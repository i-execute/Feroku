import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path
from unittest.mock import MagicMock, patch

from feroku import tui


class CommandLineTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.start_patch(patch.object(tui, "ROOT", self.root))
        self.start_patch(patch.dict(os.environ, {"FEROKU_EXEC_PID": ""}))

    def start_patch(self, context):
        context.start()
        self.addCleanup(context.stop)

    def test_live_logs_in_terminal_and_executor(self):
        with patch.object(tui.os, "execvp") as execute:
            tui.cli(["logs"])
            name, args = execute.call_args.args
            self.assertEqual(name, "journalctl")
            self.assertIn("-f", args)
            with patch.dict(os.environ, FEROKU_EXEC_PID="42"), patch.object(tui, "detached_pid", return_value=42):
                tui.cli(["logs"])
                name, args = execute.call_args.args
                self.assertEqual(name, "tail")
                self.assertIn("-F", args)
                self.assertEqual(args[-1], str(self.root / "feroku.log"))

    def test_other_commands_and_log_options_are_rejected(self):
        for args in (["status"], ["logs", "-f"], ["logs", "-n", "5"], ["logs", "--no-follow"]):
            with self.subTest(args=args), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as failure:
                tui.cli(args)
            self.assertEqual(failure.exception.code, 2)

    def test_log_view_follows_updates_and_resets_timeout_on_exit(self):
        screen = MagicMock()
        screen.getmaxyx.return_value = (24, 80)
        screen.getch.side_effect = [-1, ord("k"), ord("q")]
        with patch.object(tui.curses, "color_pair", return_value=0), patch.object(tui, "recent_logs", side_effect=[["old"], ["old", "new"]]) as logs:
            tui.show_logs(screen)
        self.assertEqual(logs.call_count, 2)
        self.assertIn("new", str(screen.addnstr.call_args_list))
        screen.timeout.assert_any_call(1500)
        screen.timeout.assert_called_with(-1)
