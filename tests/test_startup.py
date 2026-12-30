import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from feroku import loader
from feroku.database import Database


class StartupTests(unittest.IsolatedAsyncioTestCase):
    async def test_archive_startup_badge_without_git(self):
        from tempfile import TemporaryDirectory
        from feroku import main

        client = MagicMock()
        client.feroku_me.premium = False
        client.feroku_db.get.return_value = "<"
        parse = AsyncMock(return_value=("started", []))
        client.feroku_inline.bot.client._parse_message_text = parse
        handler = MagicMock()
        handler.mod.config = {"RICH_LOGS": True}
        handler.get_logs_topic_id = AsyncMock(return_value=42)
        handler.mod.inline.bot.send_rich_message = AsyncMock()
        with TemporaryDirectory() as root, patch.object(main, "BASE_PATH", root), patch.object(main, "_startup_photo", side_effect=OSError("offline")), patch.object(
            main.logging, "getLogger", return_value=SimpleNamespace(handlers=[handler])
        ):
            await main.Feroku._badge(SimpleNamespace(omit_log=True), client)
        rich = handler.mod.inline.bot.send_rich_message
        rich.assert_awaited_once()
        self.assertEqual(rich.await_args.kwargs["rich_message"].blocks[-1].text.text, "started")
        self.assertEqual(rich.await_args.kwargs["message_thread_id"], 42)
        html = parse.await_args.args[0]
        self.assertIn("started!", html)
        self.assertIn("&lt;", html)
        self.assertNotIn("commit/", html)
        self.assertNotIn("Update status", html)

    async def test_badge_uploads_photo_and_keeps_line_breaks(self):
        from tempfile import TemporaryDirectory
        from feroku import main
        from telethon.tl.functions.messages import UploadMediaRequest
        from telethon.tl.types import PageBlockPhoto

        client = MagicMock()
        client.feroku_me.premium = False
        client.feroku_db.get.return_value = "."
        bot = client.feroku_inline.bot.client
        bot._parse_message_text = AsyncMock(return_value=("started\ncommit\nprefix", []))
        bot.upload_file = AsyncMock(return_value="uploaded")
        bot.get_input_entity = AsyncMock(return_value="peer")
        photo = SimpleNamespace(id=1, access_hash=2, file_reference=b"ref")
        bot.side_effect = lambda request: self._badge_media(request, photo)
        handler = MagicMock()
        handler.mod.config = {"RICH_LOGS": True}
        handler.mod.inline.bot.send_rich_message = AsyncMock()
        handler.get_logs_topic_id = AsyncMock(return_value=42)
        with TemporaryDirectory() as root, patch.object(main, "BASE_PATH", root), patch.object(
            main.logging, "getLogger", return_value=SimpleNamespace(handlers=[handler])
        ):
            await main.Feroku._badge(SimpleNamespace(omit_log=True), client)
        self.assertIsInstance(bot.call_args.args[0], UploadMediaRequest)
        image = bot.upload_file.await_args.args[0]
        self.assertEqual(image.getvalue(), Path(main.utils.get_asset_path("Feroku.PNG")).read_bytes())
        rich = handler.mod.inline.bot.send_rich_message.await_args.kwargs["rich_message"]
        self.assertIsInstance(rich.blocks[0], PageBlockPhoto)
        self.assertEqual(rich.blocks[1].text.text, "started\ncommit\nprefix")
        self.assertEqual(rich.photos[0].file_reference, b"ref")

    async def test_startup_photo_download_reads_all_chunks(self):
        from feroku import main

        data = Path(main.utils.get_asset_path("Feroku.PNG")).read_bytes()
        response = MagicMock()
        response.__aenter__ = AsyncMock(return_value=response)
        response.__aexit__ = AsyncMock(return_value=False)
        response.content.iter_chunked.return_value.__aiter__.return_value = [data[:13780], data[13780:]]
        session = MagicMock()
        session.__aenter__ = AsyncMock(return_value=session)
        session.__aexit__ = AsyncMock(return_value=False)
        session.get.return_value = response
        with patch.object(main.utils, "get_asset_path", return_value="/missing/Feroku.PNG"), patch.object(
            main.aiohttp, "ClientSession", return_value=session
        ):
            image = await main._startup_photo()
        self.assertEqual(image.read(), data)

    async def _badge_media(self, request, photo):
        return SimpleNamespace(photo=photo)

    def test_handler_refresh_waits_for_client_ready(self):
        registry = loader.Modules.__new__(loader.Modules)
        module = SimpleNamespace(
            feroku_watchers={"watcher": "watch"},
            feroku_commands={"run": "command"},
            feroku_inline_handlers={"inline": "handler"},
            feroku_callback_handlers={"callback": "callback"},
            _feroku_ready=False,
        )
        registry.modules = [module]
        registry._refresh_handlers()
        self.assertEqual(registry.watchers, [])
        self.assertEqual(registry.commands, {})
        self.assertEqual(registry.inline_handlers, {})
        self.assertEqual(registry.callback_handlers, {})
        module._feroku_ready = True
        registry._refresh_handlers()
        self.assertEqual(registry.watchers, ["watch"])
        self.assertEqual(registry.commands, {"run": "command"})

    async def test_only_logs_and_backups_then_one_cached_lookup(self):
        client = AsyncMock()
        client.loader = SimpleNamespace(inline=SimpleNamespace(bot_id=43))
        client.get_participants.return_value = [SimpleNamespace(id=43)]
        client.get_entity.return_value = SimpleNamespace(id=1)
        db = Database(client)
        db.save = MagicMock(return_value=True)
        db["feroku.forums"] = {"channel_id": 1}
        with patch("feroku.utils.asset_forum_topic", new_callable=AsyncMock) as topic:
            await db.ensure_content_channel()
            self.assertEqual([x.args[3] for x in topic.await_args_list], ["Logs", "Backups"])
            db.set("feroku.forums", "forums_cache", {"feroku-userbot": {"Logs": 2, "Backups": 3}})
            client.return_value = SimpleNamespace(topics=[SimpleNamespace(id=2), SimpleNamespace(id=3)])
            await db.ensure_content_channel()
            self.assertEqual(topic.await_count, 2)
            self.assertEqual(client.await_args.args[0].topics, [2, 3])
            client.get_participants.assert_awaited_once()

    def test_rich_spacing(self):
        from feroku.inline.tl import TelethonBot
        from feroku.tl_cache import CustomTelegramClient
        from feroku.system_ui import render

        for client in (TelethonBot, CustomTelegramClient):
            rich = client._rich_input(html="A\r\n\r\nB<br>\n<br/>C")
            self.assertEqual(rich.html, "A\nB<br>C")
            self.assertEqual(client._rich_input(markdown="A\n\nB").markdown, "A\nB")
        self.assertEqual(render("A\n\nB"), "A<br>B")

    def test_rich_block_spacing(self):
        from feroku.Modules.Executor import Executor
        from feroku.Modules.Restart import Restart
        from feroku.inline.tl import TelethonBot
        from feroku.system_ui import render
        from feroku.tl_cache import CustomTelegramClient
        from telethon.tl.types import InputRichMessageHTML

        restart = Restart.strings
        status = render(restart["restarting"] + "\n" + restart["fully_loaded"].format(50, 137))
        self.assertIn("</h2><blockquote>", status)
        self.assertIn("</blockquote><blockquote>", status)
        shell = Executor.strings
        output = render("start" + shell["stdout"] + "a\nb\n" + shell["stderr"] + "c\n" + shell["end"] + "\ntime")
        self.assertIn("start<pre>", output)
        self.assertIn("a\nb</code></pre><pre>", output)
        self.assertTrue(output.endswith("c</code></pre>time"))
        source = InputRichMessageHTML(html="<pre>a</pre><br>\n<pre>b</pre>", rtl=True)
        for client in (TelethonBot, CustomTelegramClient):
            result = client._rich_input(rich_message=source)
            self.assertEqual(result.html, "<pre>a</pre><pre>b</pre>")
            self.assertTrue(result.rtl)
        self.assertIn("<br>", source.html)
