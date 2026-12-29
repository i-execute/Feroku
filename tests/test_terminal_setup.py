import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from feroku import tui
from feroku.qr_card import render_qr


class TerminalSetup(unittest.TestCase):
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
