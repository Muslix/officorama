"""Abgeben mit Nachweis (ADR 0090): was fehlt, was unklar bleibt und was an der Karte steht.

Was echte Repos dazu sagen, prüft `test_session_git`.
"""

from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import override

import pytest

from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Card, Column
from officorama.board.domain.evidence import (
    Doubt,
    Evidence,
    Lack,
    Made,
    Seen,
    evidence_of,
    lacks_in,
    missing,
    shown,
)
from officorama.board.domain.handing_in import UNANSWERED, HandedIn
from officorama.board.domain.history import What
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.ports.workplace import Workplace
from officorama.buero.adapters.wire_board import card_as_json
from officorama.git.domain.reach import Tip
from tests.unit.boards import ART, GAME, Desk, refused
from tests.unit.language import german

CRANE = HandedIn(Tip("c1" * 20, "kran"))
GOOD = Seen(CRANE, (Made("c1" * 20, "Der Kran dreht sich"),), commits=1, files=2)
NOT_YET = "Karte 1 ist noch nicht abgegeben. {} Hol das nach"

LACKING = [
    (replace(GOOD, handed=None), Lack.COMMIT, "Es gibt keinen Commit, seit du sie genommen hast."),
    (replace(GOOD, uncommitted=("a.gd", "b.gd")), Lack.UNCOMMITTED, "Nicht committet: a.gd, b.gd."),
    (replace(GOOD, unpushed=True), Lack.PUSH, "Der letzte Commit ist nicht gepusht."),
    (replace(GOOD, commands=("Tests",)), Lack.COMMAND, "Im Hintergrund läuft noch: Tests."),
]


class Bench(Workplace):
    def __init__(self, seen: Seen) -> None:
        self.found = seen
        self.asked: list[tuple[datetime | None, datetime | None, HandedIn | None]] = []

    @override
    def seen(self, since: datetime | None, first: datetime | None, before: HandedIn | None) -> Seen:
        self.asked.append((since, first, before))
        return self.found


class Checking(Desk):
    """Karte 1, in Arbeit bei „Spiel“, die sie mit ihrem Werkzeug abgibt."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.in_column(Column.RUNNING)

    def hands_in(self, seen: Seen | None, proof: str = "Probiert", reason: str = "") -> str:
        place = None if seen is None else Bench(seen)
        tools = ToolDesk(self.board, "hafen", GAME, german, self.clock, workplace=place)
        return tools.submit(1, proof=proof, reason=reason)

    def evidence(self) -> Evidence:
        evidence = self.card(1).evidence
        assert evidence
        return evidence

    def as_text(self) -> str:
        return ToolDesk(self.board, "hafen", ART, german, self.clock).card(1)


@pytest.fixture
def desk(tmp_path: Path) -> Checking:
    return Checking(tmp_path)


def test_with_everything_there_it_goes_to_checking(desk: Checking) -> None:
    assert desk.hands_in(GOOD, "Zehnmal gedreht.").splitlines()[-1].startswith("Karte 1")
    assert desk.card(1).column is Column.CHECKING
    assert desk.evidence() == Evidence("Zehnmal gedreht.", made=GOOD.made, commits=1, files=2)
    assert "Commits: 1, geänderte Dateien: 2.\nGeprüft: Zehnmal gedreht." in desk.as_text()


@pytest.mark.parametrize(("seen", "lack", "said"), LACKING)
def test_each_thing_missing_is_named_and_holds_the_card(
    desk: Checking, seen: Seen, lack: Lack, said: str
) -> None:
    with refused(Reason.INCOMPLETE, NOT_YET.format(said)):
        desk.hands_in(seen)
    assert (desk.card(1).column, desk.card(1).evidence) == (Column.RUNNING, None)
    desk.hands_in(seen, reason="Geht hier nicht anders")
    assert desk.card(1).column is Column.CHECKING
    assert (desk.evidence().lacks, desk.evidence().reason) == ((lack,), "Geht hier nicht anders")
    assert "\nGrund: Geht hier nicht anders" in desk.as_text()


def test_it_has_to_say_how_it_was_checked(desk: Checking) -> None:
    with refused(
        Reason.INCOMPLETE, NOT_YET.format("In `geprueft` steht nicht, wie du geprüft hast.")
    ):
        desk.hands_in(GOOD, "  ")
    desk.hands_in(GOOD, "", "Nur ein Tippfehler")
    assert desk.evidence().lacks == (Lack.PROOF,)


def test_everything_missing_is_said_at_once(desk: Checking) -> None:
    seen = Seen(uncommitted=("a", "b", "c", "d"), unpushed=True, commands=("Tests",))
    with pytest.raises(RefusedError) as refusal:
        desk.hands_in(seen, "")
    said = german(refusal.value.sentence)
    every = [german(missing(lack, seen)) for lack in Lack]
    assert len(every) == 5
    assert [each for each in every if each not in said] == []
    assert "Nicht committet: a, b, c …." in said


def test_research_has_no_commit_but_a_reason(desk: Checking) -> None:
    desk.hands_in(Seen(), "Drei Quellen verglichen", "Nur Recherche")
    evidence = desk.evidence()
    assert (evidence.lacks, evidence.commits, evidence.files) == ((Lack.COMMIT,), 0, 0)
    assert "Abgegeben ohne Commit.\nGrund: Nur Recherche" in desk.as_text()


def test_a_reason_nobody_needs_is_not_shown(desk: Checking) -> None:
    desk.hands_in(GOOD, reason="Sicherheitshalber")
    assert desk.evidence().reason == ""


def test_a_shared_folder_holds_nobody_up_but_is_said(desk: Checking) -> None:
    desk.hands_in(replace(GOOD, shared=True))
    assert (desk.evidence().lacks, desk.evidence().doubts) == ((), (Doubt.SHARED,))
    assert "Im Ordner lag noch Uncommittetes." in desk.as_text()


def test_git_that_does_not_answer_holds_nobody_up_but_is_said(desk: Checking) -> None:
    desk.hands_in(Seen(UNANSWERED, silent=True, commands=None))
    assert (desk.evidence().lacks, desk.evidence().doubts) == ((), (Doubt.GIT, Doubt.COMMANDS))
    assert "Git antwortete beim Abgeben nicht auf alles." in desk.as_text()
    assert "Ob im Hintergrund noch etwas lief, weiß das Büro nicht." in desk.as_text()


def test_without_a_place_to_look_only_the_proof_is_asked_for(desk: Checking) -> None:
    with refused(Reason.INCOMPLETE):
        desk.hands_in(None, "")
    desk.hands_in(None)
    assert desk.evidence().doubts == (Doubt.GIT, Doubt.COMMANDS)


def test_handed_in_twice(desk: Checking) -> None:
    """Beim zweiten Mal genügt, was schon abgegeben war; der Nachweis ist ein neuer."""
    desk.hands_in(replace(GOOD, handed=None), "Erst so", "Ohne Code")
    desk.board.reopen("hafen", 1, ART, "Er klemmt")
    assert "Erst so" not in desk.as_text()
    desk.board.take("hafen", 1, GAME)
    desk.hands_in(GOOD, "Zweitens")
    assert (desk.evidence().proof, desk.evidence().lacks) == ("Zweitens", ())
    desk.board.reopen("hafen", 1, ART, "Warum so?")
    desk.board.take("hafen", 1, GAME)
    desk.hands_in(Seen(), "Erklärt")
    assert (desk.evidence().lacks, desk.card(1).handed_in) == ((), CRANE)


def test_after_git_was_silent_once_the_commit_is_asked_for_again(desk: Checking) -> None:
    desk.hands_in(Seen(UNANSWERED, silent=True))
    desk.board.reopen("hafen", 1, ART, "Er klemmt")
    desk.board.take("hafen", 1, GAME)
    with refused(
        Reason.INCOMPLETE, NOT_YET.format("Es gibt keinen Commit, seit du sie genommen hast.")
    ):
        desk.hands_in(Seen())


def test_what_only_came_in_by_merge_holds_nobody_up_but_is_said(desk: Checking) -> None:
    desk.hands_in(replace(GOOD, handed=None, merged=True))
    assert (desk.evidence().lacks, desk.evidence().doubts) == ((), (Doubt.MERGED,))
    assert "Commits: 1, geänderte Dateien: 2." in desk.as_text()
    assert "kamen Commits nur per Merge herein." in desk.as_text()


def test_git_hears_since_when_and_what_was_there_before(desk: Checking) -> None:
    desk.hands_in(GOOD)
    desk.board.reopen("hafen", 1, ART, "Er klemmt")
    desk.board.take("hafen", 1, GAME)
    bench = Bench(GOOD)
    ToolDesk(desk.board, "hafen", GAME, german, desk.clock, workplace=bench).submit(1, proof="Ja")
    first, again = (each.at for each in desk.detail(1).entries if each.what is What.TAKEN)
    assert bench.asked == [(again, first, CRANE)]


def test_twice_in_a_row_changes_nothing(desk: Checking) -> None:
    desk.hands_in(GOOD, "Erst")
    with refused(Reason.WRONG_COLUMN):
        desk.hands_in(GOOD, "Noch einmal")
    assert desk.evidence().proof == "Erst"


def test_somebody_elses_card_is_refused_before_anything_is_asked(desk: Checking) -> None:
    bench = Bench(Seen())
    with refused(Reason.NOT_YOURS):
        ToolDesk(desk.board, "hafen", ART, german, desk.clock, workplace=bench).submit(1)
    assert bench.asked == []


def test_moved_by_hand_there_is_no_evidence(desk: Checking) -> None:
    desk.hands_in(GOOD)
    desk.board.reopen("hafen", 1, ART, "Er klemmt")
    desk.board.take("hafen", 1, GAME)
    desk.board.move("hafen", 1, Column.CHECKING, USER)
    assert (desk.card(1).column, desk.card(1).evidence) == (Column.CHECKING, None)
    assert "Probiert" not in desk.as_text()
    # Was sie damals abgab, braucht trotzdem noch, wer auf sie wartet.
    assert desk.card(1).handed_in == CRANE


def wire(desk: Checking) -> object:
    return card_as_json(desk.detail(1))["nachweis"]


def test_the_page_gets_it_too(desk: Checking) -> None:
    assert wire(desk) is None
    desk.hands_in(replace(GOOD, unpushed=True, commands=None), "Ja", "Kein Netz")
    assert wire(desk) == {
        "geprueft": "Ja",
        "grund": "Kein Netz",
        "ohne": ["push"],
        "unklar": ["befehle"],
        "commits": [{"commit": "c1" * 20, "titel": "Der Kran dreht sich"}],
        "anzahl": 1,
        "geaendert": 2,
    }


def test_every_lack_and_doubt_has_its_words() -> None:
    evidence = Evidence(lacks=tuple(Lack), doubts=tuple(Doubt))
    assert len({german(each) for each in shown(evidence)}) == len(Lack) + len(Doubt)


def test_a_card_from_before_has_none() -> None:
    assert Card.__dataclass_fields__["evidence"].default is None
    assert evidence_of(GOOD, lacks_in(GOOD, "Ja", None), "Ja", "") == Evidence(
        "Ja", made=GOOD.made, commits=1, files=2
    )
