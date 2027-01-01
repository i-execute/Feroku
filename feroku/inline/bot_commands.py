import asyncio
import logging
import secrets
import time
from pathlib import Path

from telethon import events, types
from telethon.errors import RPCError
from telethon.tl.functions.messages import UploadMediaRequest

from .. import bot_setup, utils


VIDEO = Path(__file__).resolve().parents[2] / "Storage" / "ExecuteForge.mp4"
LINKS = (
    ("Source code", "https://github.com/i-execute/Feroku"),
    ("Modules", "https://t.me/ExecuteForge"),
)
PREFIX = "feroku_switch_"


async def send_start(bot, peer):
    client = bot.client
    buttons = [
        types.PageButton(types.TextPlain(label), types.InlineButtonTypeUrl(url))
        for label, url in LINKS
    ]
    row = types.PageBlockButtonRow(buttons, align_center=True)
    try:
        document = bot._welcome_video
        if document is None:
            upload = await client.upload_file(str(VIDEO))
            media = await client(UploadMediaRequest(
                peer=await client.get_input_entity(peer),
                media=types.InputMediaUploadedDocument(
                    upload, "video/mp4", [
                        types.DocumentAttributeVideo(3.75, 1920, 1080, supports_streaming=True, nosound=True),
                        types.DocumentAttributeFilename(VIDEO.name),
                    ],
                ),
            ))
            video = media.document
            document = types.InputDocument(video.id, video.access_hash, video.file_reference)
            bot._welcome_video = document
        block = types.PageBlockVideo(
            document.id, types.PageCaption(types.TextEmpty(), types.TextEmpty()), autoplay=True, loop=True
        )
        return await bot.send_rich_message(
            peer, rich_message=types.InputRichMessage([block, row], documents=[document])
        )
    except (OSError, RPCError, ValueError, AttributeError) as error:
        bot._welcome_video = None
        logging.warning("Welcome video unavailable: %s", type(error).__name__)
        return await bot.send_rich_message(
            peer, rich_message=types.InputRichMessage([types.PageBlockHeader(types.TextPlain("Feroku")), row])
        )


async def open_switch(manager):
    key = PREFIX + secrets.token_hex(10)
    manager._token_switch = (key, time.monotonic() + 300)
    button = utils.button("Enter new token", query=key + " ", current_chat=True, style="primary")
    await manager.bot.send_rich_message(
        manager._me,
        html=(
            "<h2>Switch inline bot</h2>"
            "<blockquote>Paste the new BotFather token after the space and select Apply. "
            "Telegram receives inline queries. For local entry, run feroku in your terminal.</blockquote>"
            f'<tg-button-row align="center">{button}</tg-button-row>'
        ),
    )


def active(manager, user_id, key):
    pending = getattr(manager, "_token_switch", None)
    return bool(
        user_id == manager._me and pending and key == pending[0] and time.monotonic() < pending[1]
    )


async def switch_input(manager, query):
    key, _, token = query.query.partition(" ")
    peer = getattr(query.inline_query.query, "peer_type", None)
    if active(manager, query.sender_id, key) and isinstance(peer, types.InlineQueryPeerTypeSameBotPM):
        results = []
        if bot_setup.valid_shape(token.strip()):
            results.append(await query.rich_article(
                title="Apply new bot token",
                description="Validate the token and restart Feroku",
                html="<b>Checking the new inline bot...</b>",
                id=key,
            ))
        await query.answer(results, cache_time=0, is_personal=True)
    raise events.StopPropagation


async def apply_switch(manager, chosen):
    from .. import main

    key, _, token = chosen.query.partition(" ")
    if chosen.id != key or not active(manager, chosen.user_id, key):
        raise events.StopPropagation
    manager._token_switch = None
    token = token.strip()
    result = await bot_setup.check_token(token)
    if result != "ok":
        await manager.bot.send_rich_message(
            manager._me, html="<b>Could not configure this bot.</b> Current token kept. Try /switch again."
        )
        raise events.StopPropagation
    try:
        bot_setup.save_token(main.CONFIG_PATH, token)
    except (OSError, ValueError):
        await manager.bot.send_rich_message(manager._me, html="<b>Could not save the new bot token.</b>")
        raise events.StopPropagation
    try:
        await manager.bot.send_rich_message(
            manager._me, html="<b>Restarting Feroku.</b> Send /start to your new bot."
        )
    finally:
        asyncio.create_task(main.feroku.restart_runtime())
    raise events.StopPropagation
