import pytest

from news_mcp.errors import InvalidInputError
from news_mcp.matching import compile_query

TITLE = "Spoorstaking NMBS: één op de drie treinen rijdt niet"
TEASER = "Reizigers in Gent krijgen de raad om thuis te werken."


@pytest.mark.parametrize(
    ("query", "matches"),
    [
        ("spoorstaking", True),
        ("staking", True),  # part of a compound
        ("STAKING", True),
        ("een", True),  # accents don't matter
        ("nmbs", True),
        ("gent", True),
        ("rij", False),  # a short word only counts as a whole word
        ("staking gent", True),
        ("staking voetbal", False),
        ("staking AND voetbal", False),
        ("staking OR voetbal", True),
        ("voetbal OR staking AND gent", True),
        ("(voetbal OR staking) AND aalst", False),
        ("staking NOT gent", False),
        ("staking AND NOT (voetbal OR aalst)", True),
        ('"drie treinen"', True),
        ('"treinen drie"', False),
        ("\u201cdrie treinen\u201d", True),
        ("staking, treinen", True),
    ],
)
def test_query_syntax(query: str, matches: bool) -> None:
    assert (compile_query(query)(TITLE, TEASER) > 0) is matches


def test_a_hit_in_the_title_scores_higher() -> None:
    score = compile_query("staking")
    assert score("Staking", "") > score("", "staking") > score("", "") == 0


@pytest.mark.parametrize("query", ["(staking", "staking)", "staking OR", "AND staking", "NOT", "?"])
def test_unreadable_queries(query: str) -> None:
    with pytest.raises(InvalidInputError, match="Can't read the query"):
        compile_query(query)
