# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import contextlib
import copy
import logging
import os
import time
import traceback
import typing
from collections.abc import Callable
import asyncio
from asyncio import Event
from urllib.parse import urlparse

from telethon.errors.rpcerrorlist import ChatSendInlineForbiddenError, MessageNotModifiedError
from telethon.tl.types import InputGeoPoint, Message

from .. import utils
from ..assets import FEROKU_IMAGE_URL, feroku_image_document
from ..types import FerokuReplyMarkup
from .screens import Screen
from .types import InlineMessage, InlineUnit

if typing.TYPE_CHECKING:
    from ..inline.core import InlineManager

logger = logging.getLogger(__name__)
MAIN_DB_OWNER = f"{__package__.split('.inline', 1)[0]}.main"


_INPUT_TITLE_CYCLES = ("ABXY", "↑↓←→")
VERIFICATION_EMOJIES = _INPUT_TITLE_CYCLES[0]
FORM_THUMB = FEROKU_IMAGE_URL


def verification_emojis() -> list[str]:
    return list(VERIFICATION_EMOJIES)


def _input_title_symbol(length: int, cycle: str) -> str:
    if cycle not in _INPUT_TITLE_CYCLES:
        cycle = _INPUT_TITLE_CYCLES[0]
    return cycle[(length - 1) % len(cycle)] if length > 0 else ""


class Placeholder:
    pass
class Form(InlineUnit):
    async def form(
        self: "InlineManager",
        text: str,
        message: Message | int,
        reply_markup: FerokuReplyMarkup | None = None,
        *,
        markdown: str | None = None,
        rich_html: str | Screen | None = None,
        force_me: bool = False,
        always_allow: list[int] | None = None,
        manual_security: bool = False,
        disable_security: bool = False,
        ttl: int | None = None,
        on_unload: Callable | None = None,
        photo: str | None = None,
        gif: str | None = None,
        file: str | None = None,
        mime_type: str | None = None,
        video: str | None = None,
        location: str | None = None,
        audio: dict | str | None = None,
        rich_message: typing.Any = None,
        rich_controls: bool = False,
        silent: bool = False,
        top_msg_id: int | None = None,
        reply_to: Message | int | None = None,
        show_caption_above_media: bool = False,
        quiet: bool = False,
    ) -> InlineMessage | bool:
        screen = rich_html if isinstance(rich_html, Screen) else None
        if screen is not None:
            rich_html, rich_rows = screen.without_widgets()
            screen_markup = rich_rows + screen.markup
            if reply_markup:
                if isinstance(reply_markup, dict):
                    reply_markup = [reply_markup]
                reply_markup = screen_markup + list(reply_markup)
            else:
                reply_markup = screen_markup

        if rich_html is not None:
            if rich_message is not None or markdown is not None:
                logger.error("rich_html, rich_message, and markdown are mutually exclusive")
                return False
            rich_message = rich_html
        elif markdown is not None and rich_message is not None:
            logger.error("rich_message and markdown are mutually exclusive")
            return False

        if rich_controls and not isinstance(rich_message, str):
            raise ValueError("Rich controls require an HTML message")

        if reply_markup is None:
            reply_markup = []

        if always_allow is None:
            always_allow = []

        if not isinstance(text, str):
            logger.error(
                "Invalid type for `text`. Expected `str`, got `%s`",
                type(text),
            )
            return False
        if markdown is not None and not isinstance(markdown, str):
            logger.error("Invalid type for markdown: %s", type(markdown))
            return False
        if not isinstance(quiet, bool) or not isinstance(
            show_caption_above_media,
            bool,
        ):
            logger.error("quiet and show_caption_above_media must be bool")
            return False
        if (rich_message is not None or markdown is not None) and any(
            (photo, gif, file, video, location, audio)
        ):
            logger.error("Rich forms cannot be combined with media")
            return False

        text = self.sanitise_text(text)
        needs_premium_emoji_pre_edit = self._needs_premium_emoji_pre_edit(
            rich_message if isinstance(rich_message, str) else getattr(rich_message, "html", text)
        )

        if not isinstance(silent, bool):
            logger.error(
                "Invalid type for `silent`. Expected `bool`, got `%s`",
                type(silent),
            )
            return False

        if not isinstance(manual_security, bool):
            logger.error(
                "Invalid type for `manual_security`. Expected `bool`, got `%s`",
                type(manual_security),
            )
            return False

        if not isinstance(disable_security, bool):
            logger.error(
                "Invalid type for `disable_security`. Expected `bool`, got `%s`",
                type(disable_security),
            )
            return False

        if not isinstance(message, (Message, int)):
            logger.error(
                "Invalid type for `message`. Expected `Message` or `int`, got `%s`",
                type(message),
            )
            return False

        if reply_to is not None and not isinstance(reply_to, (Message, int)):
            logger.error(
                "Invalid type for `reply_to`. Expected `Message` or `int`, got `%s`",
                type(reply_to),
            )
            return False

        if not isinstance(reply_markup, (list, dict)):
            logger.error(
                "Invalid type for `reply_markup`. Expected `list` or `dict`, got `%s`",
                type(reply_markup),
            )
            return False

        if photo and (not isinstance(photo, str) or not utils.check_url(photo)):
            logger.error(
                "Invalid type for `photo`. Expected `str` with URL, got `%s`",
                type(photo),
            )
            return False

        try:
            path = urlparse(photo).path
            ext = os.path.splitext(path)[1]
        except Exception:
            ext = None

        if photo is not None and ext in {".gif", ".mp4"}:
            gif = copy.copy(photo)
            photo = None

        if gif and (not isinstance(gif, str) or not utils.check_url(gif)):
            logger.error(
                "Invalid type for `gif`. Expected `str` with URL, got `%s`",
                type(gif),
            )
            return False

        if file and (not isinstance(file, str) or not utils.check_url(file)):
            logger.error(
                "Invalid type for `file`. Expected `str` with URL, got `%s`",
                type(file),
            )
            return False

        if file and not mime_type:
            logger.error(
                "You must pass `mime_type` along with `file` field\n"
                "It may be either 'application/zip' or 'application/pdf'"
            )
            return False

        if video and (not isinstance(video, str) or not utils.check_url(video)):
            logger.error(
                "Invalid type for `video`. Expected `str` with URL, got `%s`",
                type(video),
            )
            return False

        if isinstance(audio, str):
            audio = {"url": audio}

        if audio and (
            not isinstance(audio, dict)
            or "url" not in audio
            or not utils.check_url(audio["url"])
        ):
            logger.error(
                "Invalid type for `audio`. Expected `dict` with `url` key, got `%s`",
                type(audio),
            )
            return False

        if location and (
            not isinstance(location, (list, tuple))
            or len(location) != 2
            or not all(isinstance(item, float) for item in location)
        ):
            logger.error(
                (
                    "Invalid type for `location`. Expected `list` or `tuple` with 2"
                    " `float` items, got `%s`"
                ),
                type(location),
            )
            return False

        if [
            photo is not None,
            gif is not None,
            file is not None,
            video is not None,
            audio is not None,
            location is not None,
        ].count(True) > 1:
            logger.error("You passed two or more exclusive parameters simultaneously")
            return False

        reply_markup = self._validate_markup(reply_markup) or []

        if not isinstance(force_me, bool):
            logger.error(
                "Invalid type for `force_me`. Expected `bool`, got `%s`",
                type(force_me),
            )
            return False

        if not isinstance(always_allow, list):
            logger.error(
                "Invalid type for `always_allow`. Expected `list`, got `%s`",
                type(always_allow),
            )
            return False

        if not isinstance(ttl, int) and ttl:
            logger.error("Invalid type for `ttl`. Expected `int`, got `%s`", type(ttl))
            return False

        top_msg_id = utils.get_topic(message) or top_msg_id

        if rich_controls and isinstance(message, Message) and self._premium() and reply_to is None:
            parent = getattr(message.reply_to, "reply_to_msg_id", None)
            reply_to = parent if parent and parent != top_msg_id else message.id

        if isinstance(message, Message) and not silent and not rich_controls:
            try:
                status_message = await (
                    message.edit if message.out else message.respond
                )(
                    (
                        utils.get_platform_emoji()
                        if self._client.feroku_me.premium
                        else ""
                    )
                    + self.translator.getkey("inline.opening_form"),
                    **({"reply_to": top_msg_id} if message.out else {}),
                )
            except Exception:
                status_message = None
        else:
            status_message = None

        unit_id = utils.rand(16)

        perms_map = None if manual_security else self._find_caller_sec_map()

        if not reply_markup and not ttl:
            logger.debug("Patching form reply markup with empty data")
            base_reply_markup = copy.deepcopy(reply_markup) or None
            reply_markup = self._validate_markup({"text": "­", "data": "­"})
        else:
            base_reply_markup = Placeholder()

        if (
            not any(
                any("callback" in button or "input" in button for button in row)
                for row in reply_markup
            )
            and not ttl
        ):
            logger.debug(
                "Patching form ttl to 10 minutes, because it doesn't contain any"
                " buttons"
            )
            ttl = 10 * 60

        if rich_controls:
            controls, reply_markup = self._rich_controls(reply_markup)
            rich_message = str(rich_message) + controls

        self._units[unit_id] = {
            "type": "form",
            "text": text,
            "buttons": reply_markup,
            "rich_controls": rich_controls,
            "premium_emoji_pre_edit": needs_premium_emoji_pre_edit,
            "caller": message,
            "chat": None,
            "message_id": None,
            "top_msg_id": top_msg_id,
            "uid": unit_id,
            "on_unload": on_unload,
            "future": Event(),
            **({"photo": photo} if photo else {}),
            **({"video": video} if video else {}),
            **({"gif": gif} if gif else {}),
            **({"location": location} if location else {}),
            **({"audio": audio} if audio else {}),
            **({"rich_message": rich_message} if rich_message is not None else {}),
            **({"markdown": markdown} if markdown is not None else {}),
            **(
                {"show_caption_above_media": True}
                if show_caption_above_media
                else {}
            ),
            **({"file": file, "mime_type": mime_type} if file else {}),
            **({"perms_map": perms_map} if perms_map else {}),
            **({"message": message} if isinstance(message, Message) else {}),
            **({"force_me": force_me} if force_me else {}),
            **({"disable_security": disable_security} if disable_security else {}),
            **({"ttl": round(time.time()) + ttl} if ttl else {}),
            **({"always_allow": always_allow} if always_allow else {}),
        }
        if screen is not None:
            self._bind_screen(unit_id, screen, fresh=True)

        async def answer(msg: str):
            if isinstance(message, Message):
                await (message.edit if message.out else message.respond)(
                    msg,
                    **({} if message.out else {"reply_to": top_msg_id}),
                )
            else:
                await self._client.send_message(message, msg, reply_to=top_msg_id)

        try:
            m = await self._invoke_unit(
                unit_id,
                message,
                top_msg_id,
                reply_to=reply_to,
            )
        except ChatSendInlineForbiddenError:
            if not quiet:
                await answer(self.translator.getkey("inline.inline403"))
            del self._units[unit_id]
            return False
        except Exception as e:
            logger.exception("Can't send form")

            del self._units[unit_id]

            if not quiet and "No query results" in str(e):
                await answer(
                    self.translator.getkey("inline.no_query_results").format(
                        prefix=getattr(self._client, "command_prefix", "."),
                    ),
                )

            elif not quiet:
                await answer(
                    self.translator.getkey("inline.invoke_failed_logs").format(
                        utils.escape_html(
                            "\n".join(traceback.format_exc().splitlines()[1:])
                        )
                    )
                    if self._db.get(MAIN_DB_OWNER, "inlinelogs", True)
                    else self.translator.getkey("inline.invoke_failed")
                )

            return False

        await self._units[unit_id]["future"].wait()
        del self._units[unit_id]["future"]

        self._units[unit_id]["peer_id"] = getattr(m, "chat_id", None)
        self._units[unit_id]["chat"] = utils.get_chat_id(m)
        self._units[unit_id]["message_id"] = m.id

        if not rich_controls and isinstance(message, Message) and message.out:
            with contextlib.suppress(Exception):
                await message.delete()

        if status_message and not message.out:
            with contextlib.suppress(Exception):
                await status_message.delete()

        inline_message_id = self._units[unit_id]["inline_message_id"]

        msg = InlineMessage(
            inline_manager=self, unit_id=unit_id, inline_message_id=inline_message_id
        )

        if rich_controls or needs_premium_emoji_pre_edit or not isinstance(
            base_reply_markup, Placeholder
        ):
            if needs_premium_emoji_pre_edit and not rich_controls:
                await asyncio.sleep(0.3)
            final_markup = (
                base_reply_markup
                if not isinstance(base_reply_markup, Placeholder)
                else reply_markup
            )
            if rich_message is not None or markdown is not None:
                rich_kwargs = (
                    {"markdown": markdown}
                    if markdown is not None
                    else {"html": rich_message}
                    if isinstance(rich_message, str)
                    else {"rich_message": rich_message}
                )
                try:
                    await self.bot.edit_rich_message(
                        inline_message_id=inline_message_id,
                        reply_markup=None if rich_controls else self.generate_markup(final_markup, register_callbacks=False),
                        **rich_kwargs,
                    )
                    edited = True
                except MessageNotModifiedError:
                    edited = True
                except Exception:
                    logger.exception("Unable to finalize Rich form")
                    edited = False
            else:
                edited = await msg.edit(text, reply_markup=final_markup)
            if not edited:
                with contextlib.suppress(Exception):
                    await msg.delete()
                await self._unload_unit(unit_id)
                return False

        if rich_controls and isinstance(message, Message) and message.out:
            with contextlib.suppress(Exception):
                await message.delete()

        self._allmodules.emit_activity("form_opened")
        return msg

    async def _form_inline_handler(self: "InlineManager", inline_query):
        try:
            query = inline_query.query.split()[0]
        except IndexError:
            return

        for unit in self._units.copy().values():
            for button in self._input_buttons(unit):
                if (
                    "_switch_query" in button
                    and "input" in button
                    and button["_switch_query"] == query
                    and inline_query.from_user.id
                    in [self._me]
                    + self._client.dispatcher.security._owner
                    + unit.get("always_allow", [])
                ):
                    input_text = inline_query.query[len(query) + 1:]
                    symbol = _input_title_symbol(
                        len(input_text),
                        button.get("_input_title_cycle", "ABXY"),
                    )
                    await inline_query.answer(
                        [
                            await inline_query.builder.article(
                                title=button["input"] + " " + symbol if symbol else button["input"],
                                description=(
                                    self.translator.getkey("inline.keep_id").format("")
                                ),
                                text="🔐" if button.get("marker") == "🔐" else "📝",
                                parse_mode="HTML",
                                link_preview=False,
                                thumb=feroku_image_document(),
                                id=utils.rand(20),
                            )
                        ],
                        cache_time=0,
                        is_personal=True,
                    )
                    return

        if (
            inline_query.query not in self._units
            or self._units[inline_query.query]["type"] != "form"
        ):
            return

        form = self._units[inline_query.query]
        form_text = "\u2063" if form.get("premium_emoji_pre_edit") else form.get("text")
        if form.get("show_caption_above_media"):
            original_answer = inline_query.answer

            async def answer_with_caption_position(results=None, *args, **kwargs):
                for result in results or []:
                    send_message = getattr(result, "send_message", None)
                    if hasattr(send_message, "invert_media"):
                        send_message.invert_media = True
                return await original_answer(results, *args, **kwargs)

            inline_query.answer = answer_with_caption_position
        try:
            match True:
                case _ if form.get("rich_controls"):
                    article = await inline_query.rich_article(
                        title="Feroku",
                        html=form["rich_message"],
                        buttons=self.generate_markup([[{"text": "\u00ad", "data": "\u00ad"}]]),
                        id=utils.rand(20),
                    )
                    await inline_query.answer([article], cache_time=0)
                case _ if not form.get("premium_emoji_pre_edit") and any(
                    key in form for key in ("rich_message", "rich_html", "markdown")
                ):
                    rich_value = form.get("rich_message", form.get("rich_html"))
                    rich_kwargs = (
                        {"markdown": form["markdown"]}
                        if "markdown" in form
                        else {"html": rich_value}
                        if isinstance(rich_value, str)
                        else {"rich_message": rich_value}
                    )
                    await inline_query.answer(
                        [
                            await inline_query.rich_article(
                                title="Feroku",
                                buttons=self.generate_markup(form["uid"]),
                                id=utils.rand(20),
                                **rich_kwargs,
                            )
                        ],
                        cache_time=0,
                    )
                case _ if "photo" in form:
                    await inline_query.answer(
                        [
                            await inline_query.builder.photo(
                                form["photo"],
                                id=utils.rand(20),
                                text=form_text,
                                parse_mode="HTML",
                                buttons=self.generate_markup(
                                    form["uid"],
                                ),
                            )
                        ],
                        cache_time=0,
                    )
                case _ if "gif" in form:
                    await inline_query.answer(
                        [
                            await inline_query.builder.document(
                                form["gif"],
                                title="Feroku",
                                type="gif",
                                id=utils.rand(20),
                                text=form_text,
                                parse_mode="HTML",
                                buttons=self.generate_markup(
                                    form["uid"],
                                ),
                            )
                        ],
                        cache_time=0,
                    )
                case _ if "video" in form:
                    await inline_query.answer(
                        [
                            await inline_query.builder.document(
                                form["video"],
                                title="Feroku",
                                description="Feroku",
                                type="video",
                                id=utils.rand(20),
                                text=form_text,
                                parse_mode="HTML",
                                mime_type="video/mp4",
                                buttons=self.generate_markup(
                                    form["uid"],
                                ),
                            )
                        ],
                        cache_time=0,
                    )
                case _ if "file" in form:
                    await inline_query.answer(
                        [
                            await inline_query.builder.document(
                                form["file"],
                                title="Feroku",
                                description="Feroku",
                                id=utils.rand(20),
                                text=form_text,
                                parse_mode="HTML",
                                mime_type=form["mime_type"],
                                buttons=self.generate_markup(
                                    form["uid"],
                                ),
                            )
                        ],
                        cache_time=0,
                    )
                case _ if "location" in form:
                    await inline_query.answer(
                        [
                            await inline_query.builder.article(
                                title="Feroku",
                                geo=InputGeoPoint(
                                    lat=form["location"][0],
                                    long=form["location"][1],
                                ),
                                period=60,
                                thumb=feroku_image_document(),
                                id=utils.rand(20),
                                buttons=self.generate_markup(
                                    form["uid"],
                                ),
                            )
                        ],
                        cache_time=0,
                    )
                case _ if "audio" in form:
                    await inline_query.answer(
                        [
                            await inline_query.builder.document(
                                form["audio"]["url"],
                                title=form["audio"].get("title", "Feroku"),
                                type="audio",
                                id=utils.rand(20),
                                text=form_text,
                                parse_mode="HTML",
                                buttons=self.generate_markup(
                                    form["uid"],
                                ),
                            )
                        ],
                        cache_time=0,
                    )
                case _:
                    await inline_query.answer(
                        [
                            await inline_query.builder.article(
                                title="Feroku",
                                text=form_text,
                                parse_mode="HTML",
                                link_preview=False,
                                thumb=feroku_image_document(),
                                buttons=self.generate_markup(inline_query.query),
                                id=utils.rand(20),
                            )
                        ],
                        cache_time=0,
                    )
        except Exception as e:
            if form["uid"] in self._error_events:
                self._error_events[form["uid"]].set()
                self._error_events[form["uid"]] = e
