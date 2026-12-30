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
[[ "$width" =~ ^[0-9]+$ ]] || width=72
(( width > 68 )) && width=68
accent='' dim='' bright='' surface='' muted='' reset=''
if [[ -t 1 && -z "${NO_COLOR:-}" && "${TERM:-dumb}" != dumb ]]; then
    if [[ "${COLORTERM:-}" == truecolor || "${COLORTERM:-}" == 24bit || "$TERM" == *-direct ]]; then
        accent=$'\033[38;2;126;143;205m'
        dim=$'\033[38;2;167;183;226m'
        bright=$'\033[1;38;2;210;219;249m'
        surface=$'\033[48;2;23;39;90m'
        muted=$'\033[38;2;79;86;156m'
    else
        accent=$'\033[38;5;104m'
        dim=$'\033[38;5;146m'
        bright=$'\033[1;38;5;189m'
        surface=$'\033[48;5;17m'
        muted=$'\033[38;5;61m'
    fi
    reset=$'\033[0m'
fi
rule() {
    local bar
    printf -v bar '%*s' "$((width - 2))" ''
    printf '%s%s%s%s%s\n' "$accent" "$1" "${bar// /─}" "$2" "$reset"
}
phase=0
step() {
    phase=$((phase + 1))
    local bar='' i
    if (( width >= 46 )); then
        for ((i=1; i<=5; i++)); do
            if (( i <= phase )); then bar+="$accent━━"; else bar+="$muted··"; fi
        done
        printf '  %s  %s%02d/05%s   %s%s%s\n' "$bar" "$dim" "$phase" "$reset" "$bright" "$1" "$reset"
    else
        printf '%s%d/5%s  %s\n' "$accent" "$phase" "$reset" "$1"
    fi
}
if (( width >= 38 )); then
    printf '\n'
    rule '╭' '╮'
    printf '%s│%s  %sFEROKU%s%*s%sTelegram userbot  %s%s│%s\n' "$accent" "$surface" "$bright" "$reset$surface" "$((width - 28))" '' "$dim" "$reset" "$accent" "$reset"
    rule '╰' '╯'
    printf '\n'
else
    printf '\n%sFEROKU%s\n' "$bright" "$reset"
fi
trap 'printf "\n%sSetup stopped at step %d/5.%s\n" "$accent" "$phase" "$reset" >&2' ERR
step "Check environment"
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
    step "Download Feroku"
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
step "Set up feroku command"
launcher="$(mktemp "$bin/.feroku.XXXXXXXX")"
trap 'unlink "$launcher"' EXIT
printf '#!/usr/bin/env bash\ncd %q || exit 1\nexec .venv/bin/python -m feroku.tui\n' "$PWD" > "$launcher"
chmod 700 "$launcher"
mv -T "$launcher" "$bin/feroku"
trap - EXIT
case ":$PATH:" in
    *":$bin:"*) ;;
    *) printf '\n  %sReopen%s  ~/.local/bin/feroku\n' "$dim" "$reset" ;;
esac
printf '\n  %sReady%s  %sOpening feroku%s\n\n' "$bright" "$reset" "$dim" "$reset"
exec "$bin/feroku" <&3 3<&-
