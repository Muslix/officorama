"""Wer eine Karte braucht, wartet, bis ihr abgegebener Stand im Hauptbranch ist (ADR 0075).

Git steht im Speicher; was echte Repos antworten, prüfen `test_git_reach` und `test_session_git`.
"""

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import override

import pytest

from officorama.board.adapters.board_file import NAME
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import THE_OFFICE, USER
from officorama.board.domain.card import Card, Column, Texts
from officorama.board.domain.evidence import Around, Seen
from officorama.board.domain.handing_in import UNANSWERED, HandedIn
from officorama.board.domain.history import What
from officorama.board.domain.refusals import Reason
from officorama.board.ports.workplace import Workplace
from officorama.buero.application.arriving import Arriving
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.state import Readings
from officorama.buero.ports.steps import FolderNotes
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from tests.unit.boards import refused
from tests.unit.language import german
from tests.unit.main_branch import Quay

THERE = Whereabouts(Reach.THERE)
CLASHING = Whereabouts(Reach.CLASHING, ("kran.gd", "licht.gd"))
NEVER = Whereabouts(Reach.NEVER)
UNKNOWN = Whereabouts(Reach.UNKNOWN)


class Bench(Workplace):
    """Was die Sitzung seit dem Nehmen committet hat, und wonach ihr Werkzeug fragte."""

    def __init__(self, handed: HandedIn | None) -> None:
        self.handed = handed
        self.asked: list[tuple[datetime | None, bool]] = []

    @override
    def seen(self, since: datetime | None, first: datetime | None, before: HandedIn | None) -> Seen:
        self.asked.append((since, before is not None))
        return Seen(self.handed if since else None, silent=self.handed == UNANSWERED or not since)


class Folders(FolderNotes):
    def __init__(self) -> None:
        self.full = False
        self.noted: list[tuple[str, str]] = []
        self.around: list[tuple[str, Around]] = []

    @override
    def note(self, person: str, folder: str) -> None:
        if self.full:
            raise PermissionError
        self.noted.append((person, folder))

    @override
    def note_around(self, person: str, around: Around, at: datetime) -> None:
        if self.full:
            raise PermissionError
        self.around.append((person, around))


class Slipway(Quay):
    @override
    def restart(self) -> None:
        super().restart()
        self.folders = Folders()
        self.arriving = Arriving(self.git, self.board, self.readings, self.clock, self.folders)

    def needing(self, *numbers: int, title: str = "Lager") -> int:
        return self.add(title, texts=Texts(title, needs=numbers))

    def tools(self, who: str = "a", place: Workplace | None = None) -> ToolDesk:
        return ToolDesk(self.board, "hafen", self.actor(who), german, self.clock, workplace=place)

    def builds(self, number: int, commit: str | None, branch: str = "spiel") -> str:
        """Nimmt sie und gibt sie mit diesem Stand ab, mit den Werkzeugen einer Sitzung."""
        handed = HandedIn(Tip(commit, branch)) if commit else None
        self.board.take("hafen", number, self.actor("a"))
        return self.tools(place=Bench(handed)).submit(number, proof="Probiert", reason="Recherche")

    def is_good(self, number: int) -> None:
        self.board.approve("hafen", number, USER)

    def done(self, commit: str | None, title: str = "Kran") -> int:
        number = self.add(title)
        self.builds(number, commit)
        self.is_good(number)
        return number

    def says(self, commit: str, where: Whereabouts, seconds: float = 5) -> bool:
        self.git.reaches[commit] = where
        return self.passes(seconds)

    def passes(self, seconds: float = 5) -> bool:
        self.later(seconds)
        return self.arriving.look()

    def card(self, number: int) -> Card:
        return self.board.card("hafen", number).card

    def waits(self, number: int) -> bool:
        return bool(self.board.card("hafen", number).waits_for)

    def freed(self, number: int) -> list[str]:
        entries = self.board.card("hafen", number).entries
        return [each.text for each in entries if each.what is What.FREED]

    def reached(self, number: int) -> list[str]:
        entries = self.board.card("hafen", number).entries
        assert all(each.who == THE_OFFICE for each in entries if each.what is What.REACHED)
        return [each.text for each in entries if each.what is What.REACHED]


@pytest.fixture
def slip(tmp_path: Path) -> Slipway:
    return Slipway(tmp_path)


def test_who_needs_it_waits_for_the_main_branch(slip: Slipway) -> None:
    first = slip.add("Kran")
    second = slip.needing(first)
    said = slip.builds(first, "c1" * 20)
    assert said.startswith("Abgegebener Stand: Commit c1c1c1c auf Branch spiel, noch nicht")
    slip.passes()
    slip.is_good(first)
    assert (slip.waits(second), slip.freed(second)) == (True, [])
    with refused(Reason.WAITS, f"{first} (geprüft, aber noch nicht im Hauptbranch)."):
        slip.board.take("hafen", second, slip.actor("a"))
    assert slip.says("c1" * 20, THERE)
    assert f"Braucht: {first}\n" in slip.tools().card(second) + "\n"
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first)])
    assert slip.reached(first) == ["im_hauptbranch"]
    assert not slip.passes(600)
    assert slip.freed(second) == [str(first)]
    slip.board.take("hafen", second, slip.actor("a"))


def test_everybody_gets_the_same_answer_with_the_reason(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.says("c1", CLASHING)
    why = f"{first} (geprüft, aber nicht im Hauptbranch: Konflikt in kran.gd, licht.gd)"
    for actor in (USER, slip.actor("a")):
        with refused(Reason.WAITS, f"Karte {second} wartet noch auf {why}."):
            slip.board.take("hafen", second, actor)
    tools = slip.tools()
    assert why in tools.card(second)
    assert f"wartet auf {why}" in tools.tasks()
    assert f"wartet auf {why}" in tools.column(Column.NEXT)
    slip.tend(3)
    assert slip.letters() == ()
    assert [each.number for each in (slip.readings().boards or {})["hafen"].dispatch.ready] == []
    slip.says("c1", THERE)
    slip.tend()
    assert f" {second} " in slip.letters()[0].text


def test_without_a_commit_done_is_enough(slip: Slipway) -> None:
    first = slip.add("Recherche")
    second = slip.needing(first)
    assert slip.builds(first, None).startswith(f"Karte {first}")
    slip.is_good(first)
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first)])
    slip.git.asked = 0
    assert not slip.passes()
    assert slip.git.asked == 0


def test_by_hand_to_checking_has_nothing_handed_in(slip: Slipway) -> None:
    first = slip.add("Kran")
    second = slip.needing(first)
    slip.board.take("hafen", first, slip.actor("a"))
    for column in (Column.CHECKING, Column.DONE):
        slip.board.move("hafen", first, column, USER)
    assert slip.card(first).handed_in is None
    assert not slip.waits(second)


def test_two_cards_on_one_branch_and_only_one_is_merged(slip: Slipway) -> None:
    """Der Tester nennt dieselbe Karte auf seinem Branch: Danach fragt niemand."""
    slip.git.branch(f"pruefen-karte-{1}")
    one, two = slip.done("c1"), slip.done("c2", "Licht")
    after_one, after_two = slip.needing(one), slip.needing(two)
    slip.says("c1", THERE)
    assert (slip.waits(after_one), slip.waits(after_two)) == (False, True)


@pytest.mark.parametrize("where", [THERE, CLASHING])
def test_two_cards_with_the_same_commit(slip: Slipway, where: Whereabouts) -> None:
    """Die zweite kommt, wenn Git zur ersten schon alles gesagt hat und sich nichts mehr bewegt."""
    one, two = slip.add("Kran"), slip.add("Licht")
    third = slip.needing(two)
    slip.builds(one, "c1")
    slip.says("c1", where)
    slip.passes()
    slip.builds(two, "c1")
    slip.passes()
    assert slip.card(two).handed_in == HandedIn(Tip("c1", "spiel"), where)
    slip.is_good(two)
    assert slip.waits(third) == where.holds_up
    slip.says("c1", THERE)
    assert (slip.waits(third), slip.freed(third)) == (False, [str(two)])


def test_the_same_commit_again_after_it_was_opened(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.says("c1", THERE)
    slip.board.move("hafen", first, Column.NEXT, USER, reason="Er kippt")
    slip.passes()
    slip.builds(first, "c1")
    slip.passes()
    slip.is_good(first)
    assert not slip.waits(second)


def test_merged_before_it_was_approved(slip: Slipway) -> None:
    first = slip.add("Kran")
    second = slip.needing(first)
    slip.builds(first, "c1")
    slip.says("c1", THERE)
    assert (slip.waits(second), slip.freed(second)) == (True, [])
    slip.is_good(first)
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first)])


def test_the_latest_state_counts(slip: Slipway) -> None:
    first = slip.add("Kran")
    second = slip.needing(first)
    slip.builds(first, "c1")
    slip.board.move("hafen", first, Column.NEXT, USER, reason="Er kippt")
    slip.builds(first, "c2")
    slip.is_good(first)
    slip.says("c1", THERE)
    assert slip.waits(second)
    slip.says("c2", THERE)
    assert not slip.waits(second)


def test_handed_in_again_without_a_new_commit_keeps_the_state(slip: Slipway) -> None:
    first = slip.add("Kran")
    second = slip.needing(first)
    slip.builds(first, "c1")
    slip.board.move("hafen", first, Column.NEXT, USER, reason="Warum so?")
    slip.builds(first, None)
    slip.is_good(first)
    assert slip.card(first).handed_in == HandedIn(Tip("c1", "spiel"))
    assert slip.waits(second)


def test_back_from_the_queue_and_handed_in_again(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.says("c1", CLASHING)
    [landing] = slip.board.landing.look("hafen").waiting
    meant = slip.card(first).meant_for
    assert meant
    assert slip.board.landing.bounce("hafen", landing, "Hol main herein", meant)
    # Solange sie neu gebaut wird, fragt niemand nach dem alten Stand.
    slip.git.asked = 0
    assert not slip.says("c1", THERE)
    assert slip.git.asked == 0
    slip.board.take("hafen", first, slip.actor("a"))
    bench = Bench(HandedIn(Tip("c2", "spiel")))
    slip.tools(place=bench).submit(first, proof="Probiert", reason="Nur Probe")
    # Dann zählt auch, dass sie nur den Hauptbranch hereinholte.
    assert bench.asked == [(slip.now, True)]
    slip.is_good(first)
    assert slip.waits(second)
    slip.says("c2", THERE)
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first)])


def test_opened_again_after_it_was_merged(slip: Slipway) -> None:
    first = slip.done("c1")
    second, begun = slip.needing(first), slip.needing(first, title="Steg")
    slip.says("c1", THERE)
    slip.board.take("hafen", begun, slip.actor("a"))
    slip.board.move("hafen", first, Column.NEXT, USER, reason="Er kippt")
    assert slip.waits(second)
    # Was schon begonnen ist, nimmt das Büro niemandem weg.
    assert slip.card(begun).column is Column.RUNNING
    slip.board.submit("hafen", begun, slip.actor("a"))
    slip.builds(first, "c2")
    slip.is_good(first)
    assert slip.waits(second)
    slip.says("c2", THERE)
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first), str(first)])


def test_a_second_open_need_still_holds(slip: Slipway) -> None:
    one, two = slip.done("c1"), slip.add("Licht")
    third = slip.needing(one, two)
    slip.says("c1", THERE)
    assert (slip.board.card("hafen", third).waits_for, slip.freed(third)) == ((two,), [])
    slip.builds(two, "c2")
    slip.is_good(two)
    slip.says("c2", THERE)
    assert (slip.waits(third), slip.freed(third)) == (False, [str(two)])


def test_two_arriving_together_free_it_once(slip: Slipway) -> None:
    one, two = slip.done("c1"), slip.done("c2", "Licht")
    third = slip.needing(one, two)
    slip.git.reaches["c1"] = THERE
    slip.says("c2", THERE)
    assert (slip.waits(third), len(slip.freed(third))) == (False, 1)


def test_what_nobody_merges_any_more_holds_nobody_up(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.says("c1", NEVER)
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first)])
    assert slip.reached(first) == ["kommt_nicht"]


def test_a_hidden_card_holds_nobody_up_and_gives_no_reason(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.board.hide_card("hafen", first, USER)
    assert not slip.waits(second)
    assert f"Braucht: {first}\n" in slip.tools().card(second) + "\n"


def test_who_does_not_want_to_wait_takes_the_need_away(slip: Slipway) -> None:
    second = slip.needing(slip.done("c1"))
    slip.board.edit("hafen", second, lambda texts: replace(texts, needs=()), 1, USER)
    slip.board.take("hafen", second, slip.actor("a"))


# Wenn Git nicht antwortet


def test_a_short_silence_changes_nothing(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.passes()
    slip.git.broken = True
    slip.git.lands("Etwas")
    for _ in range(3):
        assert not slip.passes(35)
    assert slip.waits(second)
    slip.git.broken = False
    slip.says("c1", THERE, 35)
    assert slip.freed(second) == [str(first)]


def test_after_a_long_silence_done_is_enough_and_it_says_so(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.git.broken = True
    slip.passes()
    asked = slip.git.asked
    slip.passes()  # So bald fragt es nicht noch einmal.
    assert slip.git.asked == asked
    slip.passes(120)
    assert (slip.waits(second), slip.freed(second)) == (False, [])
    unsure = f"{first} (fertig, ob im Hauptbranch, sagt Git gerade nicht)"
    assert unsure in slip.tools().card(second)
    assert "sagt Git gerade nicht" in slip.tools().card(first)
    # Es weiß wieder etwas: Dann wartet, wer noch nicht begonnen hat.
    slip.git.broken = False
    slip.passes(35)
    assert slip.waits(second)
    slip.says("c1", THERE)
    assert slip.freed(second) == [str(first)]


def test_git_may_be_silent_about_one_of_them(slip: Slipway) -> None:
    one, two = slip.done("c1"), slip.done("c2", "Licht")
    after_one, after_two = slip.needing(one), slip.needing(two)
    slip.git.reaches["c1"] = UNKNOWN
    slip.passes()
    slip.passes(130)
    assert (slip.waits(after_one), slip.waits(after_two)) == (False, True)


def test_silent_while_handing_in(slip: Slipway) -> None:
    first = slip.add("Kran")
    second = slip.needing(first)
    slip.board.take("hafen", first, slip.actor("a"))
    tools = slip.tools(place=Bench(UNANSWERED))
    assert tools.submit(first, proof="Probiert", reason="Nur Probe").startswith(
        "Beim Abgeben antwortete Git nicht."
    )
    assert "Beim Abgeben antwortete Git nicht." in slip.tools().card(first)
    slip.is_good(first)
    assert (slip.waits(second), slip.freed(second)) == (False, [str(first)])
    assert not slip.passes()


def test_a_restart_in_between_forgets_nothing(slip: Slipway) -> None:
    first = slip.done("c1")
    second = slip.needing(first)
    slip.says("c1", CLASHING)
    slip.restart()
    assert slip.card(first).handed_in == HandedIn(Tip("c1", "spiel"), CLASHING)
    assert not slip.passes()
    assert slip.waits(second)
    slip.git.reaches["c1"] = THERE  # Zusammengeführt, während das Büro zu war.
    slip.restart()
    assert slip.passes()
    slip.restart()
    assert not slip.passes()
    assert slip.freed(second) == [str(first)]


def test_it_asks_git_only_when_something_moved(slip: Slipway) -> None:
    slip.done("c1")
    slip.passes()
    asked = slip.git.asked
    for _ in range(3):
        slip.passes()
    slip.board.comment("hafen", 1, "Schön", USER)
    slip.passes()
    assert slip.git.asked == asked
    slip.git.lands("Etwas")
    slip.passes()
    slip.done("c2")
    slip.passes()
    assert slip.git.asked == asked + 2


def test_a_broken_board_waits_for_the_next_round(slip: Slipway) -> None:
    first = slip.done("c1")
    slip.git.reaches["c1"] = THERE
    readings = slip.readings()
    good = (slip.folder / NAME).read_bytes()
    slip.arriving = Arriving(slip.git, slip.board, lambda: readings, slip.clock, None)
    (slip.folder / NAME).write_bytes(b"kaputt" * 100)
    assert not slip.arriving.look()
    (slip.folder / NAME).write_bytes(good)
    slip.restart()
    assert slip.passes()
    assert slip.reached(first) == ["im_hauptbranch"]


def test_an_office_without_a_board_or_repository(slip: Slipway) -> None:
    assert not slip.passes()
    slip.done("c1")
    readings = slip.readings()

    def without() -> Readings:
        return replace(readings, checkouts={})

    slip.arriving = Arriving(slip.git, slip.board, without, slip.clock, None)
    slip.git.reaches["c1"] = THERE
    assert slip.passes()


def test_what_was_handed_in_meanwhile_wins(slip: Slipway) -> None:
    first = slip.done("c1")
    landing = slip.board.landing
    old = landing.handed_in("hafen")
    slip.board.move("hafen", first, Column.NEXT, USER, reason="Er kippt")
    slip.builds(first, "c2")
    there = {number: replace(each, reached=THERE) for number, each in old.items()}
    assert not landing.reach("hafen", {**there, 99: HandedIn(Tip("c9"), THERE)})
    assert slip.card(first).handed_in == HandedIn(Tip("c2", "spiel"))
    assert landing.handed_in("leer") == {}


# Was die Prüfer und die Werkzeuge erfahren


def test_who_checks_gets_the_state(slip: Slipway) -> None:
    first = slip.add("Kran")
    slip.builds(first, "c1" * 20)
    slip.comes("t", "Tester")
    slip.tend()
    assert "Commit c1c1c1c auf Branch spiel" in slip.letters("t")[0].text
    lines = slip.tools("t").card(first).splitlines()
    assert lines[2].startswith("Abgegebener Stand: Commit c1c1c1c")
    slip.is_good(first)
    slip.says("c1" * 20, THERE)
    assert "Abgegebener Stand" not in slip.tools("t").card(first)


def test_a_state_without_a_branch(slip: Slipway) -> None:
    first = slip.add("Kran")
    slip.board.take("hafen", first, slip.actor("a"))
    said = slip.tools(place=Bench(HandedIn(Tip("c1")))).submit(
        first, proof="Probiert", reason="Nur Probe"
    )
    assert said.startswith("Abgegebener Stand: Commit c1, noch nicht im Hauptbranch.")


def test_only_who_holds_the_card_is_asked(slip: Slipway) -> None:
    first = slip.add("Kran")
    slip.board.take("hafen", first, slip.actor("a"))
    slip.comes("b")
    bench = Bench(HandedIn(Tip("c1")))
    with refused(Reason.NOT_YOURS):
        slip.tools("b", bench).submit(first, proof="Probiert", reason="Nur Probe")
    with refused(Reason.UNKNOWN):
        slip.tools("b", bench).submit(99)
    assert bench.asked == []


def test_since_when_it_is_hers(slip: Slipway) -> None:
    """Gab sie sie zurück und nahm sie wieder, zählt auch, was davor entstand."""
    first = slip.add("Kran")
    slip.later(60)
    begun = slip.now
    slip.board.take("hafen", first, slip.actor("a"))
    slip.later(60)
    slip.board.give_back("hafen", first, slip.actor("a"), "Pause")
    slip.later(60)
    slip.board.take("hafen", first, slip.actor("a"))
    bench = Bench(None)
    slip.tools(place=bench).submit(first, proof="Probiert", reason="Nur Probe")
    assert bench.asked == [(begun, False)]


def test_a_card_of_unknown_beginning_has_no_state(slip: Slipway) -> None:
    first = slip.add("Kran")
    slip.board.take("hafen", first, slip.actor("a"))
    with closing(sqlite3.connect(slip.folder / NAME)) as file:
        file.execute("DELETE FROM entry WHERE what = ?", (What.TAKEN,))
        file.commit()
    bench = Bench(HandedIn(Tip("c1")))
    slip.tools(place=bench).submit(first, proof="Probiert", reason="Nur Probe")
    assert (bench.asked, slip.card(first).handed_in) == ([(None, False)], None)


def test_where_everybody_builds_is_noted_once(slip: Slipway) -> None:
    slip.set("a", folder="D:\\Hafen")
    slip.folders.full = True
    slip.passes()
    slip.folders.full = False
    slip.passes()
    slip.passes()
    assert slip.folders.noted == [("a", "D:\\Hafen")]
    slip.set("a", folder="D:\\Hafen\\kran")
    slip.passes()
    slip.set("a", condition=Condition.AWAY)
    slip.passes()
    assert slip.folders.noted[1:] == [("a", "D:\\Hafen\\kran")]


def test_what_is_around_a_session_is_noted_for_its_tools(slip: Slipway) -> None:
    def told() -> list[tuple[str, Around]]:
        slip.passes()
        found, slip.folders.around = slip.folders.around, []
        return found

    slip.set("a", folder="D:\\Hafen", condition=Condition.WORKING)
    slip.comes("b", folder="d:\\hafen")
    slip.comes("c", folder="D:\\Turm", office="leuchtturm")
    assert told() == [("a", Around(shared=True)), ("b", Around(shared=True))]
    slip.set("a", commands=("Tests",))
    slip.set("b", folder="D:\\Anderswo")
    assert told() == [("a", Around(("Tests",))), ("b", Around())]
    assert told() == []
    # Wer arbeitet, kann jederzeit abgeben: Was dasteht, bleibt frisch.
    slip.later(30)
    assert told() == [("a", Around(("Tests",)))]
    slip.folders.full = True
    slip.set("a", commands=())
    assert told() == []
    slip.folders.full = False
    assert told() == [("a", Around())]
