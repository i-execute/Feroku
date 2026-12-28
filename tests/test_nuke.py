import sys
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from Storage import nuke


class NukeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.root = self.home / "Feroku"
        self.temp = self.home / "tmp"
        self.units = self.home / ".config/systemd/user"
        self.site = self.home / ".cloudflared_on_userbot/123/site_a"
        self.keep = self.home / ".cloudflared_on_userbot/456/site_a"
        for path in (self.root / "feroku", self.temp / "Uploader-123",
                     self.temp / "Uploader-456", self.temp / "feroku-work",
                     self.units / "default.target.wants", self.site, self.keep):
            path.mkdir(parents=True)
        (self.root / "feroku/__main__.py").touch()
        (self.temp / "XRay-123").symlink_to(self.keep)
        for name, directory in (("feroku", self.root), ("wd-a-app", self.site),
                                ("wd-a-cf", self.site.parent), ("other", self.keep),
                                ("dev", self.home / "Repo/Feroku")):
            unit = self.units / (name + ".service")
            unit.write_text(f'[Service]\nWorkingDirectory={directory}\nExecStart="{directory}/app"\n')
            (self.units / "default.target.wants" / unit.name).symlink_to(unit)

    def test_scoped_removal(self):
        with patch.object(nuke, "processes", return_value={}), patch.object(
            nuke.subprocess, "run"
        ) as run:
            snapshot = (
                f"Id=arbitrary.service\nWorkingDirectory={self.site}\nTransient=yes\n\n"
                f"Id=custom.service\nExecStart={{ path=/bin/python ; argv[]=/bin/python {self.root}/worker.py ; }}\n\n"
                f"Id=other.service\nWorkingDirectory={self.keep}\n\n"
                f"Id=cleanup.service\nMainPID={nuke.os.getpid()}\nWorkingDirectory={self.root}\n"
            )
            run.side_effect = lambda cmd, **kw: subprocess.CompletedProcess(
                cmd, 0, snapshot if "show" in cmd else "inactive"
            )
            nuke.cleanup(self.root, self.home, self.temp, "123")
        self.assertEqual(run.call_args.args[0], ["systemctl", "--user", "daemon-reload"])
        self.assertEqual({c.args[0][-1] for c in run.call_args_list if "is-active" in c.args[0]},
                         {"feroku.service", "wd-a-app.service", "wd-a-cf.service",
                          "arbitrary.service", "custom.service"})
        run.assert_any_call(["systemctl", "--user", "stop", "--", "arbitrary.service"],
                            check=True, timeout=120)
        self.assertFalse(self.root.exists())
        self.assertFalse(self.site.exists())
        self.assertTrue(self.keep.exists())
        self.assertFalse((self.temp / "Uploader-123").exists())
        self.assertFalse((self.temp / "feroku-work").exists())
        self.assertTrue((self.temp / "Uploader-456").exists())
        self.assertTrue((self.temp / "XRay-123").is_symlink())
        self.assertEqual({p.name for p in (self.units / "default.target.wants").iterdir()},
                         {"dev.service", "other.service"})

    def test_stop_failure_preserves_installation(self):
        with patch.object(nuke, "live_services", return_value={}), patch.object(nuke.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "stop")):
            with self.assertRaises(subprocess.CalledProcessError):
                nuke.cleanup(self.root, self.home, self.temp, "123")
        self.assertTrue(self.root.exists())
        self.assertTrue(self.site.exists())

    def test_orphan_shutdown(self):
        process = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)", str(self.site)])
        try:
            nuke.stop_processes((str(self.site),))
            self.assertEqual(process.wait(), -15)
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
