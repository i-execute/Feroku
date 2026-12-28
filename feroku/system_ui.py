import html
import inspect
import logging
import re

from telethon.errors import FloodWaitError, RPCError, WebpageMediaEmptyError

from . import loader, utils
from ._rich_text import compact_html
from .inline.types import InlineMessage
from .inline.utils import TG_EMOJI_RE

logger = logging.getLogger(__name__)


def rich_option():
    return loader.ConfigValue(
        "RICH_MODE",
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


async def edit(module, call, text=None, reply_markup=None, *, copy_buttons=False, **kwargs):
    if (
        module.config["RICH_MODE"]
        and isinstance(call, InlineMessage)
        and text
        and (reply_markup or not _premium_html(text))
    ):
        try:
            return await call.edit(
                rich_html=copy_codes(render(text)) if copy_buttons else render(text),
                rich_controls=bool(reply_markup),
                reply_markup=reply_markup,
                **kwargs,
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
    if module.config["RICH_MODE"] and not media and (reply_markup or not _premium_html(text)):
        try:
            result = await module.inline.form(
                text,
                message,
                reply_markup=reply_markup,
                rich_message=render(text),
                rich_controls=bool(reply_markup),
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
    if module.config["RICH_MODE"] and kwargs.get("reply_markup") and isinstance(response, str):
        return await form(module, rich_message or response, message, **kwargs)
    if (
        module.config["RICH_MODE"]
        and isinstance(response, str)
        and not kwargs.get("file")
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


def module_banner(source):
    match = re.search(r"(?im)^[ \t]*#[ \t]*meta[ \t]+banner[ \t]*:[ \t]*(\S+)", source or "")
    if not match or not utils.check_url(match[1]):
        return None
    url = match[1]
    if re.match(r"https://github\.com/[^/]+/[^/]+/(blob|raw)/[^/]+/.+", url):
        return utils.normalize_git_url(url)
    return url


def module_commands(commands, inline_handlers, prefix, bot, config, undoc):
    rows = []
    for name, handler in sorted(commands.items()):
        command = f"<code>{utils.escape_html(prefix + name)}</code>"
        aliases = [
            f"<code>{utils.escape_html(prefix + alias)}</code>"
            for alias in loader.command_aliases(handler)
        ]
        if aliases:
            command += " (" + ", ".join(aliases) + ")"
        doc = utils.escape_html(inspect.getdoc(handler) or undoc)
        rows.append(f'{config["COMMAND_EMOJI"]} {command} {doc}')
    for name, handler in sorted(inline_handlers.items()):
        command = utils.escape_html(f"@{bot} {name}")
        doc = utils.escape_html(inspect.getdoc(handler) or undoc)
        rows.append(f'{config["INLINE_EMOJI"]} <code>{command}</code> {doc}')
    return rows


def module_title(module, name, *, plain=False):
    title = utils.escape_html(name.strip())
    if plain:
        title = f"<b>Module</b> <code>{title}</code>"
    version = getattr(module, "__version__", None)
    if isinstance(version, (tuple, list)):
        version = ".".join(map(str, version))
    if version:
        title += f" (v{utils.escape_html(str(version))})"
    return title


def module_card(
    strings, title, description, commands, placeholders, developer, banner,
    *, dependencies="", notice="",
):
    sections = []
    if banner:
        sections.append(f'<figure><img src="{html.escape(banner, quote=True)}"/></figure>')
    sections.append(f"<h2>{title}</h2>")
    if description:
        sections.append(f"<p>{description}</p>")
    for label, rows in (("rich_commands", commands), ("rich_placeholders", placeholders)):
        if rows:
            sections.append(
                f"<details><summary>{strings[label]}</summary>"
                + "".join(f"<p>{line}</p>" for line in rows)
                + "</details>"
            )
    for detail in (developer, dependencies):
        if detail:
            sections.append(f"<p>{detail}</p>")
    sections.append(notice)
    return copy_codes("".join(sections))


async def show_module_card(message, card, fallback):
    try:
        if isinstance(message, InlineMessage):
            try:
                return await message.edit(rich_html=card, reply_markup=[])
            except RPCError as error:
                if not card.startswith("<figure>") or not (
                    isinstance(error, WebpageMediaEmptyError)
                    or error.message in {"RICH_MESSAGE_PHOTO_NO_MEDIA_FOUND", "EXTERNAL_MEDIA_NOT_SUPPORTED"}
                ):
                    raise
                return await message.edit(rich_html=card.partition("</figure>")[2], reply_markup=[])
        return await utils.answer_with_media_fallback(message, rich_message=card)
    except FloodWaitError:
        raise
    except RPCError:
        logger.debug("Rich module card rejected", exc_info=True)
        return await utils.answer(message, fallback)
