"""Wer mit wem dieselben Dateien ändert, und wie das in Warnung und Karte dasteht."""

from dataclasses import replace
from datetime import timedelta
from itertools import combinations

import pytest

from officorama.buero.domain.alarms import all_colliding, colliding, pair_of
from officorama.buero.domain.overlaps import Clash, by_office, clashes
from officorama.buero.domain.readings import (
    Addressee,
    Checkout,
    Condition,
    Office,
    Person,
    Relief,
)
from officorama.buero.domain.state import NoticeKind, Readings, assemble
from officorama.git.domain.repository import Overlap, Repository, Strand, Worktree
from officorama.steuerung.domain.post import LONGEST_TEXT
from tests.unit.language import said
from tests.unit.offices import NOON, person

HARBOUR = Office("hafen", "Hafen", "D:\\Hafen")
CRANE, LIGHT = "D:/Hafen/.claude/worktrees/kran", "D:/Hafen/.claude/worktrees/licht"
WORKTREES = (Worktree("D:/Hafen", main=True), Worktree(CRANE), Worktree(LIGHT))
GAME = person("spiel", name="Kräne steuern", folder=f"{CRANE}/game")
ART = person("grafik", name="Grafik", folder=LIGHT)
LEAD = person("leitung", name="Leitung", folder="D:/Hafen")
ON_CRANE, ON_LIGHT = Strand("agent/kran", CRANE), Strand("agent/licht", LIGHT)


def checkout(*files: str, one: Strand = ON_CRANE, other: Strand = ON_LIGHT) -> Checkout:
    """Uncommittet. Gibt es an einer Seite niemanden, ist das keine Warnung."""
    overlaps = (Overlap(one, other, uncommitted=files or ("game/hafen.gd",)),)
    return Checkout(Repository(NOON, WORKTREES, overlaps=overlaps))


def warning(found: Checkout, *people: Person) -> str:
    [clash] = clashes(HARBOUR, found, people)
    return said(colliding(HARBOUR.id, clash, NOON).text)


def names(one: Strand, *people: Person) -> str:
    [clash] = clashes(HARBOUR, checkout(one=one), (*people, ART))
    return said(clash.one.name)


def test_the_warning_names_both_people_with_their_branches_and_the_file() -> None:
    assert warning(checkout(), GAME, ART, LEAD) == (
        "Hier ändern Kräne steuern (agent/kran) und Grafik (agent/licht) dieselbe Datei: "
        "game/hafen.gd. Das Zusammenführen wird schwierig."
    )


@pytest.mark.parametrize(
    ("count", "listed"),
    [
        (2, "0.gd, 1.gd"),
        (5, "0.gd, 1.gd, 2.gd, 3.gd, 4.gd"),
        (6, "0.gd, 1.gd, 2.gd, 3.gd, 4.gd und 1 weitere"),
        (8, "0.gd, 1.gd, 2.gd, 3.gd, 4.gd und 3 weitere"),
    ],
)
def test_at_most_five_files_are_named(count: int, listed: str) -> None:
    text = warning(checkout(*(f"{number}.gd" for number in range(count))), GAME, ART)
    assert f" dieselben Dateien: {listed}. Das" in text


def test_the_lead_is_asked_with_everything_it_needs_to_know() -> None:
    [clash] = clashes(HARBOUR, checkout("a.gd", "b.gd"), (GAME, ART))
    alert = colliding("hafen", clash, NOON)
    assert (alert.office, alert.person, alert.addressee) == ("hafen", None, Addressee.LEAD)
    message = said(alert.suggestion)
    assert message.startswith(
        "Zwei ändern gerade dieselben Dateien: Kräne steuern (agent/kran) und Grafik "
        "(agent/licht). Es geht um a.gd, b.gd. Wer soll zuerst fertig werden"
    )


def test_who_is_not_certain_is_named_by_the_branch() -> None:
    assert names(ON_CRANE, GAME) == "Kräne steuern (agent/kran)"
    assert names(Strand(None, CRANE), GAME) == "Kräne steuern"
    assert names(ON_CRANE) == "der Branch agent/kran"
    assert names(ON_CRANE, GAME, replace(LEAD, folder=CRANE)) == "der Branch agent/kran"
    assert names(Strand("alt")) == "der Branch alt"
    assert names(Strand(None, CRANE)) == "der Worktree kran"
    # Wer zuletzt dort saß, ist noch bekannt, auch wenn die Sitzung zu ist.
    assert names(ON_CRANE, replace(GAME, condition=Condition.AWAY)) == "Kräne steuern (agent/kran)"
    # Aus einem anderen Büro ist es niemand.
    assert names(ON_CRANE, replace(GAME, office="verein")) == "der Branch agent/kran"


def test_in_the_main_folder_nobody_is_guessed() -> None:
    assert names(Strand(None, "D:/Hafen"), LEAD) == "jemand im Hauptordner"
    assert names(Strand("umbau", "D:/Hafen"), LEAD) == "der Branch umbau"


@pytest.mark.parametrize(
    ("rules", "left"),
    [
        (None, ["docs/PLAN.md", "docs/grafik/UEBERGABE.md", "game/STATUS.md", "game/kai.gd"]),
        ((), ["docs/PLAN.md", "docs/STATUS.md", "docs/grafik/UEBERGABE.md", "docs/team/BRETT.md",
              "game/STATUS.md", "game/kai.gd"]),
        (("DOCS\\",), ["game/STATUS.md", "game/kai.gd"]),
        (("status.md",), ["docs/PLAN.md", "docs/grafik/UEBERGABE.md", "docs/team/BRETT.md",
                          "game/kai.gd"]),
        (("*.md",), ["game/kai.gd"]),
        (("docs/*", "game/kai.gd"), ["game/STATUS.md"]),
        (("*",), []),
    ],
)  # fmt: skip
def test_what_everybody_changes_all_the_time_is_no_overlap(
    rules: tuple[str, ...] | None, left: list[str]
) -> None:
    everything = checkout(
        "docs/PLAN.md", "docs/STATUS.md", "docs/grafik/UEBERGABE.md", "docs/team/BRETT.md",
        "game/STATUS.md", "game/kai.gd",
    )  # fmt: skip
    office = replace(HARBOUR, shared_files=rules)
    found = [list(clash.files) for clash in clashes(office, everything, (GAME, ART))]
    assert found == ([left] if left else [])


def test_a_bracket_in_a_name_is_just_a_bracket() -> None:
    office = replace(HARBOUR, shared_files=("game/[alt]/",))
    [clash] = clashes(office, checkout("game/[alt]/a.gd", "game/a/b.gd"), (GAME, ART))
    assert clash.files == ("game/a/b.gd",)


def test_a_pair_is_the_same_whoever_comes_first_and_only_in_its_office() -> None:
    [there] = clashes(HARBOUR, checkout(), (GAME, ART))
    [back] = clashes(HARBOUR, checkout(one=ON_LIGHT, other=ON_CRANE), ())
    [another] = clashes(HARBOUR, checkout(one=Strand("agent/kran-2", CRANE)), (GAME, ART))
    assert pair_of("hafen", there) == pair_of("hafen", back)
    assert len({pair_of("hafen", there), pair_of("hafen", another), pair_of("x", there)}) == 3
    # Die Kennung steht in einer Adresse, der Name eines Branches passt dort nicht hinein.
    assert (
        colliding("hafen", there, NOON).id == f"dateien:{pair_of('hafen', there)}:20261228T120000"
    )


def test_an_office_whose_git_is_unknown_or_missing_is_left_out() -> None:
    club, new = Office("verein", "Verein", "D:\\Verein"), Office("neu", "Neu", "D:\\Neu")
    found = by_office((HARBOUR, club, new), {"hafen": checkout(), "verein": None}, (GAME, ART))
    assert found.keys() == {"hafen"}
    assert len(found["hafen"]) == 1


def test_the_card_says_with_whom_and_only_on_the_cards_of_these_two() -> None:
    readings = Readings(
        offices=(HARBOUR,),
        people=(GAME, ART, LEAD),
        checkouts={"hafen": checkout("docs/STATUS.md", "game/hafen.gd")},
    )
    [office] = assemble(NOON, readings, ()).offices
    shown = {
        member.person.id: [(said(work.other.name), work.files) for work in member.shared_work]
        for member in office.members
    }
    assert shown == {
        "spiel": [("Grafik (agent/licht)", ("game/hafen.gd",))],
        "grafik": [("Kräne steuern (agent/kran)", ("game/hafen.gd",))],
        "leitung": [],
    }


def conflict(one: str, other: str, *files: str, tried: bool = True) -> Overlap:
    return Overlap(Strand(one), Strand(other), conflicts=files or ("kai.gd",), tried=tried)


def found(*overlaps: Overlap, people: tuple[Person, ...] = ()) -> tuple[Clash, ...]:
    return clashes(HARBOUR, Checkout(Repository(NOON, WORKTREES, overlaps=overlaps)), people)


def test_a_conflict_is_called_a_conflict_even_if_nobody_is_there() -> None:
    [clash] = found(conflict("portal", "nebel", "a.gd", "b.gd"))
    alert = colliding("hafen", clash, NOON)
    assert said(alert.text) == (
        "Beim Zusammenführen stoßen der Branch portal und der Branch nebel zusammen: a.gd, b.gd."
    )
    assert said(alert.suggestion).startswith(
        "Beim Zusammenführen stoßen zwei zusammen: der Branch portal und der Branch nebel. "
        "Es geht um a.gd, b.gd. Wer führt zuerst zusammen"
    )


def test_what_git_has_not_tried_is_only_the_same_file() -> None:
    [old] = found(conflict("portal", "nebel", tried=False))
    assert said(colliding("hafen", old, NOON).text).startswith("Hier ändern der Branch portal")
    both = Overlap(ON_CRANE, ON_LIGHT, conflicts=("a.gd",), uncommitted=("b.gd",))
    [mixed] = found(both, people=(GAME, ART))
    assert mixed.files == ("a.gd", "b.gd")
    assert said(colliding("hafen", mixed, NOON).text).startswith("Hier ändern Kräne steuern")
    # Ist auf einer Seite niemand, bleibt nur, was Git schon weiß.
    [alone] = found(both, people=(GAME, replace(ART, condition=Condition.AWAY)))
    assert (alone.files, alone.certain) == (("a.gd",), True)
    # Eine abgelöste arbeitet nicht mehr, auch wenn ihr Fenster noch offen ist.
    relief = Relief(NOON, "1", "Grafik", relieved=NOON)
    [relieved] = found(both, people=(GAME, replace(ART, role=None, relief=relief)))
    assert relieved.files == ("a.gd",)


def test_up_to_three_pairs_stand_alone_and_more_are_one_entry() -> None:
    pairs = found(
        conflict("portal", "nebel", "a.gd"),
        conflict("wind", "portal", "b.gd", "c.gd"),
        conflict("portal", "werft"),
        conflict("wind", "nebel"),
    )
    since = [(clash, NOON + timedelta(minutes=number)) for number, clash in enumerate(pairs)]
    assert all_colliding("hafen", since[:3]) == tuple(
        colliding("hafen", clash, at) for clash, at in since[:3]
    )
    [alert] = all_colliding("hafen", since)
    assert said(alert.text) == ("4 Paare von Branches stoßen zusammen, am häufigsten portal.")
    assert (alert.office, alert.addressee) == ("hafen", Addressee.LEAD)
    assert alert.since == NOON + timedelta(minutes=3)
    lines = [said(part.text) for part in alert.parts]
    assert lines[1] == "der Branch wind und der Branch portal: b.gd, c.gd"
    assert [part.id for part in alert.parts] == [colliding("hafen", *each).id for each in since]
    assert said(alert.suggestion).startswith(
        "4 Paare von Branches stoßen zusammen:\n\n- " + "\n- ".join(lines) + "\n\nIn welcher"
    )


def test_nobody_is_named_when_several_are_equally_frequent() -> None:
    pairs = found(*(conflict(f"a{number}", f"b{number}") for number in range(12)))
    [alert] = all_colliding("hafen", [(clash, NOON) for clash in pairs])
    assert said(alert.text) == "12 Paare von Branches stoßen zusammen."
    # Eine Nachricht darf nicht beliebig lang werden.
    assert "der Branch b9: kai.gd\n- und 2 weitere Paare\n\n" in said(alert.suggestion)
    assert len(alert.parts) == 12


def test_who_is_most_frequent_without_a_branch_is_named_as_usual() -> None:
    main = Strand(None, "D:/Hafen")
    overlaps = (Overlap(main, Strand(f"b{number}"), conflicts=("a.gd",)) for number in range(4))
    [alert] = all_colliding("hafen", [(clash, NOON) for clash in found(*overlaps)])
    assert said(alert.text).endswith("am häufigsten jemand im Hauptordner.")


def test_seventeen_branches_are_one_entry_below_the_question() -> None:
    names = [f"zweig-{number:02}" for number in range(17)]
    pairs = found(*(conflict(one, other) for one, other in combinations(names, 2)))
    assert len(pairs) == 136
    early = NOON - timedelta(hours=3)
    asking = replace(GAME, condition=Condition.WAITING_FOR_USER, since=NOON)
    readings = Readings(
        offices=(HARBOUR,),
        people=(asking,),
        alerts=all_colliding("hafen", [(clash, early) for clash in pairs]),
    )
    question, warning = assemble(NOON, readings, ()).for_you
    assert question.kind is NoticeKind.QUESTION
    assert (warning.kind, len(warning.parts)) == (NoticeKind.WARNING, 136)
    assert len(said(warning.suggestion)) < LONGEST_TEXT
