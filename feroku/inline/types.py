# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import logging
import secrets
import typing

from .._rich_text import compact_html, compact_input, compact_lines
from telethon.tl import types

from .._compat import install_inline_type_compat
from ..assets import feroku_image_document

FerokuReplyMarkup = typing.Union[list[list[dict]], list[dict], dict]
install_inline_type_compat(globals(), FerokuReplyMarkup)

logger = logging.getLogger(__name__)

if typing.TYPE_CHECKING:
    from .core import InlineManager

class InlineMessage:
    def __init__(
        self,
        inline_manager: "InlineManager",
        unit_id: str,
        inline_message_id,
    ):
        self.inline_message_id = inline_message_id
        self.unit_id = unit_id
        self.inline_manager = inline_manager
        self._units = inline_manager._units
        self.form = (
            {"id": unit_id, **self._units[unit_id]} if unit_id in self._units else {}
        )

    async def edit(self, *args, **kwargs) -> "InlineMessage":
        rich_message = kwargs.pop("rich_message", None)
        rich_html = kwargs.pop("rich_html", None)
        markdown = kwargs.pop("markdown", None)
        if kwargs.pop("rich_controls", False):
            manager = self.inline_manager
            unit = self._units[self.unit_id]
            controls, rows = manager._rich_controls(kwargs.get("reply_markup"))
            html = compact_html(rich_html + controls)
            await manager.bot.edit_rich_message(
                inline_message_id=unit.get("inline_message_id") or self.inline_message_id,
                html=html,
                reply_markup=None,
            )
            if unit.get("rich_buttons") or unit.get("reply_input"):
                manager._bind_screen(self.unit_id, None)
            for key in ("html", "rich_html", "markdown"):
                unit.pop(key, None)
            unit.update(buttons=rows, rich_message=html, rich_controls=True)
            return self
        screen = rich_html if hasattr(rich_html, "without_widgets") else None
        if screen is not None:
            rich_html, rich_rows = screen.without_widgets()
            markup = rich_rows + screen.markup
            if kwargs.get("reply_markup"):
                supplied = kwargs["reply_markup"]
                if isinstance(supplied, dict):
                    supplied = [supplied]
                markup += list(supplied)
            kwargs["reply_markup"] = markup
        if rich_message is not None or rich_html is not None or markdown is not None:
            rich_markup = (
                self.inline_manager.generate_markup(
                    kwargs["reply_markup"], register_callbacks=self.unit_id not in self._units
                )
                if kwargs.get("reply_markup") is not None
                else None
            )
            rich_kwargs = (
                {"rich_message": rich_message}
                if rich_message is not None
                else {"html": rich_html}
                if rich_html is not None
                else {"markdown": markdown}
            )
            await self.inline_manager.bot.edit_rich_message(
                inline_message_id=self.inline_message_id,
                reply_markup=rich_markup,
                **rich_kwargs,
            )
            if self.unit_id in self._units:
                unit = self._units[self.unit_id]
                for key in ("rich_message", "rich_html", "html", "markdown"):
                    unit.pop(key, None)
                unit.update(rich_controls=False, buttons=self.inline_manager._normalize_markup(kwargs.get("reply_markup") or []))
                if markdown is not None:
                    unit["markdown"] = markdown
                else:
                    unit["rich_message"] = compact_html(rich_html) if rich_html is not None else rich_message
                if screen is not None or unit.get("rich_buttons") or unit.get("reply_input"):
                    self.inline_manager._bind_screen(self.unit_id, screen)
            return self

        kwargs.pop("unit_id", None)
        kwargs.pop("inline_message_id", None)

        return await self.inline_manager._edit_unit(
            *args,
            unit_id=self.unit_id,
            inline_message_id=self.inline_message_id,
            **kwargs,
        )

    async def delete(self) -> bool:
        entity = self._units.get(self.unit_id)
        if not entity:
            if hasattr(self, "original_call"):
                return await self.original_call.answer("msg not found", alert=True)
            return False

        await self.inline_manager._client.delete_messages(
            entity.get("chat"),
            entity.get("message_id"),
        )
        if hasattr(self, "original_call"):
            return await self.original_call.answer("")
        return True

    async def unload(self) -> bool:
        return await self.inline_manager._unload_unit(unit_id=self.unit_id)

class _User:
    def __init__(self, user_id: int | None):
        self.id = user_id

class _Chat:
    def __init__(self, chat_id: int | None, type_: str = "private"):
        self.id = chat_id
        self.type = type_

def _message_thread_id(message) -> int | None:
    thread_id = getattr(message, "message_thread_id", None)
    if thread_id:
        return thread_id
    reply_to = getattr(message, "reply_to", None)
    if getattr(reply_to, "forum_topic", False):
        return getattr(reply_to, "reply_to_top_id", None) or getattr(
            reply_to,
            "reply_to_msg_id",
            None,
        )
    return None


class _MessageProxy:
    def __init__(
        self,
        inline_manager: "InlineManager",
        *,
        chat_id: int | None,
        message_id: int | None,
        sender_id: int | None = None,
        text: str = "",
        message=None,
        message_thread_id: int | None = None,
    ):
        self.inline_manager = inline_manager
        self.chat = _Chat(chat_id)
        self.chat_id = chat_id
        self.message_id = message_id
        self.id = message_id
        self.from_user = _User(sender_id)
        self.sender_id = sender_id
        self.text = text
        self.raw_text = text
        self.message = text
        self._message = message
        self.message_thread_id = message_thread_id or _message_thread_id(message)

    async def answer(self, text: str, **kwargs):
        return await self.inline_manager.bot.send_message(
            self.chat_id,
            text,
            reply_markup=kwargs.get("reply_markup"),
            message_thread_id=kwargs.get("message_thread_id", self.message_thread_id),
            rich_message=kwargs.get("rich_message"),
        )

    async def answer_photo(
        self, photo, *, caption: str = None, reply_markup=None, **kwargs
    ):
        return await self.inline_manager.bot.send_photo(
            self.chat_id,
            photo,
            caption=caption,
            reply_markup=reply_markup,
            message_thread_id=kwargs.get("message_thread_id", self.message_thread_id),
        )

    async def edit_text(self, text: str, *, reply_markup=None, **kwargs):
        return await self.inline_manager.bot.client.edit_message(
            self.chat_id,
            self.message_id,
            text,
            parse_mode="HTML",
            buttons=reply_markup,
        )

class BotInlineMessage:
    def __init__(
        self,
        inline_manager: "InlineManager",
        unit_id: str | None = None,
        chat_id: int | None = None,
        message_id: int | None = None,
        message=None,
    ):
        if message is not None:
            chat_id = message.chat_id
            message_id = message.id

        self.chat_id = chat_id
        self.unit_id = unit_id
        self.inline_manager = inline_manager
        self.message_id = message_id
        self.id = message_id
        self._units = inline_manager._units
        self.form = (
            {"id": unit_id, **self._units[unit_id]}
            if unit_id and unit_id in self._units
            else {}
        )
        self._message = message
        self.message_thread_id = self.form.get("top_msg_id") or _message_thread_id(
            message
        )
        self.text = getattr(message, "raw_text", "") if message is not None else ""
        self.raw_text = self.text
        self.message = self.text
        self.from_user = _User(getattr(message, "sender_id", None))
        self.sender_id = getattr(message, "sender_id", None)
        self.chat = _Chat(chat_id)

    async def answer(self, text: str, **kwargs):
        return await self.inline_manager.bot.send_message(
            self.chat_id,
            text,
            reply_markup=kwargs.get("reply_markup"),
            message_thread_id=kwargs.get("message_thread_id", self.message_thread_id),
            rich_message=kwargs.get("rich_message"),
        )

    async def answer_photo(
        self, photo, *, caption: str = None, reply_markup=None, **kwargs
    ):
        return await self.inline_manager.bot.send_photo(
            self.chat_id,
            photo,
            caption=caption,
            reply_markup=reply_markup,
            message_thread_id=kwargs.get("message_thread_id", self.message_thread_id),
        )

    async def edit(self, *args, **kwargs) -> "BotMessage":
        rich_message = kwargs.pop("rich_message", None)
        rich_html = kwargs.pop("rich_html", None)
        markdown = kwargs.pop("markdown", None)
        screen = rich_html if hasattr(rich_html, "without_widgets") else None
        if screen is not None:
            rich_html, rich_rows = screen.without_widgets()
            markup = rich_rows + screen.markup
            if kwargs.get("reply_markup"):
                supplied = kwargs["reply_markup"]
                if isinstance(supplied, dict):
                    supplied = [supplied]
                markup += list(supplied)
            kwargs["reply_markup"] = markup
        if rich_message is not None or rich_html is not None or markdown is not None:
            rich_markup = (
                self.inline_manager.generate_markup(kwargs.get("reply_markup"))
                if kwargs.get("reply_markup") is not None
                else None
            )
            rich_kwargs = (
                {"rich_message": rich_message}
                if rich_message is not None
                else {"html": rich_html}
                if rich_html is not None
                else {"markdown": markdown}
            )
            await self.inline_manager.bot.edit_rich_message(
                chat_id=self.chat_id,
                message_id=self.message_id,
                reply_markup=rich_markup,
                **rich_kwargs,
            )
            if self.unit_id in self._units:
                unit = self._units[self.unit_id]
                unit.update(rich_kwargs)
                if kwargs.get("reply_markup") is not None:
                    unit["buttons"] = kwargs["reply_markup"]
                if screen is not None:
                    self.inline_manager._bind_screen(self.unit_id, screen)
            return self

        kwargs.pop("unit_id", None)
        kwargs.pop("message_id", None)
        kwargs.pop("chat_id", None)

        return await self.inline_manager._edit_unit(
            *args,
            unit_id=self.unit_id,
            chat_id=self.chat_id,
            message_id=self.message_id,
            **kwargs,
        )

    async def delete(self) -> bool:
        return await self.inline_manager._delete_unit_message(
            self,
            unit_id=self.unit_id,
            chat_id=self.chat_id,
            message_id=self.message_id,
        )

    async def unload(self, *args, **kwargs) -> bool:
        kwargs.pop("unit_id", None)
        return await self.inline_manager._unload_unit(
            *args,
            unit_id=self.unit_id,
            **kwargs,
        )

class _CallbackMixin:
    def _init_callback(self, call, inline_manager: "InlineManager"):
        self.original_call = call
        self.inline_manager = inline_manager
        self.data = (
            call.data.decode("utf-8", errors="ignore")
            if isinstance(call.data, (bytes, bytearray))
            else call.data
        )
        self.id = call.id
        self.from_user = _User(call.sender_id)
        self.sender_id = call.sender_id
        self.chat_id = call.chat_id
        self.message_id = call.message_id
        self.inline_message_id = (
            call.query.msg_id
            if isinstance(
                getattr(call.query, "msg_id", None),
                (types.InputBotInlineMessageID, types.InputBotInlineMessageID64),
            )
            else None
        )
        self.message = _MessageProxy(
            inline_manager,
            chat_id=call.chat_id,
            message_id=call.message_id,
            sender_id=call.sender_id,
        )

    async def answer(
        self,
        text: str | None = None,
        *,
        show_alert: bool = False,
        alert: bool | None = None,
        **kwargs,
    ):
        return await self.original_call.answer(
            text,
            alert=show_alert if alert is None else alert,
            cache_time=kwargs.get("cache_time", 0),
            url=kwargs.get("url"),
        )

class InlineCall(_CallbackMixin, InlineMessage):
    def __init__(
        self,
        call,
        inline_manager: "InlineManager",
        unit_id: str | None,
    ):
        self._init_callback(call, inline_manager)
        InlineMessage.__init__(
            self,
            inline_manager,
            unit_id,
            self.inline_message_id,
        )
        self.message.message_thread_id = self.form.get("top_msg_id")

class BotInlineCall(_CallbackMixin, BotInlineMessage):
    def __init__(
        self,
        call,
        inline_manager: "InlineManager",
        unit_id: str | None,
    ):
        self._init_callback(call, inline_manager)
        BotInlineMessage.__init__(
            self,
            inline_manager,
            unit_id,
            call.chat_id,
            call.message_id,
        )
        self.message = _MessageProxy(
            inline_manager,
            chat_id=call.chat_id,
            message_id=call.message_id,
            sender_id=call.sender_id,
            message=getattr(call, "message", None),
            message_thread_id=self.form.get("top_msg_id"),
        )

class InlineUnit:
    def __init__(self):
        pass
class BotMessage(_MessageProxy):
    pass

class InlineQuery:
    def __init__(self, inline_query):
        self.inline_query = inline_query
        self.id = inline_query.id
        self.query = inline_query.text or ""
        self.text = self.query
        self.from_user = _User(inline_query.sender_id)
        self.sender_id = inline_query.sender_id
        self.args = (
            self.query.split(maxsplit=1)[1] if len(self.query.split()) > 1 else ""
        )

    def __getattr__(self, item: str):
        return getattr(self.inline_query, item)

    async def rich_article(
        self,
        title: str,
        html: str | None = None,
        *,
        markdown: str | None = None,
        rich_message=None,
        description: str | None = None,
        id: str | None = None,
        buttons=None,
    ):
        if rich_message is None:
            if html is not None:
                rich_message = types.InputRichMessageHTML(html=compact_html(html))
            elif markdown is not None:
                rich_message = types.InputRichMessageMarkdown(markdown=compact_lines(markdown))
            else:
                raise ValueError("One of html, markdown or rich_message is required")

        markup = (
            self.inline_query.builder._client.build_reply_markup(buttons)
            if buttons is not None
            else None
        )
        return types.InputBotInlineResult(
            id=id or secrets.token_urlsafe(15),
            type="article",
            title=title,
            description=description,
            thumb=feroku_image_document(),
            send_message=types.InputBotInlineMessageRichMessage(
                rich_message=compact_input(rich_message),
                reply_markup=markup,
            ),
        )

    async def answer(self, results=None, cache_time: int = 0, **kwargs):
        return await self.inline_query.answer(
            results or [],
            cache_time=cache_time,
            private=kwargs.pop("is_personal", kwargs.pop("private", False)),
            **kwargs,
        )

    async def _get_res(self, title: str, description: str) -> list:
        return [
            await self.inline_query.builder.article(
                title=title,
                description=description,
                text=" <i>There is nothing here...</i>",
                parse_mode="HTML",
                link_preview=False,
                thumb=feroku_image_document(),
            )
        ]

    async def e400(self):
        await self.answer(
            await self._get_res(
                title=" 400",
                description=(
                    "Bad request. You need to pass right arguments, follow module's"
                    " documentation"
                )
            ),
            cache_time=0,
        )

    async def e403(self):
        await self.answer(
            await self._get_res(
                title=" 403",
                description="You have no permissions to access this result"
            ),
            cache_time=0,
        )

    async def e404(self):
        await self.answer(
            await self._get_res(
                title=" 404",
                description="No results found"
            ),
            cache_time=0,
        )

    async def e426(self):
        await self.answer(
            await self._get_res(
                title=" 426",
                description="You need to update Feroku before sending this request"
            ),
            cache_time=0,
        )

    async def e500(self):
        await self.answer(
            await self._get_res(
                title=" 500",
                description="Internal userbot error while processing request"
            ),
            cache_time=0,
        )
