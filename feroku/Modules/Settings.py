# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

from telethon.tl.types import Message

from .. import system_ui, loader, main, utils

@loader.tds
class Settings(loader.Module):
    """Control core Feroku settings."""

    strings = {
        "name": "Settings",
        "what_prefix": "<b>What should the prefix be set to?</b>",
        "prefix_incorrect": "<b>Prefix must be one symbol in length</b>",
        "primary_owner_only": "<b>Only the primary owner can change the main prefix</b>",
        "prefix_set": "<b>Command prefix updated</b>\n<blockquote><b>Current:</b> <code>{newprefix}</code>\n<b>Restore:</b> <code>{newprefix}prefix {oldprefix}</code></blockquote>",
        "alias_created": "<b>Alias created. Access it with</b> <code>{}</code>",
        "aliases_created": "<b>Added {count} aliases:</b>\n<blockquote expandable>{aliases}</blockquote>",
        "aliases_created_line": "{aliases} for {command}",
        "no_command": "<b>Command</b> <code>{}</code> <b>does not exist</b>",
        "alias_exists": "<b>Alias</b> <code>{alias}</code> <b>already exists for command</b> <code>{command}</code>",
        "alias_args": "<b>You must provide a command and the alias for it</b>",
        "delalias_args": "<b>You must provide the alias name</b>",
        "alias_removed": "<b>Alias</b> <code>{}</code> <b>removed</b>.",
        "aliases_removed": "<b>Removed {count} aliases:</b>\n<blockquote expandable>{aliases}</blockquote>",
        "aliases_cleared": "<b>All aliases removed</b>.",
        "aliases_save_failed": "<b>Aliases could not be saved to the database.</b>",
        "aliases_list": "<b>Current aliases: {count}</b>\n<blockquote expandable>{aliases}</blockquote>",
        "aliases_list_line": "{emoji} <code>{prefix}{alias}</code> = <code>{prefix}{command}</code>",
        "aliases_empty": "<b>No aliases configured</b>",
        "no_alias": "<b>Alias</b> <code>{}</code> <b>does not exist</b>",
        "alias_emoji_doc": "Alias symbol",
        "allow_nonstandart_prefixes_doc": "Allow prefixes longer than one symbol",
        "rich_mode_doc": "Render Settings lists as Rich messages",
        "keep_message_state_doc": "Keep the command message state when supported",
    }

    def __init__(self):
        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "ALLOW_NONSTANDARD_PREFIXES",
                False,
                lambda: self.strings["allow_nonstandart_prefixes_doc"],
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "ALIAS_EMOJI",
                "→",
                lambda: self.strings["alias_emoji_doc"],
            ),
            loader.ConfigValue(
                "RICH_MODE",
                True,
                lambda: self.strings["rich_mode_doc"],
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "KEEP_MESSAGE_STATE",
                True,
                lambda: self.strings["keep_message_state_doc"],
                validator=loader.validators.Boolean(),
            ),
        )

    @loader.command(aliases=["aliases"])
    async def alias(self, message: Message):
        """Show all current aliases."""
        aliases = self.get("aliases", {})
        if not isinstance(aliases, dict) or not aliases:
            await system_ui.answer(self, message, self.strings["aliases_empty"])
            return

        prefix = utils.escape_html(self.get_prefix())
        lines = [
            self.strings["aliases_list_line"].format(
                emoji=self.config["ALIAS_EMOJI"],
                prefix=prefix,
                alias=utils.escape_html(alias),
                command=utils.escape_html(command),
            )
            for alias, command in sorted(
                aliases.items(),
                key=lambda item: str(item[0]).lower(),
            )
            if isinstance(alias, str) and isinstance(command, str)
        ]
        if not lines:
            await system_ui.answer(self, message, self.strings["aliases_empty"])
            return

        if self.config["RICH_MODE"]:
            await utils.answer_with_media_fallback(
                message,
                rich_message=(
                    f"<h1>Aliases: {len(lines)}</h1>"
                    "<details><summary>Commands</summary>"
                    + "".join(f"<p>{line}</p>" for line in lines)
                    + "</details>"
                ),
            )
            return

        await system_ui.answer(self,
            message,
            self.strings["aliases_list"].format(
                count=len(lines),
                aliases="\n".join(lines),
            ),
        )

    @loader.command(aliases=["setprefix"])
    async def prefix(self, message: Message):
        """<prefix> - Set the primary owner's command prefix."""
        if message.sender_id != self.tg_id:
            await system_ui.answer(self, message, self.strings["primary_owner_only"])
            return

        args = utils.get_args(message)
        if not args:
            await system_ui.answer(self, message, self.strings["what_prefix"])
            return

        prefix = args[0]
        if (
            len(args) != 1
            or not prefix
            or any(character.isspace() for character in prefix)
            or (
                len(prefix) != 1
                and not self.config["ALLOW_NONSTANDARD_PREFIXES"]
            )
        ):
            await system_ui.answer(self, message, self.strings["prefix_incorrect"])
            return

        oldprefix = utils.escape_html(self.get_prefix())
        self._db.set(main.__name__, "command_prefix", prefix)
        self._client.command_prefix = prefix
        await system_ui.answer(self,
            message,
            self.strings["prefix_set"].format(
                newprefix=utils.escape_html(prefix),
                oldprefix=oldprefix,
            ),
        )

    @loader.command()
    async def rich(self, message: Message):
        """Manage Rich messages for all system modules."""
        text, rows = self._rich_panel()
        await system_ui.form(self, text, message, reply_markup=rows, force_me=True)

    def _rich_options(self):
        for module in self.allmodules.modules:
            if not module.__origin__.startswith("<core"):
                continue
            for key in ("RICH_MODE", "RICH_LOGS"):
                if key in getattr(module, "config", {}):
                    yield module, key

    def _rich_panel(self):
        states = {module.config[key] for module, key in self._rich_options()}
        state = "Mixed" if len(states) > 1 else "Enabled" if True in states else "Disabled"
        buttons = [
            {
                "text": "Enable" if enabled else "Disable",
                "callback": self._toggle_rich,
                "args": (enabled,),
                "style": "success" if enabled else "danger",
            }
            for enabled in (True, False)
            if states != {enabled}
        ]
        return f"<b>Rich messages</b>\n<blockquote>{state}</blockquote>", [buttons]

    async def _toggle_rich(self, call, enabled):
        self.set("GLOBAL_RICH", bool(enabled))
        for module, key in self._rich_options():
            module.config[key] = enabled
            module.pointer("__config__", {})[key] = enabled
        text, rows = self._rich_panel()
        await system_ui.edit(self, call, text, reply_markup=rows)

    @loader.command()
    async def addalias(self, message: Message):
        """<alias> <command> - Add one or more command aliases."""
        args_raw = utils.get_args_raw(message)
        if not args_raw:
            await system_ui.answer(self, message, self.strings["alias_args"])
            return

        import keyword

        def parse_alias_line(line: str) -> tuple[list[str], str] | None:
            line = line.strip()
            if not line:
                return None

            if "&&" in line:
                parts = line.split("&&", 1)
                alias_part, command_part = parts[0].strip(), parts[1].strip()
                aliases = [a.strip().lower() for a in alias_part.split(",") if a.strip()]
                return (aliases, command_part) if aliases and command_part else None
            elif "," in line:
                parts = [part.strip() for part in line.split(",")]
                if parts:
                    last = parts[-1].split(maxsplit=1)
                    if len(last) >= 2:
                        aliases = [part.lower() for part in parts[:-1] if part]
                        aliases.append(last[0].lower())
                        return aliases, last[1]
            else:
                args = line.split(maxsplit=1)
                if len(args) >= 2:
                    return [args[0].lower()], args[1]
            return None

        alias_lines = []
        lines = args_raw.splitlines()

        for line_idx, line in enumerate(lines):
            is_new_alias = False
            parsed_aliases = None
            parsed_cmd = None
            parsed_rest = None

            stripped_line = line.strip()
            if stripped_line:
                parsed = parse_alias_line(line)
                if parsed:
                    aliases, command = parsed
                    command_parts = command.split(maxsplit=1)
                    cmd = command_parts[0]
                    rest = command_parts[1] if len(command_parts) > 1 else None

                    first_word = stripped_line.split()[0] if stripped_line else ""
                    is_valid_candidate = (
                        not line.startswith(" ")
                        and not line.startswith("\t")
                        and not keyword.iskeyword(first_word)
                        and all(c.isalnum() or c in "_-" for c in first_word)
                    )

                    if is_valid_candidate and cmd in self.allmodules.commands:
                        is_new_alias = True
                        parsed_aliases = aliases
                        parsed_cmd = cmd
                        parsed_rest = rest

            if line_idx == 0:
                parsed = parse_alias_line(line)
                if not parsed:
                    await system_ui.answer(self, message, self.strings["alias_args"])
                    return
                aliases, command = parsed
                command_parts = command.split(maxsplit=1)
                cmd = command_parts[0]
                rest = command_parts[1] if len(command_parts) > 1 else None

                if cmd not in self.allmodules.commands:
                    await system_ui.answer(self,
                        message,
                        self.strings["no_command"].format(utils.escape_html(cmd)),
                    )
                    return

                alias_lines.append((aliases, cmd, rest))
            else:
                if is_new_alias:
                    alias_lines.append((parsed_aliases, parsed_cmd, parsed_rest))
                else:
                    if alias_lines:
                        aliases, cmd, rest = alias_lines[-1]
                        if rest is None:
                            new_rest = line
                        else:
                            new_rest = rest + "\n" + line
                        alias_lines[-1] = (aliases, cmd, new_rest)

        if not alias_lines:
            await system_ui.answer(self, message, self.strings["alias_args"])
            return

        added_lines = []
        skipped_lines = []
        planned_aliases = {}
        stored_aliases = {**self.get("aliases", {})}

        for aliases, cmd, rest in alias_lines:
            target = f"{cmd} {rest}" if rest else cmd
            added_aliases = []

            for alias in aliases:
                if alias in self.allmodules.aliases:
                    skipped_lines.append(
                        self.strings["alias_exists"].format(
                            alias=utils.escape_html(alias),
                            command=utils.escape_html(self.allmodules.aliases[alias]),
                        )
                    )
                    continue

                if alias in planned_aliases:
                    skipped_lines.append(
                        self.strings["alias_exists"].format(
                            alias=utils.escape_html(alias),
                            command=utils.escape_html(planned_aliases[alias]),
                        )
                    )
                    continue

                if not self.allmodules.add_alias(alias, cmd, rest):
                    await system_ui.answer(self,
                        message,
                        self.strings["no_command"].format(utils.escape_html(cmd)),
                    )
                    return

                stored_aliases[alias] = target
                planned_aliases[alias] = target
                added_aliases.append(alias)

            if added_aliases:
                added_lines.append((added_aliases, target))

        if added_lines:
            if not self.set("aliases", stored_aliases):
                await system_ui.answer(self, message, self.strings["aliases_save_failed"])
                return

        if len(added_lines) == 1 and len(added_lines[0][0]) == 1 and not skipped_lines:
            await system_ui.answer(self,
                message,
                self.strings["alias_created"].format(
                    utils.escape_html(added_lines[0][0][0])
                ),
            )
            return

        added_count = sum(len(aliases) for aliases, _ in added_lines)
        response = []

        if added_lines:
            response.append(
                self.strings["aliases_created"].format(
                    count=added_count,
                    aliases="\n".join(
                        self.strings["aliases_created_line"].format(
                            aliases=utils.escape_html(", ".join(aliases)),
                            command=utils.escape_html(target),
                        )
                        for aliases, target in added_lines
                    ),
                )
            )

        response.extend(skipped_lines)

        await system_ui.answer(self, message, "\n\n".join(response))

    @loader.command()
    async def delalias(self, message: Message):
        """<alias or --clear> - Remove aliases or clear all aliases."""
        args_raw = utils.get_args_raw(message)

        if not args_raw:
            await system_ui.answer(self, message, self.strings["delalias_args"])
            return

        if args_raw.strip() in {"-c", "--clear"}:
            self.allmodules.aliases.clear()
            if not self.set("aliases", {}):
                await system_ui.answer(self, message, self.strings["aliases_save_failed"])
                return
            await system_ui.answer(self, message, self.strings["aliases_cleared"])
            return

        aliases = []
        seen_aliases = set()
        for line in args_raw.splitlines():
            for alias in line.split(","):
                alias = alias.lower().strip()
                if alias and alias not in seen_aliases:
                    aliases.append(alias)
                    seen_aliases.add(alias)

        if not aliases:
            await system_ui.answer(self, message, self.strings["delalias_args"])
            return

        current = self.get("aliases", {})
        removed_aliases = []
        missed_aliases = []

        for alias in aliases:
            if not self.allmodules.remove_alias(alias):
                missed_aliases.append(alias)
                continue

            current.pop(alias, None)
            removed_aliases.append(alias)

        if removed_aliases:
            if not self.set("aliases", current):
                await system_ui.answer(self, message, self.strings["aliases_save_failed"])
                return

        if len(removed_aliases) == 1 and not missed_aliases:
            await system_ui.answer(self,
                message,
                self.strings["alias_removed"].format(
                    utils.escape_html(removed_aliases[0])
                ),
            )
            return

        response = []
        if removed_aliases:
            response.append(
                self.strings["aliases_removed"].format(
                    count=len(removed_aliases),
                    aliases=utils.escape_html(", ".join(removed_aliases)),
                )
            )

        response.extend(
            self.strings["no_alias"].format(utils.escape_html(alias))
            for alias in missed_aliases
        )

        await system_ui.answer(self,
            message,
            "\n\n".join(response),
        )
