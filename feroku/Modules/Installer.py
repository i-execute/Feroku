# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

# (c) Dan Gazizullin, 2021-2023. This file is part of the Hikka Userbot: github.com/hikariatama/Hikka

from pathlib import Path
import ast
import asyncio
import contextlib
import difflib
import importlib
import inspect
import io
import logging
import os
import re
import requests
import subprocess
import sys
import uuid
from importlib.machinery import ModuleSpec
from urllib.parse import unquote, urlparse

from telethon.tl.custom import Message
from telethon.tl.types import InputMediaWebPage
from telethon.errors.rpcerrorlist import MediaCaptionTooLongError

from .. import system_ui, loader, main, utils
from .._compat import is_project_import, match_legacy_minimum
from ..inline.types import InlineCall
from ..types import CoreOverwriteError, CoreUnloadError

logger = logging.getLogger(__name__)

class ModuleInstallError(RuntimeError):
    pass

@loader.tds
class Installer(loader.Module):
    """Install, unload, and export Feroku modules."""

    strings = {
        "name": "Installer",
        "link": "<b>File of</b> {class_name}\n\n<b>{prefix}lm in reply to this message to install</b>\n\n<code>{prefix}dlm {url}</code>{not_exact}",
        "file": "<b>File of</b> {class_name}\n\n<b>{prefix}lm in reply to this message to install</b>{not_exact}",
        "loading_module_via_file": "<b>Installing module</b>",
        "ml_load_module": "<b>Preparing module file</b>",
        "no_ml": "<b>Module</b> <code>{}</code> <b>cannot be exported as a file</b>",
        "not_exact": "\n<blockquote>No exact match has been found, so the closest result is shown instead</blockquote>",
        "args": "<b>You must specify arguments</b>",
        "provide_module": "<b>Provide a module to load</b>",
        "bad_unicode": "<b>Invalid Unicode formatting in module</b>",
        "load_failed": "<b>Module installation failed</b>\n<blockquote>Check the service logs for details.</blockquote>",
        "loaded": "<b>Module</b> <code>{}</code> <b>loaded</b>",
        "no_class": "<b>What class needs to be unloaded?</b>",
        "unloaded": "{} <b>Module {} unloaded.</b>",
        "unload_suggestions": "<b>Module</b> <code>{}</code> <b>not found.</b>\n\n<b>Maybe you meant:</b>",
        "modules_unloaded": "<b>Unloaded {unloaded_num} modules:</b>\n<blockquote expandable>{unloaded}</blockquote>",
        "not_unloaded": "<b>Module not unloaded.</b>",
        "modules_not_unloaded": "<b>Failed to unload {not_unloaded} modules.</b>\n<blockquote expandable>{errors}</blockquote>",
        "requirements_failed": "<b>Requirements installation failed</b>",
        "undoc": "No docs",
        "unknown": "Unknown",
        "ihandler": "<code>{}</code> {}",
        "inline_init_failed": "<b>This module requires the Feroku inline feature, but InlineManager initialization failed.</b>\n<i>Check the configured bot token and inline mode, then restart the service.</i>",
        "version_incompatible": "<b>This module requires Feroku {}+\nPull the latest code and restart the service.</b>",
        "ffmpeg_required": "<b>This module requires FFMPEG, which is not installed</b>",
        "developer": "<b>Developer:</b> {}",
        "depends_from": "<b>Dependencies:</b> \n{}",
        "by": "by",
        "cancel": "Cancel",
        "unload_core": "<b>You can't unload core module</b> <code>{}</code><b></b>\n\n<i> Don't report it as bug. It's a security measure to prevent replacing core modules with some junk</i>",
        "cannot_unload_lib": "<b>You can't unload library</b>",
        "404": "<b>Module not found</b>",
        "installing": "<b>Downloading module</b> <code>{}</code>...",
        "installing_dependency": "<b>Installing dependency</b> <code>{}</code>",
        "module_error": " <b>{}</b>",
        "module_suspended": " <b>Module suspended itself\nReason: {}</b>",
        "modules_repo_doc": "Base URLs of module repositories with full.txt",
        "rich_mode_doc": "Render module installation results as Rich messages",
        "rich_commands": "Commands",
        "rich_placeholders": "Placeholders",
        "no_module": "<b>Can't download module from this link.</b>",
        "confirm_nuke": "<b>This will fully remove the userbot: stop service, delete systemd unit and ~/Feroku.</b>",
        "nuke": "Remove userbot",
        "nuking": "<b>Removing userbot...</b>",
        "dlmall_no_repo": "<b>Add at least one modules repository:</b> <code>.cfg Installer MODULE_REPOSITORIES &lt;url&gt;</code>",
        "dlmall_start": "<b>Installing all modules from</b> <code>{}</code>",
        "dlmall_progress": "<b>Downloading {}/{}</b>\n<blockquote>{}</blockquote>",
        "dlmall_installing": "<b>Installing {}/{}</b>",
        "dlmall_failed": "<b>Installed {} of {} modules.</b>\n<blockquote>Stopped at {}.</blockquote>",
        "dlmall_done": "<b>Installed <code>{}</code> modules.</b>",
        "repositories": "<b>Select a modules repository</b>\n<blockquote>Repositories: {}</blockquote>",
        "repository_modules": "<b>Modules in</b> <code>{}</code>\n<blockquote>Total modules: {}</blockquote>",
        "repository_failed": "<b>Could not read modules from</b> <code>{}</code>",
        "install_all": "Install all",
        "refresh_modules": "Refresh",
        "install_module_confirm": "<b>Install module</b> <code>{}</code><b>?</b>",
        "install_module": "Install",
        "back": "Back",
        "close": "Close",
        "overwrite_module": "<b>This module attempted to override the core one (</b><code>{}</code><b>)</b>\n\n<i> Don't report it as bug. It's a security measure to prevent replacing core modules with some junk</i>",
        "overwrite_command": "<b>This module attempted to override the core command (</b><code>{}{}</code><b>)</b>\n\n<i> Don't report it as bug. It's a security measure to prevent replacing core modules' commands with some junk</i>",
    }

    def __init__(self):
        self.fully_loaded = False

        self.config = loader.ModuleConfig(
            loader.ConfigValue(
                "SHOW_MODULE_PREVIEW",
                True,
                "Show the module banner after installation",
                validator=loader.validators.Boolean(),
            ),
            loader.ConfigValue(
                "COMMAND_EMOJI",
                "",
                "Command symbol. Leave empty to use the Help setting",
            ),
            loader.ConfigValue(
                "MODULE_REPOSITORIES",
                [],
                lambda: self.strings["modules_repo_doc"],
                validator=loader.validators.Series(loader.validators.String()),
            ),
            loader.ConfigValue(
                "RICH_MODE",
                True,
                lambda: self.strings["rich_mode_doc"],
                validator=loader.validators.Boolean(),
            ),
        )

    async def client_ready(self):
        while not self.lookup("settings"):
            await asyncio.sleep(0.5)

        main.feroku.ready.set()

        asyncio.ensure_future(self._update_modules())

    @loader.loop(interval=3, wait_before=True, autostart=True)
    async def _config_autosaver(self):
        for mod in self.allmodules.modules:
            if (
                not hasattr(mod, "config")
                or not mod.config
                or not isinstance(mod.config, loader.ModuleConfig)
            ):
                continue

            for option, config in mod.config._config.items():
                if not hasattr(config, "_save_marker"):
                    continue

                delattr(mod.config._config[option], "_save_marker")
                mod.pointer("__config__", {})[option] = config.value

        for lib in self.allmodules.libraries:
            if (
                not hasattr(lib, "config")
                or not lib.config
                or not isinstance(lib.config, loader.ModuleConfig)
            ):
                continue

            for option, config in lib.config._config.items():
                if not hasattr(config, "_save_marker"):
                    continue

                delattr(lib.config._config[option], "_save_marker")
                lib._lib_pointer("__config__", {})[option] = config.value

        self._db.save()

    def _repositories(self) -> list[str]:
        configured = self.config["MODULE_REPOSITORIES"]
        if isinstance(configured, str):
            configured = [configured]
        if not isinstance(configured, (list, tuple, set)):
            return []

        repositories = []
        for value in configured:
            repo = utils.normalize_git_url(str(value)).rstrip("/")
            if repo.endswith("/full.txt"):
                repo = repo[:-9]
            if utils.check_url(repo) and repo not in repositories:
                repositories.append(repo)
        return repositories

    @staticmethod
    def _looks_like_url(value: str) -> bool:
        value = value.strip().lower()
        return value.startswith(
            ("https://", "github.com/", "raw.githubusercontent.com/")
        )

    @staticmethod
    def _repo_label(repo: str) -> str:
        parsed = urlparse(repo)
        parts = [unquote(part) for part in parsed.path.split("/") if part]
        if parsed.netloc == "raw.githubusercontent.com" and len(parts) >= 3:
            label = "/".join(parts[:3])
        elif parsed.netloc == "github.com" and len(parts) >= 2:
            owner, name = parts[:2]
            branch = "main"
            if len(parts) >= 4 and parts[2] in {"tree", "blob", "raw"}:
                branch = parts[3]
            elif len(parts) >= 3:
                branch = parts[2]
            label = f"{owner}/{name}/{branch}"
        else:
            label = "/".join([parsed.netloc, *parts]).strip("/")
        return label[:64] or repo[:64]

    @staticmethod
    def _module_entry(repo: str, value: str) -> dict[str, str] | None:
        value = value.strip()
        if not value or value.startswith("#"):
            return None

        if Installer._looks_like_url(value):
            url = utils.normalize_git_url(value)
            name = Path(unquote(urlparse(url).path)).stem
        else:
            relative = value.lstrip("/")
            if not relative.lower().endswith(".py"):
                relative += ".py"
            url = f"{repo.rstrip('/')}/{relative}"
            name = Path(relative).stem

        if not utils.check_url(url) or not name:
            return None
        return {"name": name, "url": url}

    async def _resolve_raw(self, url: str) -> str:
        parsed = urlparse(url)
        if parsed.hostname != "raw.githubusercontent.com":
            return url
        match = re.fullmatch(
            r"/([\w.-]+)/([\w.-]+)/(?:refs/(?:heads|tags)/)?([\w.-]+)/(.+)",
            parsed.path,
        )
        if not match:
            return url
        owner, repo, ref, path = match.groups()
        if re.fullmatch(r"[a-fA-F0-9]{40}", ref):
            return url
        try:
            response = await utils.run_sync(
                requests.get,
                f"https://api.github.com/repos/{owner}/{repo}/commits/{ref}",
                headers={"Accept": "application/vnd.github.sha", "Cache-Control": "no-cache"},
                params={"_feroku": uuid.uuid4().hex},
                timeout=(4, 8),
            )
            response.raise_for_status()
            sha = response.text.strip()
            if re.fullmatch(r"[a-fA-F0-9]{40}", sha):
                return parsed._replace(path=f"/{owner}/{repo}/{sha}/{path}").geturl()
        except requests.RequestException as error:
            logger.warning("Cannot resolve %s/%s at %s: %s", owner, repo, ref, error)
        return url

    async def _download_text(self, url: str) -> str:
        raw = urlparse(url).hostname == "raw.githubusercontent.com"
        for attempt in range(3):
            try:
                response = await utils.run_sync(
                    requests.get,
                    url,
                    params={"_feroku": uuid.uuid4().hex} if raw and not re.search(r"/[0-9a-f]{40}/", url) else None,
                    timeout=(10, 30),
                    allow_redirects=True,
                    headers={"Cache-Control": "no-cache, no-store", "Pragma": "no-cache"},
                )
                response.raise_for_status()
                return response.content.decode("utf-8-sig")
            except requests.HTTPError as error:
                if error.response is None or error.response.status_code not in (408, 500, 502, 503, 504):
                    raise
                if attempt == 2:
                    raise
            except (requests.Timeout, requests.ConnectionError, requests.exceptions.ChunkedEncodingError):
                if attempt == 2:
                    raise
            await asyncio.sleep(2 ** attempt)

    async def _get_repo_modules(self, repo: str) -> list[dict[str, str]]:
        base = repo.rstrip("/") + "/"
        manifest = await self._resolve_raw(base + "full.txt")
        snapshot = manifest.removesuffix("full.txt")
        source = await self._download_text(manifest)
        modules = []
        seen = set()
        for line in source.splitlines():
            entry = self._module_entry(repo, line)
            if not entry or entry["name"].lower() in seen:
                continue
            if entry["url"].startswith(base):
                entry["download_url"] = snapshot + entry["url"][len(base):]
            seen.add(entry["name"].lower())
            modules.append(entry)
        return modules

    async def _download_module(self, entry):
        url = entry.get("download_url") or await self._resolve_raw(entry["url"])
        return await self._download_text(url)

    @staticmethod
    def _page(value: int, total: int, size: int) -> tuple[int, int]:
        pages = max(1, (total + size - 1) // size)
        return min(max(value, 0), pages - 1), pages

    def _repositories_markup(self, page: int) -> tuple[str, list]:
        repositories = self._repositories()
        page, pages = self._page(page, len(repositories), 3)
        markup = [
            [
                {
                    "text": self._repo_label(repo),
                    "callback": self._inline__open_repository,
                    "args": (repo, 0),
                }
            ]
            for repo in repositories[page * 3 : (page + 1) * 3]
        ]
        if len(repositories) > 3:
            row = []
            if page > 0:
                row.append(
                    {
                        "text": "←",
                        "callback": self._inline__repositories,
                        "args": (page - 1,),
                        "style": "primary",
                    }
                )
            row.append(
                {
                    "text": f"{page + 1}/{pages}",
                    "callback": self._inline__repositories,
                    "args": (page,),
                }
            )
            if page < pages - 1:
                row.append(
                    {
                        "text": "→",
                        "callback": self._inline__repositories,
                        "args": (page + 1,),
                        "style": "primary",
                    }
                )
            markup.append(row)
        markup.append(
            [
                {
                    "text": self.strings["close"],
                    "action": "close",
                    "text_button": True,
                    "style": "danger",
                }
            ]
        )
        text = self.strings["repositories"].format(len(repositories))
        return text, markup

    async def _inline__repositories(self, call: InlineCall, page: int = 0):
        text, markup = self._repositories_markup(page)
        await system_ui.edit(self, call, text, reply_markup=markup)

    def _modules_markup(
        self,
        repo: str,
        modules: list[dict[str, str]],
        page: int,
    ) -> tuple[str, list]:
        page_size = 15
        page, pages = self._page(page, len(modules), page_size)
        buttons = [
            {
                "text": module["name"][:64],
                "callback": self._inline__confirm_module,
                "args": (repo, module["name"], module["url"], page),
            }
            for module in modules[page * page_size : (page + 1) * page_size]
        ]
        markup = list(utils.chunks(buttons, 3))
        if pages > 1:
            row = []
            if page > 0:
                row.append(
                    {
                        "text": "←",
                        "callback": self._inline__open_repository,
                        "args": (repo, page - 1),
                        "style": "primary",
                    }
                )
            row.append(
                {
                    "text": f"{page + 1}/{pages}",
                    "callback": self._inline__open_repository,
                    "args": (repo, page),
                }
            )
            if page < pages - 1:
                row.append(
                    {
                        "text": "→",
                        "callback": self._inline__open_repository,
                        "args": (repo, page + 1),
                        "style": "primary",
                    }
                )
            markup.append(row)
        markup.extend(
            [
                [
                    {
                        "text": self.strings["install_all"],
                        "callback": self._inline__install_all,
                        "args": (repo,),
                        "style": "success",
                    },
                    {
                        "text": self.strings["refresh_modules"],
                        "callback": self._inline__open_repository,
                        "args": (repo, page),
                    },
                ],
                [
                    {
                        "text": self.strings["back"],
                        "text_button": True,
                        "callback": self._inline__repositories,
                        "args": (self._repositories().index(repo) // 3,),
                        "style": "primary",
                    },
                    {
                        "text": self.strings["close"],
                        "action": "close",
                        "text_button": True,
                        "style": "danger",
                    },
                ],
            ]
        )
        text = self.strings["repository_modules"].format(
            utils.escape_html(self._repo_label(repo)),
            len(modules),
        )
        return text, markup

    async def _inline__open_repository(
        self,
        call: InlineCall,
        repo: str,
        page: int = 0,
    ):
        try:
            modules = await self._get_repo_modules(repo)
        except Exception as error:
            logger.warning("Failed to fetch full.txt from %s: %s", repo, error)
            await system_ui.edit(self, call,
                self.strings["repository_failed"].format(
                    utils.escape_html(self._repo_label(repo))
                ),
                reply_markup=[
                    [
                        {
                            "text": self.strings["back"],
                            "callback": self._inline__repositories,
                            "args": (0,),
                            "style": "primary",
                        }
                    ]
                ],
            )
            return

        text, markup = self._modules_markup(repo, modules, page)
        await system_ui.edit(self, call, text, reply_markup=markup)

    async def _inline__confirm_module(
        self,
        call: InlineCall,
        repo: str,
        name: str,
        url: str,
        page: int,
    ):
        await system_ui.edit(self, call,
            self.strings["install_module_confirm"].format(utils.escape_html(name)),
            reply_markup=[
                [
                    {
                        "text": self.strings["install_module"],
                        "callback": self._inline__install_module,
                        "args": (name, url),
                        "style": "success",
                    },
                    {
                        "text": self.strings["back"],
                        "callback": self._inline__open_repository,
                        "args": (repo, page),
                        "style": "primary",
                    },
                ]
            ],
        )

    async def _inline__install_module(
        self,
        call: InlineCall,
        name: str,
        url: str,
    ):
        await system_ui.edit(self, call, self.strings["installing"].format(utils.escape_html(name)))
        try:
            source = await self._download_text(await self._resolve_raw(url))
        except Exception as error:
            logger.warning("Failed to download module from %s: %s", url, error)
            await system_ui.edit(self, call, self.strings["no_module"])
            return
        await self.load_module(source, call, origin=url, save_fs=True)

    def _install_progress(self, instance, index, total, developer):
        name = utils.escape_html(instance.strings.get("name") or type(instance).__name__)
        version = getattr(instance, "__version__", None)
        if isinstance(version, (tuple, list)):
            version = ".".join(map(str, version))
        title = f"<code>{name}</code>"
        if version:
            title += f"  <i>v{utils.escape_html(str(version))}</i>"

        lines = [self.strings["dlmall_installing"].format(index, total), title]
        description = instance.strings.get("_cls_doc") or instance.__doc__
        if description:
            text = " ".join(str(description).split())
            if len(text) > 320:
                text = text[:319].rstrip() + "…"
            lines.append(f"<blockquote>{utils.escape_html(text)}</blockquote>")

        commands = sorted(instance.commands)
        if commands:
            prefix = self.get_prefix()
            labels = [f"<code>{utils.escape_html(prefix + cmd)}</code>" for cmd in commands]
            lines.append(f"<b>{self.strings['rich_commands']}</b>  " + "  ".join(labels))
        if developer:
            lines.append(self.strings["developer"].format(system_ui.developer_text(developer)))
        return "\n".join(lines)

    async def _download_for_install(self, call, module, index, total):
        task = asyncio.create_task(self._download_module(module))
        try:
            done, _ = await asyncio.wait([task], timeout=1)
            if not done:
                await system_ui.edit(
                    self, call,
                    self.strings["dlmall_progress"].format(index, total, utils.escape_html(module["name"])),
                    reply_markup=[],
                )
            return await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)

    async def _inline__install_all(self, call: InlineCall, repo: str):
        label = utils.escape_html(self._repo_label(repo))
        await system_ui.edit(self, call, self.strings["dlmall_start"].format(label), reply_markup=[])
        try:
            modules = await self._get_repo_modules(repo)
        except Exception as error:
            logger.warning("Failed to fetch full.txt from %s: %s", repo, error)
            await system_ui.edit(self, call, self.strings["repository_failed"].format(label))
            return

        total = len(modules)
        for index, module in enumerate(modules, 1):
            name = utils.escape_html(module["name"])
            try:
                source = await self._download_for_install(call, module, index, total)
                installed = await self.load_module(
                    source, call, origin=module["url"], save_fs=True, _progress=(index, total),
                )
            except Exception:
                logger.exception("Installation failed for %s", module["name"])
                installed = False
            if not installed:
                text = self.strings["dlmall_failed"].format(index - 1, total, name)
                break
        else:
            text = self.strings["dlmall_done"].format(total) if total else self.strings["no_module"]
        await system_ui.edit(self, call,
            text,
            copy_buttons=True,
            reply_markup=[
                [
                    {
                        "text": self.strings["close"],
                        "action": "close",
                        "style": "danger",
                        "text_button": True,
                    }
                ]
            ],
        )

    @loader.command(aliases=["dlmod"])
    async def dlm(self, message: Message):
        """[module or URL] - Browse repositories or install a module."""
        args = utils.get_args_raw(message).strip()
        repositories = self._repositories()

        if not args:
            if not repositories:
                await system_ui.answer(self, message, self.strings["dlmall_no_repo"])
                return
            text, markup = self._repositories_markup(0)
            await system_ui.form(self,
                text,
                message=message,
                reply_markup=markup,
                silent=True,
            )
            return

        if self._looks_like_url(args):
            url = utils.normalize_git_url(args)
            if not utils.check_url(url):
                await system_ui.answer(self, message, self.strings["no_module"])
                return
            message = await system_ui.answer(self,
                message,
                self.strings["installing"].format(utils.escape_html(url)),
            )
            try:
                source = await self._download_text(await self._resolve_raw(url))
            except Exception as error:
                logger.warning("Failed to download module from %s: %s", url, error)
                await system_ui.answer(self, message, self.strings["no_module"])
                return
            await self.load_module(source, message, origin=url, save_fs=True)
            return

        target = args.removesuffix(".py").lower()
        for repo in repositories:
            try:
                modules = await self._get_repo_modules(repo)
            except Exception as error:
                logger.warning("Failed to fetch full.txt from %s: %s", repo, error)
                continue
            module = next(
                (item for item in modules if item["name"].lower() == target),
                None,
            )
            if not module:
                continue
            message = await system_ui.answer(self,
                message,
                self.strings["installing"].format(
                    utils.escape_html(module["name"])
                ),
            )
            try:
                source = await self._download_module(module)
            except Exception as error:
                logger.warning(
                    "Failed to download module from %s: %s",
                    module["url"],
                    error,
                )
                await system_ui.answer(self, message, self.strings["no_module"])
                return
            await self.load_module(
                source,
                message,
                origin=module["url"],
                save_fs=True,
            )
            return

        await system_ui.answer(self, message, self.strings["no_module"])

    @loader.command(aliases=["loadmod"])
    async def lm(self, message: Message):
        """<reply to file> - Install a module from a Python file."""
        msg = message if message.file else (await message.get_reply_message())

        if msg is None or msg.media is None:
            await system_ui.answer(self, message, self.strings["provide_module"])
            return

        doc = await msg.download_media(bytes)
        message = await system_ui.answer(self, message, self.strings["loading_module_via_file"])

        try:
            doc = doc.decode()
        except UnicodeDecodeError:
            await system_ui.answer(self, message, self.strings["bad_unicode"])
            return

        await self.load_module(doc, message, save_fs=True)

    @staticmethod
    def _requirement_name(import_name: str) -> str:
        root = import_name.split(".", maxsplit=1)[0]
        return {
            "cv2": "opencv-python",
            "pil": "Pillow",
            "sklearn": "scikit-learn",
            "yaml": "PyYAML",
        }.get(root.lower(), root)

    @staticmethod
    async def _install_requirement(requirement: str) -> bool:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "pip",
            "install",
            "--upgrade",
            "--disable-pip-version-check",
            "--no-warn-script-location",
            requirement,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await process.communicate()
        if process.returncode:
            logger.error(
                "Dependency installation failed for %s: %s%s",
                requirement,
                stdout.decode(errors="replace"),
                stderr.decode(errors="replace"),
            )
            return False
        return True

    async def load_module(
        self,
        doc: str,
        message: Message,
        name: str | None = None,
        origin: str = "<string>",
        save_fs: bool = True,
        _raise_install_errors: bool = False,
        _requirements_attempted: bool = False,
        _clear_unloaded: bool = True,
        _progress: tuple[int, int] | None = None,
    ) -> bool:
        module_label = name or origin

        if any(
            line.replace(" ", "") == "#scope:ffmpeg" for line in doc.splitlines()
        ) and os.system("ffmpeg -version 1>/dev/null 2>/dev/null"):
            logger.error(
                "Module %s requires ffmpeg, but ffmpeg is not installed",
                module_label,
            )
            if isinstance(message, Message):
                await system_ui.answer(self, message, self.strings["ffmpeg_required"])
            return False

        if (
            any(line.replace(" ", "") == "#scope:inline" for line in doc.splitlines())
            and not self.inline.init_complete
        ):
            logger.error(
                "Module %s requires inline mode, but inline initialization failed",
                module_label,
            )
            if isinstance(message, Message):
                await system_ui.answer(self, message, self.strings["inline_init_failed"])
            return False

        minimum = re.search(
            r"# ?scope: ?feroku_min ((?:\d+\.){2}\d+)", doc
        ) or match_legacy_minimum(doc)
        if minimum:
            ver = minimum.group(1)
            ver_ = tuple(map(int, ver.split(".")))
            if main.__version__ < ver_:
                logger.error(
                    "Module %s requires Feroku %s, current version is %s",
                    module_label,
                    ver,
                    ".".join(map(str, main.__version__)),
                )
                if isinstance(message, Message):
                    await system_ui.answer(self,
                        message, self.strings["version_incompatible"].format(ver)
                    )
                return False

        developer = re.search(r"# ?meta developer: ?(.+)", doc)
        developer = developer.group(1) if developer else False
        banner = system_ui.module_banner(doc) if self.config["SHOW_MODULE_PREVIEW"] else None
        banner_kwargs = (
            {
                "file": InputMediaWebPage(banner, optional=True),
                "invert_media": True,
            }
            if banner
            else {}
        )

        if name is None:
            try:
                node = ast.parse(doc)
                uid = next(
                    n.name
                    for n in node.body
                    if isinstance(n, ast.ClassDef)
                    and any(
                        isinstance(base, (ast.Attribute, ast.Name))
                        and ast.unparse(base).split(".")[-1] == "Module"
                        for base in n.bases
                    )
                )
            except Exception:
                uid = "__extmod_" + str(uuid.uuid4())
        else:

            uid = name.replace("%", "%%").replace(".", "%d")

        module_name = f"feroku.Modules.{uid}"

        async def core_overwrite(e: CoreOverwriteError):

            with contextlib.suppress(Exception):
                self.allmodules.modules.remove(instance)

            if not message:
                return

            await system_ui.answer(self,
                message,
                self.strings[f"overwrite_{e.type}"].format(
                    *(
                        (e.target,)
                        if e.type == "module"
                        else (utils.escape_html(self.get_prefix()), e.target)
                    )
                ),
            )

        try:
            try:
                spec = ModuleSpec(
                    module_name,
                    loader.StringLoader(doc, f"<external {module_name}>"),
                    origin=f"<external {module_name}>",
                )
                instance = await self.allmodules.register_module(
                    spec,
                    module_name,
                    origin,
                    save_fs=save_fs,
                )
                if save_fs:
                    loader.set_module_origin(
                        self._db,
                        instance.__class__.__name__,
                        origin,
                    )
            except ImportError as e:
                import_name = getattr(e, "name", "") or ""
                requirement = self._requirement_name(import_name)
                logger.error(
                    "Module %s failed to load, missing dependency: %s",
                    module_label,
                    import_name or e,
                )
                if (
                    _requirements_attempted
                    or not requirement
                    or is_project_import(import_name)
                ):
                    if _raise_install_errors:
                        raise ModuleInstallError(str(e)) from e
                    if message is not None:
                        await system_ui.answer(self,
                            message,
                            self.strings["requirements_failed"],
                        )
                    return False
                if message is not None:
                    await system_ui.answer(self,
                        message,
                        self.strings["installing_dependency"].format(
                            utils.escape_html(requirement)
                        ),
                    )
                if not await self._install_requirement(requirement):
                    if _raise_install_errors:
                        raise ModuleInstallError(requirement) from e
                    if message is not None:
                        await system_ui.answer(self,
                            message,
                            self.strings["requirements_failed"],
                        )
                    return False
                importlib.invalidate_caches()
                return await self.load_module(
                    doc,
                    message,
                    name=name,
                    origin=origin,
                    save_fs=save_fs,
                    _raise_install_errors=_raise_install_errors,
                    _requirements_attempted=True,
                    _clear_unloaded=_clear_unloaded,
                    _progress=_progress,
                )
            except CoreOverwriteError as e:
                logger.error(
                    "Module %s tried to overwrite core %s %s",
                    module_label,
                    e.type,
                    e.target,
                )
                await core_overwrite(e)
                return False
            except loader.LoadError as e:
                logger.error("Module %s failed security checks: %s", module_label, e)
                with contextlib.suppress(Exception):
                    await self.allmodules.unload_module(instance.__class__.__name__)

                with contextlib.suppress(Exception):
                    self.allmodules.modules.remove(instance)

                if message:
                    if isinstance(e, loader.LoadError):
                        await system_ui.answer(self,
                            message,
                            self.strings["module_error"].format(
                                utils.escape_html(str(e))
                            ),
                        )
                return False
        except ModuleInstallError:
            raise
        except Exception as e:
            logger.exception("Loading external module failed due to %s", e)

            if message is not None:
                await system_ui.answer(self, message, self.strings["load_failed"])

            return False

        try:
            try:
                self.allmodules.send_config_one(instance)
                if _progress is not None and message is not None:
                    try:
                        await system_ui.edit(
                            self, message, self._install_progress(instance, *_progress, developer),
                            reply_markup=[], copy_buttons=True,
                        )
                    except Exception:
                        logger.warning("Could not display installation progress for %s", uid, exc_info=True)

                await self.allmodules.send_ready_one(
                    instance,
                    no_self_unload=True,
                    from_dlmod=bool(message),
                )
            except CoreOverwriteError as e:
                logger.error(
                    "Module %s tried to overwrite core %s %s during ready stage",
                    module_label,
                    e.type,
                    e.target,
                )
                await core_overwrite(e)
                return False
            except loader.LoadError as e:
                logger.error(
                    "Module %s failed during ready security checks: %s",
                    module_label,
                    e,
                )
                with contextlib.suppress(Exception):
                    await self.allmodules.unload_module(instance.__class__.__name__)

                with contextlib.suppress(Exception):
                    self.allmodules.modules.remove(instance)

                loader.remove_module_origins(
                    self._db,
                    [instance.__class__.__name__],
                )

                if message:
                    if isinstance(e, loader.LoadError):
                        await system_ui.answer(self,
                            message,
                            self.strings["module_error"].format(
                                utils.escape_html(str(e))
                            ),
                        )
                return False
            except loader.SelfUnload as e:
                logger.warning(
                    "Module %s unloaded itself during installation: %s",
                    module_label,
                    e,
                )
                with contextlib.suppress(Exception):
                    await self.allmodules.unload_module(instance.__class__.__name__)

                with contextlib.suppress(Exception):
                    self.allmodules.modules.remove(instance)

                loader.remove_module_origins(
                    self._db,
                    [instance.__class__.__name__],
                )

                if message:
                    await system_ui.answer(self,
                        message,
                        self.strings["module_error"].format(
                            utils.escape_html(str(e))
                        ),
                    )
                return False
            except loader.SelfSuspend as e:
                logger.warning(
                    "Module %s suspended itself during installation: %s",
                    module_label,
                    e,
                )
                if message:
                    await system_ui.answer(self,
                        message,
                        self.strings["module_suspended"].format(
                            utils.escape_html(str(e))
                        ),
                    )
                return False
        except Exception as e:
            logger.exception("Module threw because of %s", e)

            if message is not None:
                await system_ui.answer(self, message, self.strings["load_failed"])

            return False

        if save_fs:
            class_name = instance.__class__.__name__
            unloaded = {
                name.lower() for name in loader.get_unloaded_modules(self._db)
            }
            if not _clear_unloaded and class_name.lower() in unloaded:
                await self.allmodules.unload_module(class_name)
                return False
            if instance not in self.allmodules.modules:
                return False
            if _clear_unloaded:
                loader.mark_modules_loaded(self._db, [class_name])

        instance.feroku_meta_pic = next(
            (
                line.replace(" ", "").split("#metapic:", maxsplit=1)[1]
                for line in doc.splitlines()
                if line.replace(" ", "").startswith("#metapic:")
            ),
            None,
        )

        for alias, cmd in self.lookup("settings").get("aliases", {}).items():
            _cmd = cmd.split(maxsplit=1)
            if _cmd[0] in instance.commands:
                self.allmodules.add_alias(alias, *_cmd)

        try:
            modname = instance.strings("name")
        except (KeyError, AttributeError):
            modname = getattr(instance, "name", instance.__class__.__name__)

        if message is None or _progress is not None:
            return True

        modhelp = []
        mod_doc = ""

        if instance.__doc__:
            mod_doc = f"<i>{utils.escape_html(inspect.getdoc(instance))}</i>"

        depends_from = []
        for key in dir(instance):
            value = getattr(instance, key)
            if isinstance(value, loader.Library):
                depends_from.append(
                    ""
                    " <code>{}</code> <b>{}</b> <code>{}</code>".format(
                        value.__class__.__name__,
                        self.strings["by"],
                        (
                            value.developer
                            if isinstance(getattr(value, "developer", None), str)
                            else self.strings["unknown"]
                        ),
                    )
                )
        placeholders = utils.help_placeholders(
            getattr(getattr(instance, "__class__"), "__name__"), self
        )

        depends_from = (
            self.strings["depends_from"].format("\n".join(depends_from))
            if depends_from
            else ""
        )

        if developer:
            developer = self.strings["developer"].format(system_ui.developer_text(developer))
        else:
            developer = ""

        title = self.strings["loaded"].format(utils.escape_html(modname.strip()))

        def loaded_msg():
            sections = [title]
            if mod_doc:
                sections.append(mod_doc)
            if modhelp:
                sections.append(
                    "<blockquote expandable>{}</blockquote>".format(
                        "\n".join(modhelp)
                    )
                )
            if placeholders:
                sections.append(
                    "<blockquote expandable>{}</blockquote>".format(
                        "\n".join(placeholders)
                    )
                )
            if developer:
                sections.append(developer)
            if depends_from:
                sections.append(depends_from)
            return re.sub(r"\n{2,}", "\n", "\n".join(sections)).strip()

        async def answer_loaded():
            if self.config["RICH_MODE"]:
                card = system_ui.module_card(
                    self.strings, title, mod_doc, modhelp, placeholders, developer,
                    banner, dependencies=depends_from,
                )
                return await system_ui.show_module_card(message, card, loaded_msg())
            return await utils.answer_with_media_fallback(
                message,
                loaded_msg(),
                **banner_kwargs,
            )

        if any(
            line.replace(" ", "") == "#scope:disable_onload_docs"
            for line in doc.splitlines()
        ):
            await answer_loaded()
            return True

        help_module = self.lookup("help")
        symbols = {
            "COMMAND_EMOJI": self.config["COMMAND_EMOJI"] or (
                help_module.config["COMMAND_EMOJI"] if help_module else "→"
            ),
            "INLINE_EMOJI": help_module.config["INLINE_EMOJI"] if help_module else "→",
        }
        modhelp = system_ui.module_commands(
            instance.commands,
            instance.inline_handlers if self.inline.init_complete else {},
            self.get_prefix(), self.inline.bot_username,
            symbols,
            self.strings["undoc"],
        )

        try:
            await answer_loaded()
        except MediaCaptionTooLongError:
            if hasattr(message, "reply"):
                await message.reply(loaded_msg(), **banner_kwargs)
            else:
                await message.edit(loaded_msg(), **banner_kwargs)

        return True

    @loader.command()
    async def reload(self, message: Message):
        """<module> - Reload an installed module from local source."""
        name = (utils.get_args_raw(message) or "").strip()
        instance = self.lookup(name) if name else None
        if not instance or instance not in self.allmodules.modules or self._is_core_module(instance):
            await system_ui.answer(self, message, "<b>Specify an installed external module.</b>")
            return
        try:
            await self.allmodules.reload_local(instance)
        except Exception:
            logger.exception("Local reload failed")
            await system_ui.answer(self, message, "<b>Reload failed.</b> Local source retained.")
            return
        await system_ui.answer(self, message, f"<b>Reloaded</b> <code>{utils.escape_html(name)}</code>")

    @loader.command(aliases=["unloadmod"])
    async def ulm(self, message: Message):
        """<module> - Unload external modules by name."""
        raw_args = utils.get_args_raw(message)
        if not raw_args:
            await system_ui.answer(self, message, self.strings["no_class"])
            return

        args = raw_args.strip()
        raw_list = re.split(r"[,\n]", args)
        modules = [m.strip() for m in raw_list if m.strip()]

        if len(modules) == 1:
            if not self.lookup(modules[0]) and not self._find_failed_module(
                modules[0]
            )[0]:
                suggestions = self._get_unload_suggestions(modules[0])
                if suggestions:
                    await system_ui.form(self,
                        self.strings["unload_suggestions"].format(
                            utils.escape_html(modules[0])
                        ),
                        message=message,
                        reply_markup=[
                            [
                                {
                                    "text": label,
                                    "callback": self._inline__unload_suggested, "style": "primary",
                                    "args": (classname,),
                                }
                            ]
                            for classname, label in suggestions
                        ]
                        + [
                            [
                                {
                                    "text": self.strings["cancel"],
                                    "action": "close", "style": "danger",
                                    "text_button": True,
                                }
                            ]
                        ],
                        silent=True,
                    )
                    return

        if not modules:
            await system_ui.answer(self, message, self.strings["no_class"])
            return
        await system_ui.form(self,
            message=message,
            text=self._unload_prompt(modules),
            reply_markup=self._unload_rows(modules),
            force_me=True,
        )

    @staticmethod
    def _unload_prompt(modules):
        names = utils.escape_html(", ".join(modules))
        return f"<b>Unload modules</b>\n<blockquote>{names}</blockquote>\nKeep saved settings and data?"

    def _unload_rows(self, modules):
        return [
            [{"text": label, "callback": self._finish_unload, "args": (modules, clear), "style": style}]
            for label, clear, style in (
                ("Keep data", False, "primary"),
                ("Erase module data", True, "danger"),
            )
        ] + [[{"text": "Cancel", "action": "close", "style": "danger", "text_button": True}]]

    async def _finish_unload(self, call: InlineCall, modules, clear):
        await system_ui.edit(self, call, "<b>Started unloading</b>", reply_markup=[])
        results = []
        for module in modules:
            results.append(await self.unload_module(module, force=clear))
        await system_ui.edit(self, call, "\n".join(results), reply_markup=[])

    def _get_unload_suggestions(
        self,
        query: str,
        limit: int = 3,
    ) -> list[tuple[str, str]]:
        query = query.lower()
        scored = []

        for module in self.allmodules.modules:
            if self._is_core_module(module):
                continue

            classname = module.__class__.__name__
            public_name = str(getattr(module, "name", "") or module.strings["name"])
            names = {
                classname,
                classname[:-3] if classname.endswith("Mod") else classname,
                public_name,
            }
            score = max(
                difflib.SequenceMatcher(None, query, name.lower()).ratio()
                for name in names
                if name
            )
            label = public_name
            scored.append((score, classname.lower(), classname, label))

        return [
            (classname, label)
            for _, _, classname, label in sorted(scored, reverse=True)[:limit]
        ]

    def _is_core_module(self, module) -> bool:
        module_name = getattr(module.__class__, "__module__", "")
        if not module_name.startswith("feroku.Modules."):
            return False

        module_file = module_name.rsplit(".", 1)[-1]
        return os.path.isfile(
            os.path.join(utils.get_base_dir(), "Modules", f"{module_file}.py")
        )

    async def _inline__unload_suggested(
        self,
        call: InlineCall,
        module: str,
    ):
        await system_ui.edit(self, call, self._unload_prompt([module]), reply_markup=self._unload_rows([module]))

    def _find_failed_module(self, module: str) -> tuple[set[str], list[Path]]:
        def normalize(name: str) -> str:
            return name.casefold().removesuffix("mod")

        query = normalize(module)
        names = {
            name
            for name in loader.get_module_origins(self._db)
            if normalize(name) == query
        }
        paths = []
        if loader.MODULES_PATH.exists():
            for path in loader.MODULES_PATH.glob("*.py"):
                try:
                    class_name = loader.module_class_name(path.read_bytes()) or path.stem
                except OSError:
                    continue
                if normalize(class_name) == query:
                    names.add(class_name)
                    paths.append(path)
        return names, paths

    def _remove_failed_module(self, module: str) -> list[str]:
        names, paths = self._find_failed_module(module)
        for path in paths:
            path.unlink(missing_ok=True)
        if names:
            loader.mark_modules_unloaded(self._db, names)
            loader.remove_module_origins(self._db, names)
        return sorted(names, key=str.casefold)

    async def unload_module(self, module: str, force: bool = False) -> str:
        instance = self.lookup(module)

        if instance and self._is_core_module(instance):
            return self.strings["unload_core"].format(module)

        if instance and issubclass(instance.__class__, loader.Library):
            return self.strings["cannot_unload_lib"]

        try:
            worked = await self.allmodules.unload_module(module)
        except CoreUnloadError:
            return self.strings["unload_core"].format(module)

        if not worked:
            worked = self._remove_failed_module(module)

        if worked:
            try:
                loader.mark_modules_unloaded(self._db, worked)
            except Exception:
                logger.exception("Failed to persist unloaded modules")
            try:
                loader.remove_module_origins(self._db, worked)
            except Exception:
                logger.exception("Failed to remove unloaded module origins")

        msg = (
            self.strings["unloaded"].format(
                "",
                ", ".join(
                    [(mod[:-3] if mod.endswith("Mod") else mod) for mod in worked]
                ),
            )
            if worked
            else self.strings["not_unloaded"]
        )
        for mod_name in worked:
            utils.unregister_placeholders(mod_name)

        if force and worked:
            from ..maintenance import clean_database

            try:
                clean_database(self._db, self.allmodules, remove=worked)
            except Exception:
                logger.exception("Unable to clean module data")
                msg += "\n<b>Data cleanup failed.</b>"

        return msg

    @loader.command()
    async def nuke(self, message: Message):
        """Remove the Feroku installation after confirmation."""
        await system_ui.form(self,
            self.strings["confirm_nuke"],
            message,
            reply_markup=[
                {
                    "text": self.strings["nuke"],
                    "callback": self._inline__nuke, "style": "primary",
                },
                {
                    "text": self.strings["cancel"],
                    "action": "close",
                    "text_button": True,
                    "style": "danger",
                },
            ],
        )

    async def _inline__nuke(self, call: InlineCall):
        await system_ui.answer(self, call, self.strings["nuking"])
        await asyncio.sleep(1)
        subprocess.Popen(
            ["bash", str(Path(__file__).resolve().parent.parent.parent / "Storage" / "Nuke.sh")],
            start_new_session=True,
        )

    async def _load_stored_modules(self):
        unloaded = {
            name.lower() for name in loader.get_unloaded_modules(self._db)
        }
        for stored_name, url in loader.get_module_origins(self._db).items():
            if stored_name.lower() in unloaded:
                loader.remove_module_origins(self._db, [stored_name], [url])
                with contextlib.suppress(OSError):
                    loader.remove_module_source(stored_name)
                continue
            existing = next(
                (
                    module
                    for module in self.allmodules.modules
                    if module.__class__.__name__.lower() == stored_name.lower()
                ),
                None,
            )
            if existing is not None:
                class_name = existing.__class__.__name__
                if existing.__origin__.startswith("<core"):
                    loader.remove_module_origins(self._db, [stored_name])
                    continue
                existing.__origin__ = url
                if class_name != stored_name:
                    loader.remove_module_origins(self._db, [stored_name])
                    loader.set_module_origin(self._db, class_name, url)
                continue
            logger.info("Skipping missing local source for %s", stored_name)

    async def _update_modules(self):
        self._secure_boot = False

        if self._db.get(loader.__name__, "secure_boot", False):
            self._db.set(loader.__name__, "secure_boot", False)
            self._secure_boot = True
        else:
            await self._load_stored_modules()

        settings = self.lookup("settings")
        if settings:
            self.allmodules.add_aliases(settings.get("aliases", {}))

        self.fully_loaded = True

    async def reload_core(self) -> int:
        self.fully_loaded = False

        if self._secure_boot:
            self._db.set(loader.__name__, "secure_boot", True)

        if not self._db.get(main.__name__, "remove_core_protection", False):
            for module in self.allmodules.modules:
                if module.__origin__.startswith("<core"):
                    module.__origin__ = "<reload-core>"

        loaded = await self.allmodules.register_all(no_external=True)
        for instance in loaded:
            self.allmodules.send_config_one(instance)
            await self.allmodules.send_ready_one(
                instance,
                no_self_unload=False,
                from_dlmod=False,
            )

        self.fully_loaded = True
        return len(loaded)

    @loader.command()
    async def ml(self, message: Message):
        """<module> - Send a module as a Python file."""
        if not (args := utils.get_args_raw(message)):
            await system_ui.answer(self, message, self.strings["args"])
            return

        exact = True
        if not (
            class_name := next(
                (
                    module.strings("name")
                    for module in self.allmodules.modules
                    if args.lower()
                    in {
                        module.strings("name").lower(),
                        module.__class__.__name__.lower(),
                    }
                ),
                None,
            )
        ):
            if not (
                class_name := next(
                    reversed(
                        sorted(
                            [
                                module.strings["name"].lower()
                                for module in self.allmodules.modules
                            ]
                            + [
                                module.__class__.__name__.lower()
                                for module in self.allmodules.modules
                            ],
                            key=lambda x: difflib.SequenceMatcher(
                                None,
                                args.lower(),
                                x,
                            ).ratio(),
                        )
                    ),
                    None,
                )
            ):
                await system_ui.answer(self, message, self.strings["404"])
                return

            exact = False

        try:
            module = self.lookup(class_name)
            sys_module = inspect.getmodule(module)
        except Exception:
            await system_ui.answer(self, message, self.strings["404"])
            return

        module_data = sys_module.__loader__.data
        if isinstance(module_data, str):
            module_data = module_data.encode("utf-8")

        module_doc = (
            module_data.decode("utf-8", errors="ignore")
            if isinstance(module_data, (bytes, bytearray))
            else str(module_data)
        )

        if any(
            line.replace(" ", "") == "#scope:no_ml" for line in module_doc.splitlines()
        ):
            await system_ui.answer(self,
                message,
                self.strings["no_ml"].format(utils.escape_html(class_name)),
            )
            return

        link = module.__origin__

        text = (
            self.strings["link"].format(
                class_name=utils.escape_html(class_name),
                url=utils.escape_html(link),
                not_exact=self.strings["not_exact"] if not exact else "",
                prefix=utils.escape_html(self.get_prefix()),
            )
            if utils.check_url(link)
            else self.strings["file"].format(
                class_name=utils.escape_html(class_name),
                not_exact=self.strings["not_exact"] if not exact else "",
                prefix=utils.escape_html(self.get_prefix()),
            )
        )

        file = io.BytesIO(module_data)
        file.name = f"{class_name}.py"
        file.seek(0)

        await system_ui.answer(self,
            message,
            text,
            file=file,
            reply_to=getattr(message, "reply_to_msg_id", None),
        )
