# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

"""Database compatibility for Feroku, Heroku, Hikka, and Ataraxia.

The database is normalized when it is read or restored. Runtime reads and writes
through legacy owners are also redirected, so modules written for another fork
see the same values as native Feroku modules.
"""

_PROJECT_NAMES = ("hikka", "heroku", "ataraxia")

_MODULE_OWNER_ALIASES = {
    "hikkabackupmod": "Backup",
    "herokubackupmod": "Backup",
    "ataraxiabackupmod": "Backup",
    "hikkaconfigmod": "Config",
    "herokuconfigmod": "Config",
    "ataraxiaconfigmod": "Config",
    "evaluator": "Executor",
    "executormod": "Executor",
    "terminalmod": "Executor",
    "info": "FInfo",
    "infomod": "FInfo",
    "ferokuinfomod": "FInfo",
    "hikkainfomod": "FInfo",
    "herokuinfomod": "FInfo",
    "ataraxiainfomod": "FInfo",
    "finfomod": "FInfo",
    "loader": "Installer",
    "loadermod": "Installer",
    "hikkasecuritymod": "Security",
    "herokusecuritymod": "Security",
    "ataraxiasecuritymod": "Security",
    "coremod": "Settings",
    "hikkasettingsmod": "Settings",
    "herokusettingsmod": "Settings",
    "ataraxiasettingsmod": "Settings",
    "testmod": "Tester",
    "updatermod": "Restart",
}

_DATABASE_KEY_ALIASES = {
    ("Restart", "selfupdatemsg"): "restart_message",
    ("Restart", "restart_ts"): "restart_started",
    ("Restart", "upd_msg"): "restart_message",
}

_SYSTEM_OPTIONS = {
    "Backup": (),
    "Config": ("CONFIG_EMOJI",),
    "Executor": (
        "FLOOD_WAIT_PROTECT", "COMMAND_PROTECT", "EXTRA_PATH", "LOAD_ALIASES",
        "EVAL_DEBUG_LOOP",
    ),
    "Help": (
        "CORE_EMOJI", "EXTERNAL_EMOJI", "EMPTY_EMOJI", "DESCRIPTION_EMOJI",
        "COMMAND_EMOJI", "INLINE_EMOJI", "BANNER_URL", "QUOTE_MEDIA",
        "INVERT_MEDIA", "SHOW_MODULE_PREVIEW",
    ),
    "Installer": ("MODULE_REPOSITORIES", "SHOW_MODULE_PREVIEW", "COMMAND_EMOJI"),
    "Restart": (),
    "Security": (),
    "Settings": ("ALLOW_NONSTANDARD_PREFIXES", "ALIAS_EMOJI", "KEEP_MESSAGE_STATE"),
    "Tester": (
        "FORCE_SEND_ALL", "LOG_LEVEL", "IGNORE_COMMON", "DISABLE_INTERNET_WARNING",
        "CUSTOM_MESSAGE", "PING_HINT", "PING_EMOJI", "BANNER_URL", "QUOTE_MEDIA",
        "RICH_LOGS", "INVERT_MEDIA",
    ),
    "Translator": ("ONLY_TEXT",),
}

_CONFIG_KEY_ALIASES = {
    "Installer": {"SHOW_BANNER": "SHOW_MODULE_PREVIEW"},
    "Config": {"CFG_EMOJI": "CONFIG_EMOJI"},
    "Help": {
        "PLAIN_EMOJI": "EXTERNAL_EMOJI",
        "DESC_ICON": "DESCRIPTION_EMOJI",
        "MEDIA_QUOTE": "QUOTE_MEDIA",
        "SHOW_PREVIEW_IN_HELP": "SHOW_MODULE_PREVIEW",
    },
    "Settings": {"ALLOW_NONSTANDART_PREFIXES": "ALLOW_NONSTANDARD_PREFIXES"},
    "Tester": {
        "TGLOG_LEVEL": "LOG_LEVEL",
        "DISABLE_INTERNET_WARN": "DISABLE_INTERNET_WARNING",
        "CUSTOM_MESSAGE1": "CUSTOM_MESSAGE",
        "CUSTOM_MESSAGE_1": "CUSTOM_MESSAGE",
        "HINT": "PING_HINT",
        "MEDIA_QUOTE": "QUOTE_MEDIA",
    },
    "FInfo": {"CUSTOM_MESSAGE1": "custom_message", "CUSTOM_MESSAGE_1": "custom_message"},
}

_REPOSITORY_KEYS = ("MODULE_REPOSITORIES", "MODULES_REPO", "ADDITIONAL_REPOS")


def resolve_database_owner(owner):
    if not isinstance(owner, str):
        return owner

    owner_folded = owner.casefold()
    for project in _PROJECT_NAMES:
        if owner_folded == project or owner_folded.startswith(f"{project}."):
            return f"feroku{owner[len(project):]}"

    return _MODULE_OWNER_ALIASES.get(owner_folded, owner)


def resolve_database_location(owner, key):
    owner = resolve_database_owner(owner)
    if isinstance(key, str):
        key = _DATABASE_KEY_ALIASES.get((owner, key), key)
    return owner, key


def _as_repository_list(value):
    if value is None:
        return []
    values = value if isinstance(value, (list, tuple, set)) else [value]
    result = []
    for item in values:
        if not isinstance(item, str):
            continue
        item = item.strip()
        if item.endswith("/full.txt"):
            item = item[:-9]
        if item and item not in result:
            result.append(item)
    return result


def normalize_module_config(owner, value):
    if not isinstance(value, dict):
        return value

    owner = resolve_database_owner(owner)
    aliases = _CONFIG_KEY_ALIASES.get(owner, {})
    options = _SYSTEM_OPTIONS.get(owner, ())
    if owner in _SYSTEM_OPTIONS:
        options = (*options, "RICH_MODE")

    result = {}
    repositories = {}
    for key, item in value.items():
        upper = key.upper() if isinstance(key, str) else key
        if owner == "Installer" and upper in _REPOSITORY_KEYS:
            repositories.setdefault(upper, []).extend(_as_repository_list(item))
            continue
        target = upper if upper in options else aliases.get(upper, key)
        if key == target or target not in result:
            result[target] = item

    if repositories:
        result["MODULE_REPOSITORIES"] = list(dict.fromkeys(
            url for key in _REPOSITORY_KEYS for url in repositories.get(key, ())
        ))
    return result


def normalize_database_value(owner, key, value):
    owner, key = resolve_database_location(owner, key)
    if key == "__config__":
        value = normalize_module_config(owner, value)
    return owner, key, value


def normalize_module_origins(value):
    if not isinstance(value, dict):
        return {}
    result = {}
    for class_name, url in value.items():
        if not isinstance(class_name, str) or not class_name.isidentifier():
            continue
        if not isinstance(url, str):
            continue
        url = url.strip()
        if url.startswith(("http://", "https://")):
            result[class_name] = url
    return result


def _merge_dicts(legacy, current):
    if not isinstance(legacy, dict):
        return current
    if not isinstance(current, dict):
        return legacy
    result = dict(legacy)
    for key, value in current.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            nested = dict(result[key])
            nested.update(value)
            result[key] = nested
        else:
            result[key] = value
    return result


def migrate_module_origin_storage(value):
    if not isinstance(value, dict):
        return value
    result = dict(value)
    installer = result.get("Installer")
    legacy = result.get("LoaderMod")
    current_present = isinstance(installer, dict) and "loaded_modules" in installer
    legacy_present = isinstance(legacy, dict) and "loaded_modules" in legacy
    if current_present or legacy_present:
        origins = normalize_module_origins(
            legacy.get("loaded_modules") if isinstance(legacy, dict) else None
        )
        origins.update(
            normalize_module_origins(
                installer.get("loaded_modules")
                if isinstance(installer, dict)
                else None
            )
        )
        installer = dict(installer) if isinstance(installer, dict) else {}
        installer["loaded_modules"] = origins
        result["Installer"] = installer
    if legacy_present:
        legacy = dict(legacy)
        legacy.pop("loaded_modules", None)
        if legacy:
            result["LoaderMod"] = legacy
        else:
            result.pop("LoaderMod", None)
    return result


def normalize_module_aliases(value):
    if not isinstance(value, dict):
        return {}
    aliases = {}
    for alias, command in value.items():
        if not isinstance(alias, str) or not isinstance(command, str):
            continue
        alias = alias.strip().lower()
        command = command.strip()
        if alias and command:
            aliases[alias] = command
    return aliases


def migrate_module_alias_storage(value):
    if not isinstance(value, dict):
        return value
    result = dict(value)
    aliases = {}
    owners = [
        owner
        for owner in result
        if isinstance(owner, str)
        and resolve_database_owner(owner) == "Settings"
    ]
    owners.sort(key=lambda owner: owner == "Settings")
    has_aliases = False
    current_aliases = None
    for owner in owners:
        section = result.get(owner)
        if not isinstance(section, dict) or "aliases" not in section:
            continue
        has_aliases = True
        normalized = normalize_module_aliases(section.get("aliases"))
        if owner == "Settings":
            current_aliases = normalized
        else:
            aliases.update(normalized)
        if owner != "Settings":
            section = dict(section)
            section.pop("aliases", None)
            if section:
                result[owner] = section
            else:
                result.pop(owner, None)
    if has_aliases:
        if current_aliases is not None:
            aliases.update(current_aliases)
        settings = result.get("Settings")
        settings = dict(settings) if isinstance(settings, dict) else {}
        settings["aliases"] = aliases
        result["Settings"] = settings
    return result


def _merge_forum_sections(*sections):
    merged = {}
    merged_cache = {}
    for section in sections:
        if not isinstance(section, dict):
            continue
        for key, item in section.items():
            if key != "forums_cache":
                merged[key] = item
                continue
            if not isinstance(item, dict):
                continue
            for channel, topics in item.items():
                if not isinstance(channel, str) or not isinstance(topics, dict):
                    continue
                merged_cache.setdefault(channel, {}).update(topics)

    canonical = {}
    for channel in (
        "hikka-userbot",
        "heroku-userbot",
        "ataraxia-userbot",
        "feroku-userbot",
    ):
        topics = merged_cache.get(channel)
        if isinstance(topics, dict):
            canonical.update(topics)
    if canonical:
        merged_cache["feroku-userbot"] = canonical
    if merged_cache:
        merged["forums_cache"] = merged_cache
    return merged


def _migrate_project_namespaces(result):
    forums = []
    for project in _PROJECT_NAMES:
        for key in list(result):
            if not isinstance(key, str):
                continue
            folded = key.casefold()
            if folded != project and not folded.startswith(f"{project}."):
                continue
            target = f"feroku{key[len(project):]}"
            legacy = result.pop(key)
            if target.casefold() == "feroku.forums":
                forums.append(legacy)
                continue
            result[target] = _merge_dicts(legacy, result.get(target))

    current_forums = result.get("feroku.forums")
    if forums or isinstance(current_forums, dict):
        result["feroku.forums"] = _merge_forum_sections(
            *forums,
            current_forums,
        )
    return result


def _migrate_combined_info(result):
    for owner in list(result):
        if not isinstance(owner, str) or owner.casefold() != "ataraxiainfomod":
            continue
        section = result.get(owner)
        if not isinstance(section, dict):
            continue
        help_section = {}
        if "hide" in section:
            help_section["hide"] = section["hide"]
        config = section.get("__config__")
        if isinstance(config, dict):
            shared = normalize_module_config("Help", config)
            help_config = {
                key: shared[key]
                for key in ("SHOW_MODULE_PREVIEW", "QUOTE_MEDIA", "RICH_MODE", "INVERT_MEDIA")
                if key in shared
            }
            if "help_banner_url" in config:
                help_config["BANNER_URL"] = config["help_banner_url"]
            if help_config:
                help_section["__config__"] = help_config
        if help_section:
            result["Help"] = _merge_dicts(help_section, result.get("Help"))
    return result


def _merge_module_sections(owner, legacy, current):
    merged = _merge_dicts(legacy, current)
    if owner != "Installer" or not isinstance(merged, dict):
        return merged

    repositories = []
    for section in (legacy, current):
        if not isinstance(section, dict):
            continue
        config = section.get("__config__")
        if isinstance(config, dict):
            repositories.extend(_as_repository_list(config.get("MODULE_REPOSITORIES")))
    if repositories:
        config = dict(merged.get("__config__", {}))
        config["MODULE_REPOSITORIES"] = list(dict.fromkeys(repositories))
        merged["__config__"] = config
    return merged


def _migrate_module_owners(result):
    for owner, section in list(result.items()):
        if isinstance(section, dict) and "__config__" in section:
            section = dict(section)
            section["__config__"] = normalize_module_config(
                owner,
                section["__config__"],
            )
            result[owner] = section

    result = _migrate_combined_info(result)
    for owner in list(result):
        if not isinstance(owner, str):
            continue
        target = _MODULE_OWNER_ALIASES.get(owner.casefold())
        if not target or owner == target:
            continue
        legacy = result.pop(owner)
        result[target] = _merge_module_sections(
            target,
            legacy,
            result.get(target),
        )

    return result


def _migrate_database_keys(result):
    for (owner, legacy_key), current_key in _DATABASE_KEY_ALIASES.items():
        section = result.get(owner)
        if not isinstance(section, dict) or legacy_key not in section:
            continue
        section = dict(section)
        section.setdefault(current_key, section[legacy_key])
        section.pop(legacy_key, None)
        result[owner] = section
    return result


def migrate_database_items(value):
    if not isinstance(value, dict):
        return value

    result = _migrate_project_namespaces(dict(value))
    result = migrate_module_origin_storage(result)
    result = migrate_module_alias_storage(result)
    result = _migrate_module_owners(result)
    return _migrate_database_keys(result)


def prepare_backup_database(value):
    if not isinstance(value, dict):
        return value
    result = migrate_database_items(value)
    for owner, section in result.items():
        if isinstance(owner, str) and owner.casefold() == "feroku.inline" and isinstance(section, dict):
            result[owner] = {
                key: item for key, item in section.items()
                if not isinstance(key, str) or key.casefold() != "bot_token"
            }
    return result
