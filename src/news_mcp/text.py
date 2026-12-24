"""Turning upstream HTML snippets into plain text, and cutting long texts."""

import re
from html.parser import HTMLParser
from typing import override


class _TextExtractor(HTMLParser):
    _BLOCK_TAGS = frozenset({"p", "br", "div", "li", "h1", "h2", "h3", "h4", "blockquote"})

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    @override
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._BLOCK_TAGS:
            self.parts.append(" ")

    @override
    def handle_data(self, data: str) -> None:
        self.parts.append(data)


def html_to_text(value: str | None) -> str | None:
    """Strip tags and entities and collapse whitespace. Returns None for empty input."""
    if value is None:
        return None
    parser = _TextExtractor()
    parser.feed(value)
    parser.close()
    text = " ".join("".join(parser.parts).split())
    return text or None


def cut_words(text: str, start: int, limit: int | None) -> tuple[str, int, int]:
    """Return at most ``limit`` words from word ``start`` (from 1), the last word's number, and
    the number of words in the whole text. Line breaks between the words are kept.
    """
    words = list(re.finditer(r"\S+", text))
    chosen = words[start - 1 :] if limit is None else words[start - 1 : start - 1 + limit]
    if not chosen:
        return "", start - 1, len(words)
    part = text[chosen[0].start() : chosen[-1].end()]
    return part, start - 1 + len(chosen), len(words)
