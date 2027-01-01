import asyncio
import json
import logging
import os
import re
import tempfile
from pathlib import Path

import aiohttp


COMMANDS = [
    {"command": "start", "description": "Open Feroku"},
    {"command": "switch", "description": "Change the inline bot (account owner only)"},
]
SETTINGS = {"supports_inline_queries": True, "inline_feedback_share_denominator": 1}


def valid_shape(token):
    return isinstance(token, str) and bool(re.fullmatch(r"[0-9]{1,20}:[A-Za-z0-9_-]{20,128}", token))


async def check_token(token, *, configure=True):
    if not valid_shape(token):
        return "invalid"
    base = f"https://api.telegram.org/bot{token}/"
    status = None
    method = "getMe"

    async def request(name, payload=None):
        nonlocal method, status
        method = name
        status = None
        call = session.get(base + name) if payload is None else session.post(base + name, json=payload)
        async with call as response:
            status = response.status
            data = await response.json(content_type=None)
        if not isinstance(data, dict) or not data.get("ok"):
            code = data.get("error_code") if isinstance(data, dict) else None
            logging.warning("Bot API %s rejected: HTTP %s, API code %s", name, status, code)
            return "invalid" if code in (401, 404) else "network", None
        return "ok", data.get("result")

    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=20)) as session:
            result, bot = await request("getMe")
            if result != "ok":
                return result
            if not isinstance(bot, dict) or not bot.get("is_bot"):
                return "invalid"
            if configure or not bot.get("supports_inline_queries"):
                result, enabled = await request("setMySettings", SETTINGS)
                if result != "ok" or enabled is not True:
                    return "settings"
                result, bot = await request("getMe")
                if result != "ok":
                    return result
                if not isinstance(bot, dict) or not bot.get("supports_inline_queries"):
                    return "inline"
                result, registered = await request("setMyCommands", {"commands": COMMANDS})
                if result != "ok" or registered is not True:
                    return "commands"
            return "ok"
    except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as error:
        errno = getattr(getattr(error, "os_error", None), "errno", None)
        reason = None
        if isinstance(errno, int) and errno > 0:
            try:
                reason = os.strerror(errno)
            except ValueError:
                pass
        logging.error(
            "Bot token validation failed: method=%s type=%s errno=%s reason=%s HTTP=%s",
            method, type(error).__name__, errno, reason, status,
        )
        return "network"


def save_token(path, token):
    config = json.loads(path.read_text()) if path.exists() else {}
    config.update(bot_token=token, configured_bot_id=token.partition(":")[0])
    stream = tempfile.NamedTemporaryFile(mode="w", dir=path.parent, delete=False)
    tmp = Path(stream.name)
    try:
        with stream:
            json.dump(config, stream, indent=4)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
