import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class ServiceManagementTests(unittest.TestCase):
    def test_tui_creates_sessions_before_starting_service(self):
        import tempfile
        from pathlib import Path
        from feroku import tui

        with tempfile.TemporaryDirectory() as root:
            with (
                patch.object(tui, "ROOT", Path(root)),
                patch.object(tui, "detached_pid", return_value=None),
                patch.object(tui.subprocess, "run", side_effect=FileNotFoundError),
                patch.object(tui.subprocess, "Popen", return_value=SimpleNamespace(pid=1234)),
            ):
                self.assertEqual(tui.service("start"), "Started (PID 1234)")
                self.assertEqual((Path(root) / "sessions/.daemon.pid").read_text(), "1234")

    def test_tui_service_logs_and_diagnostics(self):
        from feroku import tui

        result = SimpleNamespace(
            returncode=0, stdout="startup\nBot token validation failed: errno=111\n"
        )
        with (
            patch.object(tui, "detached_pid", return_value=None),
            patch.object(tui.subprocess, "run", return_value=result) as run,
        ):
            lines = tui.recent_logs()
        self.assertIn("--since", run.call_args.args[0])
        self.assertIn("errno=111", lines[-1])
        self.assertIn("Bot API", tui.diagnostic(lines))
        self.assertEqual(tui.diagnostic(["started"]), "")
        self.assertIn(
            "Telegram", tui.diagnostic(["Too many messages had to be ignored consecutively"])
        )

    def test_tui_recovery_uses_only_new_logs_and_checks_readiness(self):
        from feroku import tui

        previous = ["old", "failure"]
        current = ["failure", "Feroku 3.0.0 #1234567 (Up-to-date)"]
        lines = tui.new_log_lines(previous, current)
        self.assertEqual(lines, ["Feroku 3.0.0 #1234567 (Up-to-date)"])
        self.assertEqual(tui.recovery_state("active", lines)[0], "ready")
        self.assertEqual(tui.recovery_state("active", ["connecting"])[0], "waiting")
        self.assertEqual(tui.recovery_state("failed", lines)[0], "failed")
        self.assertEqual(
            tui.recovery_state("active", ["Bot token validation failed: errno=111"])[0], "warning"
        )

    def test_dashboard_disables_local_module_and_restarts_service(self):
        import tempfile
        from pathlib import Path
        from feroku import tui

        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(tui, "ROOT", Path(root)),
        ):
            directory = Path(root, "Modules")
            directory.mkdir()
            for name in ("Active.py", "__init__.py", "notes.txt"):
                (directory / name).touch()
            self.assertEqual(tui.modules(), [directory / "Active.py"])
            with (
                patch.object(tui, "choose", side_effect=[0, 0, 1, None]),
                patch.object(tui, "service", return_value="active") as service,
            ):
                tui.dashboard(MagicMock())
                self.assertEqual(tui.modules(), [])
                service.assert_any_call("restart")
                self.assertEqual(len(list((directory / ".disabled").iterdir())), 1)
