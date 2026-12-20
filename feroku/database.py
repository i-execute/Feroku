# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import atexit
import collections
import copy
import json
import logging
import os
import re
import time

import typing
import weakref
from pathlib import Path

from telethon import utils as tl_utils
from telethon.tl.functions.messages import GetForumTopicsByIDRequest
from telethon.tl.types import ForumTopicDeleted, Message, PeerChannel, User

from . import utils
from ._compat_database import (
    migrate_database_items,
    normalize_database_value,
    resolve_database_location,
)
from .pointers import (
    BaseSerializingMiddlewareDict,
    BaseSerializingMiddlewareList,
    NamedTupleMiddlewareDict,
    NamedTupleMiddlewareList,
    PointerDict,
    PointerList,
)
from .tl_cache import CustomTelegramClient
from .types import JSONSerializable

__all__ = [
    "Database",
    "NoAssetsChannel",
    "NoContentChannel",
    "flush_all",
    "PointerList",
    "PointerDict",
    "NamedTupleMiddlewareDict",
    "NamedTupleMiddlewareList",
    "BaseSerializingMiddlewareDict",
    "BaseSerializingMiddlewareList",
]

logger = logging.getLogger(__name__)
BASE_PATH = (
    Path("/data")
    if "DOCKER" in os.environ
    else Path(os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
)

_INSTANCES = weakref.WeakValueDictionary()


def flush_all():
    """Synchronously write pending changes of every live database."""
    for db in list(_INSTANCES.values()):
        try:
            db.flush()
        except Exception:
            logger.exception("Failed to flush database")


atexit.register(flush_all)


class NoAssetsChannel(Exception):
    pass


class NoContentChannel(Exception):
    pass


class Database(dict):
    def __init__(self, client: CustomTelegramClient):
        super().__init__()
        self._client: CustomTelegramClient = client
        _INSTANCES[id(self)] = self
        self._next_revision_call: int = 0
        self._revisions: list[dict] = []
        self._me: User = None

    def __repr__(self):
        return object.__repr__(self)

    async def redis_init(self) -> bool:
        """Redis is not used by Feroku's local database backend."""
        return False

    async def remote_force_save(self) -> bool:
        """Persist immediately using the active Feroku database backend."""
        return self.flush()

    async def init(self):
        self._db_file = BASE_PATH / f"config-{self._client.tg_id}.json"
        self.read()

    async def ensure_content_channel(self):
        content_channel = None
        existing_channel_id = self.get("feroku.forums", "channel_id", None)

        if existing_channel_id:
            stored_channel_id = int(existing_channel_id)
            channel_id = (
                tl_utils.resolve_id(stored_channel_id)[0]
                if stored_channel_id < 0
                else stored_channel_id
            )
            try:
                content_channel = await self._client.get_entity(
                    PeerChannel(channel_id)
                )
            except Exception:
                async for dialog in self._client.iter_dialogs():
                    if getattr(dialog.entity, "id", None) == channel_id:
                        content_channel = dialog.entity
                        break
            if content_channel:
                logger.debug(
                    "Found configured content channel with ID %s",
                    channel_id,
                )
                if stored_channel_id != channel_id:
                    self.set("feroku.forums", "channel_id", channel_id)
            else:
                logger.warning(
                    "Configured content channel %s is inaccessible and will be recreated",
                    channel_id,
                )
                self.set("feroku.forums", "forums_cache", {"feroku-userbot": {}})

        if not content_channel:
            content_channel, _ = await utils.asset_channel(
                client=self._client,
                title="feroku-userbot",
                description=" Content related to Feroku will be here",
                silent=True,
                invite_bot=True,
                avatar=utils.get_asset_path("Feroku.PNG"),
                forum=True,
                hide_general=True,
                _folder="feroku",
                force_new=True,
            )
            self.set("feroku.forums", "channel_id", int(content_channel.id))

        topics = (
            (
                "Logs",
                " Inline logs and error reports will be stored here",
                5384573453586179042,
            ),
            (
                "Backups",
                " Your Feroku backups will be stored here",
                5386539973082129681,
            ),
        )
        cached = self.get("feroku.forums", "forums_cache", {}).get("feroku-userbot", {})
        ids = [cached.get(name) for name, _, _ in topics]
        if all(isinstance(value, int) and value > 0 for value in ids):
            result = await self._client(GetForumTopicsByIDRequest(peer=content_channel, topics=ids))
            found = {topic.id: topic for topic in result.topics if not isinstance(topic, ForumTopicDeleted)}
            if all(value in found for value in ids):
                if all(
                    member.id != self._client.loader.inline.bot_id
                    for member in await self._client.get_participants(content_channel, limit=20)
                ):
                    await utils.invite_inline_bot(self._client, content_channel)
                return content_channel
        for title, description, icon_emoji_id in topics:
            await utils.asset_forum_topic(
                self._client,
                self,
                content_channel,
                title,
                description,
                icon_emoji_id,
                invite_bot=title == "Logs",
            )

        return content_channel

    def read(self):
        try:
            db = self._db_file.read_text()
            if re.search(r'"(legacy\.)(\S+\":)', db):
                logging.warning("Converting db after update")
                db = re.sub(r"(legacy\.)(\S+\":)", lambda m: "feroku." + m.group(2), db)
            self._update_from_read(migrate_database_items(json.loads(db)))
        except json.decoder.JSONDecodeError:
            logger.warning("Database read failed! Backing up corrupted file...")
            try:
                import os, time

                os.replace(
                    self._db_file,
                    self._db_file.with_suffix(f".corrupt.{int(time.time())}"),
                )
            except OSError:
                pass
        except FileNotFoundError:
            logger.debug("Database file not found, creating new one...")

    def _update_from_read(self, items: dict) -> None:
        super().update(items)

    def process_db_autofix(self, db: dict) -> bool:
        if not utils.is_serializable(db):
            return False

        for key, value in db.copy().items():
            if not isinstance(key, (str, int)):
                logger.warning(
                    "DbAutoFix: Dropped key %s, because it is not string or int",
                    key,
                )
                continue

            if not isinstance(value, dict):

                del db[key]
                logger.warning(
                    "DbAutoFix: Dropped key %s, because it is non-dict, but %s",
                    key,
                    type(value),
                )
                continue

            for subkey in value:
                if not isinstance(subkey, (str, int)):
                    del db[key][subkey]
                    logger.warning(
                        (
                            "DbAutoFix: Dropped subkey %s of db key %s, because it is"
                            " not string or int"
                        ),
                        subkey,
                        key,
                    )
                    continue

        return True

    def save(self) -> bool:
        if not self.process_db_autofix(self):
            try:
                rev = self._revisions.pop()
                while not self.process_db_autofix(rev):
                    rev = self._revisions.pop()
            except IndexError:
                raise RuntimeError(
                    "Can't find revision to restore broken database from "
                    "database is most likely broken and will lead to problems, "
                    "so its save is forbidden."
                )

            self.clear()
            self.update(**rev)

            raise RuntimeError(
                "Rewriting database to the last revision because new one destructed it"
            )

        if self._next_revision_call < time.time():
            self._revisions += [dict(self)]
            self._next_revision_call = time.time() + 3

        while len(self._revisions) > 15:
            self._revisions.pop()

        try:
            tmp = self._db_file.with_suffix(self._db_file.suffix + ".tmp")
            tmp.write_text(json.dumps(self, indent=4))
            import os

            os.replace(tmp, self._db_file)
        except Exception:
            logger.exception("Database save failed!")
            return False

        return True

    def flush(self) -> bool:
        """Write pending changes immediately."""
        if not hasattr(self, "_db_file"):
            return True
        return self.save()

    async def store_asset(self, message: Message) -> int:
        """Store a module asset in the private Feroku Assets topic."""
        try:
            topic_id = self.get("feroku.forums", "forums_cache", {})[
                "feroku-userbot"
            ]["Assets"]
        except (KeyError, TypeError):
            raise NoAssetsChannel("Assets topic is not available") from None
        channel_id = self.get("feroku.forums", "channel_id", None)
        if not channel_id:
            raise NoContentChannel("Content channel is not available")

        if isinstance(message, Message):
            stored = await self._client.send_message(
                channel_id,
                message,
                reply_to=topic_id,
            )
        else:
            stored = await self._client.send_file(
                channel_id,
                message,
                force_document=True,
                reply_to=topic_id,
            )
        return stored.id

    async def fetch_asset(self, asset_id: int) -> Message | None:
        """Fetch a previously stored module asset."""
        channel_id = self.get("feroku.forums", "channel_id", None)
        if not channel_id:
            raise NoContentChannel("Content channel is not available")
        try:
            topic_id = self.get("feroku.forums", "forums_cache", {})[
                "feroku-userbot"
            ]["Assets"]
        except (KeyError, TypeError):
            raise NoAssetsChannel("Assets topic is not available") from None
        assets = await self._client.get_messages(
            channel_id,
            reply_to=topic_id,
            ids=[asset_id],
        )
        return assets[0] if assets else None

    def get(
        self,
        owner: str,
        key: str,
        default: JSONSerializable | None = None,
    ) -> JSONSerializable:
        return copy.deepcopy(self._get_raw(owner, key, default))

    def _get_raw(
        self,
        owner: str,
        key: str,
        default: JSONSerializable | None = None,
    ) -> JSONSerializable:
        owner, key = resolve_database_location(owner, key)
        try:
            value = self[owner][key]
        except KeyError:
            return default
        if key == "__config__":
            _, _, value = normalize_database_value(owner, key, value)
        return value

    def set(self, owner: str, key: str, value: JSONSerializable) -> bool:
        if not utils.is_serializable(owner):
            raise RuntimeError(
                "Attempted to write object to "
                f"{owner=} ({type(owner)=}) of database. It is not "
                "JSON-serializable key which will cause errors"
            )

        if not utils.is_serializable(key):
            raise RuntimeError(
                "Attempted to write object to "
                f"{key=} ({type(key)=}) of database. It is not "
                "JSON-serializable key which will cause errors"
            )

        if not utils.is_serializable(value):
            raise RuntimeError(
                "Attempted to write object of "
                f"{key=} ({type(value)=}) to database. It is not "
                "JSON-serializable value which will cause errors"
            )

        owner, key, value = normalize_database_value(owner, key, value)
        super().setdefault(owner, {})[key] = value
        return self.save()

    def __setitem__(self, owner: str, value: JSONSerializable) -> None:
        if not utils.is_serializable(owner):
            raise RuntimeError(
                "Attempted to write object to "
                f"{owner=} ({type(owner)=}) of database. It is not "
                "JSON-serializable key which will cause errors"
            )

        if not utils.is_serializable(value):
            raise RuntimeError(
                "Attempted to write object of "
                f"{owner=} ({type(value)=}) to database. It is not "
                "JSON-serializable value which will cause errors"
            )

        migrated = migrate_database_items({owner: value})
        for migrated_owner, migrated_value in migrated.items():
            super().__setitem__(migrated_owner, migrated_value)

    def update(self, *args, **kwargs) -> None:
        items = migrate_database_items(dict(*args, **kwargs))
        return super().update(items)

    def pointer(
        self,
        owner: str,
        key: str,
        default: JSONSerializable | None = None,
        item_type: typing.Any | None = None,
    ) -> JSONSerializable | PointerList | PointerDict:
        owner, key = resolve_database_location(owner, key)
        value = self._get_raw(owner, key, default)
        mapping = {
            list: PointerList,
            dict: PointerDict,
            collections.abc.Hashable: lambda v: v,
        }

        pointer_constructor = next(
            (pointer for type_, pointer in mapping.items() if isinstance(value, type_)),
            None,
        )

        if (current_value := self._get_raw(owner, key, None)) and type(
            current_value
        ) is not type(default):
            raise ValueError(
                f"Can't switch the type of pointer in database (current: {type(current_value)}, requested: {type(default)})"
            )

        if pointer_constructor is None:
            raise ValueError(
                f"Pointer for type {type(value).__name__} is not implemented"
            )

        if item_type is not None:
            if isinstance(value, list):
                for item in self._get_raw(owner, key, default):
                    if not isinstance(item, dict):
                        raise ValueError(
                            "Item type can only be specified for dedicated keys and"
                            " can't be mixed with other ones"
                        )

                return NamedTupleMiddlewareList(
                    pointer_constructor(self, owner, key, default),
                    item_type,
                )
            if isinstance(value, dict):
                for item in self._get_raw(owner, key, default).values():
                    if not isinstance(item, dict):
                        raise ValueError(
                            "Item type can only be specified for dedicated keys and"
                            " can't be mixed with other ones"
                        )

                return NamedTupleMiddlewareDict(
                    pointer_constructor(self, owner, key, default),
                    item_type,
                )

        return pointer_constructor(self, owner, key, default)
