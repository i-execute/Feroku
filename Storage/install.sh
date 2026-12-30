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
width="$(stty size <&3 2>/dev/null || true)"
width="${width##* }"
[[ "$width" =~ ^[1-9][0-9]*$ ]] || width=72
accent='' reset='' clear='' end=$'\n'
if [[ -t 1 && "${TERM:-dumb}" != dumb ]]; then
    clear=$'\r\033[2K'
    end=''
    if [[ -z "${NO_COLOR:-}" ]]; then
        accent=$'\033[1;38;5;111m'
        reset=$'\033[0m'
        if [[ "${COLORTERM:-}" == truecolor || "${COLORTERM:-}" == 24bit || "$TERM" == *-direct ]]; then
            accent=$'\033[1;38;2;167;183;226m'
        fi
    fi
fi
phase=0
step() {
    phase=$((phase + 1))
    local prefix="Feroku  $phase/5  "
    (( width >= 38 )) || prefix="$phase/5 "
    printf '%s%s%s%s%.*s%s' "$clear" "$accent" "$prefix" "$reset" "$((width - ${#prefix} - 1))" "$1" "$end"
}
trap 'printf "\nSetup stopped at step %d/5.\n" "$phase" >&2' ERR
step "Check environment"
python3 -c 'import curses, sys, venv; sys.exit(sys.version_info < (3, 10))' || {
    printf '\n%s\n' 'Install Python 3.10+ with curses and venv.' >&2
    exit 1
}
for tool in curl git; do
    command -v "$tool" >/dev/null || {
        printf "\nInstall %s before running Feroku.\n" "$tool" >&2
        exit 1
    }
done
root="${FEROKU_HOME:-$HOME/.local/share/feroku}"
root="${root%/}"
bin="$HOME/.local/bin"
mkdir -p "$bin" "$(dirname "$root")"
if [[ ! -e "$root/.git" ]]; then
    if [[ ! -d "$root/feroku" && -e "$root" && ( ! -d "$root" || -n "$(ls -A "$root")" ) ]]; then
        printf '\n%s\n' "Installation directory is not empty: $root" >&2
        exit 1
    fi
    step "Download Feroku"
    stage="$(mktemp -d "$(dirname "$root")/.feroku-install.XXXXXXXX")"
    trap 'rm -rf -- "$stage"' EXIT
    git clone --quiet --single-branch --branch develop https://github.com/i-execute/Feroku.git "$stage/source"
    test -f "$stage/source/feroku/tui.py"
    test -f "$stage/source/Storage/requirements.txt"
    if [[ -d "$root/feroku" ]]; then
        repo=(git --git-dir="$stage/source/.git" --work-tree="$root")
        base=""
        while read -r revision; do
            "${repo[@]}" read-tree "$revision"
            if "${repo[@]}" diff --quiet "$revision" --; then
                base="$revision"
                break
            fi
        done < <("${repo[@]}" rev-list --first-parent HEAD)
        if [[ -z "$base" ]]; then
            printf '\nCould not match this installation to an unmodified release. Files left untouched.\n' >&2
            exit 1
        fi
        "${repo[@]}" update-ref HEAD "$base"
        mv -T "$stage/source/.git" "$root/.git"
        git -C "$root" merge --quiet --ff-only --no-overwrite-ignore origin/develop
    else
        mv -T "$stage/source" "$root"
    fi
    rm -rf -- "$stage"
    trap - EXIT
else
    step "Use local installation"
fi
cd "$root"
step "Prepare Python"
if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
fi
step "Install dependencies"
.venv/bin/python -m pip install --quiet --disable-pip-version-check -r Storage/requirements.txt
step "Opening feroku"
launcher="$(mktemp "$bin/.feroku.XXXXXXXX")"
trap 'unlink "$launcher"' EXIT
printf '#!/usr/bin/env bash\ncd %q || exit 1\nexec .venv/bin/python -m feroku.tui\n' "$PWD" > "$launcher"
chmod 700 "$launcher"
mv -T "$launcher" "$bin/feroku"
trap - EXIT
printf '%s' "$clear"
exec "$bin/feroku" <&3 3<&-
