import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from feroku.inline.form import _input_title_symbol


class ReleaseTests(unittest.IsolatedAsyncioTestCase):
    def test_input_cycles(self):
        for cycle in ("ABXY", "↑↓←→"):
            self.assertEqual("".join(_input_title_symbol(i, cycle) for i in range(1, 9)), cycle * 2)

    def test_sudo_reply_identity(self):
        from feroku.Modules.Executor import Executor

        keys = set()
        for peer in (123, -123, -1000000000123):
            form = SimpleNamespace(form={"peer_id": peer, "chat": 123, "message_id": 42})
            reply = SimpleNamespace(chat_id=peer, id=42)
            self.assertEqual(Executor._message_key(form), Executor._message_key(reply))
            keys.add(Executor._message_key(form))
        self.assertEqual(len(keys), 3)

    async def test_auto_inline(self):
        from feroku import main

        session = MagicMock()
        session.get.return_value.__aenter__.return_value.json = AsyncMock(side_effect=[
            {"ok": True, "result": {"is_bot": True, "supports_inline_queries": state}}
            for state in (False, True)
        ])
        session.post.return_value.__aenter__.return_value.json = AsyncMock(return_value={"ok": True})
        with patch.object(main.aiohttp, "ClientSession") as client:
            client.return_value.__aenter__.return_value = session
            status = await main.feroku._check_bot_token("123456789:" + "a" * 35)
        self.assertEqual(status, "ok")
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(session.post.call_args.kwargs["json"], {"supports_inline_queries": True})

    async def test_no_download_on_boot(self):
        from feroku.Modules.Installer import Installer
        from feroku.database import Database

        instance = Installer()
        instance._db = Database(MagicMock())
        instance._db["Installer"] = {"loaded_modules": {"Missing": "https://example.org/x.py"}}
        instance.allmodules = SimpleNamespace(modules=[])
        instance._download_text = AsyncMock()
        await instance._load_stored_modules()
        instance._download_text.assert_not_awaited()
