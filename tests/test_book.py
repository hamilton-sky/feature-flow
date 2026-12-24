import re

import pytest

from skywrights import book
from skywrights.repo import Problem

PAGES = book.pages()
PLACES = set(PAGES) | {f"{name}:{section}" for name, page in PAGES.items() for section in page["sections"]}


def test_the_contents_name_every_page_once():
    listed = re.findall(r"(?m)^  ([\w/]+) ", book.contents())
    assert listed == list(PAGES) == book.ORDER
    assert len(book.contents().split()) < 260  # it is loaded in every session


@pytest.mark.parametrize("name", PAGES)
def test_a_page_is_short_and_every_section_is_in_the_index(name):
    page = PAGES[name]
    assert {"type", "title", "description", "not_for"} <= set(page)
    assert set(page["index"]) - {""} == set(page["sections"])
    assert len(page["text"].split()) < (900 if "/" in name else 500)
    if "/" in name:
        assert f"`skywrights get {name}`" in PAGES[name.split("/")[0]]["text"]


def test_every_place_a_page_points_to_exists():
    for page in PAGES.values():
        for place in re.findall(r"`(?:skywrights get )?([a-z/]+:[a-z-]+)`|`skywrights get ([a-z/]+)`", page["text"]):
            assert (place[0] or place[1]) in PLACES
    for words, places in book.index():
        assert places, f"`see` for {words!r} leads nowhere"
        assert set(places) <= PLACES
        assert len(places) <= 3


@pytest.mark.parametrize("name", sorted(PLACES))
def test_get_prints_every_page_and_section(name):
    text = book.get(name)
    assert text.startswith("# " if ":" not in name else "## ")
    assert "{#" not in text and "index " not in text.splitlines()[0]


def test_get_helps_when_the_name_is_wrong():
    with pytest.raises(Problem, match="Try `skywrights get review/security`"):
        book.get("security")
    with pytest.raises(Problem, match="The sections: skip"):
        book.get("plan:nope")


@pytest.mark.parametrize(
    ("words", "place"),
    [
        ("flaky test", "debug:sometimes"),
        ("fails only in CI", "debug:sometimes"),
        ("skip a test", "build:never-weaken"),
        ("migration", "plan/migration"),
        ("rename a column", "plan/migration"),
        ("security", "review/security"),
        ("password", "review/security"),
        ("add a dependency", "build:reuse"),
        ("empty state", "designer:states"),
        ("done when", "plan:done-when"),
        ("scope", "plan:parts"),
        ("typo", "plan:skip"),
        ("prompt injection", "review:fresh"),
        ("subagent", "agents:ask"),
        ("second reviewer", "agents:reviewer"),
        ("large feature", "agents/flows:feature"),
        ("stuck bug", "agents/flows:stuck"),
        ("old page still open", "plan:risks"),
    ],
)
def test_search_finds_the_page_first(words, place):
    found = [name for name, _ in book.search(words)]
    assert found and found[0].split(":")[0] == place.split(":")[0]
    assert place in found or ":" not in place


def test_words_with_several_places_show_all_of_them():
    assert {name for name, _ in book.search("edge cases")} >= {"designer:states", "review:bugs"}


def test_search_finds_nothing_for_what_the_book_does_not_cover():
    assert book.search("docker image size") == []
    assert book.search("the of and") == []
