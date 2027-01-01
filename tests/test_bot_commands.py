import asyncio
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from telethon import TelegramClient, events, types
from telethon.tl.functions.messages import UploadMediaRequest

from feroku import bot_setup, main, tui
from feroku.inline import bot_commands
from feroku.inline.core import InlineManager
from feroku.inline.tl import TelethonBot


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

    async def test_start_is_public_and_contains_video_and_two_links(self):
        client = AsyncMock()
        client.get_input_entity.return_value = types.InputPeerUser(99, 123)
        client.upload_file.return_value = types.InputFile(1, 1, "ExecuteForge.mp4", "hash")
        client.build_reply_markup = MagicMock(return_value=None)
        client._get_response_message = MagicMock()
        document = SimpleNamespace(id=12, access_hash=34, file_reference=b"ref")
        client.side_effect = [SimpleNamespace(document=document), None, None]
        self.manager._bot = TelethonBot(client)
        await self.command("/start", 99)
        await self.command("/start@ExampleBot payload", 99)
        client.upload_file.assert_awaited_once_with(str(bot_commands.VIDEO))
        self.assertTrue(bot_commands.VIDEO.is_file())
        upload, first, second = [call.args[0] for call in client.await_args_list]
        self.assertIsInstance(upload, UploadMediaRequest)
        self.assertTrue(bytes(upload))
        for request in (first, second):
            self.assertTrue(bytes(request))
            video, row = request.rich_message.blocks
            self.assertEqual(video.video_id, request.rich_message.documents[0].id)
            self.assertIsInstance(video, types.PageBlockVideo)
            self.assertTrue(video.loop and video.autoplay)
            self.assertEqual([(b.text.text, b.type.url) for b in row.buttons], list(bot_commands.LINKS))
            self.assertIsNone(request.reply_markup)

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
