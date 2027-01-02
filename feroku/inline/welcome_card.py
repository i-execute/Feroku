import hashlib
from pathlib import Path

import git
from gitdb.exc import BadName
from telethon import types

from ..version import __version__
from ._strings import _ServiceStrings


ROOT = Path(__file__).resolve().parents[2]
VIDEO = ROOT / "Storage" / "ExecuteForge.mp4"
INSTALLER = ROOT / "Storage" / "install.sh"
GITHUB = "https://github.com/i-execute/Feroku"
INSTALL_COMMAND = "curl -fsSL https://raw.githubusercontent.com/i-execute/Feroku/develop/Storage/install.sh | bash"
INSTALLER_BASE = "30adfbf252467d6ea42292d90f095c92f39cb326"
INSTALLER_BASE_SHA = "2e061f01363104935ca0c4bf335af9b66cdda80d2318164b033c0588eb620ee8"
FORGE_MODULE_COUNT = 66
S = _ServiceStrings().gettext
LINKS = (
    (S("welcome_source"), GITHUB),
    (S("welcome_modules_link"), "https://t.me/ExecuteForge"),
)
ICONS = {
    "title": (6007983438294949171, "💎"),
    "features": (5936088245560419529, "⚡️"),
    "feature": (5774022692642492953, "✅"),
    "rich": (6039630677182254664, "📂"),
    "backup": (5771449289972650710, "🎛"),
    "quick_start": (6037157012242960559, "⬇️"),
    "source": (6037475557082403885, "📁"),
    "modules": (6034969813032374911, "📄"),
}


def installer_snapshot(path):
    data = path.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    revision = INSTALLER_BASE if digest == INSTALLER_BASE_SHA else None
    if revision is None:
        try:
            with git.Repo(ROOT) as repo:
                origin = repo.remotes.origin
                if origin.url in {
                    GITHUB, GITHUB + ".git", "git@github.com:i-execute/Feroku.git",
                    "ssh://git@github.com/i-execute/Feroku.git",
                }:
                    for branch in ("develop", "main"):
                        try:
                            commit = repo.commit(f"refs/remotes/origin/{branch}")
                            blob = commit.tree / path.relative_to(ROOT).as_posix()
                            if blob.data_stream.read() == data:
                                revision = commit.hexsha
                                break
                        except (git.GitError, BadName, OSError, ValueError, KeyError, AttributeError):
                            continue
        except (git.GitError, BadName, OSError, ValueError, KeyError, AttributeError):
            pass
    return data, digest, revision


def _text(value):
    return types.TextPlain(str(value))


def _icon(role, value, custom):
    document_id, alt = ICONS[role]
    emoji = types.TextCustomEmoji(document_id, alt) if custom else _text(alt)
    return types.TextConcat([emoji, _text(" " + value)])


def _paragraph(value):
    return types.PageBlockParagraph(value)


def _cell(value, header=False, colspan=None):
    if isinstance(value, str):
        value = _text(value)
    return types.PageTableCell(
        header=header, align_center=True, text=value, colspan=colspan
    )


def _row(*cells):
    return types.PageTableRow(list(cells))


def _table(*rows):
    return types.PageBlockTable(
        types.TextEmpty(), list(rows), bordered=True, compact=True
    )


def welcome_message(video=None, installer=None, digest=None, revision=None, custom=True):
    caption = types.PageCaption(types.TextEmpty(), types.TextEmpty())
    blocks = []
    documents = []
    if video is not None:
        blocks.append(types.PageBlockVideo(video.id, caption, autoplay=True, loop=True))
        documents.append(video)
    blocks.extend([
        types.PageBlockTitle(_icon("title", S("welcome_title"), custom)),
        _paragraph(types.TextItalic(_text(S("welcome_intro")))),
        _table(
            _row(_cell(S("welcome_version"), header=True), _cell(types.TextFixed(_text("v" + ".".join(map(str, __version__)))))),
            _row(_cell(S("welcome_runtime"), header=True), _cell(types.TextFixed(_text("Python 3.10+")))),
            _row(_cell(S("welcome_framework"), header=True), _cell("Telethon")),
            _row(_cell(S("welcome_license"), header=True), _cell("AGPL-3.0")),
            _row(_cell(S("welcome_modules"), header=True), _cell(types.TextBold(_text(FORGE_MODULE_COUNT)))),
        ),
        types.PageBlockDetails(
            [
                _paragraph(_icon("feature", S("welcome_feature_modules"), custom)),
                _paragraph(_icon("rich", S("welcome_feature_rich"), custom)),
                _paragraph(_icon("backup", S("welcome_feature_backup"), custom)),
            ],
            _icon("features", S("welcome_features"), custom),
            open=True,
        ),
    ])
    quick_start = [
        _paragraph(_text(S("welcome_install_file" if installer is not None else "welcome_install_no_file"))),
        types.PageBlockPreformatted(_text(INSTALL_COMMAND), "bash"),
    ]
    if installer is not None:
        quick_start.append(types.PageBlockDocument(installer.id, caption))
        documents.append(installer)
    if digest is not None:
        if revision is None:
            commit_cell = _cell(S("welcome_uncommitted"), colspan=2)
            commit_row = _row(_cell(S("welcome_commit"), header=True), commit_cell)
        else:
            commit_row = _row(
                _cell(S("welcome_commit"), header=True),
                _cell(types.TextFixed(_text(revision[:7]))),
                _cell(types.TextButton(_text(S("welcome_github")), types.InlineButtonTypeUrl(f"{GITHUB}/commit/{revision}"))),
            )
        quick_start.append(_table(
            commit_row,
            _row(_cell(S("welcome_sha"), header=True), _cell(types.TextFixed(_text(digest)), colspan=2)),
        ))
    blocks.extend([
        types.PageBlockDetails(
            quick_start,
            _icon("quick_start", S("welcome_quick_start"), custom),
        ),
        types.PageBlockButtonRow([
            types.PageButton(_icon(role, label, custom), types.InlineButtonTypeUrl(url))
            for role, (label, url) in zip(("source", "modules"), LINKS)
        ], align_center=True),
    ])
    return types.InputRichMessage(blocks, documents=documents or None)
