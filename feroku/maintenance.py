import ast
import fnmatch
from collections import defaultdict

from . import loader
from ._compat_database import resolve_database_location, resolve_database_owner


def _field(call, index, label):
    if len(call.args) > index:
        return call.args[index]
    return next((arg.value for arg in call.keywords if arg.arg == label), None)


def _literal(node, constants):
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        return constants.get(node.id)
    return None


def _scan(module, fields, patterns, opaque):
    name = type(module).__name__
    owner = resolve_database_owner(name)
    fields[owner]
    source = getattr(module, "__source__", None)
    if not isinstance(source, str) or not source:
        opaque.add(owner)
        return
    tree = ast.parse(source)
    constants = {
        node.targets[0].id: node.value.value
        for node in tree.body
        if isinstance(node, ast.Assign) and len(node.targets) == 1
        and isinstance(node.targets[0], ast.Name) and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    }
    public = getattr(module, "name", None) or name
    owners = {
        "self.name": public,
        "self.__class__.__name__": name,
        "type(self).__name__": name,
        "self.strings['name']": public,
        "self.strings('name')": public,
        "__name__": type(module).__module__,
        "main.__name__": "feroku.main",
        "loader.__name__": "feroku.loader",
    }
    assignments = defaultdict(list)
    returns = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, (ast.Name, ast.Attribute)):
                    assignments[ast.unparse(target)].append(node.value)
        elif isinstance(node, ast.FunctionDef) and len(node.body) == 1 and isinstance(node.body[0], ast.Return):
            returns["self." + node.name] = node.body[0].value
    databases = ("self.db", "self._db", "db", "database", "self.database")
    for call in ast.walk(tree):
        if isinstance(call, ast.Subscript) and isinstance(call.value, (ast.Name, ast.Attribute)):
            if ast.unparse(call.value) in databases:
                raw = _literal(call.slice, constants) or owners.get(ast.unparse(call.slice))
                if raw:
                    opaque.add(resolve_database_owner(raw))
                else:
                    opaque.update((owner, resolve_database_owner(public)))
            continue
        if not isinstance(call, ast.Call) or not isinstance(call.func, ast.Attribute):
            continue
        if call.func.attr not in ("get", "set", "pointer", "setdefault", "pop"):
            continue
        if not isinstance(call.func.value, (ast.Name, ast.Attribute)):
            continue
        obj = ast.unparse(call.func.value)
        if obj == "self":
            target = owner
            key = _field(call, 0, "key")
        elif obj in databases:
            node = _field(call, 0, "owner")
            raw = _literal(node, constants) or (owners.get(ast.unparse(node)) if node else None)
            if not raw:
                opaque.update((owner, resolve_database_owner(public)))
                continue
            target = resolve_database_owner(raw)
            key = _field(call, 1, "key")
        else:
            continue
        fields[target]
        if isinstance(key, (ast.Name, ast.Attribute)):
            choices = assignments.get(ast.unparse(key), [])
            if len(choices) == 1:
                key = choices[0]
        if isinstance(key, ast.Call):
            key = returns.get(ast.unparse(key.func), key)
        value = _literal(key, constants)
        if value is not None:
            section, resolved = resolve_database_location(target, value)
            fields[section].add(resolved)
        elif isinstance(key, ast.JoinedStr):
            patterns[target].add("".join(
                part.value if isinstance(part, ast.Constant) else "*" for part in key.values
            ))
        else:
            opaque.add(target)


def clean_database(db, registry, *, remove=None):
    modules = tuple(registry.modules)
    if remove is None and (
        not modules or getattr(registry, "_initial_registration", False)
        or getattr(registry, "secure_boot", False)
    ):
        raise RuntimeError("Module registry is incomplete")
    fields = defaultdict(set)
    patterns = defaultdict(set)
    opaque = {resolve_database_owner(type(lib).__name__) for lib in registry.libraries}
    configs = {}
    for module in modules:
        owner = resolve_database_owner(type(module).__name__)
        if remove is None:
            _scan(module, fields, patterns, opaque)
        else:
            opaque.add(owner)
        config = getattr(module, "config", None)
        if isinstance(config, loader.ModuleConfig):
            configs[owner] = set(config.keys())
    fields[loader.MODULE_ORIGINS_OWNER].update(
        (loader.MODULE_ORIGINS_KEY, loader.UNLOADED_MODULES_KEY)
    )
    selected = None if remove is None else set(remove) & loader.get_unloaded_modules(db)
    changes = {}
    for name, state in db.items():
        if not isinstance(name, str) or not isinstance(state, dict):
            continue
        owner = resolve_database_owner(name)
        if owner == "feroku" or owner.startswith(("feroku.", "__")) or name.isdecimal():
            continue
        if selected is not None:
            if name in selected and owner not in fields and owner not in opaque and not loader._module_source_files(name):
                changes[name] = None
            continue
        if owner not in fields and owner not in opaque:
            changes[name] = None
            continue
        updated = {}
        for key, value in state.items():
            if key == "__config__" and owner in configs and isinstance(value, dict):
                updated[key] = {k: v for k, v in value.items() if k in configs[owner]}
            elif owner in opaque or key in fields[owner] or any(
                fnmatch.fnmatchcase(str(key), pattern) for pattern in patterns[owner]
            ):
                updated[key] = value
        if updated != state:
            changes[name] = updated
    if not changes:
        return 0
    original = dict(db)
    try:
        for name, state in changes.items():
            if state is None:
                del db[name]
            else:
                dict.__setitem__(db, name, state)
        if not db.save():
            raise OSError("Database save failed")
    except Exception:
        dict.update(db, original)
        raise
    return len(changes)
