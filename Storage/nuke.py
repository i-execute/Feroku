import json
import logging
import os
import re
import shlex
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path


def owned(path):
    return not path.is_symlink() and path.exists() and path.stat().st_uid == os.getuid()


def targets(home, temp, owner):
    paths = []
    for base in home.glob(".*_on_userbot"):
        if owned(base) and base.is_dir() and not (base / owner).is_symlink():
            paths.append(base / owner)
    for path in temp.iterdir():
        if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*-" + owner, path.name) or path.name.startswith("feroku-"):
            if owned(path):
                paths.append(path)
    return paths


def matches(arg, paths):
    return any(arg == path or arg.startswith(path + "/") for path in paths)


def related(unit, paths):
    for line in unit.read_text(errors="replace").splitlines():
        key, _, value = line.partition("=")
        if key.strip() in ("WorkingDirectory", "ExecStart"):
            try:
                if matches(value.strip().strip('"'), paths) or any(matches(word, paths) for word in shlex.split(value)):
                    return True
            except ValueError:
                continue
    return False


def live_services(command, paths):
    try:
        result = subprocess.run(
            [*command, "show", "--all", "--no-pager",
             "--property=Id,ExecStart,WorkingDirectory,MainPID,Transient", "*.service"],
            capture_output=True, text=True, timeout=30, check=True,
        )
    except FileNotFoundError:
        return {}
    except subprocess.CalledProcessError as error:
        if "Failed to connect" in (error.stderr or ""):
            logging.warning("No systemd connection, scanning local files")
            return {}
        raise

    services = {}
    for block in result.stdout.split("\n\n"):
        fields = dict(line.split("=", 1) for line in block.splitlines() if "=" in line)
        name = fields.get("Id", "")
        if not name.endswith(".service") or "/" in name or fields.get("MainPID") == str(os.getpid()):
            continue
        if matches(fields.get("WorkingDirectory", ""), paths):
            services[name] = fields.get("Transient") == "yes"
            continue
        for args in re.findall(r"argv\[\]=(.*?) ;", fields.get("ExecStart", "")):
            try:
                if any(matches(word, paths) for word in shlex.split(args)):
                    services[name] = fields.get("Transient") == "yes"
                    break
            except ValueError:
                continue
    return services


def processes(paths):
    found = {}
    for proc in Path("/proc").iterdir():
        if not proc.name.isdigit() or int(proc.name) in (1, os.getpid()):
            continue
        try:
            if proc.stat().st_uid != os.getuid():
                continue
            start = (proc / "stat").read_text().rsplit(")", 1)[1].split()[19]
            args = (proc / "cmdline").read_bytes().decode(errors="replace").split("\0")
            if not args[0]:
                continue
            if any(matches(arg, paths) for arg in args) or (
                args[1:3] == ["-m", "feroku"] and matches(os.readlink(proc / "cwd"), paths)
            ) or matches(os.readlink(proc / "exe").removesuffix(" (deleted)"), paths):
                found[int(proc.name)] = start
        except (OSError, IndexError):
            continue
    return found


def stop_processes(paths):
    original = processes(paths)
    for sig, delay in ((signal.SIGTERM, 3), (signal.SIGKILL, 1)):
        for pid, start in processes(paths).items():
            if original.get(pid) == start:
                try:
                    os.kill(pid, sig)
                except ProcessLookupError:
                    pass
        deadline = time.monotonic() + delay
        while time.monotonic() < deadline:
            if not processes(paths):
                return
            time.sleep(0.1)
    if remaining := processes(paths):
        raise RuntimeError(f"Processes still running: {list(remaining)}")


def cleanup(root, home, temp, owner):
    if not re.fullmatch("[1-9][0-9]*", owner):
        raise ValueError("Missing or invalid Feroku owner ID")
    if root in (home, temp, Path("/")) or not (root / "feroku/__main__.py").is_file():
        raise ValueError("Invalid Feroku installation")
    data = targets(home, temp, owner)
    paths = tuple(map(str, [root, *data]))
    units = home / ".config/systemd/user"
    command = ["systemctl", "--user"]
    if os.getuid() == 0 and home == Path.home():
        units = Path("/etc/systemd/system")
        command = ["systemctl"]
    selected = live_services(command, paths)
    files = []
    for unit in units.glob("*.service"):
        if owned(unit) and unit.is_file() and related(unit, paths):
            selected.setdefault(unit.name, False)
            files.append(unit)
    links = [
        link for link in units.glob("*.*/*.service")
        if link.parent.suffix in (".wants", ".requires") and not link.parent.is_symlink()
        and link.is_symlink() and link.name in selected and link.resolve() in files
    ]
    for name, transient in selected.items():
        logging.info("Stopping %s", name)
        action = ["stop"] if transient else ["disable", "--now"]
        subprocess.run([*command, *action, "--", name], check=True, timeout=120)
    for name in selected:
        state = subprocess.run(
            [*command, "is-active", "--", name], capture_output=True, text=True, timeout=10
        )
        if state.stdout.strip() not in ("inactive", "failed", "unknown"):
            raise RuntimeError(f"Unable to confirm shutdown of {name}")
    stop_processes(paths)
    for link in links:
        if link.is_symlink():
            link.unlink()
    for unit in files:
        unit.unlink(missing_ok=True)
    if selected:
        subprocess.run([*command, "daemon-reload"], check=True, timeout=30)
    for path in [*data, root]:
        if not owned(path):
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
        if path.parent.parent == home and path.parent.name.endswith("_on_userbot"):
            if not any(path.parent.iterdir()):
                path.parent.rmdir()
    leftovers = [str(p) for p in [*files, *data, root] if p.exists()]
    leftovers.extend(str(link) for link in links if link.is_symlink())
    remaining = list(processes(paths))
    logging.info("Remaining paths=%s processes=%s", leftovers, remaining)
    if leftovers or remaining:
        raise RuntimeError("Incomplete removal")


if __name__ == "__main__":
    root = Path(__file__).resolve().parents[1]
    home = Path.home()
    logging.basicConfig(filename=home / ".feroku-nuke.log", level=logging.INFO, format="%(asctime)s %(message)s")
    try:
        owner = sys.argv[1] or str(json.loads((root / "config.json").read_text()).get("owner_id"))
        cleanup(root, home, Path("/tmp"), owner)
    except Exception:
        logging.exception("Feroku removal failed")
        raise
