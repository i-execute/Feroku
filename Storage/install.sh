#!/usr/bin/env bash
set -euo pipefail
umask 077
if (( EUID == 0 )); then
    printf '%s\n' 'Run Feroku as a regular user.' >&2
    exit 1
fi
if ! { exec 3</dev/tty; } 2>/dev/null; then
    printf '%s\n' 'Run this installer from an interactive terminal.' >&2
    exit 1
fi
python3 -c 'import curses, sys, venv; sys.exit(sys.version_info < (3, 10))' || {
    printf '%s\n' 'Install Python 3.10+ with curses and venv.' >&2
    exit 1
}
for tool in curl tar git; do
    command -v "$tool" >/dev/null || {
        printf "Install %s before running Feroku.\n" "$tool" >&2
        exit 1
    }
done
root="${FEROKU_HOME:-$HOME/.local/share/feroku}"
root="${root%/}"
bin="$HOME/.local/bin"
mkdir -p "$bin" "$(dirname "$root")"
if [[ ! -d "$root/feroku" ]]; then
    if [[ -e "$root" && ( ! -d "$root" || -n "$(ls -A "$root")" ) ]]; then
        printf '%s\n' "Installation directory is not empty: $root" >&2
        exit 1
    fi
    stage="$(mktemp -d "$(dirname "$root")/.feroku-install.XXXXXXXX")"
    trap 'rm -rf -- "$stage"' EXIT
    curl -fsSL --connect-timeout 10 --max-time 120 --retry 2 -o "$stage/source.tar.gz" https://codeload.github.com/i-execute/Feroku/tar.gz/refs/heads/develop
    mkdir "$stage/source"
    tar -xzf "$stage/source.tar.gz" --strip-components=1 -C "$stage/source"
    test -f "$stage/source/feroku/tui.py"
    test -f "$stage/source/Storage/requirements.txt"
    mv -T "$stage/source" "$root"
    rm -rf -- "$stage"
    trap - EXIT
fi
cd "$root"
if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
fi
.venv/bin/python -m pip install --disable-pip-version-check -r Storage/requirements.txt
launcher="$(mktemp "$bin/.feroku.XXXXXXXX")"
trap 'unlink "$launcher"' EXIT
printf '#!/usr/bin/env bash\ncd %q || exit 1\nexec .venv/bin/python -m feroku.tui\n' "$PWD" > "$launcher"
chmod 700 "$launcher"
mv -T "$launcher" "$bin/feroku"
trap - EXIT
case ":$PATH:" in
    *":$bin:"*) ;;
    *) printf '%s\n' 'To reopen Feroku, run ~/.local/bin/feroku or add ~/.local/bin to PATH.' ;;
esac
exec "$bin/feroku" <&3 3<&-
