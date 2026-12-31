import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class ModuleLifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def test_startup_skips_missing_local_modules_without_downloading(self):
        from feroku.Modules.Installer import Installer
        from feroku.database import Database

        instance = Installer()
        instance._db = Database(MagicMock())
        instance._db["Installer"] = {"loaded_modules": {"Missing": "https://example.org/x.py"}}
        instance.allmodules = SimpleNamespace(modules=[])
        instance._download_text = AsyncMock()
        await instance._load_stored_modules()
        instance._download_text.assert_not_awaited()

    async def test_reload_replaces_commands_and_recovers_after_invalid_source(self):
        import tempfile
        from pathlib import Path
        from feroku import loader
        from feroku.database import Database

        client = SimpleNamespace(
            tg_id=1,
            add_event_handler=MagicMock(),
            remove_event_handler=MagicMock(),
            dispatcher=SimpleNamespace(raw_handlers=[], bot_update_handlers=[]),
        )
        db = Database(client)
        db.save = MagicMock(return_value=True)
        registry = loader.Modules(client, db)
        source = """from .. import loader

class LocalDemo(loader.Module):
    strings = {"name": "LocalDemo"}

    async def client_ready(self):
        self.set("ready", self.get("ready", 0) + 1)

    async def on_unload(self):
        self.set("stopped", True)

    @loader.command()
    async def demo(self, message):
        return 1
"""
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(loader, "MODULES_PATH", Path(root)),
        ):
            path = loader.save_module_source(source)
            (old,) = await registry._register_modules([str(path)], "<file>")
            registry.send_config_one(old)
            await registry.send_ready_one(old)
            path.write_text(source.replace("return 1", "return 2"))
            new = await registry.reload_local(old)
            self.assertIsNot(old, new)
            self.assertEqual(await registry.commands["demo"](None), 2)
            self.assertEqual(db["LocalDemo"]["ready"], 2)
            self.assertTrue(db["LocalDemo"]["stopped"])
            self.assertEqual(registry.modules, [new])
            self.assertTrue(path.exists())
            self.assertEqual(loader.get_unloaded_modules(db), set())
            path.write_text("raise RuntimeError('invalid replacement')\n" + source)
            with self.assertRaises(RuntimeError):
                await registry.reload_local(new)
            self.assertEqual(len(registry.modules), 1)
            self.assertEqual(await registry.commands["demo"](None), 2)
            self.assertIn("invalid replacement", path.read_text())

    async def test_unload_requires_choice(self):
        from feroku.Modules.Installer import Installer

        installer = Installer()
        installer.lookup = MagicMock(return_value=object())
        installer.unload_module = AsyncMock(return_value="OK")
        command = SimpleNamespace(message=".ulm Example", is_reply=True)
        with patch("feroku.system_ui.form", new_callable=AsyncMock) as form:
            await installer.ulm(command)
            installer.unload_module.assert_not_awaited()
            buttons = form.await_args.kwargs["reply_markup"]
        call = MagicMock()
        call.edit = AsyncMock()
        button = buttons[1][0]
        await button["callback"](call, *button["args"])
        installer.unload_module.assert_awaited_once_with("Example", force=True)
        self.assertIn("Started unloading", call.edit.await_args_list[0].args[0])
        self.assertEqual(call.edit.await_args_list[-1].args[0], "OK")
