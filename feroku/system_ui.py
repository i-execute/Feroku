import html
import logging
import re

from telethon.errors import RPCError

from . import loader, utils
from ._rich_text import compact_html
from .inline.types import InlineMessage
from .inline.utils import TG_EMOJI_RE

logger = logging.getLogger(__name__)


def rich_option():
    return loader.ConfigValue(
        "rich_mode",
        True,
        "Use Rich messages. Disable to display standard HTML.",
        validator=loader.validators.Boolean(),
    )


def copy_codes(text):
    def replace(match):
        value = html.unescape(match[1])
        if not value or len(value) > 256:
            return match[0]
        return str(utils.button(value, copy_text=value))

    return re.sub(r"<code>([^<>]+)</code>", replace, text)


def developer_text(value):
    text = re.sub(r"<[^>]*>", "", value)
    text = re.sub(r"https?://(?:www\.)?t\.me/([a-zA-Z0-9_]+)/?", r"@\1", text)
    return utils.escape_html(html.unescape(text))


def render(text):
    text = compact_html(text)
    text = re.sub(r"^<b>([^<>]+)</b>(?:\n(?=<b>)|(?=<blockquote))", r"<h2>\1</h2>", text)
    return "".join(
        part if part.startswith("<pre") else part.replace("\n", "<br>")
        for part in re.split(r"(<pre\b[^>]*>.*?</pre>)", text, flags=re.S)
    )


def _premium_html(text):
    return isinstance(text, str) and TG_EMOJI_RE.search(text) is not None


async def edit(module, call, text=None, reply_markup=None, **kwargs):
    if module.config["rich_mode"] and isinstance(call, InlineMessage) and text and not _premium_html(text):
        try:
            return await call.edit(
                rich_html=render(text), reply_markup=reply_markup, **kwargs
            )
        except RPCError:
            logger.debug("Rich edit rejected", exc_info=True)
    return await call.edit(text, reply_markup=reply_markup, **kwargs)


async def form(module, text, message, reply_markup=None, **kwargs):
    if isinstance(message, InlineMessage):
        unit = message.inline_manager._units[message.unit_id]
        for field in ("force_me", "on_unload", "always_allow"):
            if field in kwargs:
                unit[field] = kwargs[field]
        await edit(module, message, text, reply_markup=reply_markup)
        return message
    media = any(
        kwargs.get(k) for k in ("photo", "file", "gif", "audio", "video", "location")
    )
    if module.config["rich_mode"] and not media and not _premium_html(text):
        try:
            result = await module.inline.form(
                text,
                message,
                reply_markup=reply_markup,
                rich_message=render(text),
                **kwargs,
            )
            if result:
                return result
        except RPCError:
            logger.debug("Rich form rejected", exc_info=True)
    return await module.inline.form(text, message, reply_markup=reply_markup, **kwargs)


async def answer(module, message, response="", *, rich_message=None, **kwargs):
    if isinstance(message, InlineMessage) and isinstance(response, str):
        await edit(module, message, rich_message or response, **kwargs)
        return message
    if (
        module.config["rich_mode"]
        and isinstance(response, str)
        and not kwargs.get("file")
        and not (kwargs.get("reply_markup") and _premium_html(response))
    ):
        try:
            result = await utils.answer_with_media_fallback(
                message,
                response,
                rich_message=rich_message or render(response),
                **kwargs,
            )
            if result:
                return result
        except RPCError:
            logger.debug("Rich reply rejected", exc_info=True)
    return await utils.answer(message, response, **kwargs)
