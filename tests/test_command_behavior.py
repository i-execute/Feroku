import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch


class CommandBehaviorTests(unittest.IsolatedAsyncioTestCase):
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

    async def test_owner_requires_reply_for_target(self):
        from feroku.Modules.Security import Security

        security = Security()
        security._open = AsyncMock()
        security._owner_ids = MagicMock(return_value=[1])
        security._resolve_message_target = AsyncMock(return_value=SimpleNamespace(id=7))
        command = SimpleNamespace(message=".owner add 33", is_reply=False, reply_to_msg_id=None)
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
        with patch("feroku.utils.answer_with_media_fallback", new_callable=AsyncMock) as send:
            send.return_value = message
            await tester.ping(message)
            self.assertRegex(
                send.await_args.kwargs["rich_message"],
                r'type="copy_text" text="[0-9.]+ ms"',
            )
            tester.config["RICH_MODE"] = False
            with patch("feroku.utils.answer", new_callable=AsyncMock, return_value=message):
                await tester.ping(message)
            self.assertNotIn("rich_message", send.await_args.kwargs)
            self.assertIn("<code>", send.await_args.args[1])
