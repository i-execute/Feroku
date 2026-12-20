import json
import os
import tempfile
from pathlib import Path

from . import loader


def clean_database(db, registry, *, remove=None):
    active = {type(mod).__name__: mod for mod in registry.modules}
    protected = {name.casefold() for name in active}
    protected.update(type(lib).__name__.casefold() for lib in registry.libraries)
    protected.add(loader.MODULE_ORIGINS_OWNER.casefold())
    unloaded = loader.get_unloaded_modules(db)
    candidates = unloaded if remove is None else unloaded.intersection(remove)
    deleted = {
        name for name in candidates
        if name in db and name.casefold() not in protected
        and not loader._module_source_files(name)
    }
    replacements = {}
    if remove is None:
        for name, mod in active.items():
            state = db[name] if name in db else None
            if not isinstance(state, dict):
                continue
            updated = state.copy()
            config = getattr(mod, "config", None)
            stored = state.get("__config__")
            if isinstance(config, loader.ModuleConfig) and isinstance(stored, dict):
                updated["__config__"] = {k: v for k, v in stored.items() if k in config}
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
        mode="w", dir=directory, prefix="before-cleanup-", suffix=".json", delete=False
    ) as snapshot:
        json.dump(original, snapshot)
        snapshot.flush()
        os.fsync(snapshot.fileno())
    try:
        for name in deleted:
            del db[name]
        db.update(replacements)
        if not db.save():
            raise OSError("Database save failed")
    except Exception:
        db.update(original)
        raise
    return len(deleted) + len(replacements)
