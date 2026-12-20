import re


def compact_lines(text):
    return re.sub(r"\n(?:[ \t]*\n)+", "\n", text.replace("\r\n", "\n"))


def compact_html(text):
    return re.sub(
        r"(?:<br\s*/?>|\n)(?:[ \t]*(?:<br\s*/?>|\n))+",
        lambda match: "<br>" if "<" in match[0] else "\n",
        compact_lines(text),
        flags=re.I,
    )
