import re
from copy import copy


_BLOCK = r"(?:blockquote|pre|h[1-6]|p|ul|ol|li|table|details|footer|hr)"
_BREAK = r"(?:<br\s*/?>|\n)"


def compact_lines(text):
    return re.sub(r"\n(?:[ \t]*\n)+", "\n", text.replace("\r\n", "\n"))


def compact_html(text):
    text = re.sub(
        rf"{_BREAK}(?:[ \t]*{_BREAK})+",
        lambda match: "<br>" if "<" in match[0] else "\n",
        compact_lines(text),
        flags=re.I,
    )
    text = re.sub(rf"{_BREAK}[ \t]*(?=<{_BLOCK}\b)", "", text, flags=re.I)
    text = re.sub(rf"(</{_BLOCK}>|<hr\s*/?>)[ \t]*{_BREAK}", r"\1", text, flags=re.I)
    return re.sub(r"\n(?=(?:</code>)?</pre>)", "", text, flags=re.I)


def compact_input(value):
    field = {"InputRichMessageHTML": "html", "InputRichMessageMarkdown": "markdown"}.get(
        type(value).__name__
    )
    if field is None:
        return value
    result = copy(value)
    normalize = compact_html if field == "html" else compact_lines
    setattr(result, field, normalize(getattr(value, field)))
    return result
