"""Wer an einer Karte arbeitet, erfährt, dass der Nutzer sie nicht mehr freigibt
(docs/adr/0087)."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME
from officorama.board.application.board import Arrangement
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, OnlyIf
from officorama.board.domain.gate_notices import TELLS, notices_in
from officorama.board.domain.history import What
from officorama.buero.application.regating import TRY_AGAIN, Regating
from officorama.shared.language import Language
from tests.unit.test_replying import GONE, Scene

FREE_AGAIN = (
    "Karte 2 „Endfassung“, an der du arbeitest, ist wieder freigegeben und wartet auf nichts mehr. "
    "Du kannst weitermachen."
)


class Gates(Scene):
    """Die Grafik (`g`) arbeitet an einer Karte, die nur ein „Ja“ freigibt."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.question = self.ask("l")
        self.number = self.add("Endfassung", "Grafik")
        self.needs(self.question)
        self.notes(self.question)
        self.board.take("hafen", self.number, self.actor("g"))

    def restart(self) -> None:
        super().restart()
        self.regating = Regating(self.board, self.commands, self.readings, self.clock)

    def needs(self, *numbers: int) -> None:
        only_if = tuple(OnlyIf(each, ("Ja",)) for each in numbers)
        wishes = Arrangement(needs=numbers, only_if=only_if)
        self.board.arrange("hafen", self.number, wishes, USER)

    def reports(self) -> bool:
        self.steering.look((), complete=False)
        return self.regating.tend()

    def told(self) -> list[What]:
        entries = self.board.card("hafen", self.number).entries
        return [each.what for each in entries if each.what in (What.REVOKED, What.GRANTED)]


@pytest.fixture
def gates(tmp_path: Path) -> Gates:
    return Gates(tmp_path)


def test_whoever_works_on_it_hears_it_once_and_keeps_it(gates: Gates) -> None:
    assert gates.reports() is False
    gates.notes(gates.question, "Nein")
    gates.regating.deliver("werft")  # Ein anderes Büro geht das nichts an.
    assert gates.texts("g") == []
    gates.regating.deliver("hafen")
    [letter] = gates.texts("g")
    assert letter == (
        "Karte 2 „Endfassung“, an der du arbeitest, ist nicht mehr freigegeben. "
        "Sie braucht zu Frage 1 die Antwort: Ja.\n"
        "Frage 1: „Rot?“\nSeine Antwort: „Nein“\n"
        "Die Karte behältst du. Halte an und kläre mit der Leitung oder dem Nutzer, "
        "wie es weitergeht."
    )
    card = gates.board.card("hafen", gates.number).card
    assert card.column is Column.RUNNING
    assert card.holder is not None
    assert card.holder.id == "g"
    gates.restart()  # Auch nach einem Neustart nur einmal.
    assert (gates.reports(), len(gates.texts("g")), gates.told()) == (False, 1, [What.REVOKED])


def test_he_also_hears_that_it_is_fine_again(gates: Gates) -> None:
    gates.notes(gates.question, "Nein")
    assert gates.reports() is True
    gates.notes(gates.question)
    assert gates.reports() is True
    assert gates.texts("g")[-1] == FREE_AGAIN
    assert gates.told() == [What.REVOKED, What.GRANTED]
    # Überlegt er es sich zwischen zwei Runden zweimal, gibt es nichts zu sagen.
    gates.notes(gates.question, "Nein")
    gates.notes(gates.question)
    assert (gates.reports(), len(gates.texts("g"))) == (False, 2)


def test_old_entries_from_a_backup_do_not_make_him_forget(gates: Gates) -> None:
    """Zurückgeholte Einträge stehen hinter den neuen. Es zählt, wann etwas war."""
    gates.later(60)
    gates.notes(gates.question, "Nein")
    gates.reports()
    gates.notes(gates.question)
    entries = [
        each for each in gates.board.card("hafen", gates.number).entries if each.what in TELLS
    ]
    assert [each.what for each in entries] == [What.TAKEN, What.REVOKED]
    contents = gates.board.look("hafen").contents
    [notice] = notices_in(contents, reversed(entries))
    assert notice.refusal is None


def test_a_condition_set_by_the_lead_does_not_blame_the_user(gates: Gates) -> None:
    gates.needs()
    gates.notes(gates.question, "Nein")
    assert gates.reports() is False
    only = Arrangement(needs=(gates.question,), only_if=(OnlyIf(gates.question, ("Ja",)),))
    gates.board.arrange("hafen", gates.number, only, gates.actor("l"))
    assert gates.reports() is True
    [letter] = gates.texts("g")
    assert letter.startswith(
        "Karte 2 „Endfassung“, an der du arbeitest, ist nicht mehr freigegeben"
    )


def test_own_words_are_no_yes(gates: Gates) -> None:
    gates.notes(gates.question, "Ja, aber " + "später " * 400)
    gates.reports()
    [letter] = gates.texts("g")
    assert "in eigenen Worten: Ja, aber später" in letter
    assert "(ganz: Werkzeug `karte`, Nummer 1)" in letter


def test_who_takes_it_again_begins_afresh(gates: Gates) -> None:
    gates.notes(gates.question, "Nein")
    gates.reports()
    gates.board.give_back("hafen", gates.number, gates.actor("g"))
    assert gates.reports() is False
    gates.notes(gates.question)
    gates.board.take("hafen", gates.number, gates.actor("g"))
    assert (gates.reports(), len(gates.texts("g"))) == (False, 1)


def test_an_open_or_hidden_question_and_the_user_need_no_letter(gates: Gates) -> None:
    gates.needs(gates.question, gates.ask("l"))
    assert gates.reports() is False
    gates.notes(gates.question, "Nein")
    gates.board.hide_question("hafen", gates.question, USER)
    assert gates.reports() is False
    gates.board.hide_question("hafen", gates.question, USER, hidden=False)
    gates.board.hide_card("hafen", gates.number, USER)
    assert gates.reports() is False
    gates.board.hide_card("hafen", gates.number, USER, hidden=False)
    gates.board.pass_on("hafen", "g", USER)
    assert (gates.reports(), gates.texts("g")) == (False, [])


def test_who_is_gone_hears_it_when_he_is_back(gates: Gates) -> None:
    gates.set("g", **GONE)
    gates.notes(gates.question, "Nein")
    assert gates.reports() is False
    gates.set("g", mailbox=None)
    assert gates.reports() is False
    gates.comes("g", "Grafik")
    assert (gates.reports(), len(gates.texts("g"))) == (True, 1)


def test_a_full_disk_is_tried_again_after_a_while(gates: Gates) -> None:
    gates.notes(gates.question, "Nein")
    gates.post.broken = {"k-g"}
    assert gates.reports() is False
    gates.post.broken = set()
    assert (gates.reports(), gates.told()) == (False, [])
    gates.later(TRY_AGAIN.total_seconds())
    assert (gates.reports(), gates.told()) == (True, [What.REVOKED])


def test_a_locked_board_does_not_send_it_twice(
    gates: Gates, monkeypatch: pytest.MonkeyPatch
) -> None:
    gates.notes(gates.question, "Nein")
    with closing(sqlite3.connect(gates.folder / NAME)) as file:
        # Lesen geht, schreiben nicht.
        file.execute("CREATE TRIGGER stop BEFORE INSERT ON entry BEGIN SELECT RAISE(FAIL, ''); END")
        assert gates.reports() is False
        file.execute("DROP TRIGGER stop")
    assert (gates.reports(), len(gates.texts("g")), gates.told()) == (True, 1, [What.REVOKED])


def test_a_yes_right_after_the_letter_is_not_lost(gates: Gates) -> None:
    """Das „Nein“ ging hinaus, stand aber noch nicht am Board, als er es sich anders überlegte."""
    gates.notes(gates.question, "Nein")
    with closing(sqlite3.connect(gates.folder / NAME)) as file:
        file.execute("CREATE TRIGGER stop BEFORE INSERT ON entry BEGIN SELECT RAISE(FAIL, ''); END")
        gates.regating.deliver("hafen")
        file.execute("DROP TRIGGER stop")
    assert (len(gates.texts("g")), gates.told()) == (1, [])
    gates.notes(gates.question)
    assert gates.reports() is True
    assert gates.texts("g")[1:] == [FREE_AGAIN]
    assert gates.told() == [What.REVOKED, What.GRANTED]
    assert gates.reports() is False


def test_with_two_questions_it_is_free_only_when_both_say_so(gates: Gates) -> None:
    other = gates.ask("l")
    gates.notes(other)
    gates.needs(gates.question, other)
    for number in (gates.question, other):
        gates.notes(number, "Nein")
    assert gates.reports() is True
    assert len(gates.texts("g")) == 2
    gates.notes(gates.question)
    assert (gates.reports(), len(gates.texts("g"))) == (False, 2)
    # Dass die erste wieder dagegen spricht, ändert für ihn nichts: Er hält ja noch an.
    gates.notes(gates.question, "Nein")
    assert (gates.reports(), len(gates.texts("g"))) == (False, 2)
    gates.notes(gates.question)
    gates.notes(other)
    assert gates.reports() is True
    assert gates.texts("g")[2:] == [FREE_AGAIN]
    # Einmal für die ganze Karte, und danach zählt jede Frage wieder neu.
    assert gates.reports() is False
    gates.notes(other, "Nein")
    assert (gates.reports(), len(gates.texts("g"))) == (True, 4)


@pytest.mark.parametrize("way", ["Haken weg", "Nummer weg", "ordnen"])
def test_he_hears_it_when_the_condition_or_the_need_is_gone(gates: Gates, way: str) -> None:
    gates.notes(gates.question, "Nein")
    gates.reports()
    if way == "ordnen":
        gates.board.arrange("hafen", gates.number, Arrangement(needs=()), gates.actor("l"))
    else:
        card = gates.board.card("hafen", gates.number).card
        needs = card.texts.needs if way == "Haken weg" else ()
        gates.board.edit(
            "hafen",
            gates.number,
            lambda texts: replace(texts, needs=needs, only_if=()),
            card.version,
            USER,
        )
    assert gates.board.card("hafen", gates.number).waits_for == ()
    assert gates.reports() is True
    # Ohne seine Antwort: Die ist noch „Nein“.
    assert gates.texts("g")[1:] == [FREE_AGAIN]
    assert (gates.reports(), gates.told()) == (False, [What.REVOKED, What.GRANTED])


def test_nothing_is_said_while_the_card_waits_for_something_else(gates: Gates) -> None:
    gates.notes(gates.question, "Nein")
    gates.reports()
    crane = gates.add("Kran", "Spiel")
    gates.board.arrange("hafen", gates.number, Arrangement(needs=(crane,)), gates.actor("l"))
    assert (gates.reports(), len(gates.texts("g"))) == (False, 1)
    gates.board.hide_card("hafen", crane, USER)
    assert gates.reports() is True
    assert gates.texts("g")[1:] == [FREE_AGAIN]


def test_it_speaks_the_language_of_the_office(gates: Gates) -> None:
    gates.office = replace(gates.office, language=Language.ENGLISH)
    gates.notes(gates.question, "Nein")
    gates.regating.deliver("hafen")
    assert (
        "Card 2 “Endfassung”, which you are working on, is no longer cleared."
        in gates.texts("g")[0]
    )
