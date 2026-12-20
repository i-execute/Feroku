import ast
import json
import os
import tempfile
from pathlib import Path

from . import loader


def static_keys(source):
    if not isinstance(source, str) or not source:
        return None
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return None
    keys = set()
    methods = {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Attribute)
            and node.attr in ("get", "set", "pointer")
            and id(node) not in methods
        ):
            return None
        if isinstance(node, ast.Attribute) and node.attr in ("_db", "db", "__dict__"):
            return None
        if not isinstance(node, ast.Call):
            continue
        if isinstance(node.func, ast.Name) and node.func.id in (
            "getattr",
            "eval",
            "exec",
        ):
            return None
        if not isinstance(node.func, ast.Attribute) or node.func.attr not in (
            "get",
            "set",
            "pointer",
        ):
            continue
        if not isinstance(node.func.value, ast.Name) or node.func.value.id != "self":
            continue
        if not node.args or not isinstance(node.args[0], ast.Constant):
            return None
        key = node.args[0].value
        if isinstance(key, str) and key and not key.startswith("__"):
            keys.add(key)
    return keys


def remember_keys(db, module):
    if module.__origin__.startswith("<core"):
        return
    name = type(module).__name__
    keys = static_keys(getattr(module, "__source__", None))
    if not keys:
        return
    known = db.get(loader.MODULE_ORIGINS_OWNER, "module_data_keys", {})
    if not isinstance(known, dict) or not isinstance(known.get(name, []), list):
        return
    previous = {key for key in known.get(name, []) if isinstance(key, str)}
    if keys - previous:
        known[name] = sorted(keys | previous)
        db.set(loader.MODULE_ORIGINS_OWNER, "module_data_keys", known)


def clean_database(db, registry, *, remove=None):
    active = {type(mod).__name__: mod for mod in registry.modules}
    protected = {name.casefold() for name in active}
    protected.update(type(lib).__name__.casefold() for lib in registry.libraries)
    protected.add(loader.MODULE_ORIGINS_OWNER.casefold())
    protected.update(
        {
            "backup",
            "config",
            "executor",
            "help",
            "restart",
            "security",
            "settings",
            "tester",
            "translator",
        }
    )
    unloaded = loader.get_unloaded_modules(db)
    if remove is None:
        disabled = loader.MODULES_PATH / ".disabled"
        for path in disabled.glob("*.py.*"):
            name, _, stamp = path.name.partition(".py.")
            if (
                name.isidentifier()
                and stamp.isdigit()
                and path.is_file()
                and not path.is_symlink()
            ):
                if loader.module_class_name(path.read_bytes()) == name:
                    unloaded.add(name)
    candidates = unloaded if remove is None else unloaded.intersection(remove)
    deleted = {
        name
        for name in candidates
        if name in db
        and name.casefold() not in protected
        and not loader._module_source_files(name)
    }
    replacements = {}
    if remove is None:
        known = db.get(loader.MODULE_ORIGINS_OWNER, "module_data_keys", {})
        for name, mod in active.items():
            state = db[name] if name in db else None
            if not isinstance(state, dict):
                continue
            updated = state.copy()
            config = getattr(mod, "config", None)
            stored = state.get("__config__")
            if isinstance(config, loader.ModuleConfig) and isinstance(stored, dict):
                updated["__config__"] = {k: v for k, v in stored.items() if k in config}
            previous = known.get(name) if isinstance(known, dict) else None
            if isinstance(previous, list) and not mod.__origin__.startswith("<core"):
                source = getattr(mod, "__source__", "")
                current = static_keys(source)
                if current is not None:
                    for key in previous:
                        if (
                            isinstance(key, str)
                            and not key.startswith("__")
                            and key not in current
                            and key not in source
                        ):
                            updated.pop(key, None)
            obsolete = getattr(mod, "__obsolete_db_keys__", ())
            if isinstance(obsolete, (list, tuple, set)):
                for key in obsolete:
                    if isinstance(key, str) and not key.startswith("__"):
                        updated.pop(key, None)
            if updated != state:
                replacements[name] = updated
    if not deleted and not replacements:
        return 0
    original = dict(db)
    directory = Path(db._db_file).parent / ".feroku-recovery"
    directory.mkdir(mode=0o700, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        dir=directory,
        prefix=f"before-cleanup-{Path(db._db_file).stem}-",
        suffix=".json",
        delete=False,
    ) as snapshot:
        json.dump(original, snapshot)
        snapshot.flush()
        os.fsync(snapshot.fileno())
    try:
        for name in deleted:
            del db[name]
        dict.update(db, replacements)
        if not db.save():
            raise OSError("Database save failed")
    except Exception:
        dict.update(db, original)
        raise
    return len(deleted) + len(replacements)
