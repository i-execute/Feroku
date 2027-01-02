import asyncio
import contextlib
import curses
import json
import os
import signal
import subprocess
import threading
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNIT = "feroku.service"
REQUIRED_CONFIG = ("bot_token", "api_id", "api_hash", "owner_id")


def modules():
    return sorted(
        path
        for path in (ROOT / "Modules").glob("*.py")
        if path.is_file()
        and not path.is_symlink()
        and path.stem.isidentifier()
        and not path.name.startswith("_")
    )


def detached_pid():
    try:
        pid = int((ROOT / "sessions/.daemon.pid").read_text())
        proc = Path("/proc") / str(pid)
        if pid > 1 and (proc / "cwd").resolve() == ROOT:
            args = (proc / "cmdline").read_bytes().split(b"\0")
            if args[1:3] == [b"-m", b"feroku"]:
                return pid
    except (OSError, ValueError):
        pass
    return None


def service(action):
    pid = detached_pid()
    if pid:
        if action in ("is-active", "start"):
            return f"active (PID {pid})"
        os.kill(pid, signal.SIGTERM)
        for _ in range(100):
            if detached_pid() != pid:
                break
            time.sleep(0.1)
        else:
            raise OSError("Service did not stop")
        if action == "stop":
            return "inactive"
    try:
        result = subprocess.run(
            ["systemctl", "--user", action, UNIT],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if result.returncode == 0:
            return result.stdout.strip() or "Completed"
        if action == "is-active":
            return result.stdout.strip() or "unavailable"
        if action == "stop":
            raise OSError(result.stderr.strip() or "Unable to stop service")
        if (
            "Failed to connect" not in result.stderr
            and "not found" not in result.stderr
        ):
            raise OSError(result.stderr.strip() or "Service failed")
    except FileNotFoundError:
        if action not in ("start", "restart"):
            return "unavailable"
    (ROOT / "sessions").mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / "feroku.log").open("a") as log:
        proc = subprocess.Popen(
            [sys.executable, "-m", "feroku"],
            cwd=ROOT,
            start_new_session=True,
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
        )
    (ROOT / "sessions/.daemon.pid").write_text(str(proc.pid))
    return f"Started (PID {proc.pid})"


def recent_logs():
    command = log_command(200, False)
    if command[0] == "journalctl":
        try:
            result = subprocess.run(
                [*command, "--since", "2 minutes ago"],
                capture_output=True, text=True, timeout=5,
            )
            if result.returncode == 0:
                return result.stdout.splitlines()
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        with (ROOT / "feroku.log").open(errors="replace") as log:
            from collections import deque
            return list(deque(log, maxlen=200))
    except OSError:
        return []


def diagnostic(lines):
    for line in reversed(lines):
        if (
            "Bot token validation failed:" in line
            or "Bot token validation rejected:" in line
            or ("Bot API " in line and " rejected:" in line)
        ):
            return "Recent Bot API error. Open Live logs for details"
        if "Too many messages had to be ignored consecutively" in line:
            return "Recent Telegram message errors. Open Live logs"
    return ""


def new_log_lines(previous, current):
    for count in range(min(len(previous), len(current)), 0, -1):
        if previous[-count:] == current[:count]:
            return current[count:]
    return current if previous != current else []


def recovery_state(status, lines):
    if status in ("failed", "inactive", "unavailable"):
        return "failed", f"Service status: {status}"
    for line in reversed(lines):
        if re.search(r"\bFeroku \d+\.\d+\.\d+", line):
            return "ready", "Startup completed. Check Recent logs for details"
        issue = diagnostic([line])
        if issue:
            return "warning", issue
    return "waiting", f"Service: {status}. Waiting for startup"


def recover(screen, timeout=180):
    before = recent_logs()
    result = {}

    def restart_service():
        try:
            result["message"] = service("restart")
        except (OSError, subprocess.SubprocessError) as error:
            result["error"] = (str(error) or type(error).__name__).splitlines()[0]

    thread = threading.Thread(target=restart_service, daemon=True)
    thread.start()
    deadline = time.monotonic() + timeout
    lines = []
    state, message = "waiting", "Restarting service"
    screen.timeout(1000)
    try:
        while True:
            screen.erase()
            height, width = screen.getmaxyx()
            with contextlib.suppress(curses.error):
                screen.addnstr(1, 1, "FEROKU / RECOVERY", max(0, width - 2), curses.color_pair(1) | curses.A_BOLD)
                screen.addnstr(3, 1, message, max(0, width - 2))
                for row, line in enumerate(lines[-max(0, height - 7):], 5):
                    if row >= height - 2:
                        break
                    screen.addnstr(row, 1, line.rstrip().replace("\t", " "), max(0, width - 2))
                screen.addnstr(height - 1, 1, "q back", max(0, width - 2))
            screen.refresh()
            key = screen.getch()
            if key in (27, ord("q")):
                return message
            if "error" in result:
                return f"Restart failed: {result['error']}"
            if not thread.is_alive():
                try:
                    status = service("is-active")
                    lines = new_log_lines(before, recent_logs())
                    state, message = recovery_state(status, lines)
                except (OSError, subprocess.SubprocessError) as error:
                    return f"Status check failed: {type(error).__name__}"
                if state in ("failed", "ready"):
                    return message
            if time.monotonic() >= deadline:
                return "Startup not confirmed. Open Live logs"
    finally:
        screen.timeout(-1)


def show_logs(screen):
    lines = recent_logs()
    offset = len(lines)
    follow = True
    try:
        while True:
            screen.timeout(1500 if follow else -1)
            screen.erase()
            height, width = screen.getmaxyx()
            visible = max(1, height - 4)
            offset = min(max(offset, 0), max(0, len(lines) - visible))
            with contextlib.suppress(curses.error):
                title = "FEROKU / LIVE LOGS" if follow else "FEROKU / RECENT LOGS"
                screen.addnstr(0, 0, title, max(0, width - 1), curses.color_pair(1) | curses.A_BOLD)
                for row, line in enumerate(lines[offset:offset + visible], 1):
                    screen.addnstr(row, 0, line.rstrip().replace("\t", " "), max(0, width - 1))
                screen.addnstr(height - 1, 0, "f follow/pause   Up/Down scroll   r refresh   q back", max(0, width - 1))
            screen.refresh()
            try:
                key = screen.getch()
            except KeyboardInterrupt:
                return
            if key in (27, ord("q")):
                return
            if key in (curses.KEY_UP, ord("k")):
                follow = False
                offset -= 1
            elif key in (curses.KEY_DOWN, ord("j")):
                offset += 1
            elif key == ord("f"):
                follow = not follow
            if key == ord("r") or (follow and key in (-1, ord("f"))):
                lines = recent_logs()
                offset = max(0, len(lines) - visible)
    finally:
        screen.timeout(-1)


def choose(screen, title, rows, status, note=""):
    selected = 0
    while True:
        screen.erase()
        height, cols = screen.getmaxyx()
        if height < 10 or cols < 28:
            with contextlib.suppress(curses.error):
                screen.addnstr(0, 0, "Resize terminal or Esc", max(0, cols - 1))
            screen.refresh()
            if screen.getch() in (27, ord("q")):
                return None
            continue
        width = min(72, cols - 6)
        left = (cols - width) // 2
        accent = curses.color_pair(1) | curses.A_BOLD
        muted = curses.color_pair(3)
        stride = 2 if height >= 8 + len(rows) * 2 else 1
        count = min(len(rows), (height - 8) // stride)
        first = max(0, selected - count + 1)
        bottom = 5 + stride * count
        top = (height - bottom - 2) // 2

        def line(y, text, attr=0):
            with contextlib.suppress(curses.error):
                screen.addnstr(top + y, left, text, width, attr)

        header = " FEROKU / " + title.upper() + " "
        position = f" {selected + 1}/{len(rows)} "
        header = header[:width - len(position)].ljust(width - len(position), "─")
        with contextlib.suppress(curses.error):
            screen.addstr(top, left - 2, "╭─" + header + position + "─╮", accent)
            for y in range(1, bottom):
                screen.addstr(top + y, left - 2, "│", muted)
                screen.addstr(top + y, left + width + 1, "│", muted)
            screen.addstr(top + bottom, left - 2, "╰" + "─" * (width + 2) + "╯", muted)
        line(1, f" {status.upper()}   │   {len(modules())} modules", accent)
        line(2, "─" * width, muted)
        for index, (label, hint) in enumerate(rows[first:first + count], first):
            y = 3 + (index - first) * stride
            active = index == selected
            line(y, ((" › " if active else "   ") + label).ljust(width),
                 curses.color_pair(2) | curses.A_BOLD if active else 0)
            if stride == 2:
                line(y + 1, "   " + hint, muted)
        line(bottom - 2, note or (rows[selected][1] if stride == 1 else ""), accent)
        line(bottom - 1, "↑↓ Move   Enter Select   Esc Back" if width >= 33 else "↑↓   Enter   Esc", muted)
        screen.refresh()
        key = screen.getch()
        if key in (27, ord("q")):
            return None
        if key in (curses.KEY_UP, ord("k")):
            selected = (selected - 1) % len(rows)
        if key in (curses.KEY_DOWN, ord("j")):
            selected = (selected + 1) % len(rows)
        if key in (10, 13, 32, curses.KEY_ENTER):
            return selected


async def change_bot(screen):
    from . import bot_setup, setup_ui

    ui = setup_ui.Setup(screen, curses, switching=True)
    try:
        token = await ui.ask(0, hint="Paste the new BotFather token. Esc cancels without changes.")
    except setup_ui.Cancelled:
        return False, "Bot change cancelled"
    ui.draw(0, status="Checking token and configuring bot...")
    result = await bot_setup.check_token(token)
    if result != "ok":
        return False, f"Bot setup failed ({result}). Current token kept."
    try:
        bot_setup.save_token(ROOT / "config.json", token)
    except (OSError, ValueError):
        return False, "Cannot save bot configuration"
    return True, "Bot changed. Send /start to the new bot."


def dashboard(screen):
    with contextlib.suppress(curses.error):
        curses.curs_set(0)
        curses.start_color()
        curses.use_default_colors()
        if curses.COLORS >= 256:
            curses.init_pair(1, 111, -1)
            curses.init_pair(2, 189, 17)
            curses.init_pair(3, 146, -1)
        else:
            curses.init_pair(1, curses.COLOR_CYAN, -1)
            curses.init_pair(2, curses.COLOR_WHITE, curses.COLOR_BLUE)
            curses.init_pair(3, curses.COLOR_CYAN, -1)
    note = ""
    while True:
        try:
            status = service("is-active")
            note = note or diagnostic(recent_logs())
            choice = choose(
                screen,
                "Userbot",
                [
                    (
                        "Installed modules",
                        "List modules or disable one and restart",
                    ),
                    ("Restart and check", "Restart and watch startup status"),
                    ("Start", "Launch the background service"),
                    ("Stop", "Keep sessions and settings"),
                    ("Refresh", "Check service status"),
                    ("Live logs", "Follow service output and errors"),
                    ("Change inline bot", "Validate a new token and restart if active"),
                    ("Exit", "Leave Feroku running"),
                ],
                status,
                note,
            )
            note = ""
            if choice in (None, 7):
                return
            if choice == 0:
                files = modules()
                if not files:
                    note = "No external modules installed"
                    continue
                index = choose(
                    screen, "Modules", [(p.stem, p.name) for p in files], status
                )
                if index is None:
                    continue
                path = files[index]
                confirm = choose(
                    screen,
                    path.stem,
                    [
                        ("Cancel", "Keep this module installed"),
                        (
                            "Remove and restart",
                            "Keep data and move source to .disabled",
                        ),
                    ],
                    status,
                )
                if confirm == 1:
                    target = path.parent / ".disabled"
                    target.mkdir(mode=0o700, exist_ok=True)
                    path.rename(target / f"{path.name}.{time.time_ns()}")
                    note = service("restart")
            elif choice == 1:
                note = recover(screen)
            elif choice in (2, 3):
                note = service(("start", "stop")[choice - 2])
                if choice == 2:
                    note = diagnostic(recent_logs()) or note
            elif choice == 5:
                show_logs(screen)
            elif choice == 6:
                changed, note = asyncio.run(change_bot(screen))
                if changed and status.startswith("active"):
                    service("restart")
        except (OSError, subprocess.SubprocessError) as error:
            note = (
                str(error).splitlines()[0][:75] if str(error) else "Service unavailable"
            )


def service_pid():
    pid = detached_pid()
    if pid:
        return pid
    caller = os.environ.get("FEROKU_EXEC_PID", "")
    if caller.isdecimal() and int(caller) > 1:
        return int(caller)
    try:
        result = subprocess.run(
            ["systemctl", "--user", "show", UNIT, "--property=MainPID", "--value"],
            capture_output=True, text=True, timeout=5,
        )
        if result.returncode == 0 and result.stdout.strip().isdigit():
            return int(result.stdout.strip()) or None
    except (OSError, subprocess.SubprocessError):
        pass
    return None


def log_command(lines, follow):
    log = ROOT / "feroku.log"
    if detached_pid() or (log.exists() and service("is-active") in {"unavailable", "inactive"}):
        return ["tail", "-n", str(lines), *(["-F"] if follow else []), str(log)]
    return [
        "journalctl", "--user", "-u", UNIT, "--no-pager", "-o", "cat",
        "-n", str(lines), *(["-f"] if follow else []),
    ]


def cli(argv):
    import argparse
    from datetime import timedelta

    parser = argparse.ArgumentParser(prog="feroku", description="Run feroku without arguments to open the dashboard.")
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("status", help="Show service status, PID, memory and uptime")
    commands.add_parser("uptime", help="Show Feroku process uptime")
    commands.add_parser("modules", help="List installed external modules")
    commands.add_parser("version", help="Show version and Git branch")
    commands.add_parser("doctor", help="Check configuration and recent service errors")
    commands.add_parser("logs", help="Follow live Feroku logs")
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    if args.command == "modules":
        files = modules()
        print(f"Installed external modules: {len(files)}")
        for path in files:
            print(path.stem)
        return 0
    if args.command == "version":
        from .version import __version__, branch
        print(f"Feroku {'.'.join(map(str, __version__))} ({branch})")
        return 0
    if args.command == "logs":
        command = log_command(30, True)
        return os.execvp(command[0], command)

    import psutil

    pid = service_pid()
    try:
        process = psutil.Process(pid) if pid else None
        if process:
            uptime = timedelta(seconds=max(0, int(time.time() - process.create_time())))
            memory = process.memory_info().rss / 1024**2
    except (psutil.Error, OverflowError):
        process = None
    if args.command == "uptime":
        if not process:
            sys.exit("Feroku is not running or its PID is unavailable")
        print(uptime)
        return 0
    print("Service:", "active" if process else service("is-active"))
    if process:
        print(f"PID: {pid}\nUptime: {uptime}\nMemory: {memory:.1f} MiB")
    print(f"External modules: {len(modules())}")
    if args.command == "doctor":
        config = read_config()
        missing = [key for key in REQUIRED_CONFIG if not config.get(key)]
        issue = diagnostic(recent_logs())
        print("Setup:", "missing " + ", ".join(missing) if missing else "complete")
        if issue:
            print(issue, file=sys.stderr)
        return int(bool(missing or issue or not process))
    return 0


def read_config():
    config_path = ROOT / "config.json"
    try:
        config = json.loads(config_path.read_text()) if config_path.exists() else {}
    except (OSError, ValueError):
        sys.exit(f"Cannot read {config_path}. Check the file before restarting Feroku.")
    if not isinstance(config, dict):
        sys.exit(f"Expected a JSON object in {config_path}.")
    return config


def main(argv=()):
    os.chdir(ROOT)
    os.umask(0o077)
    if argv or os.environ.get("FEROKU_EXEC_PID"):
        try:
            return cli(argv)
        except (OSError, subprocess.SubprocessError) as error:
            sys.exit(f"feroku: {error}")
    config = read_config()
    if not all(config.get(key) for key in REQUIRED_CONFIG):
        os.execv(sys.executable, [sys.executable, "-m", "feroku"])
    try:
        curses.wrapper(dashboard)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
