# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import datetime
import io
import logging
import zipfile
import orjson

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
        "restoring_backup": "<b>Restoring backup</b>\n<blockquote>Applying your selection.</blockquote>",
        "all_restored": "<b>Backup restored</b>\n<blockquote>Feroku is restarting.</blockquote>",
        "reply_to_file": "<b>Backup file required</b>\n<blockquote>Reply to a JSON or Feroku backup file.</blockquote>",
        "invalid_backup": "<b>Cannot read backup</b>\n<blockquote>Reply to a database JSON or a Feroku archive. Nothing was changed.</blockquote>",
        "restore_failed": "<b>Restore failed</b>\n<blockquote>Check the service logs before retrying.</blockquote>",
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
        database[owner].pop("module_data_keys", None)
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

    @staticmethod
    def _read_sources(archive):
        sources = {}
        with zipfile.ZipFile(io.BytesIO(archive.read("mods.zip"))) as modules:
            for item in modules.infolist():
                if not item.filename.endswith(".py"):
                    continue
                source = modules.read(item)
                name = loader.module_class_name(source)
                if not name or name.startswith("_") or name in sources:
                    raise ValueError("Invalid or duplicate module")
                sources[name] = source
        return sources

    def _read_backup(self, data):
        sources = {}
        if zipfile.is_zipfile(io.BytesIO(data)):
            with zipfile.ZipFile(io.BytesIO(data)) as archive:
                raw = orjson.loads(archive.read("db.json"))
                if "mods.zip" in archive.namelist():
                    try:
                        sources = self._read_sources(archive)
                    except (ValueError, zipfile.BadZipFile, RuntimeError, OSError):
                        logger.warning("Cannot restore archived modules", exc_info=True)
                        sources = None
        else:
            raw = orjson.loads(data)
        if not isinstance(raw, dict) or not raw or not all(isinstance(v, dict) for v in raw.values()):
            raise ValueError("Invalid database")
        database = prepare_backup_database(raw)
        if not database or not self._db.process_db_autofix(database):
            raise ValueError("Invalid database")
        installer = database.get(loader.MODULE_ORIGINS_OWNER, {})
        unloaded = installer.get(loader.UNLOADED_MODULES_KEY, [])
        if sources and isinstance(unloaded, list):
            skip = {item.casefold() for item in unloaded if isinstance(item, str)}
            sources = {k: v for k, v in sources.items() if k.casefold() not in skip}
        return database, sources

    def _apply_restore(self, database, sources):
        previous = dict(self._db)
        owner = loader.MODULE_ORIGINS_OWNER
        installer = database.setdefault(owner, {})
        local = previous.get(owner, {})
        for key in (loader.MODULE_ORIGINS_KEY, loader.UNLOADED_MODULES_KEY, "module_data_keys"):
            installer.pop(key, None)
            if key in local:
                installer[key] = local[key]
        if sources:
            names = {name.casefold() for name in sources}
            installer[loader.UNLOADED_MODULES_KEY] = sorted(
                name for name in loader.get_unloaded_modules(self._db)
                if name.casefold() not in names
            )
            installer[loader.MODULE_ORIGINS_KEY] = {
                name: url for name, url in loader.get_module_origins(self._db).items()
                if name.casefold() not in names
            }
        saved = {}
        try:
            for name, source in sources.items():
                target = loader.MODULES_PATH / f"{name}.py"
                for path in {target, *loader._module_source_files(name)}:
                    if path.is_symlink():
                        raise ValueError("Cannot replace linked module")
                    if path not in saved:
                        saved[path] = path.read_bytes() if path.exists() else None
                loader.save_module_source(source, name)
            self._db.clear()
            self._db.update(database)
            if not self._db.save():
                raise OSError("Database save failed")
        except Exception:
            self._db.clear()
            dict.update(self._db, previous)
            for path, content in saved.items():
                if content is None:
                    path.unlink(missing_ok=True)
                else:
                    path.write_bytes(content)
            raise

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
        """Reply to a JSON database or a backup to preview and restore it."""
        reply = await message.get_reply_message()
        if not reply or not reply.media:
            await system_ui.answer(self, message, self.strings["reply_to_file"])
            return
        try:
            database, sources = self._read_backup(await reply.download_media(bytes))
        except Exception:
            logger.warning("Cannot read backup", exc_info=True)
            await system_ui.answer(self, message, self.strings["invalid_backup"])
            return

        summary = f"Saved modules · {len(sources)}" if sources is not None else "Module archive unreadable"
        preview = (
            "<b>Your Feroku backup</b>\n"
            f"<blockquote>Database · {len(database)} sections\n"
            f"{summary}</blockquote>\n"
            "Restoring replaces the current database and restarts Feroku."
        )
        if sources:
            preview += "\nInstall saved modules too? Matching files will be replaced. Only install code you trust."
        else:
            preview += "\nYour installed modules will stay unchanged."

        pending = True

        async def confirm(call, install=False):
            nonlocal pending
            if not pending:
                return
            pending = False
            if install is None:
                await call.delete()
                return
            await system_ui.edit(self, call, self.strings["restoring_backup"], reply_markup=[])
            try:
                self._apply_restore(database, sources if install else {})
            except Exception:
                logger.exception("Restore failed")
                await system_ui.edit(self, call, self.strings["restore_failed"], reply_markup=[])
                return
            try:
                key = "all_restored" if install else "db_restored"
                await system_ui.edit(self, call, self.strings[key], reply_markup=[])
            finally:
                await self.invoke("restart", peer=message.peer_id)

        rows = [[{"text": "Restore database only", "callback": confirm, "style": "primary"}]]
        if sources:
            rows.append([{"text": "Restore database + modules", "callback": confirm, "args": (True,)}])
        rows.append([{"text": "Cancel", "callback": confirm, "args": (None,), "style": "danger"}])
        if not await system_ui.form(self, preview, message, reply_markup=rows, force_me=True, ttl=600):
            await system_ui.answer(self, message, "<b>Could not open restore preview.</b> Nothing was changed.")
