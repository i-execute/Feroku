import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from feroku import tui
from feroku.qr_card import render_qr


class TerminalSetupTests(unittest.TestCase):
    def test_setup_and_returning_user(self):
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(tui, "ROOT", Path(directory)),
            patch.object(tui.os, "chdir"),
            patch.object(tui.os, "umask"),
            patch.object(tui.os, "execv", side_effect=SystemExit) as launch,
            patch.object(tui.curses, "wrapper") as menu,
            patch("sys.stdout", new_callable=io.StringIO),
        ):
            config = Path(directory) / "config.json"
            with self.assertRaises(SystemExit):
                tui.main()
            launch.assert_called_once_with(tui.sys.executable, [tui.sys.executable, "-m", "feroku"])
            menu.assert_not_called()
            config.write_text(json.dumps(dict.fromkeys(("bot_token", "api_id", "api_hash", "owner_id"), 1)))
            tui.main()
            menu.assert_called_once_with(tui.dashboard)
            config.write_text("{")
            with self.assertRaisesRegex(SystemExit, "Cannot read"):
                tui.main()
            self.assertEqual(config.read_text(), "{")

    def test_qr_card_has_a_clear_border(self):
        with Image.open(io.BytesIO(render_qr("https://example.org/preview"))) as image:
            self.assertEqual(image.format, "PNG")
            self.assertEqual(image.size, (720, 852))
            for y in (210, 760):
                self.assertEqual(len(image.crop((90, y, 630, y + 1)).getcolors()), 1)


class GuidedSetupTests(unittest.IsolatedAsyncioTestCase):
    def screen(self, keys, width=68):
        import curses
        from unittest.mock import MagicMock
        from feroku.setup_ui import Setup

        self.display = MagicMock()
        self.display.getmaxyx.return_value = (24, width)
        self.display.get_wch.side_effect = keys
        with patch.dict("os.environ", {"NO_COLOR": "1"}):
            return Setup(self.display, curses)

    async def test_masked_paste_and_correction(self):
        ui = self.screen("example\x7fZ\r", 32)
        self.assertEqual(await ui.ask(0), "examplZ")
        self.assertNotIn("exampl", str(self.display.addnstr.call_args_list))
        self.assertIn("*******", str(self.display.addnstr.call_args_list))

    async def test_validate_fields_and_clear(self):
        ui = self.screen("bad\r0\r123\rwrong\r" + "a" * 32 + "\r123\x15456\r")
        self.assertEqual(await ui.ask(1), "123")
        self.assertEqual(await ui.ask(2), "a" * 32)
        self.assertEqual(await ui.ask(3), "456")
        self.assertNotIn("aaaaaaaa", str(self.display.addnstr.call_args_list))

    async def test_cancel_and_retry(self):
        from feroku.setup_ui import Cancelled

        ui = self.screen("\r\x1b")
        self.assertEqual(await ui.ask(0, retry=True), "")
        with self.assertRaises(Cancelled):
            await ui.ask(1)

    async def test_resume_and_network_retry(self):
        from unittest.mock import AsyncMock
        from feroku import main

        ui = self.screen("\r" + "b" * 32 + "\r")
        instance = object.__new__(main.Feroku)
        instance.api_token = None
        values = {"bot_token": "demo", "configured_bot_id": "demo", "api_id": 123}
        instance._check_bot_token = AsyncMock(side_effect=["network", "ok"])
        with (
            patch.object(main, "get_config_key", side_effect=values.get),
            patch.object(main, "save_config_key", side_effect=values.__setitem__),
        ):
            await instance._get_bot_token(ui)
            await instance._get_token(ui)
        self.assertEqual(instance.api_token.ID, 123)
        self.assertEqual(instance.api_token.HASH, "b" * 32)
        self.assertEqual(instance._check_bot_token.await_count, 2)
