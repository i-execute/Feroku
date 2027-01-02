# CopyLeft 2026 github.com/i-execute // i_execute.t.me
# Licensed under AGPLv3.

from __future__ import annotations


class _ServiceStrings:


    _S = {
        "welcome_title": "Feroku",
        "welcome_intro": "A Telegram userbot for developers.",
        "welcome_version": "Version",
        "welcome_runtime": "Runtime",
        "welcome_framework": "Framework",
        "welcome_license": "License",
        "welcome_modules": "Forge modules",
        "welcome_features": "Features",
        "welcome_feature_modules": "Build Python modules and reload them on the fly.",
        "welcome_feature_rich": "Design rich interfaces and inline forms.",
        "welcome_feature_backup": "Back up settings and installed modules.",
        "welcome_quick_start": "Quick start",
        "welcome_install_file": "Install from a regular Linux user account. The attachment is the installer snapshot below.",
        "welcome_install_no_file": "Install from a regular Linux user account.",
        "welcome_commit": "Commit",
        "welcome_uncommitted": "Local file",
        "welcome_sha": "SHA-256",
        "welcome_github": "GitHub",
        "welcome_source": "Source code",
        "welcome_modules_link": "Modules",
        "opening_form": "<b>Opening form...</b>",
        "opening_gallery": "<b>Opening gallery...</b>",
        "opening_list": "<b>Opening list...</b>",
        "inline403": "<b>You can't send inline units in this chat</b>",
        "invoke_failed": "<b>Unit invoke failed! More info in logs</b>",
        "invoke_failed_logs": "<b>Unit invoke failed!</b>\n<pre><code class=\"language-logs\">{}</code></pre>",
        "show_inline_cmds": "Show all available inline commands",
        "no_inline_cmds": "You have no available commands",
        "no_inline_cmds_msg": "<b> There are no available inline commands or you lack access to them</b>",
        "inline_cmds": "You have {} available command(-s)",
        "inline_cmds_msg": "<b>Available inline commands:</b>\n\n{}",
        "run_command": "Run command",
        "command_msg": "<b> Command «{}»</b>\n\n<i>{}</i>",
        "command": "Command «{}»",
        "button403": "You are not allowed to press this button!",
        "keep_id": "Do not remove ID! {}",
        "no_query_results": "<b>Failed to create form</b>\n<blockquote>Check that the bot token is valid and inline mode is enabled in @BotFather, then restart the service.</blockquote>",
    }

    def getkey(self, key: str, **kwargs) -> str:
        return self._S.get(key[len("inline.") :] if key.startswith("inline.") else key, key).format(
            **kwargs
        ) if kwargs else self._S.get(key[len("inline.") :] if key.startswith("inline.") else key, key)

    def gettext(self, text: str) -> str:
        return self._S.get(text, text)