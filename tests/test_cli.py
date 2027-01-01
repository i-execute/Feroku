import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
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

    def test_module_listing_excludes_disabled_and_linked_sources(self):
        directory = self.root / "Modules"
        directory.mkdir()
        (directory / "Weather.py").touch()
        (directory / "__init__.py").touch()
        (directory / "Linked.py").symlink_to(directory / "Weather.py")
        (directory / ".disabled").mkdir()
        (directory / ".disabled" / "Other.py").touch()
        with redirect_stdout(io.StringIO()) as output:
            self.assertEqual(tui.cli(["modules"]), 0)
        self.assertEqual(output.getvalue().splitlines(), ["Installed external modules: 1", "Weather"])

    def test_status_and_uptime_use_executor_parent(self):
        with patch.dict(os.environ, FEROKU_EXEC_PID=str(os.getpid())), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(tui.cli(["status"]), 0)
            self.assertEqual(tui.cli(["uptime"]), 0)
        self.assertIn(f"PID: {os.getpid()}", output.getvalue())
        self.assertIn("Uptime:", output.getvalue())
        self.assertNotIn("\x1b", output.getvalue())

    def test_logs_select_backend_and_respect_explicit_follow(self):
        with patch.object(tui.os, "execvp") as execute:
            tui.cli(["logs", "-n", "7"])
            name, args = execute.call_args.args
            self.assertEqual(name, "journalctl")
            self.assertIn("7", args)
            self.assertNotIn("-f", args)
            tui.cli(["logs", "-f"])
            self.assertIn("-f", execute.call_args.args[1])
            with patch.dict(os.environ, FEROKU_EXEC_PID="42"), patch.object(tui, "detached_pid", return_value=42):
                tui.cli(["logs"])
                name, args = execute.call_args.args
                self.assertEqual(name, "tail")
                self.assertIn("-F", args)
                self.assertEqual(args[-1], str(self.root / "feroku.log"))
                tui.cli(["logs", "--no-follow"])
                self.assertNotIn("-F", execute.call_args.args[1])

    def test_invalid_line_count_is_stderr_only(self):
        with redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
            with self.assertRaises(SystemExit) as failure:
                tui.cli(["logs", "-n", "-2"])
        self.assertEqual(failure.exception.code, 2)
        self.assertFalse(output.getvalue())
        self.assertIn("non-negative", errors.getvalue())

    def test_doctor_does_not_print_configuration_values(self):
        (self.root / "config.json").write_text('{"bot_token":"private-value"}')
        with (
            patch.object(tui, "service_pid", return_value=os.getpid()),
            patch.object(tui, "recent_logs", return_value=["Bot API getMe rejected: HTTP 401"]),
            redirect_stdout(io.StringIO()) as output,
            redirect_stderr(io.StringIO()) as errors,
        ):
            self.assertEqual(tui.cli(["doctor"]), 1)
        self.assertIn("api_hash", output.getvalue())
        self.assertIn("Bot API", errors.getvalue())
        self.assertNotIn("private-value", output.getvalue() + errors.getvalue())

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
