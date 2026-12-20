# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import ast
import asyncio
import builtins
import contextlib
import contextvars
import hashlib
import importlib
import importlib.machinery
import importlib.util
import inspect
import logging
import os
import re
import sys
import typing
from functools import wraps
from pathlib import Path
from types import FunctionType
from uuid import uuid4

from telethon.tl.tlobject import TLObject

from ._compat import (
    _install as install_compat,
    install_client_compat,
    install_project_compat,
    redirect_import,
)
from ._compat_database import normalize_module_origins

install_compat()

from . import security, utils, validators
from .database import Database
from .inline.core import BotUpdateType, InlineManager
from .types import (
    Command,
    ConfigCategory,
    ConfigValue,
    CoreOverwriteError,
    CoreUnloadError,
    InlineMessage,
    JSONSerializable,
    Library,
    LibraryConfig,
    LoadError,
    Module,
    ModuleConfig,
    SelfSuspend,
    SelfUnload,
    StopLoop,
    StringLoader,
    Strings,
    get_callback_handlers,
    get_commands,
    get_inline_handlers,
)

sys.modules.setdefault("hikka", sys.modules[__package__])
sys.modules.setdefault("hikka.loader", sys.modules[__name__])
sys.modules.setdefault("hikka.utils", utils)
sys.modules.setdefault("hikka.validators", validators)

if typing.TYPE_CHECKING:
    from .tl_cache import CustomTelegramClient

__all__ = [
    "Modules",
    "InfiniteLoop",
    "Command",
    "CoreOverwriteError",
    "CoreUnloadError",
    "InlineMessage",
    "JSONSerializable",
    "Library",
    "LibraryConfig",
    "LoadError",
    "Module",
    "SelfSuspend",
    "SelfUnload",
    "StopLoop",
    "StringLoader",
    "get_commands",
    "get_inline_handlers",
    "get_callback_handlers",
    "validators",
    "Database",
    "InlineManager",
    "Strings",
    "ConfigCategory",
    "ConfigValue",
    "ModuleConfig",
    "owner",
    "group_owner",
    "group_admin_add_admins",
    "group_admin_change_info",
    "group_admin_ban_users",
    "group_admin_delete_messages",
    "group_admin_pin_messages",
    "group_admin_invite_users",
    "group_admin",
    "group_member",
    "pm",
    "unrestricted",
    "inline_everyone",
    "loop",
    "need_update",
    "guest_command",
    "translatable_docstring",
    "get_module_hash",
    "set_data_root",
    "VALID_PIP_PACKAGES",
    "VALID_APT_PACKAGES",
    "LOADED_MODULES_DIR",
    "LOADED_MODULES_PATH",
    "USER_INSTALL",
    "IMPORT_PIP_ALIASES",
    "drop_unsupported",
    "pip_install",
    "unsupported_import",
]

logger = logging.getLogger(__name__)
MAIN_DB_OWNER = f"{__package__}.main"

VALID_PIP_PACKAGES = re.compile(
    r"^\s*# ?requires:(?: ?)((?:{item} )*(?:{item}))\s*$".format(
        item=r"[-[\]_.~:/?#@!$&'()*+,;%<=>a-zA-Z0-9]+"
    ),
    re.MULTILINE,
)
VALID_APT_PACKAGES = re.compile(
    r"^\s*# ?packages:(?: ?)((?:{item} )*(?:{item}))\s*$".format(
        item=r"[-[\]_.~:/?#@!$&'()*+,;%<=>a-zA-Z0-9]+"
    ),
    re.MULTILINE,
)
USER_INSTALL = False
IMPORT_PIP_ALIASES = {}
UNSUPPORTED_PACKAGES = {
    "aiogram": "aiogram is not supported; use self.inline",
}
PIP_TIMEOUT = 5 * 60


def unsupported_import(error: ImportError) -> str | None:
    name = (getattr(error, "name", None) or "").lower()
    return UNSUPPORTED_PACKAGES.get(name.split(".", maxsplit=1)[0])


def drop_unsupported(requirements: typing.Iterable[str]) -> list[str]:
    result = []
    for requirement in requirements:
        name = re.split(r"[\[<>=!~;@\s]", requirement.strip(), maxsplit=1)[0]
        if reason := UNSUPPORTED_PACKAGES.get(name.lower()):
            logger.warning("Not installing %s: %s", requirement, reason)
            continue
        result.append(requirement)
    return result


async def pip_install(requirements: list[str]) -> bool:
    requirements = drop_unsupported(requirements)
    if not requirements:
        return False
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-m",
        "pip",
        "install",
        "--upgrade",
        "--disable-pip-version-check",
        "--no-warn-script-location",
        *requirements,
    )
    try:
        return await asyncio.wait_for(process.wait(), PIP_TIMEOUT) == 0
    except asyncio.TimeoutError:
        process.kill()
        await process.wait()
        logger.error("Installing %s timed out", ", ".join(requirements))
        return False


owner = security.owner

sudo = security.sudo
support = security.support

group_owner = security.group_owner
group_admin_add_admins = security.group_admin_add_admins
group_admin_change_info = security.group_admin_change_info
group_admin_ban_users = security.group_admin_ban_users
group_admin_delete_messages = security.group_admin_delete_messages
group_admin_pin_messages = security.group_admin_pin_messages
group_admin_invite_users = security.group_admin_invite_users
group_admin = security.group_admin
group_member = security.group_member
pm = security.pm
unrestricted = security.unrestricted
inline_everyone = security.inline_everyone

async def stop_placeholder() -> bool:
    return True

class Placeholder:
    pass
native_import = builtins.__import__
_IMPORT_DEPTH = contextvars.ContextVar("_IMPORT_DEPTH", default=0)
_MAX_IMPORT_DEPTH = 80

def patched_import(name: str, *args, **kwargs):
    depth = _IMPORT_DEPTH.get()
    if depth > _MAX_IMPORT_DEPTH:
        return native_import(name, *args, **kwargs)
    token = _IMPORT_DEPTH.set(depth + 1)
    try:
        return native_import(redirect_import(name), *args, **kwargs)
    finally:
        _IMPORT_DEPTH.reset(token)

builtins.__import__ = patched_import
install_project_compat()

class InfiniteLoop:
    _task = None
    status = False
    module_instance = None

    def __init__(
        self,
        func: FunctionType,
        interval: int,
        autostart: bool,
        wait_before: bool,
        stop_clause: str | None,
    ):
        self.func = func
        self.interval = interval
        self._wait_before = wait_before
        self._stop_clause = stop_clause
        self.autostart = autostart
        self._wait_for_stop = asyncio.Event()

    def _stop(self, *args, **kwargs):
        self._wait_for_stop.set()

    def stop(self, *args, **kwargs):
        if self._task:
            logger.debug("Stopped loop for method %s", self.func)
            self._wait_for_stop = asyncio.Event()
            self.status = False
            self._task.add_done_callback(self._stop)
            self._task.cancel()
            self._task = None
            return asyncio.ensure_future(self._wait_for_stop.wait())

        logger.debug("Loop is not running")
        return asyncio.ensure_future(stop_placeholder())

    def start(self, *args, **kwargs):
        if not self._task:
            logger.debug("Started loop for method %s", self.func)
            self._task = asyncio.ensure_future(self.actual_loop(*args, **kwargs))
        else:
            logger.debug("Attempted to start already running loop")

    async def actual_loop(self, *args, **kwargs):

        while not self.module_instance:
            await asyncio.sleep(0.01)

        if isinstance(self._stop_clause, str) and self._stop_clause:
            self.module_instance.set(self._stop_clause, True)

        self.status = True

        while self.status:
            if self._wait_before:
                await asyncio.sleep(self.interval)

            if (
                isinstance(self._stop_clause, str)
                and self._stop_clause
                and not self.module_instance.get(self._stop_clause, False)
            ):
                break

            try:
                await self.func(self.module_instance, *args, **kwargs)
            except StopLoop:
                break
            except Exception:
                logger.exception("Error running loop!")

            if not self._wait_before:
                await asyncio.sleep(self.interval)

        self._wait_for_stop.set()

        self.status = False
        self._task = None

    def __del__(self):


        if self._task is None:
            return

        with contextlib.suppress(Exception):
            self.stop()

def loop(
    interval: int = 5,
    autostart: bool | None = False,
    wait_before: bool | None = False,
    stop_clause: str | None = None,
) -> FunctionType:
    def wrapped(func):
        return InfiniteLoop(func, interval, autostart, wait_before, stop_clause)

    return wrapped

MODULES_NAME = "Modules"
MODULE_ORIGINS_OWNER = "Installer"
MODULE_ORIGINS_KEY = "loaded_modules"
UNLOADED_MODULES_KEY = "unloaded_modules"


def get_module_origins(db: Database) -> dict[str, str]:
    return normalize_module_origins(
        db.get(MODULE_ORIGINS_OWNER, MODULE_ORIGINS_KEY, {})
    )


def set_module_origins(db: Database, origins) -> dict[str, str]:
    origins = normalize_module_origins(origins)
    db.set(MODULE_ORIGINS_OWNER, MODULE_ORIGINS_KEY, origins)
    return origins


def set_module_origin(
    db: Database,
    class_name: str,
    origin: str | None,
) -> dict[str, str]:
    origins = get_module_origins(db)
    updated = dict(origins)
    candidate = normalize_module_origins({class_name: origin})
    if candidate:
        url = candidate[class_name]
        updated = {
            name: stored_url
            for name, stored_url in updated.items()
            if name.lower() != class_name.lower() and stored_url != url
        }
        updated.update(candidate)
    else:
        updated = {
            name: stored_url
            for name, stored_url in updated.items()
            if name.lower() != class_name.lower()
        }
    if updated != origins:
        set_module_origins(db, updated)
    return updated


def remove_module_origins(
    db: Database,
    class_names,
    origin_urls=(),
) -> dict[str, str]:
    origins = get_module_origins(db)
    names = {
        class_name.lower()
        for class_name in class_names
        if isinstance(class_name, str)
    }
    urls = {url for url in origin_urls if isinstance(url, str)}
    updated = {
        class_name: url
        for class_name, url in origins.items()
        if class_name.lower() not in names and url not in urls
    }
    if updated != origins:
        set_module_origins(db, updated)
    return updated


def get_unloaded_modules(db: Database) -> set[str]:
    value = db.get(MODULE_ORIGINS_OWNER, UNLOADED_MODULES_KEY, [])
    if not isinstance(value, (list, tuple, set)):
        return set()
    return {
        class_name
        for class_name in value
        if isinstance(class_name, str) and class_name.isidentifier()
    }


def mark_modules_unloaded(db: Database, class_names) -> set[str]:
    current = get_unloaded_modules(db)
    by_name = {name.lower(): name for name in current}
    for class_name in class_names:
        if isinstance(class_name, str) and class_name.isidentifier():
            by_name[class_name.lower()] = class_name
    updated = set(by_name.values())
    if updated != current:
        db.set(
            MODULE_ORIGINS_OWNER,
            UNLOADED_MODULES_KEY,
            sorted(updated, key=str.lower),
        )
    return updated


def mark_modules_loaded(db: Database, class_names) -> set[str]:
    current = get_unloaded_modules(db)
    names = {
        class_name.lower()
        for class_name in class_names
        if isinstance(class_name, str)
    }
    updated = {name for name in current if name.lower() not in names}
    if updated != current:
        db.set(
            MODULE_ORIGINS_OWNER,
            UNLOADED_MODULES_KEY,
            sorted(updated, key=str.lower),
        )
    return updated


BASE_DIR = (
    "/data"
    if "DOCKER" in os.environ
    else os.path.normpath(os.path.join(utils.get_base_dir(), ".."))
)

MODULES_DIR = os.path.join(BASE_DIR, "Modules")
MODULES_PATH = Path(MODULES_DIR)
MODULES_PATH.mkdir(parents=True, exist_ok=True)
LOADED_MODULES_DIR = MODULES_DIR
LOADED_MODULES_PATH = MODULES_PATH


def set_data_root(base_dir: str):
    """Point dynamically loaded module storage to another data directory."""
    global BASE_DIR, MODULES_DIR, MODULES_PATH
    global LOADED_MODULES_DIR, LOADED_MODULES_PATH
    BASE_DIR = base_dir
    MODULES_DIR = os.path.join(BASE_DIR, "Modules")
    MODULES_PATH = Path(MODULES_DIR)
    MODULES_PATH.mkdir(parents=True, exist_ok=True)
    LOADED_MODULES_DIR = MODULES_DIR
    LOADED_MODULES_PATH = MODULES_PATH


def get_module_hash(module: Module) -> str | None:
    """Return a stable hash for a dynamically loaded module."""
    if value := getattr(module, "__module_hash__", None):
        return value
    if source := getattr(module, "__source__", None):
        return hashlib.sha256(
            source.encode("utf-8", errors="ignore")
        ).hexdigest()
    return None


def module_class_name(source: str | bytes) -> str | None:

    if isinstance(source, bytes):
        try:
            source = source.decode("utf-8")
        except UnicodeDecodeError:
            return None

    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, TypeError):
        return None

    return next(
        (
            node.name
            for node in tree.body
            if isinstance(node, ast.ClassDef)
            and any(
                isinstance(base, (ast.Attribute, ast.Name))
                and ast.unparse(base).split(".")[-1] == "Module"
                for base in node.bases
            )
        ),
        None,
    )


def _module_source_files(class_name: str, directory: Path | None = None) -> list[Path]:
    directory = directory or MODULES_PATH
    if not directory.exists():
        return []
    target = class_name.lower()
    result = []
    for path in directory.glob("*.py"):
        try:
            source_class = module_class_name(path.read_bytes())
        except OSError:
            continue
        if (
            isinstance(source_class, str) and source_class.lower() == target
        ) or path.stem.lower() == target:
            result.append(path)
    return result


def remove_module_source(class_name: str) -> list[Path]:
    removed = []
    for path in _module_source_files(class_name):
        try:
            path.unlink()
            removed.append(path)
        except FileNotFoundError:
            pass
    return removed


def save_module_source(source: str | bytes, class_name: str | None = None) -> Path:
    class_name = class_name or module_class_name(source)
    if not class_name or not class_name.isidentifier():
        raise ValueError("Module class name could not be determined")
    if isinstance(source, str):
        source = source.encode("utf-8")
    MODULES_PATH.mkdir(parents=True, exist_ok=True)
    path = MODULES_PATH / f"{class_name}.py"
    temporary = MODULES_PATH / f".{class_name}.{uuid4().hex}.tmp"
    try:
        temporary.write_bytes(source)
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)
    for stale in _module_source_files(class_name):
        if stale != path:
            stale.unlink(missing_ok=True)
    return path


def _external_module_files() -> list[Path]:
    if not MODULES_PATH.exists():
        return []
    grouped = {}
    unmatched = []
    for path in (Path(item) for item in _iter_module_files(MODULES_PATH)):
        try:
            class_name = module_class_name(path.read_bytes())
        except OSError:
            continue
        if not class_name:
            unmatched.append(path.resolve())
            continue
        grouped.setdefault(class_name, []).append(path)
    selected = []
    for class_name, paths in grouped.items():
        canonical = MODULES_PATH / f"{class_name}.py"
        latest = max(
            paths,
            key=lambda item: (
                item.stat().st_mtime_ns,
                item == canonical,
                item.name,
            ),
        )
        if latest != canonical or len(paths) > 1:
            canonical = save_module_source(latest.read_bytes(), class_name)
        selected.append(canonical.resolve())
    return sorted(selected + unmatched, key=lambda item: item.name)

def _iter_module_files(
    directory: str | Path,
    *,
    suffix: str = ".py",
    include: typing.Callable[[str], bool] | None = None,
) -> list[str]:
    with os.scandir(directory) as entries:
        return [
            entry.path
            for entry in entries
            if entry.is_file()
            and entry.name.endswith(suffix)
            and not entry.name.startswith("_")
            and (include(entry.name) if include else True)
        ]

def bind_module_docs(cls):
    original = cls.config_complete

    @wraps(original)
    def config_complete(self, *args, **kwargs):

        for command_name, function in get_commands(cls).items():
            value = self.strings.get(f"_cmd_doc_{command_name}")
            if value:
                function.__doc__ = value

        for handler_name, function in get_inline_handlers(cls).items():
            value = self.strings.get(f"_ihandle_doc_{handler_name}")
            if value:
                function.__doc__ = value

        class_doc = self.strings.get("_cls_doc")
        if class_doc:
            self.__doc__ = class_doc
        return original(self, *args, **kwargs)

    cls.config_complete = config_complete
    return cls


tds = bind_module_docs
translatable_docstring = bind_module_docs


def ratelimit(func: Command) -> Command:
    func.ratelimit = True
    return func

def tag(*tags, **kwarg_tags):
    def inner(func: Command) -> Command:
        for _tag in tags:
            setattr(func, _tag, True)

        for _tag, value in kwarg_tags.items():
            setattr(func, _tag, value)

        return func

    return inner

def _mark_method(mark: str, *args, **kwargs) -> typing.Callable[..., Command]:
    def decorator(func: Command) -> Command:
        setattr(func, mark, True)
        for arg in args:
            setattr(func, arg, True)

        for kwarg, value in kwargs.items():
            setattr(func, kwarg, value)

        return func

    return decorator

def command(*args, **kwargs):
    return _mark_method("is_command", *args, **kwargs)

def guest_command(*args, **kwargs):
    return _mark_method("is_guest_handler", *args, **kwargs)

def debug_method(*args, **kwargs):
    return _mark_method("is_debug_method", *args, **kwargs)

def inline_handler(*args, **kwargs):
    return _mark_method("is_inline_handler", *args, **kwargs)

def watcher(*args, **kwargs):
    return _mark_method("is_watcher", *args, **kwargs)

def callback_handler(*args, **kwargs):
    return _mark_method("is_callback_handler", *args, **kwargs)

def raw_handler(*updates: TLObject):
    def inner(func: Command) -> Command:
        func.is_raw_handler = True
        func.updates = updates
        func.id = uuid4().hex
        return func

    return inner

def need_update(*update_types: BotUpdateType):
    def inner(func: Command) -> Command:
        func.is_bot_update_handler = True
        func.bot_update_types = list(update_types)
        func.id = uuid4().hex
        return func

    return inner

class Modules:
    def __init__(
        self,
        client: "CustomTelegramClient",
        db: Database,
    ):
        self._initial_registration = True
        self._ready_sent = False
        self.commands = {}
        self.inline_handlers = {}
        self.callback_handlers = {}
        self.aliases = {}
        self.modules: list["Module" | None] = []
        self.libraries = []
        self.watchers = []
        self._log_handlers = []
        self._activity_listeners = set()
        self._core_commands = []
        self.__approve = []
        self.client = client
        self.allclients = [client]
        self._db = db
        self.db = db
        self.secure_boot = False
        asyncio.ensure_future(self._junk_collector())
        self.inline = InlineManager(self.client, self._db, self)
        install_client_compat(self.client, inline=self.inline)

    def subscribe_activity(self, listener):
        self._activity_listeners.add(listener)

    def unsubscribe_activity(self, listener):
        self._activity_listeners.discard(listener)

    def emit_activity(self, kind, **fields):
        for listener in tuple(self._activity_listeners):
            try:
                listener(kind, **fields)
            except Exception:
                logger.exception("Activity listener failed for %s", kind)

    def source_path(self, name: str) -> Path:
        """Return the persisted source path for a module class name."""
        return LOADED_MODULES_PATH / f"{name}.py"

    def installed_modules(self) -> list[tuple[Path, str]]:
        """Return installed module source paths together with their origins."""
        origins = get_module_origins(self._db)
        return [
            (path, origins.get(path.stem, "<file>"))
            for path in sorted(LOADED_MODULES_PATH.glob("*.py"))
            if path.is_file() and not path.name.startswith("_")
        ]

    async def _junk_collector(self):
        while True:
            await asyncio.sleep(30)
            self._refresh_handlers()

    def _refresh_handlers(self):
        commands = {}
        inline_handlers = {}
        callback_handlers = {}
        watchers = []
        for module in self.modules:
            if not getattr(module, "_feroku_ready", False):
                continue
            commands.update(module.feroku_commands)
            inline_handlers.update(module.feroku_inline_handlers)
            callback_handlers.update(module.feroku_callback_handlers)
            watchers.extend(module.feroku_watchers.values())

        self.commands = commands
        self.inline_handlers = inline_handlers
        self.callback_handlers = callback_handlers
        self.watchers = watchers

        logger.debug(
            (
                "Reloaded %s commands,"
                " %s inline handlers,"
                " %s callback handlers and"
                " %s watchers"
            ),
            len(self.commands),
            len(self.inline_handlers),
            len(self.callback_handlers),
            len(self.watchers),
        )

    async def register_all(
        self,
        mods: list[str] | None = None,
        no_external: bool = False,
    ) -> list[Module]:
        external_mods = []

        if not mods:
            mods = _iter_module_files(os.path.join(utils.get_base_dir(), MODULES_NAME))

            self.secure_boot = self._db.get(__name__, "secure_boot", False)

            external_mods = (
                []
                if self.secure_boot
                else _external_module_files()
            )

        loaded = []
        loaded += await self._register_modules(mods)

        if not no_external:
            loaded += await self._register_modules(external_mods, "<file>")

        return loaded

    async def _register_modules(
        self,
        modules: list,
        origin: str = "<core>",
    ) -> list[Module]:
        loaded = []
        module_origins = get_module_origins(self._db) if origin == "<file>" else {}
        module_origins_by_name = {
            name.lower(): url for name, url in module_origins.items()
        }
        unloaded = (
            {name.lower() for name in get_unloaded_modules(self._db)}
            if origin == "<file>"
            else set()
        )

        for mod in modules:
            try:
                mod_shortname = os.path.basename(mod).rsplit(".py", maxsplit=1)[0]
                module_name = f"{__package__}.{MODULES_NAME}.{mod_shortname}"
                user_friendly_origin = (
                    "<core {}>" if origin == "<core>" else "<file {}>"
                ).format(module_name)
                path = Path(mod)
                source = path.read_text(encoding="utf-8")
                source_class = module_class_name(source)
                if (
                    origin == "<file>"
                    and (source_class or mod_shortname).lower() in unloaded
                ):
                    try:
                        path.unlink(missing_ok=True)
                    except OSError:
                        logger.exception(
                            "Failed to delete unloaded module file %s",
                            path,
                        )
                    remove_module_origins(
                        self._db,
                        [source_class or mod_shortname],
                    )
                    continue
                module_origin = (
                    module_origins_by_name.get(
                        (source_class or mod_shortname).lower(),
                        origin,
                    )
                    if origin == "<file>"
                    else origin
                )

                logger.debug("Loading %s from filesystem", module_name)

                spec = importlib.machinery.ModuleSpec(
                    module_name,
                    StringLoader(source, user_friendly_origin),
                    origin=user_friendly_origin,
                )

                loaded += [
                    await self.register_module(spec, module_name, module_origin)
                ]

                logger.debug("Successfully loaded %s from filesystem", module_name)
            except Exception as e:
                logger.exception("Failed to load module %s due to %s:", mod, e)

        return loaded

    @staticmethod
    def _select_module_strings(module: Module) -> dict:
        own_values = dict(vars(module.__class__))
        own_values.update(vars(module))
        inherited_values = {}
        for cls in reversed(module.__class__.__mro__[1:]):
            inherited_values.update(vars(cls))

        def mapping(value: typing.Any) -> dict | None:
            if isinstance(value, dict):
                return dict(value)
            if inspect.isclass(value):
                result = {
                    key: item
                    for key, item in vars(value).items()
                    if not key.startswith("_") and isinstance(item, str)
                }
                return result or None
            return None

        def candidates(values: dict) -> dict:
            return {
                name: result
                for name, value in values.items()
                if "strings" in name.lower() and (result := mapping(value)) is not None
            }

        variants = candidates(own_values)
        if not variants:
            variants = candidates(inherited_values)
        def priority(name: str) -> int:
            normalized = name.lower().replace("-", "_")
            parts = normalized.split("_")
            if normalized == "strings":
                return 0
            if "en" in parts or "english" in normalized:
                return 1
            if "ru" in parts or "russian" in normalized:
                return 2
            return 3

        selected = dict(
            min(
                variants.items(),
                key=lambda item: priority(item[0]),
                default=("", {}),
            )[1]
        )
        if not selected.get("name"):
            selected["name"] = module.__class__.__name__
        return selected

    async def register_module(
        self,
        spec: importlib.machinery.ModuleSpec,
        module_name: str,
        origin: str = "<core>",
        save_fs: bool = False,
    ) -> Module:
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module

        source_data = (
            spec.loader.data.decode()
            if hasattr(spec.loader, "data") and spec.loader.data
            else None
        )

        spec.loader.exec_module(module)

        ret = None

        ret = next(
            (
                value()
                for value in vars(module).values()
                if inspect.isclass(value) and issubclass(value, Module)
            ),
            None,
        )

        if hasattr(module, "__version__"):
            ret.__version__ = module.__version__

        if ret is None:
            ret = module.register(module_name)
            if not isinstance(ret, Module):
                raise TypeError(f"Instance is not a Module, it is {type(ret)}")

        ret.__origin__ = origin
        ret.strings = self._select_module_strings(ret)

        ret.__source__ = (
            source_data if source_data else inspect.getsource(ret.__class__)
        )

        if not hasattr(ret, "name"):
            ret.name = ret.strings["name"]

        await self.complete_registration(ret)

        cls_name = ret.__class__.__name__

        if save_fs:
            path = save_module_source(spec.loader.data, cls_name)
            logger.debug("Saved class %s to path %s", cls_name, path)

        return ret

    def add_aliases(self, aliases: dict):
        self.aliases.update(aliases)
        for alias, cmd in aliases.items():
            self.add_alias(alias, *cmd.split(maxsplit=1))

    def register_raw_handlers(self, instance: Module):
        for name, handler in utils.iter_attrs(instance):
            if getattr(handler, "is_raw_handler", False):
                self.client.dispatcher.raw_handlers.append(handler)
                logger.debug(
                    "Registered raw handler %s for %s. ID: %s",
                    name,
                    instance.__class__.__name__,
                    handler.id,
                )

    def register_bot_update_handlers(self, instance: Module):
        for name, handler in utils.iter_attrs(instance):
            if not getattr(handler, "is_bot_update_handler", False):
                continue

            for update_type in getattr(handler, "bot_update_types", []):
                self.inline.register_bot_update_handler(
                    f"{handler.id}_{update_type}",
                    update_type,
                    handler,
                )
                logger.debug(
                    "Registered bot update handler %s (%s) for module %s, update type %s",
                    name,
                    handler.id,
                    instance.__class__.__name__,
                    update_type,
                )

    def unregister_bot_update_handlers(self, instance: Module, purpose: str):
        for name, handler in utils.iter_attrs(instance):
            if not getattr(handler, "is_bot_update_handler", False):
                continue

            for update_type in getattr(handler, "bot_update_types", []):
                self.inline.unregister_bot_update_handler(f"{handler.id}_{update_type}")
                logger.debug(
                    "Unregistered bot update handler %s of module %s for %s",
                    name,
                    instance.__class__.__name__,
                    purpose,
                )

    @property
    def _remove_core_protection(self) -> bool:
        return self._db.get(MAIN_DB_OWNER, "remove_core_protection", False)

    def register_commands(self, instance: Module):
        if instance.__origin__.startswith("<core"):
            self._core_commands += list(
                map(lambda x: x.lower(), list(instance.feroku_commands))
            )

        for _command, cmd in instance.feroku_commands.items():

            if (
                not self._remove_core_protection
                and _command.lower() in self._core_commands
                and not instance.__origin__.startswith("<core")
            ):
                with contextlib.suppress(Exception):
                    self.modules.remove(instance)

                raise CoreOverwriteError(command=_command)

            self.commands.update({_command.lower(): cmd})

        for alias, cmd in self.aliases.copy().items():
            _cmd = cmd.split(maxsplit=1)
            if _cmd[0] in instance.feroku_commands:
                self.add_alias(alias, *_cmd)

        self.register_inline_stuff(instance)

    def register_inline_stuff(self, instance: Module):
        for name, func in instance.feroku_inline_handlers.copy().items():
            if name.lower() in self.inline_handlers:
                if (
                    hasattr(func, "__self__")
                    and hasattr(self.inline_handlers[name], "__self__")
                    and (
                        func.__self__.__class__.__name__
                        != self.inline_handlers[name].__self__.__class__.__name__
                    )
                ):
                    logger.debug(
                        "Duplicate inline_handler %s of %s",
                        name,
                        instance.__class__.__name__,
                    )

                logger.debug(
                    "Replacing inline_handler %s for %s",
                    self.inline_handlers[name],
                    instance.__class__.__name__,
                )

            self.inline_handlers.update({name.lower(): func})

        for name, func in instance.feroku_callback_handlers.copy().items():
            if name.lower() in self.callback_handlers and (
                hasattr(func, "__self__")
                and hasattr(self.callback_handlers[name], "__self__")
                and func.__self__.__class__.__name__
                != self.callback_handlers[name].__self__.__class__.__name__
            ):
                logger.debug(
                    "Duplicate callback_handler %s of %s",
                    name,
                    instance.__class__.__name__,
                )

            self.callback_handlers.update({name.lower(): func})

    def unregister_inline_stuff(self, instance: Module, purpose: str):
        for name, func in instance.feroku_inline_handlers.copy().items():
            if name.lower() in self.inline_handlers and (
                hasattr(func, "__self__")
                and hasattr(self.inline_handlers[name], "__self__")
                and func.__self__.__class__.__name__
                == self.inline_handlers[name].__self__.__class__.__name__
            ):
                del self.inline_handlers[name.lower()]
                logger.debug(
                    "Unregistered inline_handler %s of %s for %s",
                    name,
                    instance.__class__.__name__,
                    purpose,
                )

        for name, func in instance.feroku_callback_handlers.copy().items():
            if name.lower() in self.callback_handlers and (
                hasattr(func, "__self__")
                and hasattr(self.callback_handlers[name], "__self__")
                and func.__self__.__class__.__name__
                == self.callback_handlers[name].__self__.__class__.__name__
            ):
                del self.callback_handlers[name.lower()]
                logger.debug(
                    "Unregistered callback_handler %s of %s for %s",
                    name,
                    instance.__class__.__name__,
                    purpose,
                )

    def register_watchers(self, instance: Module):
        for _watcher in self.watchers:
            if _watcher.__self__.__class__.__name__ == instance.__class__.__name__:
                logger.debug("Removing watcher %s for update", _watcher)
                self.watchers.remove(_watcher)

        for _watcher in instance.feroku_watchers.values():
            self.watchers += [_watcher]

    def lookup(
        self,
        modname: str,
    ) -> bool | Module | Library:
        return next(
            (lib for lib in self.libraries if lib.name.lower() == modname.lower()),
            False,
        ) or next(
            (
                mod
                for mod in self.modules
                if mod.__class__.__name__.lower() == modname.lower()
                or getattr(mod, "name", "").lower() == modname.lower()
            ),
            False,
        )

    @property
    def get_approved_channel(self):
        return self.__approve.pop(0) if self.__approve else None

    def get_prefix(self, ent_id: int = None) -> str:
        key = MAIN_DB_OWNER
        default = "."

        main_prefix = utils.normalize_prefix(
            self._db.get(key, "command_prefix", default), default
        )
        if ent_id:
            prefixes = self._db.get(key, "command_prefixes", {})
            return utils.normalize_prefix(prefixes.get(str(ent_id)), main_prefix)
        return main_prefix

    def get_prefixes(self) -> set[str]:
        key = MAIN_DB_OWNER
        default = "."

        main_prefix = utils.normalize_prefix(
            self._db.get(key, "command_prefix", default), default
        )
        prefixes = {
            utils.normalize_prefix(value, main_prefix)
            for value in self._db.get(key, "command_prefixes", {}).values()
        }
        prefixes.add(main_prefix)
        return prefixes

    async def complete_registration(self, instance: Module):
        instance.allmodules = self
        instance._feroku_ready = False
        instance.internal_init()

        for module in self.modules:
            if module.__class__.__name__ == instance.__class__.__name__:
                if not self._remove_core_protection and module.__origin__.startswith(
                    "<core"
                ):
                    raise CoreOverwriteError(
                        module=(
                            module.__class__.__name__[:-3]
                            if module.__class__.__name__.endswith("Mod")
                            else module.__class__.__name__
                        )
                    )

                logger.debug("Removing module %s for update", module)
                await module.on_unload()

                self.unregister_raw_handlers(module, "update")
                self.unregister_bot_update_handlers(module, "update")
                self.unregister_loops(module, "update")

                self.modules.remove(module)
                self.emit_activity("module_unloaded", module=type(module).__name__)

        self.modules += [instance]

    def find_alias(
        self,
        alias: str,
        include_legacy: bool = False,
    ) -> str | None:
        if not alias:
            return None

        for command_name, _command in self.commands.items():
            aliases = []
            if getattr(_command, "alias", None) and not (
                aliases := getattr(_command, "aliases", None)
            ):
                aliases = [_command.alias]

            if not aliases:
                continue

            if any(
                alias.lower() == _alias.lower()
                and alias.lower() not in self._core_commands
                for _alias in aliases
            ):
                return command_name

        if alias in self.aliases and include_legacy:
            return self.aliases[alias]

        return None

    def dispatch(self, _command: str) -> tuple[str, str | None]:
        resolved = next(
            (
                (cmd, self.commands[cmd.split()[0].lower()])
                for cmd in [
                    _command,
                    self.aliases.get(_command.lower()),
                    self.find_alias(_command),
                ]
                if cmd and cmd.split()[0].lower() in self.commands
            ),
            (_command, None),
        )

        cmd, func = resolved
        if not func:
            return resolved

        try:
            disabled_modules = self._db.get(MAIN_DB_OWNER, "disabled_modules", [])
            disabled_commands = self._db.get(MAIN_DB_OWNER, "disabled_commands", {})
        except Exception:
            disabled_modules = []
            disabled_commands = {}

        module_name = None
        try:
            module_name = func.__self__.__class__.__name__
        except Exception:
            module_name = None

        if module_name and module_name in disabled_modules:
            return (_command, None)

        if module_name and module_name in disabled_commands:
            disabled_for_mod = [
                x.lower() for x in disabled_commands.get(module_name, [])
            ]
            if cmd.split()[0].lower() in disabled_for_mod:
                return (_command, None)

        return (cmd, func)

    def dispatch_candidates(self, command: str):
        """Return the resolved command text and all available handlers."""
        resolved, handler = self.dispatch(command)
        return resolved, [handler] if handler is not None else []

    def send_config(self, skip_hook: bool = False):
        for mod in self.modules:
            self.send_config_one(mod, skip_hook)

    def send_config_one(self, mod: Module, skip_hook: bool = False):
        if hasattr(mod, "config"):
            modcfg = self._db.get(
                mod.__class__.__name__,
                "__config__",
                {},
            )
            try:
                for conf in mod.config:
                    with contextlib.suppress(validators.ValidationError):
                        mod.config.set_no_raise(
                            conf,
                            (
                                modcfg[conf]
                                if conf in modcfg
                                else os.environ.get(f"{mod.__class__.__name__}.{conf}")
                                or mod.config.getdef(conf)
                            ),
                        )
            except AttributeError:
                logger.warning(
                    "Got invalid config instance. Expected `ModuleConfig`, got %s, %s",
                    type(mod.config),
                    mod.config,
                )

        if not hasattr(mod, "name"):
            mod.name = mod.strings["name"]

        if skip_hook:
            return

        if not isinstance(mod.strings, Strings):
            mod.strings = Strings(mod)

        try:
            mod.config_complete()
        except Exception as e:
            logger.exception("Failed to send mod config complete signal due to %s", e)
            raise

    async def send_ready_one_wrapper(self, mod, **kwargs):
        loop = asyncio.get_running_loop()
        started = loop.time()
        try:
            await self.send_ready_one(mod, **kwargs)
        except Exception:
            logger.exception("Initialization failed for %s", type(mod).__name__)
        finally:
            elapsed = loop.time() - started
            if elapsed >= 3:
                logger.warning("Slow client_ready: %s took %.1fs", type(mod).__name__, elapsed)

    async def send_inline_ready_one(self, mod: Module):
        try:
            await mod.inline_ready()
        except Exception:
            logger.exception("Failed to call inline_ready of %s", mod)

    async def send_inline_ready(self):
        if not (self._ready_sent and self.inline.init_complete):
            return
        await asyncio.gather(
            *[self.send_inline_ready_one(mod) for mod in self.modules.copy()
              if getattr(mod, "_feroku_ready", True)]
        )

    async def send_ready(self):
        self._ready_sent = True
        await asyncio.gather(
            *(self.send_ready_one_wrapper(mod) for mod in self.modules.copy())
        )
        self._initial_registration = False

    async def send_ready_one(
        self,
        mod: Module,
        no_self_unload: bool = False,
        from_dlmod: bool = False,
    ):
        if from_dlmod:
            try:
                if len(inspect.signature(mod.on_dlmod).parameters) == 2:
                    await mod.on_dlmod(self.client, self._db)
                else:
                    await mod.on_dlmod()
            except Exception:
                logger.info("Can't process `on_dlmod` hook", exc_info=True)

        try:
            if len(inspect.signature(mod.client_ready).parameters) == 2:
                await mod.client_ready(self.client, self._db)
            else:
                await mod.client_ready()
        except SelfUnload as e:
            if no_self_unload:
                raise e

            logger.debug("Unloading %s, because it raised SelfUnload", mod)
            self.modules.remove(mod)
            return
        except SelfSuspend as e:
            if no_self_unload:
                raise e

            logger.debug("Suspending %s, because it raised SelfSuspend", mod)
            return
        except Exception as e:
            logger.exception(
                (
                    "Failed to send mod init complete signal for %s due to %s,"
                    " attempting unload"
                ),
                mod,
                e,
            )
            self.modules.remove(mod)
            raise

        if mod not in self.modules or getattr(mod, "_unloading", False):
            return

        for _, method in utils.iter_attrs(mod):
            if isinstance(method, InfiniteLoop):
                setattr(method, "module_instance", mod)

                if method.autostart:
                    method.start()

                logger.debug("Added module %s to method %s", mod, method)

        self.unregister_commands(mod, "update")
        self.unregister_raw_handlers(mod, "update")
        self.unregister_bot_update_handlers(mod, "update")

        self.register_commands(mod)
        self.register_watchers(mod)
        self.register_raw_handlers(mod)
        self.register_bot_update_handlers(mod)
        mod._feroku_ready = True
        self.emit_activity("module_loaded", module=type(mod).__name__)

        if self._ready_sent and self.inline.init_complete:
            await self.send_inline_ready_one(mod)

    async def reload_translations(self) -> bool:
        """Reload each module's localized strings and dynamic docstrings."""
        for module in self.modules:
            try:
                module.strings = self._select_module_strings(module)
                try:
                    module.config_complete(reload_dynamic_translate=True)
                except TypeError:
                    module.config_complete()
            except Exception:
                logger.debug(
                    "Failed to reload translations of %s",
                    module,
                    exc_info=True,
                )
        return True

    def get_classname(self, name: str) -> str:
        return next(
            (
                module.__class__.__module__
                for module in reversed(self.modules)
                if name in (module.name, module.__class__.__module__)
            ),
            name,
        )

    async def reload_local(self, module: Module):
        if module not in self.modules or module.__origin__.startswith("<core"):
            raise ValueError("An installed external module is required")
        name = type(module).__name__
        path = MODULES_PATH / f"{name}.py"
        if path.is_symlink() or not path.is_file():
            raise FileNotFoundError(name)
        source = path.read_text(encoding="utf-8")
        if module_class_name(source) != name:
            raise ValueError("Module class changed")
        compile(source, str(path), "exec")
        module_name = type(module).__module__

        async def activate(code):
            spec = importlib.machinery.ModuleSpec(
                module_name, StringLoader(code, str(path)), origin=str(path)
            )
            fresh = await self.register_module(spec, module_name, module.__origin__)
            try:
                self.send_config_one(fresh)
                await self.send_ready_one(fresh, no_self_unload=True)
            except Exception:
                if fresh not in self.modules:
                    self.modules.append(fresh)
                await self.unload_module(name, reloading=fresh)
                raise
            return fresh

        previous = module.__source__
        await self.unload_module(name, reloading=module)
        try:
            return await activate(source)
        except Exception:
            if previous and previous != source:
                try:
                    await activate(previous)
                except Exception:
                    logger.exception("Could not resume previous version of %s", name)
            raise

    async def unload_module(self, classname: str, *, reloading=None) -> list[str]:
        worked = []

        for module in self.modules.copy():
            if reloading is not None and module is not reloading:
                continue
            if classname.lower() not in (
                module.name.lower(),
                module.__class__.__name__.lower(),
            ):
                continue
            if not self._remove_core_protection and module.__origin__.startswith(
                "<core"
            ):
                raise CoreUnloadError(module.__class__.__name__)

            name = module.__class__.__name__
            origin = module.__origin__
            origin_names = [name]
            if isinstance(module.name, str):
                origin_names.append(module.name)
            worked.append(name)
            if reloading is None:
                try:
                    mark_modules_unloaded(self._db, [name])
                except Exception:
                    logger.exception("Failed to persist unload marker for %s", name)
                try:
                    remove_module_origins(self._db, origin_names, [origin])
                except Exception:
                    logger.exception("Failed to remove module origins for %s", name)

            logger.debug("Removing module %s for unload", module)
            self.modules.remove(module)
            self.emit_activity("module_unloaded", module=type(module).__name__)
            module._unloading = True

            managed_tasks = set(getattr(module, "_managed_tasks", ()))
            managed_tasks.discard(asyncio.current_task())
            for task in managed_tasks:
                if not task.done():
                    task.cancel()
            if managed_tasks:
                done, pending = await asyncio.wait(managed_tasks, timeout=5)
                for task in pending:
                    task.cancel()
                for task in done:
                    if not task.cancelled():
                        with contextlib.suppress(Exception):
                            task.exception()

            cancelled_error = None
            try:
                await asyncio.wait_for(module.on_unload(), timeout=5)
            except asyncio.TimeoutError:
                logger.error("Module %s unload hook timed out", name)
            except asyncio.CancelledError as error:
                cancelled_error = error
            except Exception:
                logger.exception("Module %s unload hook failed", name)

            for cleanup in (
                self.unregister_raw_handlers,
                self.unregister_bot_update_handlers,
                self.unregister_loops,
                self.unregister_commands,
                self.unregister_watchers,
                self.unregister_inline_stuff,
            ):
                try:
                    cleanup(module, "unload")
                except Exception:
                    logger.exception(
                        "Failed to run unload cleanup %s for %s",
                        cleanup.__name__,
                        name,
                    )

            if reloading is not None:
                if cancelled_error is not None:
                    raise cancelled_error
                continue
            try:
                for path in remove_module_source(name):
                    logger.debug("Removed %s file at path %s", name, path)
            except OSError:
                logger.exception("Failed to delete module files for %s", name)
            try:
                mark_modules_unloaded(self._db, [name])
            except Exception:
                logger.exception("Failed to finalize unload marker for %s", name)
            try:
                remove_module_origins(self._db, origin_names, [origin])
            except Exception:
                logger.exception("Failed to finalize module origins for %s", name)
            if cancelled_error is not None:
                raise cancelled_error

        logger.debug("Worked: %s", worked)
        return worked

    def unregister_loops(self, instance: Module, purpose: str):
        for name, method in utils.iter_attrs(instance):
            if isinstance(method, InfiniteLoop):
                logger.debug(
                    "Stopping loop for %s in module %s, method %s",
                    purpose,
                    instance.__class__.__name__,
                    name,
                )
                method.stop()

    def unregister_commands(self, instance: Module, purpose: str):
        for name, cmd in self.commands.copy().items():
            if cmd.__self__.__class__.__name__ == instance.__class__.__name__:
                logger.debug(
                    "Removing command %s of module %s for %s",
                    name,
                    instance.__class__.__name__,
                    purpose,
                )
                del self.commands[name]

    def unregister_watchers(self, instance: Module, purpose: str):
        for _watcher in self.watchers.copy():
            if _watcher.__self__.__class__.__name__ == instance.__class__.__name__:
                logger.debug(
                    "Removing watcher %s of module %s for %s",
                    _watcher,
                    instance.__class__.__name__,
                    purpose,
                )
                self.watchers.remove(_watcher)

    def unregister_raw_handlers(self, instance: Module, purpose: str):
        for handler in self.client.dispatcher.raw_handlers:
            if handler.__self__.__class__.__name__ == instance.__class__.__name__:
                self.client.dispatcher.raw_handlers.remove(handler)
                logger.debug(
                    "Unregistered raw handler of module %s for %s. ID: %s",
                    instance.__class__.__name__,
                    purpose,
                    handler.id,
                )

    def add_alias(self, alias: str, cmd: str, args: str = None) -> bool:
        if cmd not in self.commands:
            return False

        self.aliases[alias.lower().strip()] = f"{cmd} {args}" if args else cmd
        return True

    def remove_alias(self, alias: str) -> bool:
        return bool(self.aliases.pop(alias.lower().strip(), None))

    async def log(self, *args, **kwargs):
        pass
