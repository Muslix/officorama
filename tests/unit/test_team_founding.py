"""„Team einrichten“: welche Rollen es geben darf und mit welchen Regeln ein Team anfängt."""

import ntpath
import re

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.domain.meetings import LONGEST_RULE
from officorama.shared.language import Language
from officorama.team.domain.founding import (
    LONGEST_ROLE,
    LONGEST_TASK,
    MOST_ROLES,
    Kind,
    RolesRefusedError,
    accepted,
    crew_from,
    first_two,
    folders_of,
    roles_from,
    suggested,
)
from officorama.team.domain.starters import Starter, starters
from officorama.team.domain.team import Job
from tests.unit.language import german


def crew(*roles: str) -> tuple[Job, ...]:
    return tuple(Job(role, f"macht, was {role} macht") for role in roles)


def test_the_suggested_roles_have_their_spelling_and_each_is_there_once() -> None:
    assert roles_from([" leitung ", "PRÜFER", "Ton  und Musik", "ton und musik"]) == (
        "Leitung",
        "Prüfer",
        "Ton und Musik",
    )
    assert roles_from(["Pru\u0308fer"]) == ("Prüfer",)  # So schreibt es ein Mac.


@pytest.mark.parametrize(
    ("names", "why"),
    [
        ([], "mindestens eine"),
        ([""], "Buchstaben und Ziffern"),
        (["Ton | Musik"], "Buchstaben und Ziffern"),
        (["**Ton**"], "Buchstaben und Ziffern"),
        (["Ton, Musik"], "Buchstaben und Ziffern"),
        (["../Ton"], "Buchstaben und Ziffern"),
        (["Ton-"], "Buchstaben und Ziffern"),
        (["{0}"], "Buchstaben und Ziffern"),
        (["x" * (LONGEST_ROLE + 1)], f"höchstens {LONGEST_ROLE} Zeichen"),
        ([f"Rolle {number}" for number in range(MOST_ROLES + 1)], f"Mehr als {MOST_ROLES}"),
    ],
)
def test_other_roles_are_refused_with_a_sentence(names: list[str], why: str) -> None:
    with pytest.raises(RolesRefusedError) as refused:
        roles_from(names)
    assert why in german(refused.value.why)


def test_folders_are_ones_windows_can_make_and_nobody_shares_one() -> None:
    roles = roles_from(["Prüfer", "Pruefer", "Team", "CON", "Com1", "Größe-3", "Café", "\uff9e"])
    assert list(folders_of(roles).values()) == [
        "pruefer",
        "pruefer-2",
        "rolle-team",
        "rolle-con",
        "rolle-com1",
        "groesse-3",
        "cafe",
        "rolle",
    ]


def test_a_role_that_is_there_twice_keeps_its_first_sentence() -> None:
    twice = [Job("licht", "macht hell"), Job(" LICHT ", "macht dunkel"), Job("ton", "macht Krach")]
    assert crew_from(twice) == (Job("licht", "macht hell"), Job("Ton", "macht Krach"))


@pytest.mark.parametrize("nothing", ["", " \n ", "–", "***", "nichts", "\x00", "🎵"])
def test_a_role_without_a_task_is_refused(nothing: str) -> None:
    """Auch, was `team/` später für leer hielte."""
    with pytest.raises(RolesRefusedError) as refused:
        crew_from([*crew("Leitung"), Job("Ton", nothing)])
    assert german(refused.value.why) == "Schreib dazu, was die Rolle „Ton“ macht."


def test_a_task_is_one_sentence_and_not_a_page() -> None:
    longest = "x" * LONGEST_TASK
    assert crew_from([Job("Ton", f" {longest}\n")]) == (Job("Ton", longest),)
    with pytest.raises(RolesRefusedError) as refused:
        crew_from([Job("Ton", f"{longest}x")])
    assert f"höchstens {LONGEST_TASK} Zeichen" in german(refused.value.why)


@pytest.mark.parametrize("kind", Kind)
@pytest.mark.parametrize("language", Language)
def test_every_suggested_team_is_one_the_office_accepts(language: Language, kind: Kind) -> None:
    roles = suggested(language)[kind]
    chosen = crew(*roles)
    assert crew_from(chosen) == chosen
    assert set(first_two(kind, language)) <= set(roles)


# Die ersten Arbeitsregeln


@pytest.mark.parametrize("kind", Kind)
@pytest.mark.parametrize("language", Language)
def test_the_first_rules_are_few_and_the_board_takes_them(language: Language, kind: Kind) -> None:
    roles = suggested(language)[kind]
    rules = starters(roles, language)
    assert 3 <= len(rules) <= 6
    assert len({rule.text for rule in rules}) == len(rules)
    assert all(len(rule.text) <= LONGEST_RULE and set(rule.roles) <= set(roles) for rule in rules)
    text = "\n".join(rule.text for rule in rules)
    # Sie gehören zu keinem bestimmten Projekt und nennen keine der alten Dateien.
    assert not re.search(r"godot|blender|\{|\}|\.md", text, re.IGNORECASE)


def test_who_checks_depends_on_who_is_there() -> None:
    def checked(*roles: str) -> str:
        return starters(roles, Language.GERMAN)[1].text

    assert "prüft die Rolle Test," in checked("Leitung", "Ton", "Test")
    assert "prüft eine andere Rolle" in checked("Leitung", "Ton")
    assert "hat der Nutzer" in checked("Ton")


def test_a_rule_for_one_role_comes_only_with_it() -> None:
    def meant(*roles: str) -> list[tuple[str, ...]]:
        return [rule.roles for rule in starters(roles, Language.GERMAN) if rule.roles]

    assert meant("Ton", "Licht") == []
    assert meant("Leitung", "Ton") == [("Leitung",)]
    assert meant("Ton", "Prüfer", "Leitung") == [("Leitung",), ("Prüfer",)]


def test_alone_nobody_needs_rules_about_the_others() -> None:
    assert starters(["Ton"], Language.ENGLISH) == (
        Starter("A card goes to checking only once what it says under “Done when …” is true."),
        Starter("The user has the verdict on finished cards."),
    )


_ROWS = st.tuples(st.text(max_size=LONGEST_ROLE + 1), st.text(max_size=LONGEST_TASK + 1))


@given(st.lists(_ROWS, max_size=MOST_ROLES + 1))
def test_whatever_is_accepted_has_a_folder_of_its_own(rows: list[tuple[str, str]]) -> None:
    try:
        chosen = crew_from(Job(*row) for row in rows)
    except RolesRefusedError:
        return
    roles = tuple(job.role for job in chosen)
    assert tuple(accepted(role) for role in roles) == roles
    # Unter ihrem Ordner legt jede Rolle ihre Dokumente ab, auch unter Windows.
    folders = [f"docs/{folder}".casefold() for folder in folders_of(roles).values()]
    assert len(set(folders)) == len(roles)
    assert not any(ntpath.isreserved(path) for path in folders)
    assert all(len(rule.text) <= LONGEST_RULE for rule in starters(roles, Language.GERMAN))
