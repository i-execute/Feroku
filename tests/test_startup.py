import unittest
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
        with TemporaryDirectory() as root, patch.object(main, "BASE_PATH", root), patch.object(
            main.logging, "getLogger", return_value=SimpleNamespace(handlers=[handler])
        ):
            await main.Feroku._badge(SimpleNamespace(omit_log=True), client)
        rich = handler.mod.inline.bot.send_rich_message
        rich.assert_awaited_once()
        self.assertIn(main.FEROKU_IMAGE_URL, rich.await_args.kwargs["html"])
        self.assertIn("started!", rich.await_args.kwargs["html"])
        self.assertEqual(rich.await_args.kwargs["message_thread_id"], 42)
        html = parse.await_args.args[0]
        self.assertIn("started!", html)
        self.assertIn("&lt;", html)
        self.assertNotIn("commit/", html)
        self.assertNotIn("Update status", html)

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
