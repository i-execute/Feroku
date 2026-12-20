import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from feroku.inline.form import _input_title_symbol


class ReleaseTests(unittest.IsolatedAsyncioTestCase):
    def test_input_cycles(self):
        for cycle in ("ABXY", "↑↓←→"):
            self.assertEqual("".join(_input_title_symbol(i, cycle) for i in range(1, 9)), cycle * 2)
