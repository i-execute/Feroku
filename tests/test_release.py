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
