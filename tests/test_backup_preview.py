import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from feroku import loader, main, system_ui
from feroku.database import Database
from feroku.Modules.Backup import Backup


def packed(files):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as archive:
        for path, content in files.items():
            archive.writestr(path, content)
    return stream.getvalue()


class RestorePreview(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        paths = patch.object(loader, "MODULES_PATH", self.root)
        paths.start()
        self.addCleanup(paths.stop)
        self.module = Backup()
        self.module._db = Database(MagicMock())
        self.module._db.save = MagicMock(return_value=True)
        self.module._db["Installer"] = {"unloaded_modules": ["Saved"]}
        self.module._db["Local"] = {"old": True}
        self.module.invoke = AsyncMock()
        self.payload = json.dumps({
            "Saved": {"version": 1},
            "Installer": {
                "loaded_modules": {"Missing": "https://example.org/Missing.py"},
                "unloaded_modules": ["Local"],
            },
        })
        self.source = b"class Saved(loader.Module): pass"
        self.archive = packed({
            "db.json": self.payload,
            "mods.zip": packed({
                "Saved.py": self.source,
                "db_mods.json": '{"Missing":"https://example.org/Missing.py"}',
            }),
        })

    async def preview(self, payload):
        reply = SimpleNamespace(media=True, download_media=AsyncMock(return_value=payload))
        message = SimpleNamespace(peer_id=7, get_reply_message=AsyncMock(return_value=reply))
        with patch.object(system_ui, "form", new_callable=AsyncMock) as form:
            await self.module.restore(message)
        self.module._db.save.assert_not_called()
        self.module.invoke.assert_not_awaited()
        self.assertTrue(form.await_args.kwargs["force_me"])
        return form.await_args.kwargs["reply_markup"]

    async def press(self, rows, index):
        button = rows[index][0]
        call = AsyncMock()
        await button["callback"](call, *button.get("args", ()))
        return call

    async def test_restore_keeps_local_bot_token(self):
        config = self.root / "config.json"
        config.write_text(json.dumps({"bot_token": "local-token"}))
        raw = json.dumps({
            "feroku.inline": {"bot_token": "invalid", "setting": True},
            "heroku.inline": {"BOT_TOKEN": "123456789:" + "x" * 35},
            "Other": {"bot_token": "module-setting"},
        })
        with (
            patch.object(main, "CONFIG_PATH", config),
            patch.object(main, "_CONFIG_CACHE", None),
            patch.object(main, "_CONFIG_MTIME_NS", None),
        ):
            for payload in (raw.encode(), packed({"db.json": raw})):
                self.module._db.save.reset_mock()
                self.module.invoke.reset_mock()
                rows = await self.preview(payload)
                await self.press(rows, 0)
                self.module._db.save.assert_called_once()
                self.assertEqual(self.module._db["feroku.inline"], {"setting": True})
                self.assertEqual(self.module._db["Other"]["bot_token"], "module-setting")
                self.assertEqual(main.get_config_key("bot_token"), "local-token")

    async def test_cancel_does_not_change_anything(self):
        rows = await self.preview(self.archive)
        call = await self.press(rows, -1)
        call.delete.assert_awaited_once()
        await self.press(rows, 1)
        self.module._db.save.assert_not_called()
        self.assertFalse(list(self.root.iterdir()))

    async def test_database_only_preserves_local_installation(self):
        local = self.root / "Local.py"
        local.write_text("class Local(loader.Module): pass")
        rows = await self.preview(self.archive)
        self.assertEqual(len(rows), 3)
        await self.press(rows, 0)
        self.assertEqual(list(self.root.iterdir()), [local])
        self.assertEqual(loader.get_unloaded_modules(self.module._db), {"Saved"})
        self.assertEqual(loader.get_module_origins(self.module._db), {})
        self.assertEqual(self.module._db["Saved"]["version"], 1)
        self.module.invoke.assert_awaited_once_with("restart", peer=7)

    async def test_install_only_local_sources_once(self):
        rows = await self.preview(self.archive)
        await self.press(rows, 1)
        await self.press(rows, 0)
        self.assertEqual((self.root / "Saved.py").read_bytes(), self.source)
        self.assertFalse(loader.get_unloaded_modules(self.module._db))
        self.assertFalse(loader.get_module_origins(self.module._db))
        self.module._db.save.assert_called_once()
        self.module.invoke.assert_awaited_once()

    async def test_save_failure_reverts_files_and_database(self):
        path = self.root / "Saved.py"
        path.write_bytes(b"old")
        rows = await self.preview(self.archive)
        self.module._db.save.return_value = False
        with self.assertLogs(level="ERROR"):
            await self.press(rows, 1)
        self.assertEqual(path.read_bytes(), b"old")
        self.assertEqual(self.module._db["Local"], {"old": True})
        self.module.invoke.assert_not_awaited()

    async def test_invalid_database(self):
        for data in (b"{}", b"[]", b'{"value":true}', b"broken"):
            with self.assertRaises(ValueError):
                self.module._read_backup(data)
        self.module._db.save.assert_not_called()

    async def test_unreadable_modules_still_offer_database(self):
        with self.assertLogs(level="WARNING"):
            rows = await self.preview(packed({"db.json": self.payload, "mods.zip": b"broken"}))
        self.assertEqual(len(rows), 2)
        await self.press(rows, 0)
        self.assertEqual(self.module._db["Saved"]["version"], 1)

    async def test_links_without_files_are_not_installable(self):
        data = packed({"db.json": self.payload, "mods.zip": packed({"db_mods.json": "{}"})})
        rows = await self.preview(data)
        self.assertEqual(len(rows), 2)
        await self.press(rows, 0)
        self.assertFalse(loader.get_module_origins(self.module._db))
        self.assertFalse(list(self.root.iterdir()))
