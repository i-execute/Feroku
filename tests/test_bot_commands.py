import asyncio
import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import git
from telethon import TelegramClient, events, types
from telethon.errors import BadRequestError, FloodWaitError
from telethon.tl.functions.messages import SendMessageRequest, UploadMediaRequest

from feroku import bot_setup, main, tui
from feroku.botpm import BotPM
from feroku.inline import bot_commands, welcome_card
from feroku.inline.core import InlineManager
from feroku.inline.tl import TelethonBot
from feroku.utils.rich import rich_message_to_html


TOKEN = "123456789:" + "x" * 35


class BotCommandTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        client = SimpleNamespace(dispatcher=SimpleNamespace(security=SimpleNamespace(_owner=[2])))
        self.manager = InlineManager(client, {}, SimpleNamespace(modules=[]))
        self.manager._me = 1
        self.manager.bot_username = "ExampleBot"
        self.bot = SimpleNamespace(send_rich_message=AsyncMock())
        self.manager._bot = self.bot

    async def command(self, text, sender):
        await self.manager._message_handler(SimpleNamespace(
            raw_text=text, sender_id=sender, chat_id=sender, id=1, is_private=True, out=False
        ))

    def start_client(self):
        client = AsyncMock()
        client.get_input_entity.return_value = types.InputPeerUser(99, 123)
        client.build_reply_markup = MagicMock(return_value=None)
        client._get_response_message = MagicMock()
        self.manager._bot = TelethonBot(client)
        return client

    @staticmethod
    def uploaded(document_id):
        return SimpleNamespace(document=SimpleNamespace(
            id=document_id, access_hash=34, file_reference=b"ref"
        ))

    @staticmethod
    def rich_requests(client):
        return [call.args[0] for call in client.await_args_list if isinstance(call.args[0], SendMessageRequest)]

    async def test_start_is_public_and_contains_approved_rich_card(self):
        client = self.start_client()
        snapshots = []

        async def upload(file):
            if isinstance(file, str):
                self.assertEqual(file, str(bot_commands.VIDEO))
                return types.InputFile(1, 1, "ExecuteForge.mp4", "hash")
            self.assertEqual(file.name, "install.sh")
            snapshots.append(file.read())
            return types.InputFile(2, 1, "install.sh", "hash")

        client.upload_file.side_effect = upload
        client.side_effect = [self.uploaded(12), self.uploaded(13), None, None]
        await self.command("/start", 99)
        await self.command("/start@ExampleBot payload", 99)
        self.assertEqual(client.upload_file.await_count, 2)
        self.assertTrue(bot_commands.VIDEO.is_file())
        self.assertEqual(snapshots, [bot_commands.INSTALLER.read_bytes()])
        up_video, up_installer, first, second = [call.args[0] for call in client.await_args_list]
        for upload_request in (up_video, up_installer):
            self.assertIsInstance(upload_request, UploadMediaRequest)
            self.assertTrue(bytes(upload_request))
        self.assertEqual(up_video.media.mime_type, "video/mp4")
        self.assertEqual(up_installer.media.mime_type, "application/octet-stream")
        self.assertTrue(up_installer.media.force_file)
        self.assertEqual(up_installer.media.attributes[0].file_name, "install.sh")
        for request in (first, second):
            self.assertTrue(bytes(request))
            video, title, intro, overview, features, quick, row = request.rich_message.blocks
            self.assertEqual(video.video_id, request.rich_message.documents[0].id)
            self.assertIsInstance(video, types.PageBlockVideo)
            self.assertTrue(video.loop and video.autoplay)
            self.assertIsInstance(title, types.PageBlockTitle)
            self.assertEqual(title.text.texts[1].text, " Feroku")
            self.assertEqual(intro.text.text.text, "A Telegram userbot for developers.")
            self.assertTrue(overview.bordered and overview.compact)
            self.assertEqual([r.cells[0].text.text for r in overview.rows], [
                "Version", "Runtime", "Framework", "License", "Forge modules",
            ])
            self.assertTrue(all(c.align_center for r in overview.rows for c in r.cells))
            self.assertTrue(features.open)
            self.assertFalse(quick.open)
            caption, code, document, integrity = quick.blocks
            self.assertIn("attachment is the installer snapshot", caption.text.text)
            self.assertEqual(code.language, "bash")
            self.assertEqual(code.text.text, welcome_card.INSTALL_COMMAND)
            self.assertIsInstance(document, types.PageBlockDocument)
            self.assertEqual(document.document_id, request.rich_message.documents[1].id)
            self.assertTrue(integrity.bordered and integrity.compact)
            self.assertTrue(all(c.align_center for r in integrity.rows for c in r.cells))
            self.assertEqual(integrity.rows[0].cells[1].text.text.text, welcome_card.INSTALLER_BASE[:7])
            self.assertEqual(integrity.rows[0].cells[2].text.type.url, welcome_card.GITHUB + "/commit/" + welcome_card.INSTALLER_BASE)
            self.assertEqual(integrity.rows[1].cells[1].colspan, 2)
            self.assertEqual(integrity.rows[1].cells[1].text.text.text, hashlib.sha256(snapshots[0]).hexdigest())
            self.assertEqual([(b.text.texts[1].text.strip(), b.type.url) for b in row.buttons], list(welcome_card.LINKS))
            self.assertTrue(row.align_center)
            self.assertTrue(all(b.style is None for b in row.buttons))
            self.assertIsNone(request.reply_markup)
            rendered = rich_message_to_html(request.rich_message)
            for emoji_id, alt in welcome_card.ICONS.values():
                self.assertIn(f'<tg-emoji emoji-id="{emoji_id}">{alt}</tg-emoji>', rendered)
            self.assertEqual(rendered.count("<tg-emoji "), 8)
            self.assertIn("<details open>", rendered)
            self.assertIn("<details><summary>", rendered)
            self.assertTrue(rendered.endswith("</tg-button-row>"))

    async def test_missing_video_keeps_installer_and_rich_card(self):
        client = self.start_client()
        client.upload_file.side_effect = [OSError("missing video"), types.InputFile(1, 1, "install.sh", "hash")]
        client.side_effect = [self.uploaded(13), None]
        await self.command("/start", 99)
        request, = self.rich_requests(client)
        self.assertTrue(bytes(request))
        self.assertIsInstance(request.rich_message.blocks[0], types.PageBlockTitle)
        self.assertEqual([d.id for d in request.rich_message.documents], [13])
        self.assertIn("<tg-document ", rich_message_to_html(request.rich_message))

    async def test_missing_installer_leaves_video_and_no_false_checksum(self):
        client = self.start_client()
        client.upload_file.return_value = types.InputFile(1, 1, "ExecuteForge.mp4", "hash")
        client.side_effect = [self.uploaded(12), None]
        with tempfile.TemporaryDirectory() as root:
            with patch.object(bot_commands, "INSTALLER", Path(root, "missing.sh")):
                await self.command("/start", 99)
        request, = self.rich_requests(client)
        self.assertTrue(bytes(request))
        self.assertEqual([d.id for d in request.rich_message.documents], [12])
        self.assertIsInstance(request.rich_message.blocks[0], types.PageBlockVideo)
        rendered = rich_message_to_html(request.rich_message)
        self.assertIn(welcome_card.INSTALL_COMMAND, rendered)
        self.assertNotIn("<tg-document ", rendered)
        self.assertNotIn("SHA-256", rendered)
        self.assertNotIn("attachment is", rendered)

    async def test_rejected_rich_media_falls_back_without_documents_or_custom_emoji(self):
        client = self.start_client()
        client.upload_file.return_value = types.InputFile(1, 1, "file", "hash")
        client.side_effect = [
            self.uploaded(12), self.uploaded(13),
            BadRequestError(None, "FILE_REFERENCE_EXPIRED"), None,
        ]
        await self.command("/start", 99)
        first, fallback = self.rich_requests(client)
        self.assertTrue(bytes(first))
        self.assertTrue(bytes(fallback))
        self.assertIsNone(fallback.rich_message.documents)
        self.assertIsNone(self.manager._bot._welcome_video)
        self.assertIsNone(self.manager._bot._welcome_installer)
        rendered = rich_message_to_html(fallback.rich_message)
        self.assertNotIn("<tg-emoji ", rendered)
        self.assertNotIn("<tg-document ", rendered)
        self.assertNotIn("attachment is", rendered)
        self.assertIn(welcome_card.INSTALLER_BASE_SHA, rendered)
        self.assertIn("<tg-button-row align=", rendered)

    async def test_flood_wait_does_not_send_fallback(self):
        client = self.start_client()
        client.upload_file.return_value = types.InputFile(1, 1, "file", "hash")
        client.side_effect = [self.uploaded(12), self.uploaded(13), FloodWaitError(None, capture=15)]
        with self.assertRaises(FloodWaitError):
            await self.command("/start", 99)
        self.assertEqual(len(self.rich_requests(client)), 1)

    async def test_installer_cache_invalidates_and_unpublished_commit_not_claimed(self):
        client = self.start_client()
        client.upload_file.return_value = types.InputFile(1, 1, "file", "hash")
        client.side_effect = [
            self.uploaded(12), self.uploaded(13), None,
            self.uploaded(14), None,
        ]
        original = bot_commands.INSTALLER.read_bytes()
        modified = original + bytes([10])
        with tempfile.TemporaryDirectory() as root:
            installer = Path(root, "install.sh")
            installer.write_bytes(original)
            with patch.object(bot_commands, "INSTALLER", installer):
                await self.command("/start", 99)
                installer.write_bytes(modified)
                await self.command("/start", 99)
        original_request, changed_request = self.rich_requests(client)
        self.assertEqual([d.id for d in original_request.rich_message.documents], [12, 13])
        self.assertEqual([d.id for d in changed_request.rich_message.documents], [12, 14])
        self.assertEqual(client.upload_file.await_count, 3)
        changed = rich_message_to_html(changed_request.rich_message)
        self.assertIn(hashlib.sha256(modified).hexdigest(), changed)
        self.assertIn("Local file", changed)
        self.assertNotIn("/commit/", changed)

    async def test_sync_repairs_only_missing_private_commands(self):
        client = AsyncMock(side_effect=[[], True])
        await bot_commands.sync_commands(client)
        request = client.await_args.args[0]
        self.assertIsInstance(request.scope, types.BotCommandScopeUsers)
        self.assertEqual([cmd.command for cmd in request.commands], ["start", "switch"])
        self.assertTrue(bytes(request))
        ready = AsyncMock(return_value=request.commands)
        await bot_commands.sync_commands(ready)
        ready.assert_awaited_once()

    async def test_setup_echo_only_returns_id(self):
        client = self.start_client()
        client.on = MagicMock(side_effect=lambda *_: lambda handler: handler)
        client.upload_file.return_value = types.InputFile(1, 1, "file", "hash")
        client.side_effect = [self.uploaded(12), self.uploaded(13), None]
        startup = object.__new__(BotPM)
        startup.client = client
        startup._remember_start = AsyncMock()
        startup.start_echo()
        event = SimpleNamespace(is_private=False, chat_id=99, sender_id=99, reply=AsyncMock())
        await startup._echo_handler(event)
        event.reply.assert_not_awaited()
        self.assertEqual(len(self.rich_requests(client)), 0)
        event.is_private = True
        await startup._echo_handler(event)
        event.reply.assert_awaited_once()
        self.assertIn("99", event.reply.await_args.args[0])
        client.upload_file.assert_not_awaited()
        self.assertFalse(self.rich_requests(client))

    async def test_switch_ignores_additional_owners_and_strangers(self):
        for sender in (2, 99):
            await self.command("/switch", sender)
        self.bot.send_rich_message.assert_not_awaited()
        await self.command("/switch", 1)
        key, _ = self.manager._token_switch
        html = self.bot.send_rich_message.await_args.kwargs["html"]
        self.assertIn('type="switch_inline_query_current_chat"', html)
        self.assertIn(f'query="{key} "', html)
        for sender in (2, 99, 1):
            query = SimpleNamespace(
                id=1, text=key + " " + TOKEN, sender_id=sender, answer=AsyncMock(),
                query=SimpleNamespace(peer_type=types.InlineQueryPeerTypeSameBotPM()),
                builder=SimpleNamespace(_client=TelegramClient),
            )
            with self.assertRaises(events.StopPropagation):
                await self.manager._inline_handler(query)
            if sender != 1:
                query.answer.assert_not_awaited()
            else:
                result = query.answer.await_args.args[0][0]
                self.assertNotIn(TOKEN.encode(), bytes(result))
                self.assertTrue(query.answer.await_args.kwargs["private"])
                self.assertEqual(query.answer.await_args.kwargs["cache_time"], 0)

    async def test_switch_checks_identity_and_expiry_before_saving_once(self):
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(main, "CONFIG_PATH", Path(root, "config.json")),
            patch.object(main.feroku, "restart_runtime", new_callable=AsyncMock) as restart,
            patch.object(bot_setup, "check_token", new_callable=AsyncMock, return_value="ok") as check,
        ):
            main.CONFIG_PATH.write_text('{"bot_token":"old","owner_id":1}')
            await self.command("/switch", 1)
            key, expires = self.manager._token_switch
            for sender, deadline in ((2, expires), (99, expires), (1, 0), (1, expires)):
                self.manager._token_switch = (key, deadline)
                chosen = types.UpdateBotInlineSend(user_id=sender, query=key + " " + TOKEN, id=key)
                with self.assertRaises(events.StopPropagation):
                    await self.manager._chosen_inline_handler(chosen)
                if sender != 1 or deadline == 0:
                    check.assert_not_awaited()
                    self.assertEqual(json.loads(main.CONFIG_PATH.read_text())["bot_token"], "old")
            with self.assertRaises(events.StopPropagation):
                await self.manager._chosen_inline_handler(chosen)
            await asyncio.sleep(0)
            check.assert_awaited_once_with(TOKEN)
            restart.assert_awaited_once()
            config = json.loads(main.CONFIG_PATH.read_text())
            self.assertEqual(config["owner_id"], 1)
            self.assertEqual(config["bot_token"], TOKEN)
            self.assertEqual(main.CONFIG_PATH.stat().st_mode & 0o777, 0o600)

    async def test_rejected_switch_keeps_current_bot(self):
        await self.command("/switch", 1)
        key, _ = self.manager._token_switch
        chosen = types.UpdateBotInlineSend(user_id=1, query=key + " " + TOKEN, id=key)
        with (
            patch.object(bot_setup, "check_token", new_callable=AsyncMock, return_value="invalid"),
            patch.object(bot_setup, "save_token") as save,
            self.assertRaises(events.StopPropagation),
        ):
            await self.manager._chosen_inline_handler(chosen)
        save.assert_not_called()
        self.assertNotIn(TOKEN, str(self.bot.send_rich_message.await_args))


class WelcomeProvenanceTests(unittest.TestCase):
    def test_only_matching_origin_revision_can_replace_known_snapshot(self):
        with tempfile.TemporaryDirectory() as root:
            root = Path(root)
            installer = root / "Storage" / "install.sh"
            installer.parent.mkdir()
            installer.write_bytes(b"installer revision")
            with git.Repo.init(root) as repo:
                with repo.config_writer() as config:
                    config.set_value("user", "name", "Test")
                    config.set_value("user", "email", "test@example.invalid")
                repo.index.add(["Storage/install.sh"])
                commit = repo.index.commit("Local commit")
                repo.create_remote("origin", welcome_card.GITHUB + ".git")
                with patch.object(welcome_card, "ROOT", root):
                    self.assertIsNone(welcome_card.installer_snapshot(installer)[2])
                    repo.git.update_ref("refs/remotes/origin/develop", commit.hexsha)
                    self.assertEqual(welcome_card.installer_snapshot(installer)[2], commit.hexsha)
                    installer.write_bytes(b"uncommitted installer")
                    self.assertIsNone(welcome_card.installer_snapshot(installer)[2])
                    installer.write_bytes(bot_commands.INSTALLER.read_bytes())
                    self.assertEqual(welcome_card.installer_snapshot(installer)[2], welcome_card.INSTALLER_BASE)


class DashboardBotTests(unittest.TestCase):
    def test_change_token_restarts_active_service_only_after_success(self):
        for result, status in (("invalid", "active"), ("ok", "active"), ("ok", "inactive")):
            with (
                tempfile.TemporaryDirectory() as root,
                patch.object(tui, "ROOT", Path(root)),
                patch.object(tui, "choose", side_effect=[6, None]),
                patch.object(tui, "service", return_value=status) as service,
                patch.object(tui, "recent_logs", return_value=[]),
                patch("feroku.setup_ui.Setup") as setup,
                patch.object(bot_setup, "check_token", new_callable=AsyncMock, return_value=result),
            ):
                config = Path(root, "config.json")
                config.write_text('{"bot_token":"old","owner_id":1}')
                setup.return_value.ask = AsyncMock(return_value=TOKEN)
                tui.dashboard(MagicMock())
                saved = json.loads(config.read_text())
                self.assertEqual(saved["bot_token"], TOKEN if result == "ok" else "old")
                actions = [c.args[0] for c in service.call_args_list]
                self.assertEqual("restart" in actions, result == "ok" and status == "active")
