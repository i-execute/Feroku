# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import datetime
import io
import logging
import zipfile
import orjson

from pathlib import Path

from telethon.tl.types import Message

from .. import system_ui, loader, utils
from .._compat_database import prepare_backup_database

logger = logging.getLogger(__name__)


def _without_inline_bot_token(value):
    if not isinstance(value, dict):
        return value
    result = dict(value)
    inline = result.get("feroku.inline")
    if isinstance(inline, dict):
        inline = dict(inline)
        inline.pop("bot_token", None)
        result["feroku.inline"] = inline
    return result


@loader.tds
class Backup(loader.Module):
    """Create and restore Feroku backups."""

    def __init__(self):
        self.config = loader.ModuleConfig(system_ui.rich_option())

    strings = {
        "name": "Backup",
        "backupall_info": "<b>Feroku backup</b>\n<blockquote>This file contains private data. Keep it secure. To restore it, reply with <code>{prefix}restore</code>.</blockquote>",
        "restoring_backup": "<b>Restoring backup</b>\n<blockquote>Database and modules are being restored.</blockquote>",
        "all_restored": "<b>Backup restored</b>\n<blockquote>Feroku is restarting.</blockquote>",
        "reply_to_file": "<b>Backup file required</b>\n<blockquote>Reply to a JSON or Feroku backup file.</blockquote>",
        "db_restored": "<b>Database restored</b>\n<blockquote>Feroku is restarting.</blockquote>",
        "backupall_sent": "<b>Backup created</b>\n<blockquote><a href=\"{}\">Open backup</a></blockquote>",
        "backup_failed": "<b>Backup failed</b>\n<blockquote>Check the service logs for details</blockquote>",
    }

    async def client_ready(self):
        self._content_channel_id = await utils.wait_for_content_channel(self._db)

    @staticmethod
    def _message_id(message) -> int:
        if isinstance(message, (list, tuple)) and message:
            message = message[0]
        message_id = getattr(message, "message_id", None) or getattr(
            message, "id", None
        )
        if message_id is None and isinstance(message, dict):
            message_id = message.get("message_id") or message.get("id")
        if not isinstance(message_id, int):
            raise RuntimeError("Backup message ID is unavailable")
        return message_id

    def _build_archive(self) -> io.BytesIO:
        unloaded = {name.casefold() for name in loader.get_unloaded_modules(self._db)}
        active = {
            type(module).__name__ for module in self.allmodules.modules
            if not module.__origin__.startswith("<core")
            and type(module).__name__.casefold() not in unloaded
        }
        sources = {}
        for name in sorted(active):
            path = loader.MODULES_PATH / f"{name}.py"
            if path.is_file() and not path.is_symlink():
                source = path.read_bytes()
                if loader.module_class_name(source) == name:
                    sources[name] = source
        origins = {
            name: url for name, url in loader.get_module_origins(self._db).items()
            if name in sources
        }
        database = prepare_backup_database(_without_inline_bot_token(dict(self._db)))
        owner = loader.MODULE_ORIGINS_OWNER
        database[owner] = {**database.get(owner, {}), loader.MODULE_ORIGINS_KEY: origins}
        key_history = database[owner].get("module_data_keys")
        if isinstance(key_history, dict):
            database[owner]["module_data_keys"] = {
                name: keys for name, keys in key_history.items() if name in sources
            }
        for name in loader.get_unloaded_modules(self._db):
            if name not in {type(module).__name__ for module in self.allmodules.modules}:
                database.pop(name, None)
        database_file = io.BytesIO(orjson.dumps(database, option=orjson.OPT_NON_STR_KEYS))
        modules_file = io.BytesIO()
        with zipfile.ZipFile(modules_file, "w", zipfile.ZIP_DEFLATED) as archive:
            for name, source in sources.items():
                archive.writestr(f"{name}.py", source)
            archive.writestr("db_mods.json", orjson.dumps(origins))
        result = io.BytesIO()
        with zipfile.ZipFile(result, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("db.json", database_file.getvalue())
            archive.writestr("mods.zip", modules_file.getvalue())
        result.seek(0)
        result.name = f"Feroku-{datetime.datetime.now():%d-%m-%Y-%H-%M}.backup"
        return result

    async def _restore_modules(self, archive: zipfile.ZipFile):
        names = archive.namelist()
        unloaded = {
            name.lower() for name in loader.get_unloaded_modules(self._db)
        }
        restored_classes = set()
        for name in names:
            if not Path(name).name.endswith(".py"):
                continue
            with archive.open(name, "r") as module:
                source = module.read()
            class_name = loader.module_class_name(source)
            if not class_name:
                logger.warning("restore: skipped %s: module class not found", name)
                continue
            if class_name.lower() in unloaded:
                continue
            loader.save_module_source(source, class_name)
            restored_classes.add(class_name)

        if "db_mods.json" not in names:
            return

        try:
            links = orjson.loads(archive.read("db_mods.json"))
        except orjson.JSONDecodeError:
            logger.warning("restore: invalid db_mods.json")
            return
        if not isinstance(links, dict):
            logger.warning("restore: invalid db_mods.json structure")
            return
        links = loader.normalize_module_origins(links)

        restored_lookup = {name.lower(): name for name in restored_classes}
        restored_origins = {}
        for mod, url in links.items():
            if class_name := restored_lookup.get(mod.lower()):
                restored_origins[class_name] = url
        loader.set_module_origins(self._db, restored_origins)

    async def _send_backup(self, caption: str | None = None):
        caption = caption or self.strings["backupall_info"].format(
            prefix=utils.escape_html(self.get_prefix())
        )
        backup_topic_id = await utils.get_topic_id(self._db, "Backups")
        if not backup_topic_id:
            raise RuntimeError("Backups topic not found in database")
        message = await self.inline.bot.send_document(
            int(f"-100{self._content_channel_id}"),
            self._build_archive(),
            caption=caption,
            message_thread_id=backup_topic_id,
        )
        self.set("last_backup", round(datetime.datetime.now().timestamp()))
        return message, backup_topic_id

    @loader.loop(interval=3600, autostart=True)
    async def handler(self):
        try:
            await self._send_backup()
        except loader.StopLoop:
            raise
        except Exception:
            logger.exception("Backup failed")

    @loader.command(aliases=["backupall", "backupdb", "backupmods"])
    async def backup(self, message: Message):
        """Create and send a Feroku backup."""
        message = await system_ui.answer(self, message, "<b>Creating backup…</b>") or message
        try:
            backup_message, backup_topic_id = await self._send_backup(
                self.strings["backupall_info"].format(
                    prefix=utils.escape_html(self.get_prefix())
                )
            )
        except Exception:
            logger.exception("Backup failed")
            await system_ui.answer(self, message, self.strings["backup_failed"])
            return
        await system_ui.answer(self,
            message,
            self.strings["backupall_sent"].format(
                f"https://t.me/c/{self._content_channel_id}/{backup_topic_id}/"
                f"{self._message_id(backup_message)}"
            ),
        )



    @loader.command(aliases=["restoreall", "restoredb", "restoremods"])
    async def restore(self, message: Message):
        """<reply to backup> - Restore a Feroku backup."""
        if not (reply := await message.get_reply_message()) or not reply.media:
            await system_ui.answer(self, message, self.strings["reply_to_file"])
            return

        file = await reply.download_media(bytes)

        try:
            decoded_text = orjson.loads(file.decode())
        except (UnicodeDecodeError, orjson.JSONDecodeError):
            decoded_text = None

        if decoded_text is not None:
            decoded_text = prepare_backup_database(
                _without_inline_bot_token(decoded_text)
            )

            if not self._db.process_db_autofix(decoded_text):
                raise RuntimeError("Attempted to restore broken database")

            self._db.clear()
            self._db.update(**decoded_text)
            self._db.save()

            await system_ui.answer(self, message, self.strings["db_restored"])
            await self.invoke("restart", peer=message.peer_id)
            return

        status_message = await system_ui.answer(self, message, self.strings["restoring_backup"])
        try:
            zipfile_bytes = io.BytesIO(file)
            with zipfile.ZipFile(zipfile_bytes) as zf:
                with zf.open("db.json") as f:
                    db_data = orjson.loads(f.read().decode())

                db_data = prepare_backup_database(
                    _without_inline_bot_token(db_data)
                )

                if not self._db.process_db_autofix(db_data):
                    raise RuntimeError("Attempted to restore broken database")

                self._db.clear()
                self._db.update(**db_data)
                self._db.save()

                if "mods.zip" in zf.namelist():
                    with zf.open("mods.zip") as modzip_bytes:
                        with zipfile.ZipFile(io.BytesIO(modzip_bytes.read())) as modzip:
                            await self._restore_modules(modzip)
        except Exception:
            logger.exception("Restore failed")
            await system_ui.answer(self, status_message, self.strings["reply_to_file"])
            return

        await system_ui.answer(self, status_message, self.strings["all_restored"])
        await self.invoke("restart", peer=message.peer_id)
