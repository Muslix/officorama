"""Ob zwei Angaben zu Dateien dieselbe meinen können (docs/adr/0091-dieselben-dateien.md)."""

from fnmatch import fnmatchcase

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.domain.named_files import can_meet, meeting, touching

CRANE = "game/hafen/kran.gd"


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (CRANE, CRANE),
        ("Game\\Hafen\\Kran.gd", CRANE),
        ("./game/hafen/kran.gd", CRANE),
        ("game/hafen", CRANE),
        ("game/hafen/", CRANE),
        ("game", "game/hafen/"),
        ("game/hafen/*.gd", CRANE),
        ("game/**/kran.gd", CRANE),
        ("game/**/kran.gd", "game/kran.gd"),
        ("**/kran.gd", CRANE),
        ("**/kran.gd", "kran.gd"),
        ("*.gd", CRANE),
        ("kran.gd", CRANE),
        ("kran.??", CRANE),
        ("game/*/kran.gd", "game/hafen/*.gd"),
        ("game/hafen/kr*", "game/hafen/*an.gd"),
        ("hafen", CRANE),
        ("game/stufe.2", "game/stufe.2/kran.gd"),
        ("game/stufe.2/", "*.tscn"),
        (".github", ".github/pruefen.yml"),
    ],
)
def test_they_can_mean_the_same_file(one: str, other: str) -> None:
    assert can_meet(one, other)
    assert can_meet(other, one)


@pytest.mark.parametrize(
    ("one", "other"),
    [
        (CRANE, "game/hafen/kai.gd"),
        ("game/haf", CRANE),
        ("hafen/", CRANE),
        ("*.tscn", CRANE),
        ("game/industrie/*", "game/hafen/*"),
        ("kran.gd", "game/hafen/kran.gd.uid"),
        ("kran.?", CRANE),
        ("", CRANE),
        ("  ", CRANE),
        ("/", CRANE),
    ],
)
def test_they_never_mean_the_same_file(one: str, other: str) -> None:
    assert not can_meet(one, other)
    assert not can_meet(other, one)


@given(st.text("ab*?/", max_size=7), st.text("ab*?/", max_size=7), st.text("ab/", max_size=6))
def test_what_both_hit_is_never_missed(one: str, other: str, file: str) -> None:
    is_file = file and file.strip("/") == file
    if is_file and fnmatchcase(file, one) and fnmatchcase(file, other):
        assert can_meet(one, other)
        assert touching((one,), frozenset({file})) == (file,)


def test_the_more_exact_of_the_two_is_named() -> None:
    assert meeting(("game/hafen",), (CRANE,)) == (CRANE,)
    assert meeting((CRANE,), ("game/hafen",)) == (CRANE,)
    assert meeting((CRANE,), ("*.gd",)) == (CRANE,)
    assert meeting(("*.gd",), (CRANE,)) == (CRANE,)
    assert meeting(("*.gd", "game"), (CRANE,)) == (CRANE,)


def test_without_any_files_nothing_is_known() -> None:
    assert meeting((), (CRANE,)) == meeting((CRANE,), ()) == ()
    assert touching((), frozenset({CRANE})) == ()


def test_what_git_names_falls_under_a_folder_or_a_pattern() -> None:
    changed = frozenset({CRANE, "game/hafen/kai.tscn", "docs/hafen.md", "game/neu/"})
    assert touching(("game/hafen",), changed) == ("game/hafen/kai.tscn", CRANE)
    assert touching(("*.gd",), changed) == (CRANE, "game/neu/")
    assert touching(("game/neu/boje.gd",), changed) == ("game/neu/",)
    assert touching(("docs/licht.md",), changed) == ()
