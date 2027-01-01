"""Karten, die nur eine bestimmte Antwort des Nutzers freigibt (docs/adr/0087)."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.application.board import Arrangement
from officorama.board.application.counting import Counting
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, OnlyIf, Texts
from officorama.board.domain.finishing import coming
from officorama.board.domain.gates import Gate, gate_of
from officorama.board.domain.history import What
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.refusals import Reason
from officorama.board.domain.rules import Draft, QuestionDraft, named_needs, waits_for
from tests.unit.boards import ART, GAME, LEAD, Desk, refused
from tests.unit.language import german
from tests.unit.test_board_tools import Talk

RELEASE = "Endfassung ausgeben"


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def gated(desk: Desk, question: int, *answers: str, title: str = RELEASE) -> int:
    texts = Texts(title, needs=(question,), only_if=(OnlyIf(question, answers),))
    return desk.board.create("hafen", Draft(texts, Column.NEXT, meant_for=Meant("Spiel")), USER)


def contents(desk: Desk) -> Contents:
    return desk.board.look("hafen").contents


def reason(desk: Desk, number: int) -> str:
    card, everything = desk.card(number), contents(desk)
    named = named_needs(card, waits_for(card, everything), everything)
    return named if isinstance(named, str) else german(named)


def handed_out(desk: Desk) -> tuple[list[int], list[int]]:
    """Was von selbst zugestellt würde, und womit jemand frisch weitermachen könnte."""
    ready = Counting(BoardFile(desk.folder)).tallies()["hafen"].dispatch.ready
    return [each.number for each in ready], [each.number for each in coming(contents(desk))]


def tools(desk: Desk, actor: Actor = GAME) -> ToolDesk:
    return ToolDesk(desk.board, "hafen", actor, german, desk.clock)


@pytest.mark.parametrize(
    ("answer", "is_free", "words"),
    [
        (None, False, "1 (frei nur bei „Ja“)"),
        ("Ja", True, ""),
        ("Nein", False, "1 (beantwortet mit „Nein“, frei nur bei „Ja“)"),
        (
            "Ja, mach das",
            False,
            "1 (beantwortet in eigenen Worten: „Ja, mach das“, frei nur bei „Ja“)",
        ),
    ],
)
def test_every_place_gives_the_same_answer(
    desk: Desk, answer: str | None, is_free: bool, words: str
) -> None:
    question = desk.ask()
    number = gated(desk, question, "Ja")
    if answer:
        desk.answer(question, answer)
    assert (desk.detail(number).waits_for, reason(desk, number)) == (
        () if is_free else (question,),
        words,
    )
    assert handed_out(desk) == (([number], [number]) if is_free else ([], []))
    # Der Einstieg und die Aufgaben nennen auch den Grund.
    for text in (tools(desk).begin(), tools(desk).tasks()):
        assert (f"wartet auf {words}" in text) is not is_free
    if is_free:
        desk.board.take("hafen", number, GAME)
        return
    for actor in (GAME, LEAD, USER):
        with refused(Reason.WAITS, words):
            desk.board.take("hafen", number, actor)
    with refused(Reason.WAITS):
        desk.board.move("hafen", number, Column.RUNNING, USER)


def test_without_a_condition_any_answer_does(desk: Desk) -> None:
    question = desk.ask()
    number = desk.add(needs=(question,))
    assert reason(desk, number) == "1"
    desk.answer(question, "Weder noch")
    assert desk.detail(number).waits_for == ()


def test_two_cards_at_one_question_go_different_ways(desk: Desk) -> None:
    question = desk.ask()
    release, rework = gated(desk, question, "Ja"), gated(desk, question, "Nein", title="Umbau")
    both = gated(desk, question, "Nein", "Ja", title="Notiz")
    desk.answer(question, "Nein")
    assert [bool(desk.detail(each).waits_for) for each in (release, rework, both)] == [
        True,
        False,
        False,
    ]
    assert desk.card(both).texts.only_if == (OnlyIf(question, ("Ja", "Nein")),)
    desk.answer(question, "In eigenen Worten", 2)
    assert all(desk.detail(each).waits_for for each in (release, rework, both))


def test_a_changed_answer_locks_and_frees_before_anybody_took_it(desk: Desk) -> None:
    question = desk.ask()
    number = gated(desk, question, "Ja")
    for version, answer in enumerate(("Nein", "Ja", "Nein", "Ja"), 1):
        desk.answer(question, answer, version)
        assert bool(desk.detail(number).waits_for) is (answer == "Nein")
    freed = [each for each in desk.detail(number).entries if each.what is What.FREED]
    assert [each.text for each in freed] == ["1", "1"]


def test_whoever_works_on_it_keeps_it_and_sees_it(desk: Desk) -> None:
    question = desk.ask()
    number = gated(desk, question, "Ja")
    desk.answer(question)
    desk.board.take("hafen", number, GAME)
    assert "gibt sie gerade nicht frei" not in tools(desk).begin()
    desk.answer(question, "Nein", 2)
    card = desk.card(number)
    assert (card.column, card.holder) == (Column.RUNNING, GAME)
    words = "1 (beantwortet mit „Nein“, frei nur bei „Ja“)"
    assert f"Achtung, der Nutzer gibt sie gerade nicht frei: {words}" in tools(desk).begin()
    assert f"wartet auf {words}" in tools(desk).tasks()
    assert f"Braucht: {words}" in tools(desk).card(number)
    desk.board.submit("hafen", number, GAME)
    assert "wartet auf" not in tools(desk, ART).column(Column.CHECKING)


def test_a_question_taken_back_opens_nothing(desk: Desk) -> None:
    """Sonst machte wer gefragt hat den Weg selbst frei."""
    question = desk.ask()
    number, plain = gated(desk, question, "Ja"), desk.add(needs=(question,))
    desk.board.hide_question("hafen", question, GAME)
    assert (desk.detail(number).waits_for, desk.detail(plain).waits_for) == ((question,), ())
    assert reason(desk, number) == "1 (Frage ist ausgeblendet, frei nur bei „Ja“)"
    desk.board.hide_question("hafen", question, USER, hidden=False)
    desk.answer(question)
    desk.board.hide_question("hafen", question, USER)
    assert desk.detail(number).waits_for == ()


def test_only_an_answer_of_a_question_can_be_asked_for(desk: Desk) -> None:
    question, card = desk.ask(), desk.add()
    bare = replace(contents(desk).questions[question], number=9, answers=(), recommendation="")
    with BoardFile(desk.folder).changing("hafen") as sheet:
        sheet.save_question(bare)
    with refused(Reason.NOT_AN_ANSWER, "Zur Wahl stehen: Ja / Nein"):
        gated(desk, question, "Vielleicht")
    with refused(Reason.ONLY_QUESTIONS, "Nummer 2 ist keine Frage"):
        gated(desk, card, "Ja")
    with refused(Reason.NO_CHOICE, "Frage 9 hat keine Antworten zur Wahl"):
        gated(desk, 9, "Ja")
    number = desk.add(needs=(9,))
    desk.answer(9, "Irgendetwas")
    assert desk.detail(number).waits_for == ()


def test_only_lead_and_user_make_it_easier(desk: Desk) -> None:
    question = desk.ask()
    number = gated(desk, question, "Ja")

    def change(actor: Actor, *answers: str) -> None:
        version = desk.card(number).version
        only = (OnlyIf(question, answers),)
        desk.board.edit("hafen", number, lambda old: replace(old, only_if=only), version, actor)

    for looser in ((), ("Ja", "Nein"), ("Nein",)):
        with refused(Reason.ONLY_LEAD):
            change(GAME, *looser)
    change(LEAD, "Ja", "Nein")
    change(GAME, "Nein")  # Strenger darf es jeder machen.
    change(USER)
    assert desk.card(number).texts.only_if == ()
    assert [each.before.get("nur_bei") for each in desk.detail(number).entries] == [
        None,
        "1: Ja",
        "1: Ja / Nein",
        "1: Nein",
    ]


def test_with_the_need_goes_its_condition(desk: Desk) -> None:
    question, other = desk.ask(), desk.add()
    number = gated(desk, question, "Ja")
    desk.answer(question, "Nein")
    # Die Leitung nennt die Frage ohne Antwort: Aus Versehen fällt die Bedingung nicht weg.
    desk.board.arrange("hafen", number, Arrangement(needs=(other, question)), LEAD)
    assert desk.detail(number).waits_for == (other, question)
    desk.board.arrange("hafen", number, Arrangement(needs=()), LEAD)
    assert (desk.detail(number).waits_for, desk.card(number).texts.only_if) == ((), ())


def test_the_tools_say_and_change_it(desk: Desk, tmp_path: Path) -> None:
    question = desk.ask()
    lead = Talk(tmp_path, LEAD)
    lead.reads("anlegen", titel=RELEASE, spalte="als_naechstes", fuer="Spiel", braucht=["1: Ja"])
    assert desk.card(2).texts.only_if == (OnlyIf(question, ("Ja",)),)
    said = lead.reads("ordnen", nummer=2, braucht=["1: Ja", "1: Nein"])
    assert "1 gibt nur frei bei „Ja / Nein“" in said
    Talk(tmp_path, GAME).reads("vorschlagen", titel="Möwe", braucht=[1, "1: Nein"])
    assert desk.card(3).texts.only_if == (OnlyIf(question, ("Nein",)),)
    assert desk.card(3).texts.needs == (question,)
    for wrong in ("1:", "eins: Ja", "Ja"):
        said, is_refusal = lead.call("ordnen", {"nummer": 2, "braucht": [wrong]})
        assert (is_refusal, "„braucht“ passt nicht" in said) == (True, True)


def test_an_older_file_keeps_its_cards_as_they_were(tmp_path: Path) -> None:
    before = Desk(tmp_path)
    number = before.add(needs=(before.ask(),))
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        file.executescript(
            "DROP TABLE entrusted; ALTER TABLE card DROP COLUMN only_if;"
            "ALTER TABLE card DROP COLUMN evidence;"
            "ALTER TABLE meeting DROP COLUMN rhythm; ALTER TABLE meeting DROP COLUMN measured;"
            "ALTER TABLE meeting DROP COLUMN spent; ALTER TABLE meeting DROP COLUMN declined;"
            f"PRAGMA user_version = {len(STEPS) - 4};"
        )
    desk = Desk(tmp_path)
    assert desk.detail(number).waits_for == (1,)
    desk.answer(1, "Nein")
    assert (desk.detail(number).waits_for, desk.card(number).texts.only_if) == ((), ())


def test_a_number_that_is_no_question_anymore_opens_nothing(desk: Desk) -> None:
    """So kann es nach einem Verlust von `board.db` und einer alten Sicherung sein."""
    draft = InsightDraft(Kind.TECHNIQUE, "Schiffe drehen")
    insight = desk.board.knowledge.note("hafen", draft, GAME)
    texts = Texts(RELEASE, needs=(insight,), only_if=(OnlyIf(insight, ("Ja",)),))
    with BoardFile(desk.folder).changing("hafen") as sheet:
        sheet.save_cards((Card(5, texts, column=Column.NEXT),))
    assert desk.detail(5).waits_for == (insight,)
    assert reason(desk, 5) == "1 (keine Frage mehr, frei nur bei „Ja“)"


def test_the_same_word_at_another_question_counts_only_if_it_was_a_choice(desk: Desk) -> None:
    draft = QuestionDraft("Rot oder Blau?", ("Rot", "Blau"), "Rot")
    question = desk.board.ask("hafen", draft, GAME)
    desk.answer(question, "Ja")
    assert gate_of(OnlyIf(question, ("Ja",)), contents(desk)) is Gate.OWN_WORDS


def test_a_met_condition_is_just_a_number(desk: Desk) -> None:
    question = desk.ask()
    number = gated(desk, question, "Ja")
    desk.answer(question)
    assert "Braucht: 1\n" in f"{tools(desk).card(number)}\n"
