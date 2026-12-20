#!/usr/bin/env bash
set -euo pipefail
umask 077
if (( EUID == 0 )); then
    printf '%s\n' 'Run Feroku as a regular user.' >&2
    exit 1
fi
root="${FEROKU_HOME:-$HOME/.local/share/feroku}"
bin="$HOME/.local/bin"
mkdir -p "$bin" "$(dirname "$root")"
if [[ ! -d "$root/feroku" ]]; then
    mkdir -p "$root"
    if [[ -n "$(ls -A "$root")" ]]; then
        printf '%s\n' "Installation directory is not empty: $root" >&2
        exit 1
    fi
    archive="$(mktemp)"
    trap 'unlink "$archive"' EXIT
    curl -fsSL --connect-timeout 10 --max-time 60 --retry 2 -o "$archive" https://codeload.github.com/i-execute/Feroku/tar.gz/refs/heads/develop
    tar -xzf "$archive" --strip-components=1 -C "$root"
    unlink "$archive"
    trap - EXIT
fi
cd "$root"
python3 -c 'import curses, sys; sys.exit(sys.version_info < (3, 10))' || {
    printf '%s\n' 'Install Python 3.10+ with curses and venv.' >&2
    exit 1
}
python3 -m venv .venv
.venv/bin/python -m pip install --disable-pip-version-check -r Storage/requirements.txt
printf '#!/usr/bin/env bash\ncd %q || exit 1\nexec .venv/bin/python -m feroku.tui\n' "$PWD" > "$bin/feroku"
chmod 700 "$bin/feroku"
case ":$PATH:" in
    *":$bin:"*) ;;
    *) printf '%s\n' 'Add ~/.local/bin to your PATH to run feroku from any directory.' ;;
esac
exec "$bin/feroku" </dev/tty
