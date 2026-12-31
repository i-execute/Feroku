import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch


class DatabaseCleanupTests(unittest.TestCase):
    def test_cleanup_removes_stale_data_and_rolls_back_failed_save(self):
        import tempfile
        from pathlib import Path
        from feroku import loader, maintenance
        from feroku.database import Database

        db = Database(MagicMock())
        db["Installer"] = {"unloaded_modules": ["Gone", "Live", "Broken"]}
        db["Gone"] = {"private": 1}
        db["GoneExtra"] = {"keep": True}
        db["Broken"] = {"keep": True}
        db["Live"] = {"__config__": {"new": 1, "old": 2}, "dynamic": 3, "legacy": 5}
        live = type("Live", (), {})()
        live.__source__ = 'self.get("dynamic")'
        db["feroku.main"] = {"command_prefix": "!"}
        live.config = loader.ModuleConfig(loader.ConfigValue("new", 0))
        registry = SimpleNamespace(modules=[live], libraries=[])
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(loader, "MODULES_PATH", Path(root)),
        ):
            Path(root, "Broken.py").touch()
            db._db_file = Path(root, "db.json")
            db.save = MagicMock(return_value=False)
            old = dict(db)
            with self.assertRaises(OSError):
                maintenance.clean_database(db, registry)
            self.assertEqual(dict(db), old)
            db.save.return_value = True
            self.assertEqual(maintenance.clean_database(db, registry), 4)
            self.assertNotIn("Gone", db)
            self.assertNotIn("GoneExtra", db)
            self.assertNotIn("Broken", db)
            self.assertEqual(db["feroku.main"], {"command_prefix": "!"})
            self.assertEqual(db["Live"], {"__config__": {"new": 1}, "dynamic": 3})
            self.assertEqual(list(Path(root).iterdir()), [Path(root, "Broken.py")])

    def test_cleanup_preserves_dynamic_keys_and_refuses_secure_boot(self):
        from feroku import maintenance
        from feroku.database import Database

        db = Database(MagicMock())
        db.save = MagicMock(return_value=True)
        module = type("Example", (), {"__origin__": "<file>"})()
        registry = SimpleNamespace(modules=[module], libraries=[])
        db["Example"] = {"old": 1, "keep": 2, "unknown": 3}
        module.__source__ = "self.get(dynamic_key)"
        self.assertEqual(maintenance.clean_database(db, registry), 0)
        module.__source__ = 'self._db["Example"]["keep"]'
        self.assertEqual(maintenance.clean_database(db, registry), 0)
        db["Shared"] = {"live": 1, "old": 2}
        module.__source__ = 'self.get("keep"); self._db.get("Shared", "live"); key = f"chat_{uid}"; self.set(key, 1)'
        db["Example"]["chat_1"] = 42
        self.assertEqual(maintenance.clean_database(db, registry), 2)
        self.assertEqual(db["Example"], {"keep": 2, "chat_1": 42})
        self.assertEqual(db["Shared"], {"live": 1})
        registry.secure_boot = True
        with self.assertRaises(RuntimeError):
            maintenance.clean_database(db, registry)
