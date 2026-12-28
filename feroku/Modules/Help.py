# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

import asyncio
import difflib
import inspect
import logging
import re

from telethon.tl.types import Message
from telethon.types import InputMediaWebPage

from .. import system_ui, loader, utils

logger = logging.getLogger(__name__)

@loader.tds
class Help(loader.Module):
    """Show help for modules and commands."""

    strings = {
        "name": "Help",
        "undoc": "No docs",
        "unknown_module": "ERROR",
        "no_mod": "<b>Specify at least one module.</b>",
        "hidden_shown": "<b>Help visibility updated</b>\n<blockquote>Hidden: {hidden}\nShown: {shown}</blockquote>",
        "all_header": "<b>Available {} modules</b>",
        "help_lib": "<b>Package</b> <code>{}</code> <b>is a library.</b>\n<b>Libraries do not have descriptions...</b>",

        "show_preview_in_help": "Show # meta banner in help preview [module]",
        "core_notice": "<blockquote>Core module</blockquote>",
        "developer": "<b>Developer:</b> {}",
        "core_emoji_doc": "Core module symbol",
        "plain_emoji_doc": "External module symbol",
        "empty_emoji_doc": "Module without commands symbol",
        "desc_icon_doc": "Module description symbol",
        "command_emoji_doc": "Command symbol",
        "inline_emoji_doc": "Inline command symbol",
        "banner_url_doc": "Banner for .help",
        "media_quote_doc": "Quote the help banner",
        "invert_media_doc": "Invert the help banner",
        "rich_mode_doc": "Render help as a Rich message",
        "rich_commands": "Commands",
        "rich_placeholders": "Placeholders",
        "rich_core": "Core modules",
        "rich_modules": "External modules",
        "not_exact": "\n<blockquote>An exact command match was not found.</blockquote>",
        "partial_load": "<i>Modules are still loading.</i>",
    }

    def __init__(self):
        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "CORE_EMOJI",
                "→",
                lambda: self.strings["core_emoji_doc"],
            ),
            loader.ConfigValue(
                "EXTERNAL_EMOJI",
                "→",
                lambda: self.strings["plain_emoji_doc"],
            ),
            loader.ConfigValue(
                "EMPTY_EMOJI",
                "→",
                lambda: self.strings["empty_emoji_doc"],
            ),
            loader.ConfigValue(
                "DESCRIPTION_EMOJI",
                "→",
                lambda: self.strings["desc_icon_doc"],
            ),
            loader.ConfigValue(
                "COMMAND_EMOJI",
                "→",
                lambda: self.strings["command_emoji_doc"],
            ),
            loader.ConfigValue(
                "INLINE_EMOJI",
                "→",
                lambda: self.strings["inline_emoji_doc"],
            ),
            loader.ConfigValue(
                "BANNER_URL",
                None,
                lambda: self.strings["banner_url_doc"],
                validator=loader.validators.RandomLink(),
            ),
            loader.ConfigValue(
                "QUOTE_MEDIA",
                "False",
                lambda: self.strings["media_quote_doc"],
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "INVERT_MEDIA",
                "False",
                lambda: self.strings["invert_media_doc"],
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "SHOW_MODULE_PREVIEW",
                True,
                lambda: self.strings["show_preview_in_help"],
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "RICH_MODE",
                True,
                lambda: self.strings["rich_mode_doc"],
                validator=loader.validators.Boolean(),
            ),
        )

    def _module_emoji(self, module) -> str:
        return self.config[
            "CORE_EMOJI" if module.__origin__.startswith("<core") else "EXTERNAL_EMOJI"
        ]

    def find_aliases(self, command: str) -> list:
        return loader.command_aliases(self.allmodules.commands[command])

    async def modhelp(self, message: Message, args: str):
        exact = True
        if not (module := self.lookup(args)):
            if method := self.allmodules.dispatch(
                args.lower().strip(self.get_prefix())
            )[1]:
                module = method.__self__
            else:
                module = self.lookup(
                    next(
                        (
                            reversed(
                                sorted(
                                    [
                                        module.strings["name"]
                                        for module in self.allmodules.modules
                                    ],
                                    key=lambda x: difflib.SequenceMatcher(
                                        None,
                                        args.lower(),
                                        x,
                                    ).ratio(),
                                )
                            )
                        ),
                        None,
                    )
                )

                exact = False

        try:
            name = module.strings("name")
        except (KeyError, AttributeError):
            name = getattr(module, "name", self.strings["unknown_module"])

        if isinstance(module, loader.Library):
            return await system_ui.answer(self, message, self.strings["help_lib"].format(name))

        title = utils.escape_html(name.strip())
        if not self.config["RICH_MODE"]:
            title = f"<b>Module</b> <code>{title}</code>"
        if hasattr(module, "__version__"):
            title += " (v" + ".".join(map(str, module.__version__)) + ")"
        description = ""
        if module.__doc__:
            description = f"<i>{utils.escape_html(inspect.getdoc(module))}</i>"

        commands = {
            key: func
            for key, func in module.commands.items()
            if await self.allmodules.check_security(message, func)
        }
        lines = system_ui.module_commands(
            commands, getattr(module, "inline_handlers", {}), self.get_prefix(),
            self.inline.bot_username, self.config, self.strings["undoc"],
        )
        source = getattr(module, "__source__", None) or ""
        developer = re.search(r"# ?meta developer: ?(.+)", source)
        credit = (
            self.strings["developer"].format(system_ui.developer_text(developer[1]))
            if developer else ""
        )
        placeholders = list(utils.help_placeholders(module.__class__.__name__, self))
        banner = system_ui.module_banner(source) if self.config["SHOW_MODULE_PREVIEW"] else None
        notice = self.strings["not_exact"] if not exact else ""
        if module.__origin__.startswith("<core"):
            notice += self.strings["core_notice"]
        plain = f"<b>{title}</b>" if self.config["RICH_MODE"] else title
        if description:
            plain += f'\n{self.config["DESCRIPTION_EMOJI"]} {description}'
        if lines:
            plain += "<blockquote expandable>" + "\n".join(lines) + "</blockquote>"
        if placeholders:
            plain += "<blockquote expandable>" + "\n".join(placeholders) + "</blockquote>"
        plain += credit + notice

        if self.config["RICH_MODE"]:
            card = system_ui.module_card(
                self.strings, title, description, lines,
                placeholders, credit, banner, notice=notice,
            )
            await system_ui.show_module_card(message, card, plain)
            return

        banner_kwargs = (
            {"file": InputMediaWebPage(banner, optional=True), "invert_media": True}
            if banner else {}
        )
        await utils.answer_with_media_fallback(message, plain, **banner_kwargs)

    @loader.command()
    async def helphide(self, message: Message):
        """<modules> - Toggle modules in the main help list."""
        modules = utils.get_args(message)
        if not modules:
            await system_ui.answer(self, message, self.strings["no_mod"])
            return

        currently_hidden = list(self.get("hide", []))
        hidden = []
        shown = []
        for name in modules:
            module = self.lookup(name)
            if not module:
                continue
            class_name = module.__class__.__name__
            if class_name in currently_hidden:
                currently_hidden.remove(class_name)
                shown.append(class_name)
            else:
                currently_hidden.append(class_name)
                hidden.append(class_name)
        self.set("hide", currently_hidden)
        await system_ui.answer(self,
            message,
            self.strings["hidden_shown"].format(
                hidden=utils.escape_html(", ".join(hidden) or "none"),
                shown=utils.escape_html(", ".join(shown) or "none"),
            ),
        )

    @loader.command()
    async def help(self, message: Message):
        """[module] - Show help for modules and commands."""
        args = utils.get_args_raw(message)
        force = False
        if "-f" in args:
            args = args.replace(" -f", "").replace("-f", "")
            force = True

        banner = str(self.config["BANNER_URL"])

        if self.config["BANNER_URL"] and self.config["QUOTE_MEDIA"] is True:
            banner = InputMediaWebPage(str(self.config["BANNER_URL"]))

        if (
            self.config["BANNER_URL"] and self.client.feroku_me.premium is False
        ):
            banner = InputMediaWebPage(str(self.config["BANNER_URL"]))

        if not self.config["BANNER_URL"]:
            banner = None

        only_core = False
        if "-c" in args:
            args = args.replace(" -c", "").replace("-c", "")
            only_core = True
            force = True

        only_loaded = False
        if "-l" in args:
            args = args.replace(" -l", "").replace("-l", "")
            only_loaded = True
            force = True

        if args:
            await self.modhelp(message, args)
            return

        rich = self.config["RICH_MODE"]
        plain_ = []
        core_ = []
        plain_empty = []
        core_empty = []

        for mod in self.allmodules.modules:
            if not hasattr(mod, "commands"):
                logger.debug("Module %s is not inited yet", mod.__class__.__name__)
                continue
            if mod.__class__.__name__ in self.get("hide", []) and not force:
                continue

            try:
                name = mod.strings["name"]
            except KeyError:
                name = getattr(mod, "name", self.strings["unknown_module"])

            core = mod.__origin__.startswith("<core")
            placeholders = utils.module_placeholders(mod.__class__.__name__)

            if (
                not getattr(mod, "commands", None)
                and not getattr(mod, "inline_handlers", None)
                and not getattr(mod, "callback_handlers", None)
                and not placeholders
            ):
                target = core_empty if core else plain_empty
                label = f"{self.config['EMPTY_EMOJI']} {utils.escape_html(name)}"
                target.append(
                    f"<p><b>{label}</b></p>" if rich
                    else f"{self.config['EMPTY_EMOJI']} <code>{utils.escape_html(name)}</code>"
                )
                continue

            commands = [
                command_name
                for command_name, func in mod.commands.items()
                if await self.allmodules.check_security(message, func) or force
            ]

            if force:
                inline_commands = list(mod.inline_handlers)
            else:
                results = await asyncio.gather(
                    *(
                        self.inline.check_inline_security(
                            func=func,
                            user=(
                                message.sender_id
                                if not message.out
                                else self._client.tg_id
                            ),
                        )
                        for func in mod.inline_handlers.values()
                    )
                )
                inline_commands = [
                    command_name
                    for command_name, passed in zip(
                        mod.inline_handlers.keys(),
                        results,
                    )
                    if passed is True
                ]

            if not (commands or inline_commands or placeholders):
                continue

            icon = self._module_emoji(mod)
            name = utils.escape_html(name)
            inline_icon = self.config["INLINE_EMOJI"]
            fields = ["{" + utils.escape_html(key) + "}" for key in placeholders]
            if rich:
                actions = [f"<code>{utils.escape_html(self.get_prefix() + cmd)}</code>" for cmd in commands]
                actions.extend(
                    f"{inline_icon} <code>@{utils.escape_html(self.inline.bot_username)} {utils.escape_html(cmd)}</code>"
                    for cmd in inline_commands
                )
                tmp = f"<p><b>{icon} {name}</b> " + " ".join(actions + fields) + "</p>"
            else:
                actions = [utils.escape_html(cmd) for cmd in commands]
                actions.extend(f"{inline_icon} {utils.escape_html(cmd)}" for cmd in inline_commands)
                tmp = f"{icon} <code>{name}</code>: ( " + " | ".join(actions + fields) + " )"
            (core_ if core else plain_).append(tmp)

        for collection in (plain_, core_, plain_empty, core_empty):
            collection.sort(key=str.lower)

        if only_core:
            entries = core_ + core_empty
        elif only_loaded:
            entries = plain_ + plain_empty
        else:
            entries = core_ + plain_ + core_empty + plain_empty

        available = len(entries)
        if not self.lookup("Installer").fully_loaded:
            entries.append(self.strings["partial_load"])

        reply = self.strings["all_header"].format(available)
        if self.config["RICH_MODE"]:
            core_entries = core_ + core_empty
            external_entries = plain_ + plain_empty
            if only_core:
                sections = [(self.strings["rich_core"], core_entries)]
            elif only_loaded:
                sections = [(self.strings["rich_modules"], external_entries)]
            else:
                sections = [
                    (self.strings["rich_core"], core_entries),
                    (self.strings["rich_modules"], external_entries),
                ]
            rich_message = (
                (
                    f'<figure><img src="{utils.escape_html(str(self.config["BANNER_URL"]))}"/></figure>'
                    if self.config["BANNER_URL"]
                    else ""
                )
                + reply
                + "".join(
                    f"<details><summary>{title}</summary>"
                    + "".join(content)
                    + "</details>"
                    for title, content in sections
                    if content
                )
                + (
                    f"<p>{self.strings['partial_load']}</p>"
                    if not self.lookup("Installer").fully_loaded
                    else ""
                )
            )
            await utils.answer_with_media_fallback(
                message,
                rich_message=system_ui.copy_codes(rich_message),
            )
            return

        module_list = "\n".join(entries)
        await utils.answer_with_media_fallback(
            message,
            f"{reply}\n<blockquote expandable>{module_list}</blockquote>",
            file=banner,
            invert_media=self.config["INVERT_MEDIA"],
        )
