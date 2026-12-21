<p align="center">
  <a href="https://t.me/I_execute"><img src="https://img.shields.io/badge/Telegram-%40I__execute-545a92?style=flat&labelColor=3c4279&logo=telegram&logoColor=white" alt="Telegram"></a>
  <img src="https://img.shields.io/badge/Python-3.10%2B-5862c4?style=flat&labelColor=3c4279&logo=python&logoColor=white" alt="Python">
  <img src="https://img.shields.io/badge/Powered%20by-Telethon-545a92?style=flat&labelColor=3c4279" alt="Telethon">
  <img src="https://img.shields.io/badge/Release-v3.0.0-5862c4?style=flat&labelColor=3c4279" alt="Release">
</p>

<p align="center">
  <img src="Storage/Feroku.PNG" alt="Feroku logo" width="96">
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="Storage/feroku-hero-dark.svg">
    <img src="Storage/feroku-hero-light.svg" alt="Feroku modular Telegram userbot" width="840">
  </picture>
</p>

Feroku is a modular Telegram userbot built on Telethon. Manage the service from your terminal and use Telegram commands to configure, install and reload modules.

## Install Feroku

Run the [installation script](https://raw.githubusercontent.com/i-execute/Feroku/develop/Storage/install.sh) in an interactive Linux terminal as a regular user. You need Bash, curl, tar, Git and Python 3.10+ with `venv` and `curses`.

```bash
curl -fsSL https://raw.githubusercontent.com/i-execute/Feroku/develop/Storage/install.sh | bash
```

The installer downloads the `develop` branch to `~/.local/share/feroku`, creates a virtual environment and opens setup. It adds the `feroku` launcher to `~/.local/bin`.

## First launch

1. Create a bot with [@BotFather](https://t.me/BotFather) and enter its token in the terminal. **Feroku enables inline mode automatically.**
2. Enter your **API ID** and **API hash** from [my.telegram.org](https://my.telegram.org).
3. Send `/start` to your bot. Enter the Telegram ID it returns in the terminal.
4. Wait for the terminal to confirm that setup has moved to Telegram. You can then disconnect from SSH and finish authorization in the bot chat.

## Manage the userbot

Run `feroku` to check the service status, start, stop or restart Feroku, and manage local modules. If the command is missing from your PATH, run `~/.local/bin/feroku`.

Feroku uses the `feroku.service` systemd user unit when available. For a service started by systemd, follow its logs with `journalctl --user -u feroku.service -f`.

## Telegram commands

| Command | What it does |
|---|---|
| `.help` or `.help Name` | List available modules or open a module card. |
| `.cfg` | Edit module settings and configure repositories under `Installer`. |
| `.rich` | Switch system modules between Rich messages and HTML with inline keyboards. |
| `.dlm` | Browse configured repositories. Install all follows `full.txt` in order and stops on failure. |
| `.dlm Name` or `.dlm URL` | Download and install one module. |
| `.lm` | Install a Python file by replying to it. |
| `.reload Name` | Reload the installed module from disk. |
| `.ulm Name` | Unload the module and choose whether to keep its data. |
| `.backup` | Create a backup and get a link to it. |
| `.restart` | Restart Feroku using local module files. |

Use `.rich` to change all system modules at once. For one module, open `.cfg` and set `RICH_MODE` (enabled by default). `Tester` → `RICH_LOGS` controls log formatting separately.

Feroku automatically maps supported settings from older Feroku, Heroku and Ataraxia databases on startup and during `.restore`.

To browse [i-execute/Modules](https://github.com/i-execute/Modules), add `https://github.com/i-execute/Modules` to `Installer` → `MODULE_REPOSITORIES` in `.cfg`. Only install modules you trust.

**Before running `.restart f`, create a backup with `.backup`.** This command removes database entries for absent modules and obsolete settings before restarting. It does not create a recovery copy.

[Release checklist](Readme/3.1.0-checklist.md) · [Bundled modules](feroku/Modules) · [Tests](tests)

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="Storage/block-roadmap-dark.svg">
    <img src="Storage/block-roadmap-light.svg" alt="Feroku 3.1.0 roadmap" width="840">
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="Storage/todo-dark.svg">
    <img src="Storage/todo-light.svg" alt="Feroku 3.1.0 TODO" width="840">
  </picture>
</p>

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="Storage/wave-dark.svg">
    <img src="Storage/wave-light.svg" alt="" width="840">
  </picture>
</p>

<p align="center"><a href="https://github.com/i-execute/Feroku">github.com/i-execute/Feroku</a></p>

<p align="center"><strong>CopyLeft 2026</strong></p>
