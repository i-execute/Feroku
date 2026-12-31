import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from telethon.tl import types

from feroku import system_ui
from feroku.inline.core import InlineManager
from feroku.inline.tl import TelethonBot
from feroku.inline.types import InlineQuery


class RichControlTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        client = SimpleNamespace(
            feroku_me=SimpleNamespace(premium=True),
            dispatcher=SimpleNamespace(
                security=SimpleNamespace(
                    _owner=[1], get_flags=MagicMock(), check=AsyncMock(return_value=True)
                )
            ),
        )
        registry = SimpleNamespace(inline_handlers={}, callback_handlers={}, emit_activity=MagicMock())
        manager = InlineManager(client, {}, registry)
        manager._me = 1
        manager._bot_client = MagicMock()
        manager._bot_client.edit_message = AsyncMock()
        manager._bot = TelethonBot(manager._bot_client)
        manager.bot._call_inline = AsyncMock()
        self.manager = manager
        self.module = SimpleNamespace(inline=manager, config={"RICH_MODE": True})
        self.inline_id = types.InputBotInlineMessageID(1, 2, 3)

        async def invoke(uid, *args, **kwargs):
            from telethon import TelegramClient

            self.anchor = kwargs["reply_to"]
            builder = SimpleNamespace(_client=TelegramClient)
            query = SimpleNamespace(
                id=1, sender_id=1, text=uid, builder=builder, answer=AsyncMock()
            )
            await manager._form_inline_handler(InlineQuery(query))
            query.answer.assert_awaited_once()
            article = query.answer.await_args.args[0][0]
            self.assertTrue(bytes(article))
            self.initial = article.send_message.rich_message.html
            await manager._chosen_inline_handler(
                types.UpdateBotInlineSend(user_id=1, query=uid, id="test", msg_id=self.inline_id)
            )
            return SimpleNamespace(chat_id=1, id=22)

        manager._invoke_unit = invoke

    def request(self):
        request = self.manager.bot._call_inline.await_args.args[1]
        self.assertTrue(bytes(request))
        self.assertIsNone(request.reply_markup)
        self.assertEqual(request.id, self.inline_id)
        return request.rich_message.html

    def test_text_button_renders_inline_and_keeps_callback(self):
        markup = [[{"text": "Close", "action": "close", "style": "danger", "text_button": True}]]
        html, buttons = self.manager._rich_controls(markup)
        self.assertTrue(html.startswith(' <tg-button'))
        self.assertNotIn('<p>', html)
        self.assertIn('style="danger"', html)
        self.assertNotIn('<tg-button-row', html)
        self.assertTrue(callable(buttons[0][0]["callback"]))
        self.assertIn(buttons[0][0]["_callback_data"], html)
        standard = self.manager.generate_markup(markup)
        self.assertEqual(standard[0][0].text, "Close")

    async def test_installer_result_close_after_disabling_rich(self):
        from feroku.Modules.Installer import Installer
        from telethon import TelegramClient

        installer = Installer()
        installer.inline = self.manager
        form = await system_ui.form(installer, "Installing", 1, reply_markup=[
            [{"text": "Install", "callback": AsyncMock()}]
        ])
        await installer._show_result(form, "Installed")
        self.assertIn('Installed <tg-button type="callback_data" style="danger"', self.request())
        installer.config["RICH_MODE"] = False
        await installer._show_result(form, "Unloaded")
        edit = self.manager._bot_client.edit_message.await_args
        keyboard = TelegramClient.build_reply_markup(edit.kwargs["buttons"])
        self.assertIsInstance(keyboard, types.ReplyInlineMarkup)
        self.assertTrue(bytes(keyboard))
        button = keyboard.rows[0].buttons[0]
        self.assertEqual(button.text, "Close")
        self.assertTrue(button.style.bg_danger)
        self.assertIsInstance(button.type, types.InlineButtonTypeCallback)

    async def test_private_input_results(self):
        button = {"input": "Value", "_switch_query": "key"}
        self.manager._units["test"] = {"buttons": [[button]]}
        query = SimpleNamespace(
            query="key 1", from_user=SimpleNamespace(id=2),
            builder=SimpleNamespace(article=AsyncMock()), answer=AsyncMock(),
        )
        await self.manager._form_inline_handler(query)
        query.answer.assert_not_awaited()
        query.from_user.id = 1
        for marker in (0x1F4DD, 0x1F510):
            if marker == 0x1F510:
                button["marker"] = chr(marker)
            query.answer.reset_mock()
            await self.manager._form_inline_handler(query)
            query.answer.assert_awaited_once_with(
                [query.builder.article.return_value], cache_time=0, is_personal=True
            )
            article = query.builder.article.await_args.kwargs
            self.assertEqual(article["title"], "Value A")
            self.assertEqual(article["text"], chr(marker))

    async def test_open_click_input_and_switch_modes(self):
        clicked = AsyncMock()
        entered = AsyncMock()
        rows = [
            [{"text": "A < B", "callback": clicked, "args": (17,), "style": "primary"}],
            [{"text": "Input", "input": "Value", "handler": entered}],
            [{"text": "Close", "action": "close", "style": "danger"}],
        ]
        form = await system_ui.form(self.module, "Panel", 1, reply_markup=rows, force_me=True)
        html = self.request()
        self.assertEqual(html.count("<tg-button-row"), 3)
        self.assertIn("A &lt; B", html)
        self.assertIn('style="primary"', html)
        self.assertIn('style="danger"', html)
        unit = self.manager._units[form.unit_id]
        token = unit["buttons"][0][0]["_callback_data"]
        self.assertIn(f'data="{token}"', html)
        self.assertFalse(self.manager._custom_map)
        call = SimpleNamespace(
            sender_id=1, via_inline=True, data=token.encode(), query=SimpleNamespace(msg_id=self.inline_id),
            chat_id=None, message_id=None, id=1, answer=AsyncMock(),
        )
        await self.manager._callback_query_handler(call)
        self.assertEqual(clicked.await_args.args[1], 17)
        query = unit["buttons"][1][0]["_switch_query"]
        self.assertIn(f'query="{query} "', html)
        await self.manager._chosen_inline_handler(
            types.UpdateBotInlineSend(user_id=1, query=query + " hello", id="value")
        )
        self.assertEqual(entered.await_args.args[1], "hello")
        await system_ui.edit(self.module, entered.await_args.args[0], "Next", reply_markup=rows[2:])
        self.assertNotIn(token, self.request())
        self.assertEqual(len(unit["buttons"]), 1)
        self.module.config["RICH_MODE"] = False
        await system_ui.edit(self.module, form, "Plain", reply_markup=rows)
        edit = self.manager._bot_client.edit_message.await_args
        self.assertEqual(edit.args[-1], "Plain")
        self.assertEqual(len(edit.kwargs["buttons"]), 3)
        self.module.config["RICH_MODE"] = True
        await system_ui.edit(self.module, form, "Rich", reply_markup=rows)
        self.assertEqual(self.request().count("<tg-button-row"), 3)
        self.assertFalse(self.manager._custom_map)

    async def test_cfg_premium_and_navigation(self):
        from feroku.Modules.Config import Config

        config = Config()
        config.inline = self.manager
        config.allmodules = SimpleNamespace(modules=[], libraries=[])
        config.config["CONFIG_EMOJI"] = '<tg-emoji emoji-id="5389032763510795246">X</tg-emoji>'
        message = types.Message(id=83, peer_id=types.PeerUser(1), message=".cfg", out=True)
        message.delete = AsyncMock()

        async def verify_order(*args):
            message.delete.assert_not_awaited()

        self.manager.bot._call_inline.side_effect = verify_order
        await config.cfg(message)
        self.manager.bot._call_inline.side_effect = None
        self.assertEqual(self.anchor, 83)
        message.delete.assert_awaited_once()
        html = self.request()
        self.assertEqual(self.initial, html)
        self.assertIn(config.config["CONFIG_EMOJI"], html)
        self.assertIn("<tg-button-row", html)
        request = self.manager.bot._call_inline.await_args.args[1]
        self.assertEqual(request.entities[0].document_id, 5389032763510795246)
        unit = next(iter(self.manager._units.values()))
        token = unit["buttons"][0][0]["_callback_data"]
        call = SimpleNamespace(
            sender_id=1, via_inline=True, data=token.encode(), query=SimpleNamespace(msg_id=self.inline_id),
            chat_id=None, message_id=None, id=1, answer=AsyncMock(),
        )
        await self.manager._callback_query_handler(call)
        self.assertNotIn(token, self.request())
        self.assertIn("<tg-button-row", self.request())
        await self.manager._callback_query_handler(call)
        self.assertEqual(self.manager.bot._call_inline.await_count, 2)
        call.data = unit["buttons"][-1][0]["_callback_data"].encode()
        await self.manager._callback_query_handler(call)
        self.assertIn(config.config["CONFIG_EMOJI"], self.request())
        self.assertIn("<tg-button-row", self.request())

    async def test_rich_toggle_replaces_keyboard(self):
        from feroku.Modules.Settings import Settings
        from feroku.database import Database

        settings = Settings()
        settings.__origin__ = "<core test>"
        settings.inline = self.manager
        settings._db = Database(self.manager._client)
        settings._db.save = MagicMock(return_value=True)
        settings.allmodules = SimpleNamespace(modules=[settings])
        await settings.rich(1)
        unit = next(iter(self.manager._units.values()))
        self.assertIn("Disable</tg-button>", self.request())
        for enabled in (False, True):
            token = unit["buttons"][0][0]["_callback_data"]
            call = SimpleNamespace(
                sender_id=1, via_inline=True, data=token.encode(), query=SimpleNamespace(msg_id=self.inline_id),
                chat_id=None, message_id=None, id=1, answer=AsyncMock(),
            )
            await self.manager._callback_query_handler(call)
            self.assertEqual(settings.config["RICH_MODE"], enabled)
            if not enabled:
                edit = self.manager._bot_client.edit_message.await_args
                self.assertEqual(edit.kwargs["buttons"][0][0].text, "Enable")
        self.assertIn("Disable</tg-button>", self.request())
        self.assertEqual(self.manager.bot._call_inline.await_count, 2)

    async def test_premium_topic_reply_anchor(self):
        for parent, expected in ((77, 83), (81, 81)):
            with self.subTest(parent=parent):
                message = types.Message(
                    id=83, peer_id=types.PeerChannel(10), message=".cfg",
                    reply_to=types.MessageReplyHeader(
                        reply_to_msg_id=parent, reply_to_top_id=77, forum_topic=True
                    ),
                )
                await system_ui.form(
                    self.module, "Panel", message, silent=True,
                    reply_markup=[[{"text": "Close", "action": "close"}]],
                )
                self.assertEqual(self.anchor, expected)
                client = AsyncMock()
                result = SimpleNamespace(_query_id=50, result=SimpleNamespace(id="result"))
                client.inline_query.return_value = [result]
                client.get_input_entity.return_value = types.InputPeerChannel(10, 20)
                client._get_response_message = MagicMock()
                manager = InlineManager(client, {}, self.manager._allmodules)
                manager._units["test"] = {"rich_controls": True}
                await manager._invoke_unit("test", message, top_msg_id=77, reply_to=self.anchor)
                request = client.await_args.args[0]
                self.assertTrue(bytes(request))
                self.assertEqual(request.reply_to.reply_to_msg_id, expected)
                self.assertEqual(request.reply_to.top_msg_id, 77)

    def test_icon_and_escaped_label_survive_rich_conversion(self):
        button = {
            "text": "A < B & C",
            "emoji_id": "5389032763510795246",
            "style": "primary",
            "action": "close",
        }
        html, rows = self.manager._rich_controls(button)
        self.assertIn('<tg-emoji emoji-id="5389032763510795246">', html)
        self.assertIn("</tg-emoji> A &lt; B &amp; C</tg-button>", html)
        self.assertIn(rows[0][0]["_callback_data"], html)
        self.assertIn('style="primary"', html)

    async def test_inline_help_uses_global_mode_for_overview_and_run_button(self):
        from telethon import TelegramClient

        manager = self.manager
        manager.bot_username = "ExampleBot"
        manager._db = MagicMock()
        manager.check_inline_security = AsyncMock(return_value=True)
        handler = AsyncMock()
        handler.__doc__ = "Scan <host> & port"
        for rich in (True, False):
            for available in (True, False):
                with self.subTest(rich=rich, available=available):
                    manager._db.get.return_value = rich
                    manager._allmodules.inline_handlers = {"ip": handler} if available else {}
                    builder = SimpleNamespace(_client=TelegramClient, article=AsyncMock())
                    query = SimpleNamespace(
                        id=1, sender_id=1, text="", builder=builder, answer=AsyncMock()
                    )
                    await manager._query_help(InlineQuery(query))
                    results = query.answer.await_args.args[0]
                    self.assertEqual(len(results), 1 + available)
                    if rich:
                        builder.article.assert_not_awaited()
                        for result in results:
                            self.assertTrue(bytes(result))
                            self.assertIsNone(result.send_message.reply_markup)
                        summary = results[0].send_message.rich_message.html
                        self.assertEqual("@ExampleBot ip" in summary, available)
                        self.assertNotIn("<br><br>", summary)
                        if available:
                            html = results[1].send_message.rich_message.html
                            self.assertIn("<blockquote>Scan &lt;host&gt; &amp; port</blockquote>", html)
                            self.assertIn('<tg-button-row', html)
                            self.assertIn('type="switch_inline_query_current_chat"', html)
                            self.assertIn('query="ip "', html)
                    else:
                        self.assertEqual(builder.article.await_count, len(results))
                        if available:
                            details = builder.article.await_args_list[0].kwargs
                            self.assertIn("<blockquote expandable>", details["text"])
                            keyboard = TelegramClient.build_reply_markup(details["buttons"])
                            self.assertTrue(bytes(keyboard))
                            self.assertEqual(keyboard.rows[0].buttons[0].type.query, "ip ")

    async def test_form_edits_replace_controls_without_leaking_callbacks(self):
        manager = self.manager
        manager.generate_markup({"text": "Standalone", "callback": AsyncMock()})
        standalone = dict(manager._custom_map)
        self.assertEqual(len(standalone), 1)
        form = await system_ui.form(
            self.module, "Start", 1, reply_markup={"text": "Open", "action": "close"}, force_me=True
        )
        unit = manager._units[form.unit_id]
        for rich in (False, False, True, True, False):
            self.module.config["RICH_MODE"] = rich
            callback = AsyncMock()
            await system_ui.edit(
                self.module, form, "Next", reply_markup={"text": "Go", "callback": callback}
            )
            self.assertEqual(manager._custom_map, standalone)
            self.assertEqual(unit["rich_controls"], rich)
            token = unit["buttons"][0][0]["_callback_data"]
            if rich:
                self.assertEqual(unit["rich_message"], self.request())
                self.assertIn(token, unit["rich_message"])
            else:
                self.assertNotIn("rich_message", unit)
            call = SimpleNamespace(
                sender_id=1, via_inline=True, data=token.encode(), query=SimpleNamespace(msg_id=self.inline_id),
                chat_id=None, message_id=None, id=1, answer=AsyncMock(),
            )
            await manager._callback_query_handler(call)
            callback.assert_awaited_once()
        self.module.config["RICH_MODE"] = True
        await system_ui.edit(self.module, form, "Done", reply_markup=[])
        self.assertFalse(unit["rich_controls"])
        self.assertEqual(unit["rich_message"], "Done")
        self.assertEqual(unit["buttons"], [])
        self.assertEqual(manager._custom_map, standalone)
