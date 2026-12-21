import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from telethon.tl import types

from feroku.inline.form import Form
from feroku.inline.tl import TelethonBot


class PremiumInlineTests(unittest.IsolatedAsyncioTestCase):
    async def test_pre_edit_uses_placeholder_only_for_premium(self):
        manager = MagicMock()
        manager._input_buttons.return_value = []
        unit = {"type": "form", "uid": "test", "rich_message": "content", "premium_emoji_pre_edit": True}
        manager._units = {"test": unit}
        query = SimpleNamespace(
            query="test", answer=AsyncMock(), rich_article=AsyncMock(),
            builder=SimpleNamespace(article=AsyncMock()),
        )
        await Form._form_inline_handler(manager, query)
        self.assertEqual(query.builder.article.await_args.kwargs["text"], "\u2063")
        query.rich_article.assert_not_awaited()
        unit["premium_emoji_pre_edit"] = False
        await Form._form_inline_handler(manager, query)
        query.rich_article.assert_awaited_once()

    async def test_inline_rich_edit_retains_custom_emoji(self):
        bot = TelethonBot(MagicMock())
        bot._call_inline = AsyncMock()
        html = '<b>test</b> <tg-emoji emoji-id="123">X</tg-emoji>'
        await bot.edit_rich_message(html=html, inline_message_id=types.InputBotInlineMessageID(1, 2, 3))
        request = bot._call_inline.await_args.args[1]
        self.assertTrue(bytes(request))
        self.assertEqual(request.rich_message.html, html)
        self.assertEqual(request.message, "test X")
        entity, = request.entities
        self.assertIsInstance(entity, types.MessageEntityCustomEmoji)
        self.assertEqual((entity.document_id, entity.offset, entity.length), (123, 5, 1))

    async def test_system_form_and_button_edits_keep_html_emoji(self):
        from feroku import system_ui
        from feroku.inline.types import InlineMessage
        from feroku.inline.utils import Utils

        manager = Utils()
        manager._client = SimpleNamespace(feroku_me=SimpleNamespace(premium=True))
        manager.form = AsyncMock()
        manager.generate_markup = MagicMock(return_value=[])
        manager._validate_markup = lambda buttons: buttons
        manager._bot_client = SimpleNamespace(edit_message=AsyncMock())
        manager.bot = SimpleNamespace(edit_message_reply_markup=AsyncMock())
        manager._units = {"test": {"inline_message_id": "id"}}
        module = SimpleNamespace(config={"RICH_MODE": False}, inline=manager)
        markup = [[{"text": "test", "data": "test"}]]
        text = '<b>test</b> <tg-emoji emoji-id="5389032763510795246">X</tg-emoji>'
        await system_ui.form(module, text, 1, reply_markup=markup)
        manager.form.assert_awaited_once_with(text, 1, reply_markup=markup)
        self.assertTrue(manager._needs_premium_emoji_pre_edit(text))
        call = InlineMessage(manager, "test", "id")
        await system_ui.edit(module, call, text, reply_markup=markup)
        await call.edit(reply_markup=markup)
        manager._bot_client.edit_message.assert_awaited_once()
        edit = manager._bot_client.edit_message.await_args
        self.assertEqual(edit.args[-1], text)
        self.assertEqual(edit.kwargs["parse_mode"], "HTML")
        manager.bot.edit_message_reply_markup.assert_awaited_once_with(
            inline_message_id="id", chat_id=None, message_id=None, reply_markup=[]
        )
        module.config["RICH_MODE"] = True
        await system_ui.form(module, "plain", 1, reply_markup=markup)
        self.assertEqual(manager.form.await_args.kwargs["rich_message"], "plain")

    async def test_cfg_opens_once_with_configured_premium_emoji(self):
        from feroku.Modules.Config import Config
        from feroku.inline.utils import Utils
        from telethon.extensions import html

        config = Config()
        config.allmodules = SimpleNamespace(modules=[], libraries=[])
        config.config["CONFIG_EMOJI"] = '<tg-emoji emoji-id="5389032763510795246">X</tg-emoji>'
        manager = Utils()
        manager.form = AsyncMock()
        manager._client = SimpleNamespace(feroku_me=SimpleNamespace(premium=True))
        manager._client.loader = SimpleNamespace(inline=manager)
        message = SimpleNamespace(message=".cfg", out=True, client=manager._client)
        config.inline = manager
        await config.cfg(message)
        manager.form.assert_awaited_once()
        args = manager.form.await_args
        self.assertTrue(args.kwargs["rich_controls"])
        self.assertIn(config.config["CONFIG_EMOJI"], args.kwargs["rich_message"])
        self.assertTrue(manager._needs_premium_emoji_pre_edit(args.args[0]))
        _, entities = html.parse(args.args[0])
        self.assertEqual(
            [e.document_id for e in entities if isinstance(e, types.MessageEntityCustomEmoji)],
            [5389032763510795246],
        )
