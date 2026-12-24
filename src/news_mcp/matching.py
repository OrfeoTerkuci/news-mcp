"""Matching a search query against headlines, for sources without a search of their own.

The syntax is the Guardian's: AND, OR, NOT, brackets and quoted phrases; words side by side must
all occur.
"""

import re
import unicodedata
from collections.abc import Callable

from news_mcp.errors import InvalidInputError

type Scorer = Callable[[str, str], int]
"""Scores a title and teaser against a query. 0 means no match; a hit in the title counts double."""

# Dutch joins words, so "staking" should also find "spoorstaking". Short words turn up inside
# unrelated ones ("gent" in "intelligentie"), so up to this length only the whole word counts.
WHOLE_WORD_LENGTH = 4

_TOKEN = re.compile(r'"([^"]*)"|([()])|([^\s()"]+)')
_CURLY_QUOTES = str.maketrans("“”„", '"""')
_OPERATORS = frozenset({"AND", "OR", "NOT"})


def compile_query(query: str) -> Scorer:
    """Raises ``InvalidInputError`` if the brackets or operators don't add up."""
    return _Parser(query).parse()


class _Parser:
    def __init__(self, query: str) -> None:
        self._query = query
        self._tokens: list[tuple[str, bool]] = []
        """Each token, and whether it is a bracket or operator."""
        for phrase, bracket, word in _TOKEN.findall(query.translate(_CURLY_QUOTES)):
            if bracket or word in _OPERATORS:
                self._tokens.append((bracket or word, True))
            elif term := _normalise(phrase or word).strip(" .,;:!?"):
                self._tokens.append((term, False))
        self._next = 0

    def parse(self) -> Scorer:
        scorer = self._either()
        if self._next < len(self._tokens):
            raise self._error()
        return scorer

    def _either(self) -> Scorer:
        options = [self._all()]
        while self._take("OR"):
            options.append(self._all())
        return lambda title, teaser: sum(o(title, teaser) for o in options)

    def _all(self) -> Scorer:
        parts = [self._single()]
        while self._next < len(self._tokens) and not self._at("OR") and not self._at(")"):
            self._take("AND")
            parts.append(self._single())

        def score(title: str, teaser: str) -> int:
            scores = [p(title, teaser) for p in parts]
            return sum(scores) if all(scores) else 0

        return score

    def _single(self) -> Scorer:
        if self._take("NOT"):
            excluded = self._single()
            return lambda title, teaser: int(not excluded(title, teaser))
        if self._take("("):
            inner = self._either()
            if not self._take(")"):
                raise self._error()
            return inner
        if self._next == len(self._tokens) or self._tokens[self._next][1]:
            raise self._error()
        term = self._tokens[self._next][0]
        self._next += 1
        return _term(term)

    def _at(self, symbol: str) -> bool:
        return self._next < len(self._tokens) and self._tokens[self._next] == (symbol, True)

    def _take(self, symbol: str) -> bool:
        if not self._at(symbol):
            return False
        self._next += 1
        return True

    def _error(self) -> InvalidInputError:
        return InvalidInputError(
            f"Can't read the query {self._query!r}. Check the brackets, and that AND, OR and NOT "
            "have a search term next to them."
        )


def _term(term: str) -> Scorer:
    pattern = re.escape(term)
    if len(term) <= WHOLE_WORD_LENGTH:
        pattern = rf"(?<!\w){pattern}(?!\w)"
    found = re.compile(pattern).search

    def score(title: str, teaser: str) -> int:
        in_title = found(_normalise(title)) is not None
        in_teaser = found(_normalise(teaser)) is not None
        return 2 * in_title + in_teaser

    return score


def _normalise(text: str) -> str:
    """Lowercase, without accents or repeated whitespace."""
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return " ".join("".join(c for c in decomposed if not unicodedata.combining(c)).split())
