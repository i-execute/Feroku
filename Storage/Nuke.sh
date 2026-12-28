#!/usr/bin/env bash
set -euo pipefail
umask 077
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
[[ "$root" != / && "$root" != "$HOME" && -f "$root/feroku/__main__.py" ]] || exit 1
cd /
runner=(python3 -I "$root/Storage/nuke.py" "${1:-}")
if grep -qE '/feroku\.service(/|$)' /proc/self/cgroup; then
    scope=(--user)
    if (( EUID == 0 )); then scope=(); fi
    exec systemd-run "${scope[@]}" --collect --quiet -- "${runner[@]}"
fi
exec "${runner[@]}"
