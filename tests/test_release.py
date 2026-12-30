import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

from feroku.inline.form import _input_title_symbol


class ReleaseTests(unittest.IsolatedAsyncioTestCase):
    def test_input_cycles(self):
        for cycle in ("ABXY", "↑↓←→"):
            self.assertEqual(_input_title_symbol(0, cycle), "")
            self.assertEqual(
                "".join(_input_title_symbol(i, cycle) for i in range(1, 9)), cycle * 2
            )

    def test_tui_creates_sessions_before_starting_service(self):
        import tempfile
        from pathlib import Path
        from feroku import tui

        with tempfile.TemporaryDirectory() as root:
            with patch.object(tui, "ROOT", Path(root)), patch.object(
                tui, "detached_pid", return_value=None
            ), patch.object(tui.subprocess, "run", side_effect=FileNotFoundError), patch.object(
                tui.subprocess, "Popen", return_value=SimpleNamespace(pid=1234)
            ):
                self.assertEqual(tui.service("start"), "Started (PID 1234)")
                self.assertEqual((Path(root) / "sessions/.daemon.pid").read_text(), "1234")

    def test_tui_service_logs_and_diagnostics(self):
        from feroku import tui

        result = SimpleNamespace(returncode=0, stdout="startup\nBot token validation failed: errno=111\n")
        with patch.object(tui, "detached_pid", return_value=None), patch.object(
            tui.subprocess, "run", return_value=result
        ) as run:
            lines = tui.recent_logs()
        self.assertIn("--since", run.call_args.args[0])
        self.assertIn("errno=111", lines[-1])
        self.assertIn("Bot API", tui.diagnostic(lines))
        self.assertEqual(tui.diagnostic(["started"]), "")
        self.assertIn("Telegram", tui.diagnostic(["Too many messages had to be ignored consecutively"]))

    def test_tui_recovery_uses_only_new_logs_and_checks_readiness(self):
        from feroku import tui

        previous = ["old", "failure"]
        current = ["failure", "Feroku 3.0.0 #1234567 (Up-to-date)"]
        lines = tui.new_log_lines(previous, current)
        self.assertEqual(lines, ["Feroku 3.0.0 #1234567 (Up-to-date)"])
        self.assertEqual(tui.recovery_state("active", lines)[0], "ready")
        self.assertEqual(tui.recovery_state("active", ["connecting"])[0], "waiting")
        self.assertEqual(tui.recovery_state("failed", lines)[0], "failed")
        self.assertEqual(tui.recovery_state("active", ["Bot token validation failed: errno=111"])[0], "warning")

    def test_sudo_reply_identity(self):
        from feroku.Modules.Executor import Executor

        keys = set()
        for peer in (123, -123, -1000000000123):
            form = SimpleNamespace(
                form={"peer_id": peer, "chat": 123, "message_id": 42}
            )
            reply = SimpleNamespace(chat_id=peer, id=42)
            self.assertEqual(Executor._message_key(form), Executor._message_key(reply))
            keys.add(Executor._message_key(form))
        self.assertEqual(len(keys), 3)

    async def test_auto_inline(self):
        from feroku import main

        session = MagicMock()
        session.get.return_value.__aenter__.return_value.json = AsyncMock(
            side_effect=[
                {
                    "ok": True,
                    "result": {"is_bot": True, "supports_inline_queries": state},
                }
                for state in (False, True)
            ]
        )
        session.post.return_value.__aenter__.return_value.json = AsyncMock(
            return_value={"ok": True}
        )
        with patch.object(main.aiohttp, "ClientSession") as client:
            client.return_value.__aenter__.return_value = session
            status = await main.feroku._check_bot_token("123456789:" + "a" * 35)
        self.assertEqual(status, "ok")
        self.assertEqual(session.get.call_count, 2)
        self.assertEqual(
            session.post.call_args.kwargs["json"], {"supports_inline_queries": True}
        )

    async def test_token_check_logs_network_code_without_token(self):
        import aiohttp
        from feroku import main

        token = "123456789:" + "a" * 35
        error = aiohttp.ClientConnectorError(None, OSError(111, token))
        with patch.object(main.aiohttp, "ClientSession", side_effect=error), self.assertLogs(level="ERROR") as captured:
            status = await main.feroku._check_bot_token(token)
        self.assertEqual(status, "network")
        self.assertIn("errno=111", captured.output[0])
        self.assertIn("ClientConnectorError", captured.output[0])
        self.assertNotIn(token, captured.output[0])

    async def test_no_download_on_boot(self):
        from feroku.Modules.Installer import Installer
        from feroku.database import Database

        instance = Installer()
        instance._db = Database(MagicMock())
        instance._db["Installer"] = {
            "loaded_modules": {"Missing": "https://example.org/x.py"}
        }
        instance.allmodules = SimpleNamespace(modules=[])
        instance._download_text = AsyncMock()
        await instance._load_stored_modules()
        instance._download_text.assert_not_awaited()

    def test_backup_only_live_sources(self):
        import io
        import json
        import tempfile
        import zipfile
        from pathlib import Path
        from feroku import loader
        from feroku.Modules.Backup import Backup
        from feroku.database import Database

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
                Path(root, name + ".py").write_text(
                    f"class {name}(loader.Module): pass"
                )
            with zipfile.ZipFile(backup._build_archive()) as outer:
                database = json.loads(outer.read("db.json"))
                self.assertNotIn("Gone", database)
                self.assertIn("Gone", backup._db)
                with zipfile.ZipFile(io.BytesIO(outer.read("mods.zip"))) as inner:
                    self.assertEqual(
                        set(inner.namelist()), {"Active.py", "db_mods.json"}
                    )
                    self.assertEqual(
                        list(json.loads(inner.read("db_mods.json"))), ["Active"]
                    )

    def test_selective_cleanup_and_rollback(self):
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

    async def test_topic_code_block(self):
        from feroku.log import TelegramLogsHandler

        logs = TelegramLogsHandler([], 10)
        from telethon.tl import types
        from feroku.inline.tl import TelethonBot

        client = AsyncMock()
        client.get_input_entity.return_value = types.InputPeerSelf()
        client.build_reply_markup = MagicMock(return_value=None)
        client._get_response_message = MagicMock()
        logs._mod = SimpleNamespace(
            config={"RICH_LOGS": True, "RICH_MODE": False},
            logchat=7,
            inline=SimpleNamespace(bot=TelethonBot(client)),
        )
        await logs._send_log("a < b & c\n\nline", 9)
        request = client.await_args.args[0]
        self.assertTrue(bytes(request))
        self.assertEqual(request.reply_to.reply_to_msg_id, 9)
        block = request.rich_message.blocks[0]
        self.assertIsInstance(block, types.PageBlockPreformatted)
        self.assertEqual(block.text.text, "a < b & c\nline")
        logs._mod.config["RICH_LOGS"] = False
        await logs._send_log("a", 9)
        self.assertEqual(client.send_message.await_args.args, (7, "<code>a</code>"))

    def test_rich_copy_and_mentions(self):
        from feroku import system_ui
        from telethon.tl.types import InputRichMessageHTML

        text = system_ui.copy_codes("<code>12.5 ms</code> <code>.help</code>")
        self.assertIn('type="copy_text" text="12.5 ms"', text)
        self.assertIn('text=".help"', text)
        self.assertTrue(bytes(InputRichMessageHTML(text)))
        self.assertEqual(system_ui.developer_text('<a href="x">@Author</a>'), "@Author")
        self.assertEqual(system_ui.developer_text("https://t.me/Author"), "@Author")

    def test_manager_local_sources(self):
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

    def test_credentials_preserve_bot(self):
        import tempfile
        import json
        from pathlib import Path
        from feroku import main, configurator

        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(main, "CONFIG_PATH", Path(root, "config.json")),
            patch.object(main, "_CONFIG_CACHE", None),
            patch.object(main, "_CONFIG_MTIME_NS", None),
            patch("builtins.input", return_value="1234"),
            patch.object(configurator, "getpass", return_value="a" * 32),
        ):
            main.save_config_key("bot_token", "test-token")
            configurator.api_config()
            data = json.loads(main.CONFIG_PATH.read_text())
            self.assertEqual(
                data, {"bot_token": "test-token", "api_id": 1234, "api_hash": "a" * 32}
            )

    async def test_real_local_reload(self):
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

    async def test_kill_sudo_form_after_rich_output(self):
        import signal
        from feroku.Modules.Executor import Executor, SudoMessageEditor
        from feroku.inline.types import InlineMessage

        module = Executor()
        module.tg_id = 1
        manager = MagicMock()
        from feroku.inline.utils import Utils
        manager._rich_controls = Utils()._rich_controls
        manager._units = {"u": {"peer_id": -1000000000123, "message_id": 25}}
        manager.bot.edit_rich_message = AsyncMock()
        form = InlineMessage(manager, "u", 22)
        target = SimpleNamespace(pid=99, returncode=None)
        module._register_process("exec", "test", target, form, 99)
        editor = SudoMessageEditor(form, "test", module.strings, module)
        editor.update_process(target)
        await editor.update_stderr("[sudo-execution] password:")
        self.assertIs(editor.inline_editor.form, form)
        self.assertTrue(manager._units["u"]["force_me"])
        reply = SimpleNamespace(chat_id=-1000000000123, id=25)
        command = SimpleNamespace(
            message=".kill",
            is_reply=True,
            get_reply_message=AsyncMock(return_value=reply),
        )
        with (
            patch("os.killpg") as stop,
            patch("feroku.system_ui.answer", new_callable=AsyncMock),
        ):
            await module.kill(command)
            stop.assert_called_once_with(99, signal.SIGTERM)
            module._drop_process(99)
            await module.kill(command)
            self.assertEqual(stop.call_count, 1)

    async def test_toggle_only_system_modules(self):
        from feroku.Modules.Settings import Settings
        from feroku.Modules.Backup import Backup
        from feroku.Modules.Translate import Translator
        from feroku.database import Database

        db = Database(MagicMock())
        db.save = MagicMock(return_value=True)
        settings, backup, external = Settings(), Backup(), Translator()
        for module in (settings, backup, external):
            module._db = db
            module.__origin__ = "<core test>"
        external.__origin__ = "<file>"
        settings.allmodules = SimpleNamespace(modules=[settings, backup, external])
        with patch("feroku.system_ui.form", new_callable=AsyncMock) as form:
            await settings.rich(SimpleNamespace(message=".rich off"))
            self.assertTrue(settings.config["RICH_MODE"])
            rows = form.await_args.kwargs["reply_markup"]
        call = AsyncMock()
        for state in (False, True):
            button = rows[0][0]
            self.assertEqual(button["text"], "Enable" if state else "Disable")
            await button["callback"](call, *button["args"])
            rows = call.edit.await_args.kwargs["reply_markup"]
            for module in (settings, backup):
                self.assertIs(module.config["RICH_MODE"], state)
                self.assertIs(db[type(module).__name__]["__config__"]["RICH_MODE"], state)
            self.assertTrue(external.config["RICH_MODE"])

        backup.config["RICH_MODE"] = False
        backup.pointer("__config__", {})["RICH_MODE"] = False
        text, rows = settings._rich_panel()
        self.assertIn("Mixed", text)
        self.assertEqual([button["args"] for button in rows[0]], [(True,), (False,)])
        self.assertTrue(settings.config["RICH_MODE"])
        restored = Backup()
        from feroku import loader
        registry = loader.Modules.__new__(loader.Modules)
        registry._db = db
        registry.send_config_one(restored, skip_hook=True)
        self.assertIs(restored.config["RICH_MODE"], False)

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

    def test_current_database_keys(self):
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

    async def test_owner_requires_reply_for_target(self):
        from feroku.Modules.Security import Security

        security = Security()
        security._open = AsyncMock()
        security._owner_ids = MagicMock(return_value=[1])
        security._resolve_message_target = AsyncMock(return_value=SimpleNamespace(id=7))
        command = SimpleNamespace(
            message=".owner add 33", is_reply=False, reply_to_msg_id=None
        )
        await security.owner(command)
        security._open.assert_awaited_once_with(command, security._show)
        security._resolve_message_target.assert_not_awaited()
        command.is_reply = True
        await security.owner(command)
        security._open.assert_awaited_with(command, security._add_confirm, 7)

    async def test_ping_button_default_and_html(self):
        from feroku.Modules.Tester import Tester

        tester = Tester()
        message = MagicMock()
        with patch(
            "feroku.utils.answer_with_media_fallback", new_callable=AsyncMock
        ) as send:
            send.return_value = message
            await tester.ping(message)
            self.assertRegex(
                send.await_args.kwargs["rich_message"],
                r'type="copy_text" text="[0-9.]+ ms"',
            )
            tester.config["RICH_MODE"] = False
            with patch(
                "feroku.utils.answer", new_callable=AsyncMock, return_value=message
            ):
                await tester.ping(message)
            self.assertNotIn("rich_message", send.await_args.kwargs)
            self.assertIn("<code>", send.await_args.args[1])

    async def test_restore_legacy_config_from_json_and_zip(self):
        import io
        import json
        import zipfile
        from feroku.Modules.Backup import Backup
        from feroku.database import Database

        payload = json.dumps({
            "ataraxiaInfoMod": {"__config__": {"rich_mode": False, "help_banner_url": "https://a/b"}},
            "HerokuConfigMod": {"__config__": {"cfg_emoji": "X"}},
            "Help": {"__config__": {"media_quote": False}},
            "Tester": {"__config__": {"custom_message": "{ping}", "rich_logs": False}},
        }).encode()
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as output:
            output.writestr("db.json", payload)
        for data in (payload, archive.getvalue()):
            module = Backup()
            module._db = Database(MagicMock())
            module._db.save = MagicMock(return_value=True)
            module.invoke = AsyncMock()
            reply = SimpleNamespace(media=True, download_media=AsyncMock(return_value=data))
            message = SimpleNamespace(peer_id=1, get_reply_message=AsyncMock(return_value=reply))
            with patch("feroku.system_ui.form", new_callable=AsyncMock) as form:
                await module.restore(message)
            module.invoke.assert_not_awaited()
            rows = form.await_args.kwargs["reply_markup"]
            self.assertEqual(len(rows), 2)
            await rows[0][0]["callback"](AsyncMock())
            module.invoke.assert_awaited_once_with("restart", peer=1)
            self.assertEqual(module._db["Help"]["__config__"], {
                "BANNER_URL": "https://a/b", "RICH_MODE": False, "QUOTE_MEDIA": False,
            })
            self.assertEqual(module._db["Config"]["__config__"], {"CONFIG_EMOJI": "X"})
            self.assertEqual(module._db["Tester"]["__config__"], {
                "CUSTOM_MESSAGE": "{ping}", "RICH_LOGS": False,
            })

    async def test_backup_edits_progress(self):
        from feroku.Modules.Backup import Backup

        backup = Backup()
        backup._content_channel_id = 888
        backup.get_prefix = lambda: "."
        backup._send_backup = AsyncMock(return_value=(SimpleNamespace(id=456), 123))
        status = MagicMock()
        with patch(
            "feroku.system_ui.answer", new_callable=AsyncMock, return_value=status
        ) as send:
            await backup.backup(MagicMock())
            self.assertIn("Creating backup", send.await_args_list[0].args[2])
            self.assertIs(send.await_args.args[1], status)
            self.assertIn("https://t.me/c/888/123/456", send.await_args.args[2])
