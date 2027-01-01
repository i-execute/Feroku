# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import asyncio
import inspect
import logging
import typing

from telethon.tl.types import UpdateBotInlineSend

from .. import utils, security
from ..assets import feroku_image_document
from . import bot_commands
from .types import BotInlineCall, InlineCall, InlineQuery, InlineUnit

if typing.TYPE_CHECKING:
    from ..inline.core import InlineManager

logger = logging.getLogger(__name__)

class Events(InlineUnit):
    def _input_buttons(self: "InlineManager", unit: dict) -> list[dict]:
        result = []
        seen = set()
        for rows in (unit.get("buttons", []), unit.get("_low_buttons", [])):
            if isinstance(rows, dict):
                rows = [[rows]]
            elif isinstance(rows, list) and any(isinstance(item, dict) for item in rows):
                rows = [rows]
            for row in rows if isinstance(rows, list) else []:
                for button in row if isinstance(row, list) else []:
                    if not isinstance(button, dict) or id(button) in seen:
                        continue
                    seen.add(id(button))
                    result.append(button)
        return result

    async def _message_handler(self: "InlineManager", message):
        if not message.is_private:
            return

        wrapped_message = self._bot_message(message)
        match True:
            case _ if (
                wrapped_message.chat.type != "private"
                or wrapped_message.text == "/start feroku init"
            ):
                return

        command = (wrapped_message.text or "").split(maxsplit=1)
        if command and not getattr(message, "out", False):
            name, _, target = command[0].partition("@")
            if not target or target.lower() == (self.bot_username or "").lower():
                if name == "/start":
                    await bot_commands.send_start(self.bot, message.chat_id)
                    return
                if name == "/switch":
                    if message.sender_id == self._me and message.chat_id == self._me:
                        await bot_commands.open_switch(self)
                    return

        for mod in self._allmodules.modules:
            if not hasattr(mod, "bot_watcher"):
                continue

            try:
                await mod.bot_watcher(wrapped_message)
            except Exception:
                logger.exception("Error on running bot watcher!")

    def _bot_message(self: "InlineManager", message):
        from .types import BotInlineMessage

        return BotInlineMessage(self, message=message)

    async def _inline_handler(self: "InlineManager", inline_query):
        wrapped_query = InlineQuery(inline_query=inline_query)
        inline_query.inline_manager = self
        if wrapped_query.query.startswith(bot_commands.PREFIX):
            return await bot_commands.switch_input(self, wrapped_query)

        if (
            not self._db.get(security.__name__, "allow_inline_query", False)
            and wrapped_query.from_user.id
            not in self._client.dispatcher.security.all_users
        ):
            return

        if not (query := wrapped_query.query):
            await self._query_help(wrapped_query)
            return

        cmd = query.split()[0].lower()
        if (
            cmd in self._allmodules.inline_handlers
            and await self.check_inline_security(
                func=self._allmodules.inline_handlers[cmd],
                user=wrapped_query.from_user.id,
            )
        ):
            try:
                if not (
                    result := await self._allmodules.inline_handlers[cmd](wrapped_query)
                ):
                    return
            except Exception:
                logger.exception("Error on running inline watcher!")
                return

            if isinstance(result, dict):
                result = [result]

            if not isinstance(result, list):
                logger.error(
                    "Got invalid type from inline handler. It must be `dict`, got `%s`",
                    type(result),
                )
                await wrapped_query.e500()
                return

            for res in result:
                mandatory = ["message", "photo", "gif", "video", "file"]
                if all(item not in res for item in mandatory):
                    logger.error(
                        (
                            "Got invalid type from inline handler. It must contain one"
                            " of `%s`"
                        ),
                        mandatory,
                    )
                    await wrapped_query.e500()
                    return

                if "file" in res and "mime_type" not in res:
                    logger.error(
                        "Got invalid type from inline handler. It contains field"
                        " `file`, so it must contain `mime_type` as well"
                    )

            try:
                await wrapped_query.answer(
                    [
                        await self._build_inline_result(wrapped_query, res)
                        for res in result
                    ],
                    cache_time=0,
                )
            except Exception:
                logger.exception(
                    "Exception when answering inline query with result from %s",
                    cmd,
                )
                return

        await self._form_inline_handler(wrapped_query)
        await self._gallery_inline_handler(wrapped_query)
        await self._list_inline_handler(wrapped_query)

    async def _build_inline_result(
        self: "InlineManager", query: InlineQuery, res: dict
    ):
        buttons = self.generate_markup(res.get("reply_markup"))
        match True:
            case _ if "message" in res:
                return await query.builder.article(
                    title=self.sanitise_text(res["title"]),
                    description=self.sanitise_text(res.get("description")),
                    text=self.sanitise_text(res["message"]),
                    parse_mode="HTML",
                    link_preview=False,
                    thumb=self._web_document(res.get("thumb")),
                    buttons=buttons,
                    id=utils.rand(20),
                )
            case _ if "photo" in res:
                return await query.builder.photo(
                    res["photo"],
                    text=self.sanitise_text(res.get("caption")),
                    parse_mode="HTML",
                    buttons=buttons,
                    id=utils.rand(20),
                )
            case _ if "gif" in res:
                return await query.builder.document(
                    res["gif"],
                    title=self.sanitise_text(res.get("title")),
                    type="gif",
                    text=self.sanitise_text(res.get("caption")),
                    parse_mode="HTML",
                    buttons=buttons,
                    id=utils.rand(20),
                )
            case _ if "video" in res:
                return await query.builder.document(
                    res["video"],
                    title=self.sanitise_text(res.get("title")),
                    description=self.sanitise_text(res.get("description")),
                    type="video",
                    mime_type="video/mp4",
                    text=self.sanitise_text(res.get("caption")),
                    parse_mode="HTML",
                    buttons=buttons,
                    id=utils.rand(20),
                )
            case _:
                return await query.builder.document(
                    res["file"],
                    title=self.sanitise_text(res.get("title")),
                    description=self.sanitise_text(res.get("description")),
                    mime_type=res["mime_type"],
                    text=self.sanitise_text(res.get("caption")),
                    parse_mode="HTML",
                    buttons=buttons,
                    id=utils.rand(20),
                )

    async def _callback_query_handler(
        self: "InlineManager",
        call,
        reply_markup: None | (list[list[dict[str, typing.Any]]]) = None,
    ):
        if reply_markup is None:
            reply_markup = []

        call_data = (
            call.data.decode("utf-8", errors="ignore")
            if isinstance(call.data, (bytes, bytearray))
            else call.data
        )
        user_id = call.sender_id

        for func in self._allmodules.callback_handlers.values():
            if await self.check_inline_security(func=func, user=user_id):
                try:
                    await func(
                        (InlineCall if call.via_inline else BotInlineCall)(
                            call, self, None
                        ),
                    )
                except Exception:
                    logger.exception("Error on running callback watcher!")
                    await call.answer(
                        "Error occured while processing request. More info in logs",
                        alert=True,
                    )
                    continue

        for unit_id, unit in self._units.copy().items():
            for button in utils.array_sum(unit.get("buttons", [])):
                if not isinstance(button, dict):
                    logger.warning(
                        "Can't process update, because of corrupted button: %s",
                        button,
                    )
                    continue

                if button.get("_callback_data") == call_data:
                    match True:
                        case _ if (
                            button.get("disable_security", False)
                            or unit.get("disable_security", False)
                            or (unit.get("force_me", False) and user_id == self._me)
                            or not unit.get("force_me", False)
                            and (
                                await self.check_inline_security(
                                    func=unit.get(
                                        "perms_map",
                                        lambda: self._client.dispatcher.security._default,
                                    )(),
                                    user=user_id,
                                )
                                if "message" in unit
                                else False
                            )
                        ):
                            pass
                        case _ if user_id not in (
                            self._client.dispatcher.security._owner
                            + unit.get("always_allow", [])
                            + button.get("always_allow", [])
                        ):
                            await call.answer(
                                self.translator.getkey("inline.button403")
                            )
                            return

                    try:
                        result = await button["callback"](
                            (InlineCall if call.via_inline else BotInlineCall)(
                                call, self, unit_id
                            ),
                            *button.get("args", []),
                            **button.get("kwargs", {}),
                        )
                    except Exception:
                        logger.exception("Error on running callback watcher!")
                        await call.answer(
                            (
                                "Error occurred while processing request. More info in"
                                " logs"
                            ),
                            alert=True,
                        )
                        return

                    return result

        if call_data in self._custom_map:
            entry = self._custom_map[call_data]
            unit_id = entry.get("unit_id")
            unit = self._units.get(unit_id, {}) if unit_id is not None else {}
            if unit_id is not None and not unit:
                self._custom_map.pop(call_data, None)
                return

            force_me = entry.get("force_me", False) or unit.get("force_me", False)
            perms_map = entry.get("perms_map") or unit.get("perms_map")
            match True:
                case _ if (
                    entry.get("disable_security", False)
                    or unit.get("disable_security", False)
                    or (force_me and user_id == self._me)
                    or not force_me
                    and (
                        await self.check_inline_security(
                            func=(
                                perms_map
                                or (lambda: self._client.dispatcher.security._default)
                            )(),
                            user=user_id,
                        )
                        if "message" in entry or "message" in unit
                        else False
                    )
                ):
                    pass
                case _ if user_id not in (
                    list(self._client.dispatcher.security._owner)
                    + list(entry.get("always_allow") or [])
                    + list(unit.get("always_allow") or [])
                ):
                    await call.answer(self.translator.getkey("inline.button403"))
                    return

            await entry["handler"](
                (InlineCall if call.via_inline else BotInlineCall)(
                    call,
                    self,
                    unit_id,
                ),
                *entry.get("args", []),
                **entry.get("kwargs", {}),
            )
            return

    async def _inline_input_marker_handler(self, event):
        message = event.message
        if (
            getattr(message, "via_bot_id", None) != self.bot_id
            or getattr(message, "raw_text", None) != "📝"
        ):
            return
        try:
            processing_done = await asyncio.wait_for(
                self._input_marker_events.get(), timeout=10
            )
        except asyncio.TimeoutError:
            processing_done = None
        if processing_done:
            await processing_done.wait()
        try:
            await message.delete()
        except Exception:
            logger.debug("Failed to delete inline input message", exc_info=True)

    async def _chosen_inline_handler(
        self: "InlineManager",
        chosen_inline_query,
    ):
        if not isinstance(chosen_inline_query, UpdateBotInlineSend):
            return
        query = chosen_inline_query.query
        if query and query.startswith(bot_commands.PREFIX):
            return await bot_commands.apply_switch(self, chosen_inline_query)
        if not query:
            return
        for unit_id, unit in self._units.items():
            if (
                unit_id == query
                and "future" in unit
                and isinstance(unit["future"], asyncio.Event)
            ):
                if (
                    "_chosen_result_id" in unit
                    and unit["_chosen_result_id"] != chosen_inline_query.id
                ):
                    continue
                unit["inline_message_id"] = chosen_inline_query.msg_id
                unit["future"].set()
                return
        for unit_id, unit in self._units.copy().items():
            for button in self._input_buttons(unit):
                if not (
                    "_switch_query" in button
                    and "input" in button
                    and button["_switch_query"] == query.split()[0]
                    and chosen_inline_query.user_id
                    in [self._me]
                    + self._client.dispatcher.security._owner
                    + unit.get("always_allow", [])
                ):
                    continue
                value = query.split(maxsplit=1)[1] if len(query.split()) > 1 else ""

                class ChosenInlineCall:
                    data = b""
                    chat_id = None
                    message_id = None

                    def __init__(self, update):
                        self.id = update.id
                        self.sender_id = update.user_id
                        self.query = update
                        self.query.msg_id = update.msg_id

                    async def answer(self, *args, **kwargs):
                        return None

                processing_done = asyncio.Event()
                self._input_marker_events.put_nowait(processing_done)
                try:
                    self._allmodules.emit_activity("inline_input")
                    return await button["handler"](
                        InlineCall(
                            ChosenInlineCall(chosen_inline_query), self, unit_id
                        ),
                        value,
                        *button.get("args", []),
                        **button.get("kwargs", {}),
                    )
                except Exception:
                    logger.exception("Exception while running chosen query watcher")
                    return
                finally:
                    processing_done.set()

    async def _query_help(self: "InlineManager", inline_query: InlineQuery):
        rich = self._db.get("Settings", "GLOBAL_RICH", True)
        results = []
        lines = []
        for name, fun in self._allmodules.inline_handlers.items():
            if not await self.check_inline_security(
                func=fun,
                user=inline_query.from_user.id,
            ):
                continue

            try:
                doc = inspect.getdoc(fun)
            except Exception:
                doc = " No docs"

            doc = doc or "No docs"
            title = self.translator.getkey("inline.command").format(name)
            button = {
                "text": self.translator.getkey("inline.run_command"),
                "switch_inline_query_current_chat": f"{name} ",
            }
            safe_title = utils.escape_html(title)
            safe_doc = utils.escape_html(doc)
            if rich:
                controls, _ = self._rich_controls(button)
                article = await inline_query.rich_article(
                    title=title,
                    description=doc,
                    html=f"<b>{safe_title}</b><blockquote>{safe_doc}</blockquote>{controls}",
                    id=utils.rand(20),
                )
            else:
                article = await inline_query.builder.article(
                    title=title,
                    description=doc,
                    text=f"<b>{safe_title}</b>\n<blockquote expandable>{safe_doc}</blockquote>",
                    parse_mode="HTML",
                    link_preview=False,
                    thumb=self._web_document(None),
                    buttons=self.generate_markup(button),
                    id=utils.rand(20),
                )
            results.append(article)
            lines.append(f"<code>@{self.bot_username} {utils.escape_html(name)}</code> - {safe_doc}")

        if results:
            description = self.translator.getkey("inline.inline_cmds").format(len(results))
            text = self.translator.getkey("inline.inline_cmds_msg").format("\n".join(lines))
        else:
            description = self.translator.getkey("inline.no_inline_cmds")
            text = self.translator.getkey("inline.no_inline_cmds_msg")
        summary = {
            "title": self.translator.getkey("inline.show_inline_cmds"),
            "description": description,
            "id": utils.rand(20),
        }
        if rich:
            overview = await inline_query.rich_article(
                **summary, html=text.replace("\n", "<br>")
            )
        else:
            overview = await inline_query.builder.article(
                **summary, text=text, parse_mode="HTML", link_preview=False, thumb=feroku_image_document()
            )
        await inline_query.answer([overview, *results], cache_time=0)
