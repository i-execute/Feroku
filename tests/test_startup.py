import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from feroku import loader
from feroku.database import Database


class StartupTests(unittest.IsolatedAsyncioTestCase):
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
