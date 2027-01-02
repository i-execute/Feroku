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


class BackupRestoreTests(unittest.IsolatedAsyncioTestCase):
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
        self.module.lookup = MagicMock()
        self.restart = self.module.lookup.return_value.restart_from_restore
        self.payload = json.dumps(
            {
                "Saved": {"version": 1},
                "Installer": {
                    "loaded_modules": {"Missing": "https://example.org/Missing.py"},
                    "unloaded_modules": ["Local"],
                },
            }
        )
        self.source = b"class Saved(loader.Module): pass"
        self.archive = packed(
            {
                "db.json": self.payload,
                "mods.zip": packed(
                    {
                        "Saved.py": self.source,
                        "db_mods.json": '{"Missing":"https://example.org/Missing.py"}',
                    }
                ),
            }
        )

    async def preview(self, payload):
        reply = SimpleNamespace(media=True, download_media=AsyncMock(return_value=payload))
        message = SimpleNamespace(peer_id=7, get_reply_message=AsyncMock(return_value=reply))
        with patch.object(system_ui, "form", new_callable=AsyncMock) as form:
            await self.module.restore(message)
        self.module._db.save.assert_not_called()
        self.restart.assert_not_called()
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
        raw = json.dumps(
            {
                "feroku.inline": {"bot_token": "invalid", "setting": True},
                "heroku.inline": {"BOT_TOKEN": "123456789:" + "x" * 35},
                "Other": {"bot_token": "module-setting"},
            }
        )
        with (
            patch.object(main, "CONFIG_PATH", config),
            patch.object(main, "_CONFIG_CACHE", None),
            patch.object(main, "_CONFIG_MTIME_NS", None),
        ):
            for payload in (raw.encode(), packed({"db.json": raw})):
                self.module._db.save.reset_mock()
                self.restart.reset_mock()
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
        call = await self.press(rows, 0)
        self.assertEqual(list(self.root.iterdir()), [local])
        self.assertEqual(loader.get_unloaded_modules(self.module._db), {"Saved"})
        self.assertEqual(loader.get_module_origins(self.module._db), {})
        self.assertEqual(self.module._db["Saved"]["version"], 1)
        self.restart.assert_called_once_with(call, False)

    async def test_install_only_local_sources_once(self):
        rows = await self.preview(self.archive)
        await self.press(rows, 1)
        await self.press(rows, 0)
        self.assertEqual((self.root / "Saved.py").read_bytes(), self.source)
        self.assertFalse(loader.get_unloaded_modules(self.module._db))
        self.assertFalse(loader.get_module_origins(self.module._db))
        self.module._db.save.assert_called_once()
        self.restart.assert_called_once()

    async def test_save_failure_reverts_files_and_database(self):
        path = self.root / "Saved.py"
        path.write_bytes(b"old")
        rows = await self.preview(self.archive)
        self.module._db.save.return_value = False
        with self.assertLogs(level="ERROR"):
            await self.press(rows, 1)
        self.assertEqual(path.read_bytes(), b"old")
        self.assertEqual(self.module._db["Local"], {"old": True})
        self.restart.assert_not_called()

    async def test_invalid_database_is_rejected_before_restore(self):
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

    async def test_restore_legacy_config_from_json_and_zip(self):
        payload = json.dumps(
            {
                "ataraxiaInfoMod": {
                    "__config__": {"rich_mode": False, "help_banner_url": "https://a/b"}
                },
                "HerokuConfigMod": {"__config__": {"cfg_emoji": "X"}},
                "Help": {"__config__": {"media_quote": False}},
                "Tester": {"__config__": {"custom_message": "{ping}", "rich_logs": False}},
            }
        ).encode()
        for data in (payload, packed({"db.json": payload})):
            self.restart.reset_mock()
            self.module._db.save.reset_mock()
            rows = await self.preview(data)
            self.assertEqual(len(rows), 2)
            call = await self.press(rows, 0)
            self.restart.assert_called_once_with(call, False)
            self.assertEqual(
                self.module._db["Help"]["__config__"],
                {
                    "BANNER_URL": "https://a/b",
                    "RICH_MODE": False,
                    "QUOTE_MEDIA": False,
                },
            )
            self.assertEqual(self.module._db["Config"]["__config__"], {"CONFIG_EMOJI": "X"})
            self.assertEqual(
                self.module._db["Tester"]["__config__"],
                {
                    "CUSTOM_MESSAGE": "{ping}",
                    "RICH_LOGS": False,
                },
            )


class BackupCreationTests(unittest.IsolatedAsyncioTestCase):
    def test_backup_includes_only_active_module_sources(self):

        backup = Backup()
        backup._db = Database(MagicMock())
        backup._db["Installer"] = {
            "unloaded_modules": ["Gone"],
            "loaded_modules": {
                name: "https://example.org/" + name + ".py"
                for name in ("Active", "Gone", "Missing")
            },
        }
        backup._db["Gone"] = {"value": 1}
        backup.allmodules = SimpleNamespace(
            modules=[type("Active", (), {"__origin__": "<file>"})()]
        )
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(loader, "MODULES_PATH", Path(root)),
        ):
            for name in ("Active", "Gone", "Inactive"):
                Path(root, name + ".py").write_text(f"class {name}(loader.Module): pass")
            with zipfile.ZipFile(backup._build_archive()) as outer:
                database = json.loads(outer.read("db.json"))
                self.assertNotIn("Gone", database)
                self.assertIn("Gone", backup._db)
                with zipfile.ZipFile(io.BytesIO(outer.read("mods.zip"))) as inner:
                    self.assertEqual(set(inner.namelist()), {"Active.py", "db_mods.json"})
                    self.assertEqual(list(json.loads(inner.read("db_mods.json"))), ["Active"])

    async def test_backup_edits_progress(self):

        backup = Backup()
        backup._content_channel_id = 888
        backup.get_prefix = lambda: "."
        backup._send_backup = AsyncMock(return_value=(SimpleNamespace(id=456), 123))
        status = MagicMock()
        with patch("feroku.system_ui.answer", new_callable=AsyncMock, return_value=status) as send:
            await backup.backup(MagicMock())
            self.assertIn("Creating backup", send.await_args_list[0].args[2])
            self.assertIs(send.await_args.args[1], status)
            self.assertIn("https://t.me/c/888/123/456", send.await_args.args[2])


class RestoreStatusTests(unittest.IsolatedAsyncioTestCase):
    async def test_restart_edits_original_restore_form_through_completion(self):
        from telethon import types
        from feroku.Modules.Restart import Restart

        module = Restart()
        state = {}
        module.set = state.__setitem__
        module.get = state.get
        module._queue_restart = MagicMock()
        module._edit_restart_message = AsyncMock()
        inline_id = types.InputBotInlineMessageID(2, 3, 4)
        call = SimpleNamespace(inline_message_id=inline_id, form={"chat": 7, "message_id": 12})
        module.restart_from_restore(call, False)
        module._queue_restart.assert_called_once()
        self.assertEqual(module._decode_inline_id(state["restart_message"]["inline"]), inline_id)
        await module.client_ready()
        await module.full_restart_complete()
        self.assertEqual(module._edit_restart_message.await_count, 2)
        for edit in module._edit_restart_message.await_args_list:
            self.assertIn("Database restored", edit.args[0])
        self.assertIsNone(state["restart_message"])
