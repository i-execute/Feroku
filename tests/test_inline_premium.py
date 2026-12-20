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
