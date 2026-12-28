import asyncio
import inspect
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from feroku import loader, system_ui, utils
from feroku.database import Database
from feroku.inline.types import InlineMessage


class SystemCommands(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        before = set(asyncio.all_tasks())
        self.client = SimpleNamespace(
            tg_id=1,
            feroku_me=SimpleNamespace(premium=True),
            command_prefix=".",
            add_event_handler=Mock(),
            remove_event_handler=Mock(),
            dispatcher=SimpleNamespace(
                security=SimpleNamespace(owner=[], check=AsyncMock(return_value=True))
            ),
            get_entity=AsyncMock(return_value=None),
        )
        self.db = Database(self.client)
        self.db.save = Mock(return_value=True)
        self.registry = loader.Modules(self.client, self.db)
        self.client.loader = self.registry
        self.registry.check_security = AsyncMock(return_value=True)
        loaded = await self.registry.register_all(no_external=True)
        self.registry.send_config()
        for module in loaded:
            self.registry.register_commands(module)
        self.tasks = set(asyncio.all_tasks()) - before

    async def asyncTearDown(self):
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)

    def test_aliases(self):
        help_module = self.registry.commands["help"].__self__
        for name, handler in self.registry.commands.items():
            for alias in getattr(handler, "aliases", []):
                with self.subTest(alias=alias):
                    self.assertEqual(self.registry.dispatch(alias.upper())[1], handler)
                    self.assertIn(alias, help_module.find_aliases(name))

    async def test_nuke_callback_uses_installation_script(self):
        from pathlib import Path

        installer = self.registry.commands["nuke"].__self__
        with (
            patch.object(system_ui, "answer", new_callable=AsyncMock),
            patch("asyncio.sleep", new_callable=AsyncMock),
            patch("subprocess.Popen") as launch,
        ):
            await installer._inline__nuke(Mock())
        script = Path(__file__).resolve().parents[1] / "Storage" / "Nuke.sh"
        self.assertTrue(script.is_file())
        launch.assert_called_once_with(["bash", str(script), "1"], start_new_session=True)

    async def test_commands(self):
        registry = self.registry
        expected = set(
            "backup restore cfg exec e kill help helphide dlm lm reload ulm nuke ml layer restart owner alias prefix rich addalias delalias ping tr".split()
        )
        self.assertEqual(set(registry.commands), expected)
        form = Mock(spec=InlineMessage)
        form.edit = AsyncMock()
        registry.inline.form = AsyncMock(return_value=form)
        answer = AsyncMock()
        media = AsyncMock()
        restart = registry.commands["restart"].__self__
        backup = registry.commands["backup"].__self__
        backup._content_channel_id = 123
        with (
            patch.object(utils, "answer", answer),
            patch.object(utils, "answer_with_media_fallback", media),
            patch.object(
                restart, "_fetch_release", autospec=True, return_value=("1.0", 200)
            ),
            patch.object(
                restart, "_fetch_telegram_layer", autospec=True, return_value=200
            ),
            patch.object(
                restart, "_fetch_tdlib_layer", autospec=True, return_value=200
            ),
            patch.object(restart, "_begin_restart", autospec=True),
            patch.object(restart, "_queue_restart", autospec=True),
            patch.object(
                backup,
                "_send_backup",
                autospec=True,
                return_value=(SimpleNamespace(id=42), 7),
            ),
        ):
            for rich in (True, False):
                for mod in registry.modules:
                    mod.config["RICH_MODE"] = rich
                for command in (
                    sorted(expected)
                    + [
                        "help -c",
                        "help -l",
                        "addalias x &&",
                        "addalias x ping",
                        "alias",
                        "delalias x",
                        "prefix !",
                        "helphide Config",
                        "helphide Config",
                        "restart invalid",
                        "ulm Config",
                        "kill invalid",
                        "reload Config",
                    ]
                    + [
                        cmd + " " + mod.name
                        for mod in registry.modules
                        for cmd in ("help", "cfg")
                    ]
                    + [
                        f"cfg {mod.name} {key}"
                        for mod in registry.modules
                        for key in mod.config
                    ]
                ):
                    with self.subTest(command=command, rich=rich):
                        text = "." + command
                        message = SimpleNamespace(
                            message=text,
                            raw_text=text,
                            text=text,
                            sender_id=1,
                            client=self.client,
                            out=True,
                            is_reply=False,
                            reply_to_msg_id=None,
                            get_reply_message=AsyncMock(return_value=None),
                            file=None,
                            chat_id=1,
                            id=1,
                        )
                        answer.return_value = media.return_value = message
                        outputs = (answer, media, registry.inline.form)
                        form.edit.reset_mock()
                        for output in outputs:
                            output.reset_mock()
                        _, handler = registry.dispatch(command.split()[0])
                        await handler(message)
                        self.assertTrue(any(out.await_count for out in outputs))
                        if command.startswith("cfg "):
                            registry.inline.form.assert_awaited_once()
                        if command == "addalias x &&":
                            self.assertNotIn("x", registry.aliases)
                        if command == "addalias x ping":
                            self.assertEqual(
                                registry.dispatch("x")[1], registry.commands["ping"]
                            )
                        if command == "delalias x":
                            self.assertIsNone(registry.dispatch("x")[1])
                        if command == "prefix !":
                            self.assertEqual(self.client.command_prefix, "!")
                        for request in (
                            registry.inline.form.await_args_list
                            + form.edit.await_args_list
                        ):
                            rows = registry.inline._validate_markup(
                                request.kwargs.get("reply_markup")
                            )
                            self.assertIsNotNone(rows)
                            if rows:
                                self.assertEqual(bool(request.kwargs.get("rich_controls")), rich)
                                if rich:
                                    markup, prepared = registry.inline._rich_controls(rows)
                                    self.assertIn("<tg-button-row", markup)
                                    self.assertEqual(markup.count("<tg-button "), sum(map(len, rows)))
                                    for group in prepared:
                                        for item in group:
                                            if "callback" in item:
                                                self.assertIn(item["_callback_data"], markup)
                                            if "input" in item:
                                                self.assertIn(item["_switch_query"], markup)
                            for row in rows:
                                for button in row if isinstance(row, list) else [row]:
                                    if "handler" in button:
                                        inspect.signature(button["handler"]).bind(
                                            form,
                                            "value",
                                            *button.get("args", ()),
                                            **button.get("kwargs", {}),
                                        )
                                    if "callback" in button:
                                        inspect.signature(button["callback"]).bind(
                                            form,
                                            *button.get("args", ()),
                                            **button.get("kwargs", {}),
                                        )

    async def test_install_all_describes_module_before_ready(self):
        installer = self.registry.commands["dlm"].__self__
        self.client.dispatcher.raw_handlers = []
        self.client.dispatcher.bot_update_handlers = []
        source = (
            'from .. import loader\n'
            '__version__ = (1, 1, 2)\n'
            '# meta banner: https://example.org/banner.png\n'
            'class ProgressDemo(loader.Module):\n'
            '    """Convert <gift> to sticker"""\n'
            '    strings = {"name": "ProgressDemo"}\n'
            '    @loader.command()\n'
            '    async def gts(self, message):\n'
            '        return 1\n'
        )
        call = Mock(spec=InlineMessage)
        call.edit = AsyncMock()

        async def ready(instance, **kwargs):
            card = call.edit.await_args.kwargs["rich_html"]
            self.assertIn("Installing 1/1", card)
            self.assertIn("ProgressDemo", card)
            self.assertIn("v1.1.2", card)
            self.assertIn("<blockquote>Convert &lt;gift&gt; to sticker</blockquote>", card)
            self.assertIn('type="copy_text" text="ProgressDemo"', card)
            self.assertIn('type="copy_text" text=".gts"', card)
            self.assertNotIn("<img", card)
            self.assertNotIn("<tg-button-row", card)

        with (
            patch.object(installer, "_download_text", side_effect=["ProgressDemo", source]),
            patch.object(self.registry, "send_ready_one", side_effect=ready) as check,
            patch.object(loader, "save_module_source"),
            patch.object(loader, "set_module_origin"),
        ):
            await installer._inline__install_all(call, "https://example.org/modules")
        check.assert_awaited_once()
        self.assertIn("Installed 1 modules.", call.edit.await_args.kwargs["rich_html"])
        button = call.edit.await_args.kwargs["reply_markup"][0][0]
        self.assertEqual(button["style"], "danger")
        self.assertTrue(button["text_button"])
        self.assertEqual(button["action"], "close")
        controls, _ = self.registry.inline._rich_controls([[button]])
        rendered = call.edit.await_args.kwargs["rich_html"] + controls
        self.assertIn("</b> <tg-button", rendered)
        self.assertNotIn("<p>", controls)

    async def test_module_cards(self):
        import tempfile
        from pathlib import Path

        source = (
            "# meta banner: https://github.com/example/modules/blob/main/card.png\n"
            "# meta developer: @example\n"
            "from .. import loader\n"
            "class CardDemo(loader.Module):\n"
            "    __version__ = (1, 5, 9)\n"
            '    strings = {"name": "CardDemo"}\n'
            "    @loader.command()\n"
            "    async def carddemo(self, message):\n"
            "        return 1\n"
        )
        self.client.dispatcher.raw_handlers = []
        self.client.dispatcher.bot_update_handlers = []
        installer = self.registry.commands["dlm"].__self__
        message = SimpleNamespace(message=".dlm https://example.org/CardDemo.py")
        with (
            tempfile.TemporaryDirectory() as root,
            patch.object(loader, "MODULES_PATH", Path(root)),
            patch.object(installer, "_download_text", return_value=source),
            patch.object(utils, "answer_with_media_fallback", return_value=message) as send,
        ):
            await installer.dlm(message)
            installed = send.await_args.kwargs["rich_message"]
            message.message = ".help CardDemo"
            await self.registry.commands["help"](message)
            help_card = send.await_args.kwargs["rich_message"]
            self.assertEqual(installed, help_card)
            self.assertTrue(help_card.startswith(
                '<figure><img src="https://raw.githubusercontent.com/example/modules/main/card.png"/></figure>'
            ))
            self.assertIn('type="copy_text" text=".carddemo"', help_card)
            self.assertIn("<h2>CardDemo (v1.5.9)</h2>", help_card)
            self.assertNotIn('text="CardDemo"', help_card)
            self.registry.commands["help"].__self__.config["SHOW_MODULE_PREVIEW"] = False
            await self.registry.commands["help"](message)
            self.assertNotIn("<img", send.await_args.kwargs["rich_message"])

    async def test_inline_card_keeps_buttons_when_banner_is_rejected(self):
        from telethon.errors import WebpageMediaEmptyError

        message = Mock(spec=InlineMessage)
        message.edit = AsyncMock(side_effect=[WebpageMediaEmptyError(request=None), True])
        card = system_ui.module_card(
            {}, "<code>Example</code>", "", [], [], "", "https://example.org/banner.png"
        )
        await system_ui.show_module_card(message, card, "Example")
        retry = message.edit.await_args.kwargs["rich_html"]
        self.assertNotIn("<figure>", retry)
        self.assertIn('type="copy_text" text="Example"', retry)

    async def test_execution_and_translation(self):
        message = SimpleNamespace(
            chat_id=1,
            id=1,
            to_id=1,
            get_reply_message=AsyncMock(return_value=None),
        )
        executor = self.registry.commands["exec"].__self__
        executor.config["LOAD_ALIASES"] = False
        executor.config["FLOOD_WAIT_PROTECT"] = 0
        translator = self.registry.commands["tr"].__self__
        translated = SimpleNamespace(text="translated", entities=[])
        translator._client = AsyncMock(
            return_value=SimpleNamespace(result=[translated])
        )
        for rich in (True, False):
            executor.config["RICH_MODE"] = translator.config["RICH_MODE"] = rich
            for command, expected in (
                ("e 6 * 7", "42"),
                ("exec printf %s 123", "123</code>"),
                ("tr en original", "translated"),
            ):
                with self.subTest(command=command, rich=rich):
                    message.message = message.raw_text = "." + command
                    handler = self.registry.dispatch(command.split()[0])[1]
                    with (
                        patch.object(utils, "answer", return_value=message) as answer,
                        patch.object(
                            utils, "answer_with_media_fallback", return_value=message
                        ) as media,
                    ):
                        await handler(message)
                        calls = media if rich else answer
                        self.assertIn(expected, calls.await_args.args[1])
                        self.assertFalse(executor.activecmds)


class ExecutorStreams(unittest.IsolatedAsyncioTestCase):
    async def test_output_encoding_and_tail(self):
        from feroku.Modules.Executor import read_stream

        stream = asyncio.StreamReader()
        stream.feed_data(b"a" * 16383 + "Я".encode() + b"\xff")
        stream.feed_eof()
        update = AsyncMock()
        await read_stream(update, stream, 2)
        update.assert_awaited_once_with("a" * 4094 + "Я\ufffd")

    async def test_prompt_before_eof(self):
        from feroku.Modules.Executor import read_stream, InlineSudoEditor

        stream = asyncio.StreamReader()
        ready = asyncio.Event()
        output = []

        async def update(text):
            output.append(text)
            ready.set()

        stream.feed_data(b"[sudo-execution] password:")
        task = asyncio.create_task(read_stream(update, stream, 0.01))
        try:
            await asyncio.wait_for(ready.wait(), timeout=1)
            self.assertTrue(InlineSudoEditor.password_requested(output[0]))
            self.assertFalse(task.done())
        finally:
            stream.feed_eof()
            await task
        self.assertEqual(len(output), 1)


class RestartFeedback(unittest.IsolatedAsyncioTestCase):
    async def test_feedback_before_cleanup(self):
        from feroku.Modules.Restart import Restart

        module = Restart()
        module._db = {}
        module.allmodules = SimpleNamespace()
        module._begin_restart = Mock()
        module._queue_restart = Mock()
        message = SimpleNamespace(message=".restart f")
        status = object()
        with (
            patch("feroku.system_ui.answer", return_value=status) as answer,
            patch("feroku.maintenance.clean_database") as clean,
        ):
            def check_status(db, registry):
                answer.assert_awaited_once_with(module, message, module.strings["optimizing"])
                self.assertIn("<blockquote>", answer.await_args.args[2])

            clean.side_effect = check_status
            await module.restart(message)
            clean.assert_called_once()
            answer.assert_awaited_with(module, status, module.strings["optimized"])
            module._begin_restart.assert_called_once_with(status)
            module._queue_restart.assert_called_once()
