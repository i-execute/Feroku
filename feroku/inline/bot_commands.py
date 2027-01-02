import asyncio
import io
import logging
import secrets
import time

from telethon import events, types
from telethon.errors import FloodWaitError, RPCError
from telethon.tl.functions.messages import UploadMediaRequest

from .. import bot_setup, utils
from .welcome_card import INSTALLER, VIDEO, installer_snapshot, welcome_message


PREFIX = "feroku_switch_"


async def sync_commands(client):
    from telethon.tl.functions.bots import GetBotCommandsRequest, SetBotCommandsRequest

    scope = types.BotCommandScopeUsers()
    expected = [types.BotCommand(**item) for item in bot_setup.COMMANDS]
    try:
        current = await asyncio.wait_for(client(GetBotCommandsRequest(scope, "")), 5)
        if current != expected:
            request = SetBotCommandsRequest(scope, "", expected)
            if not await asyncio.wait_for(client(request), 5):
                logging.warning("Telegram declined the private command menu")
    except (RPCError, OSError, asyncio.TimeoutError) as error:
        logging.warning("Command menu sync failed: %s", type(error).__name__)


async def _welcome_document(client, peer, upload, mime_type, attributes, force_file=None):
    media = await client(UploadMediaRequest(
        peer=await client.get_input_entity(peer),
        media=types.InputMediaUploadedDocument(upload, mime_type, attributes, force_file=force_file),
    ))
    document = media.document
    return types.InputDocument(document.id, document.access_hash, document.file_reference)


async def welcome_video(client, peer):
    upload = await client.upload_file(str(VIDEO))
    return await _welcome_document(client, peer, upload, "video/mp4", [
        types.DocumentAttributeVideo(3.75, 1920, 1080, supports_streaming=True, nosound=True),
        types.DocumentAttributeFilename(VIDEO.name),
    ])


async def send_start(bot, peer):
    client = bot.client
    video = bot._welcome_video
    installer = None
    digest = None
    revision = None
    try:
        if video is None:
            video = await welcome_video(client, peer)
            bot._welcome_video = video
    except FloodWaitError:
        raise
    except (OSError, RPCError, ValueError, AttributeError) as error:
        bot._welcome_video = None
        video = None
        logging.warning("Welcome video unavailable: %s", type(error).__name__)
    try:
        data, digest, revision = await asyncio.to_thread(installer_snapshot, INSTALLER)
        cached = bot._welcome_installer
        if cached is not None and cached[0] == digest:
            installer = cached[1]
        else:
            source = io.BytesIO(data)
            source.name = INSTALLER.name
            upload = await client.upload_file(source)
            installer = await _welcome_document(client, peer, upload, "application/octet-stream", [
                types.DocumentAttributeFilename(INSTALLER.name),
            ], force_file=True)
            bot._welcome_installer = (digest, installer)
    except FloodWaitError:
        raise
    except (OSError, RPCError, ValueError, AttributeError) as error:
        bot._welcome_installer = None
        installer = None
        logging.warning("Welcome installer unavailable: %s", type(error).__name__)
    try:
        return await bot.send_rich_message(
            peer, rich_message=welcome_message(video, installer, digest, revision)
        )
    except FloodWaitError:
        raise
    except (RPCError, ValueError, AttributeError) as error:
        bot._welcome_video = None
        bot._welcome_installer = None
        logging.warning("Welcome media or formatting unavailable: %s", type(error).__name__)
        return await bot.send_rich_message(
            peer, rich_message=welcome_message(digest=digest, revision=revision, custom=False)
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
