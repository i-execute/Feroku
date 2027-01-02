import asyncio
import contextlib
import logging
import os
import string
import sys
import textwrap


class Cancelled(Exception):
    pass


@contextlib.contextmanager
def terminal(enabled=True):
    if not (enabled and sys.stdin.isatty() and sys.stdout.isatty()
            and os.getenv("TERM", "dumb") != "dumb"):
        yield None
        return
    try:
        import curses
        curses.setupterm()
    except (ImportError, OSError):
        yield None
        return
    except curses.error:
        yield None
        return
    screen = curses.initscr()
    streams = [
        handler for root in logging.getLogger().handlers
        for handler in getattr(root, "targets", (root,))
        if isinstance(handler, logging.StreamHandler)
        and getattr(handler.stream, "isatty", lambda: False)()
    ]

    def quiet(record):
        return False

    for handler in streams:
        handler.addFilter(quiet)
    try:
        curses.noecho()
        curses.raw()
        screen.keypad(True)
        with contextlib.suppress(curses.error):
            curses.curs_set(0)
        yield Setup(screen, curses)
    finally:
        for handler in streams:
            handler.removeFilter(quiet)
        screen.keypad(False)
        curses.noraw()
        curses.echo()
        curses.endwin()


class Setup:
    titles = ("Bot token", "API ID", "API hash", "Telegram ID")
    hints = (
        "Paste the token from @BotFather. Feroku sets up inline mode with 100% feedback and registers /start and /switch.",
        "Enter the numeric API ID from my.telegram.org.",
        "Paste the 32-character API hash from my.telegram.org.",
        "Enter the ID your bot sent you.",
    )

    def __init__(self, screen, curses, switching=False):
        self.switching = switching
        self.screen = screen
        self.step = None
        self.keys = curses
        self.accent = self.muted = 0
        self.field = curses.A_REVERSE
        if switching and not os.getenv("NO_COLOR"):
            with contextlib.suppress(curses.error):
                self.accent = curses.color_pair(1)
                self.muted = curses.color_pair(3)
                self.field = curses.color_pair(2)
        elif not os.getenv("NO_COLOR"):
            with contextlib.suppress(curses.error):
                curses.start_color()
                curses.use_default_colors()
                if curses.COLORS >= 256:
                    curses.init_pair(1, 111, -1)
                    curses.init_pair(2, 146, -1)
                    curses.init_pair(3, 189, 17)
                    self.accent = curses.color_pair(1)
                    self.muted = curses.color_pair(2)
                    self.field = curses.color_pair(3)

    def draw(self, step, value="", hint="", error="", status=""):
        screen = self.screen
        height, cols = screen.getmaxyx()
        width = min(64, cols - 6)
        left = (cols - width) // 2
        if step != self.step:
            screen.clear()
            self.step = step
        else:
            screen.erase()
        if width < 24 or height < 12:
            with contextlib.suppress(self.keys.error):
                screen.addnstr(0, 0, "Resize terminal or Esc", max(0, cols - 1))
            screen.refresh()
            return False
        lines = textwrap.wrap(hint or self.hints[step], width - 2)
        if len(lines) > height - 10:
            lines = textwrap.wrap(("Paste your bot token.", "Enter API ID.", "Enter API hash.", "Enter Telegram ID.")[step], width - 2)
        hint_rows = max(len(lines), 2)
        top = max(0, (height - 10 - hint_rows) // 2)

        def line(row, text, style=0):
            with contextlib.suppress(self.keys.error):
                screen.addnstr(top + row, left, text, width, style)

        bold = self.keys.A_BOLD
        bottom = min(height - top - 1, 9 + hint_rows)
        for y in range(1, bottom):
            with contextlib.suppress(self.keys.error):
                screen.addnstr(top + y, left - 2, "│", 1, self.muted)
                screen.addnstr(top + y, left + width + 1, "│", 1, self.muted)
        with contextlib.suppress(self.keys.error):
            screen.addnstr(top + bottom, left - 2, "╰" + "─" * (width + 2) + "╯", width + 4, self.muted)
        title = "FEROKU  /  CHANGE BOT" if self.switching else "FEROKU  /  SETUP".ljust(width - 5) + f"{step+1} / 4"
        with contextlib.suppress(self.keys.error):
            screen.addnstr(top, left - 2, "╭ " + title.ljust(width) + " ╮", width + 4, self.accent | bold)
        length, extra = divmod(width - 3, 4)
        bars = [("━" if i <= step else "·") * (length + (i < extra)) for i in range(4)]
        line(1, "━" * width if self.switching else " ".join(bars), self.accent)
        line(3, self.titles[step], self.accent | bold)
        for i, part in enumerate(lines):
            line(4 + i, part, self.muted)
        row = 5 + hint_rows
        display = "*" * len(value) if step in (0, 2) else value
        line(row, ("  " + (status or display[-(width-4):] + "▏")).ljust(width), self.field)
        if error:
            line(row + 1, error, self.accent | bold)
        if not status:
            line(min(row + 3, bottom - 1), "Enter  Continue    Esc  Exit" if width >= 28 else "Enter  Next   Esc  Exit", self.muted)
        screen.refresh()
        return True

    async def ask(self, step, hint="", error="", retry=False):
        value = ""
        keys = self.keys
        while True:
            ready = self.draw(step, value, hint, error)
            key = await asyncio.to_thread(self.screen.get_wch)
            if key in ("\x1b", "\x04", "\x03"):
                raise Cancelled
            if not ready or key == keys.KEY_RESIZE:
                continue
            if key in ("\n", "\r", keys.KEY_ENTER):
                value = value.strip()
                if not value and retry:
                    return ""
                if not value:
                    error = "Enter a value"
                elif step in (1, 3) and not (value.isascii() and value.isdigit() and 0 < int(value) < 2**63):
                    error = "Enter a positive number"
                elif step == 2 and (len(value) != 32 or not all(c in string.hexdigits for c in value)):
                    error = "Expected 32 hex digits"
                else:
                    return value
                value = ""
                continue
            if key in ("\b", "\x7f", keys.KEY_BACKSPACE):
                value = value[:-1]
            elif key == "\x15":
                value = ""
            elif isinstance(key, str) and key.isprintable() and len(value) < 256:
                value += key
            error = ""
