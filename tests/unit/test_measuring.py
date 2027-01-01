"""Zahlen je fertiger Karte und ob eine Änderung am Ablauf geholfen hat. Das Erwartete steht in
docs/spec.md, Abschnitt 7, und in ADR 0053."""

import sqlite3
import threading
from collections.abc import Sequence
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Texts
from officorama.board.domain.history import Entry, What
from officorama.board.domain.measuring import Figures, Measure, MeasuredCard, measured
from officorama.board.domain.reforms import (
    LAST_BEFORE,
    Better,
    Filed,
    OwnCase,
    Reform,
    ReformDraft,
    Side,
    Verdict,
    judged,
    verdict_in,
)
from officorama.board.domain.refusals import Reason
from officorama.board.domain.rules import QuestionDraft
from tests.unit.boards import ART, GAME, LEAD, broken, refused
from tests.unit.language import german
from tests.unit.workshop import EXAMINER, OFFICE, Workshop, at

MINUTE = 60.0


@pytest.fixture
def shop(tmp_path: Path) -> Workshop:
    return Workshop(tmp_path)


def said(shop: Workshop, number: int) -> list[str]:
    return [german(remark) for remark in shop.judged(number).remarks]


# --- Karten -------------------------------------------------------------------------------------


def test_a_card_knows_how_long_it_lay_where(shop: Workshop) -> None:
    number = shop.create(0, column=Column.IDEAS)
    shop.move(5, number, Column.NEXT, USER)
    shop.move(12, number, Column.RUNNING)
    shop.move(42, number, Column.CHECKING)
    shop.move(50, number, Column.DONE, LEAD)
    shop.numbers.record(OFFICE, number, Figures(at(50), 0, 3, 90_000, 40_000))
    card = shop.cards()[number]
    assert (card.begun, card.done) == (at(12), at(50))
    assert card.values == {
        Measure.DURATION: 38 * MINUTE,
        Measure.WAITING: 7 * MINUTE,
        Measure.RUNNING: 30 * MINUTE,
        Measure.CHECKING: 8 * MINUTE,
        Measure.USER: 0,
        Measure.REOPENED: 0,
        Measure.MESSAGES: 3,
        Measure.SPENT: 90_000,
        Measure.READ: 40_000,
    }


def test_a_card_twice_open_again_counts_every_round(shop: Workshop) -> None:
    number = shop.create(0)
    for begin in (10, 40, 70):
        shop.move(begin, number, Column.RUNNING)
        shop.move(begin + 15, number, Column.CHECKING)
        if begin < 70:
            shop.move(begin + 20, number, Column.NEXT, LEAD)
    shop.move(95, number, Column.DONE, LEAD)
    shop.numbers.record(OFFICE, number, Figures(at(95), held=0))
    values = shop.cards()[number].values
    assert values[Measure.REOPENED] == 2
    assert values[Measure.DURATION] == 85 * MINUTE, "vom ersten Nehmen bis zum letzten Fertig"
    assert values[Measure.RUNNING] == 45 * MINUTE
    assert values[Measure.CHECKING] == 20 * MINUTE
    assert values[Measure.WAITING] == 30 * MINUTE


def test_time_on_hold_does_not_count(shop: Workshop) -> None:
    number = shop.finish(10, 70, held=20 * MINUTE)
    values = shop.cards()[number].values
    assert values[Measure.DURATION] == 40 * MINUTE
    assert values[Measure.RUNNING] == 10 * MINUTE
    assert values[Measure.CHECKING] == 30 * MINUTE


def test_what_nobody_measured_is_missing_and_never_zero(shop: Workshop) -> None:
    number = shop.finish(10, 70, held=None)
    values = shop.cards()[number].values
    unknown = {measure for measure, value in values.items() if value is None}
    assert unknown == {
        Measure.DURATION,
        Measure.RUNNING,
        Measure.MESSAGES,
        Measure.SPENT,
        Measure.READ,
    }


def test_figures_are_only_for_the_time_it_was_done(shop: Workshop) -> None:
    """Wird sie danach noch einmal geöffnet, gilt die alte Messung nicht mehr."""
    number = shop.finish(10, 40, held=0)
    shop.move(50, number, Column.NEXT, LEAD)
    assert shop.cards() == {}
    shop.numbers.record(OFFICE, number, Figures(at(40), held=5))
    shop.move(60, number, Column.RUNNING)
    shop.move(70, number, Column.CHECKING)
    shop.move(80, number, Column.DONE, LEAD)
    assert shop.cards()[number].values[Measure.DURATION] is None
    [card] = shop.numbers.unmeasured(OFFICE)
    assert (card.number, card.done) == (number, at(80))
    shop.numbers.record(OFFICE, number, Figures(at(40), held=5))
    assert shop.numbers.unmeasured(OFFICE), "eine verspätete Messung ändert nichts"
    shop.numbers.record(OFFICE, number, Figures(at(80), held=0))
    assert shop.numbers.unmeasured(OFFICE) == ()
    assert shop.cards()[number].values[Measure.DURATION] == 70 * MINUTE


def test_waiting_for_the_user_counts_overlapping_questions_once(shop: Workshop) -> None:
    number = shop.create(0)
    shop.move(10, number, Column.RUNNING)
    for minute, words in [(20, "Rot?"), (25, "Hoch?")]:
        shop.now = at(minute)
        draft = QuestionDraft(words, ("Ja", "Nein"), "Ja", card=number)
        question = shop.board.ask(OFFICE, draft, GAME)
        shop.now = at(minute + 10)
        if words == "Rot?":
            shop.board.answer(OFFICE, question, "Ja", 1, USER)
    shop.move(60, number, Column.CHECKING)
    shop.move(65, number, Column.DONE, LEAD)
    assert shop.cards()[number].values[Measure.USER] == 45 * MINUTE, "ohne Antwort bis fertig"


def card_with(*entries: tuple[What, float]) -> MeasuredCard:
    log = [Entry(1, at(minute), GAME, what) for what, minute in entries]
    contents = Contents({1: Card(number=1, texts=Texts("Kran"), column=Column.DONE)}, {})
    [card] = measured(contents, log, {1: Figures(at(entries[-1][1]), held=0)})
    return card


def test_a_card_from_the_file_does_not_know_how_long_it_waited() -> None:
    card = card_with((What.TAKEN, 5), (What.SUBMITTED, 6), (What.APPROVED, 9))
    assert (card.values[Measure.WAITING], card.values[Measure.DURATION]) == (None, 4 * MINUTE)


def test_without_a_begin_or_after_a_restore_the_way_is_unknown() -> None:
    moved = card_with((What.CREATED, 0), (What.APPROVED, 9))
    assert moved.begun is None
    restored = card_with((What.CREATED, 0), (What.TAKEN, 1), (What.RESTORED, 4), (What.APPROVED, 9))
    # Sie kam schon in Arbeit aus der Datei: Von ihrer ersten Runde weiß niemand.
    second = card_with(
        (What.SUBMITTED, 3),
        (What.REOPENED, 4),
        (What.TAKEN, 5),
        (What.SUBMITTED, 6),
        (What.APPROVED, 9),
    )
    for card in (moved, restored, second):
        assert {card.values[measure] for measure in (Measure.DURATION, Measure.REOPENED)} == {None}


# --- Änderungen ---------------------------------------------------------------------------------


REOPENED = ReformDraft("Wer abgibt, prüft selbst.", Measure.REOPENED)
OWN = ReformDraft(
    "Immer derselbe Spielstand.",
    own="Versuche",
    per="Probe",
    enough=2,
    before=(("Montag", 4), ("Dienstag", 6)),
)


def reformed(shop: Workshop, minute: float, draft: ReformDraft = REOPENED) -> int:
    shop.now = at(minute)
    return shop.numbers.propose(OFFICE, draft, EXAMINER)


def test_a_change_helped_when_the_cards_after_it_say_so(shop: Workshop) -> None:
    for turn in range(5):
        shop.finish(20 * turn, 20 * turn + 15, reopened=2)
    number = reformed(shop, 200)
    for turn in range(5):
        shop.finish(210 + 20 * turn, 225 + 20 * turn, reopened=turn % 2)
    found = shop.judged(number)
    assert found.verdict is Verdict.HELPED
    assert (found.before.counted.count, found.before.counted.mean) == (5, 2)
    assert (found.after.counted.count, found.after.counted.mean) == (5, 0.4)
    assert found.remarks == ()


def test_a_card_in_the_middle_of_a_change_counts_on_neither_side(shop: Workshop) -> None:
    before = shop.finish(0, 20)
    middle = shop.create(25)
    shop.move(30, middle, Column.RUNNING)
    number = reformed(shop, 40)
    shop.move(50, middle, Column.CHECKING)
    shop.move(60, middle, Column.DONE, LEAD)
    after = shop.finish(70, 90)
    found = shop.judged(number)
    sides = {case.id: case.side for case in found.cases}
    assert sides == {before: Side.BEFORE, middle: Side.BETWEEN, after: Side.AFTER}
    assert (found.before.everything.count, found.after.everything.count) == (1, 1)
    assert "Eine Karte war schon in Arbeit" in " ".join(said(shop, number))


def test_too_few_cards_give_no_verdict(shop: Workshop) -> None:
    shop.finish(0, 20, reopened=2)
    number = reformed(shop, 30)
    assert (shop.judged(number).verdict, shop.judged(number).after.counted.mean) == (
        Verdict.UNMEASURABLE,
        None,
    )
    for turn in range(4):
        shop.finish(40 + 20 * turn, 55 + 20 * turn)
    assert shop.judged(number).verdict is Verdict.UNMEASURABLE
    assert said(shop, number) == [
        "Danach sind es erst 4 von 5 Fällen, die es für ein Urteil braucht."
    ]
    shop.finish(200, 215)
    assert shop.judged(number).verdict is Verdict.HELPED
    assert said(shop, number) == [
        "Wenige Fälle, 1 vorher und 5 nachher: Das kann auch Zufall sein."
    ]


def test_a_case_that_does_not_count_stays_visible_with_its_reason(shop: Workshop) -> None:
    shop.create(0)
    number = reformed(shop, 0, OWN)
    for minute, (text, value) in enumerate([("Mittwoch", 2), ("Donnerstag", 3), ("Sturm", 19)]):
        shop.now = at(minute)
        shop.numbers.add_case(OFFICE, number, text, value, LEAD)
    assert shop.judged(number).verdict is Verdict.NOT_HELPED
    shop.now = at(9)
    shop.numbers.leave_out(OFFICE, number, 5, "Godot ist abgestürzt.", EXAMINER)
    found = shop.judged(number)
    assert found.verdict is Verdict.HELPED
    assert (found.after.counted.count, found.after.counted.mean) == (2, 2.5)
    assert (found.after.everything.count, found.after.everything.mean) == (3, 8)
    [out] = [case.left_out for case in found.cases if case.left_out]
    assert (out.why, out.who, out.at) == ("Godot ist abgestürzt.", EXAMINER, at(9))
    assert "Mit allen Fällen wäre das Urteil: nicht geholfen." in said(shop, number)
    shop.numbers.leave_out(OFFICE, number, 5, " ", USER)
    assert shop.judged(number).verdict is Verdict.NOT_HELPED


@pytest.mark.parametrize(
    ("before", "after", "verdict"),
    [
        (3, 2.7, Verdict.HELPED),
        (0.7, 0.63, Verdict.HELPED),
        (3, 2.71, Verdict.NOT_HELPED),
        (0, 0, Verdict.NOT_HELPED),
    ],
)
def test_exactly_a_tenth_better_has_helped(
    shop: Workshop, before: float, after: float, verdict: Verdict
) -> None:
    shop.create(0)
    number = reformed(shop, 0, replace(OWN, before=(("Montag", before),)))
    for text in ("Mittwoch", "Donnerstag"):
        shop.numbers.add_case(OFFICE, number, text, after, LEAD)
    assert shop.judged(number).verdict is verdict


def test_more_can_be_better(shop: Workshop) -> None:
    shop.create(0)
    number = reformed(shop, 0, replace(OWN, better=Better.MORE))
    for text in ("Mittwoch", "Donnerstag"):
        shop.numbers.add_case(OFFICE, number, text, 9, LEAD)
    assert shop.judged(number).verdict is Verdict.HELPED


def test_what_else_changed_stands_next_to_the_verdict(shop: Workshop) -> None:
    shop.finish(0, 20)
    first = reformed(shop, 30, replace(REOPENED, hint="Anderes Modell."))
    second = reformed(shop, 40, replace(REOPENED, change="Kürzere Übergaben."))
    drawn = shop.create(50, meant_for=Meant("Grafik"))
    shop.move(60, drawn, Column.RUNNING, ART)
    shop.move(70, drawn, Column.CHECKING, ART)
    shop.move(80, drawn, Column.DONE, LEAD)
    remarks = said(shop, first)
    assert any("Änderung 2: Kürzere Übergaben." in remark for remark in remarks)
    assert "Neu dabei ist die Rolle Grafik." in remarks
    assert any("Änderung 1" in remark for remark in said(shop, second))
    shop.numbers.hint(OFFICE, first, "Genauer hingesehen.", LEAD)
    shop.numbers.hint(OFFICE, first, "Genauer hingesehen.", LEAD)
    hints = [hint.text for hint in shop.judged(first).reform.hints]
    assert hints == ["Anderes Modell.", "Genauer hingesehen."]


def test_a_change_needs_something_to_measure_and_a_value_before_it(shop: Workshop) -> None:
    with refused(Reason.NOTHING_BEFORE):
        reformed(shop, 0)
    shop.create(1)
    with refused(Reason.NOTHING_BEFORE):
        reformed(shop, 2)
    with refused(Reason.NOTHING_BEFORE):
        reformed(shop, 2, replace(OWN, before=()))
    for lacking in (replace(OWN, own=""), replace(OWN, per=" "), replace(OWN, change="")):
        with refused(Reason.MISSING):
            reformed(shop, 2, lacking)
    assert shop.numbers.look(OFFICE).reforms == ()


def test_what_cannot_be_right_is_refused(shop: Workshop) -> None:
    done = shop.finish(0, 20)
    own, counted = reformed(shop, 30, OWN), reformed(shop, 30)
    with refused(Reason.CHANGE_KNOWN):
        reformed(shop, 31, replace(OWN, change="immer derselbe spielstand."))
    fresh = replace(OWN, change="Anders.")
    with refused(Reason.ENOUGH, "ab 2"):
        reformed(shop, 31, replace(fresh, enough=1))
    with refused(Reason.IN_FUTURE):
        reformed(shop, 31, replace(fresh, since=at(32)))
    with refused(Reason.CASE_KNOWN, "montag"):
        reformed(shop, 31, replace(fresh, before=(("Montag", 1), ("montag", 2))))
    for value in (-1, float("nan"), float("inf")):
        with refused(Reason.VALUE):
            shop.numbers.add_case(OFFICE, own, "Mittwoch", value, LEAD)
    with refused(Reason.COUNTS_ITSELF, "2"):
        shop.numbers.add_case(OFFICE, counted, "Mittwoch", 1, LEAD)
    with refused(Reason.NO_CASE):
        shop.numbers.leave_out(OFFICE, counted, done + 1, "Fremd.", LEAD)
    with refused(Reason.NO_CHANGE, "7"):
        shop.numbers.hint(OFFICE, 7, "Neu.", LEAD)


def test_who_builds_does_not_judge(shop: Workshop) -> None:
    shop.create(0)
    number = reformed(shop, 1, OWN)
    for actor in (GAME, Actor("p-frei", "Aufräumen")):
        with refused(Reason.ONLY_EXAMINER):
            shop.numbers.propose(OFFICE, replace(OWN, change="Neu."), actor)
        with refused(Reason.ONLY_EXAMINER):
            shop.numbers.add_case(OFFICE, number, "Mittwoch", 1, actor)
        with refused(Reason.ONLY_EXAMINER):
            shop.numbers.leave_out(OFFICE, number, 1, "Passt nicht.", actor)
        with refused(Reason.ONLY_EXAMINER):
            shop.numbers.hint(OFFICE, number, "Neu.", actor)


def test_an_older_card_does_not_take_the_place_of_one_left_out(shop: Workshop) -> None:
    done = [shop.finish(20 * turn, 20 * turn + 15) for turn in range(LAST_BEFORE + 2)]
    number = reformed(shop, 1000)
    assert [case.id for case in shop.judged(number).cases] == done[2:]
    shop.numbers.leave_out(OFFICE, number, done[-1], "Nur ein Test.", LEAD)
    found = shop.judged(number).before
    assert (found.everything.count, found.counted.count) == (LAST_BEFORE, LAST_BEFORE - 1)
    with refused(Reason.NO_CASE):
        shop.numbers.leave_out(OFFICE, number, done[0], "Zu alt.", LEAD)


def test_cards_without_that_value_are_named(shop: Workshop) -> None:
    shop.finish(0, 20, held=0)
    number = reformed(shop, 30, replace(REOPENED, measure=Measure.DURATION))
    shop.finish(40, 60, held=None)
    assert (shop.judged(number).after.everything.count, len(shop.judged(number).cases)) == (0, 2)
    assert any("fehlt" in remark for remark in said(shop, number))


def test_with_every_case_before_left_out_nothing_is_left_to_compare(shop: Workshop) -> None:
    shop.create(0)
    number = reformed(shop, 1, replace(OWN, before=(("Montag", 4),)))
    shop.numbers.leave_out(OFFICE, number, 1, "Falsch gezählt.", LEAD)
    assert shop.judged(number).before.counted.mean is None
    assert "Vorher zählt kein Fall mehr, also gibt es nichts zum Vergleichen." in said(shop, number)


@given(
    st.lists(st.integers(0, 50), min_size=1, max_size=8),
    st.lists(st.integers(0, 50), min_size=2, max_size=8),
)
def test_turned_around_a_change_never_helps_both_ways(
    before: Sequence[int], after: Sequence[int]
) -> None:
    def verdict(better: Better) -> Verdict:
        reform = Reform(1, "Neu.", LEAD, at(0), own="Versuche", per="Probe", enough=2)
        cases = [(value, True) for value in before] + [(value, False) for value in after]
        occasions = tuple(OwnCase(f"{n}", v, at(n), b) for n, (v, b) in enumerate(cases))
        return judged(replace(reform, better=better, occasions=occasions), ()).verdict

    verdicts = [verdict(better) for better in Better]
    assert Verdict.UNMEASURABLE not in verdicts
    assert verdicts != [Verdict.HELPED, Verdict.HELPED]
    if sum(before) * len(after) == sum(after) * len(before):
        assert verdicts == [Verdict.NOT_HELPED, Verdict.NOT_HELPED]


# --- Übernahme aus PRUEFUNG.md ------------------------------------------------------------------

ROWS = (
    Filed(1, "Erst fragen, dann bauen.", "doppelte Suchen", "3", "0", "wirkt"),
    Filed(2, "Kurze Übergaben.", "Tokens", "9000"),
    Filed(None, ""),
)


def test_the_file_is_taken_over_word_for_word_and_only_once(shop: Workshop) -> None:
    shop.create(0)
    assert shop.numbers.still_in_files(OFFICE, ROWS, ()) == 2
    shop.numbers.take_over(OFFICE, ROWS, ())
    known = shop.numbers.look(OFFICE).reforms
    assert [each.reform.filed for each in known] == [ROWS[1], ROWS[0]]
    assert [each.verdict for each in known] == [Verdict.UNMEASURABLE, Verdict.HELPED]
    assert {each.reform.since for each in known} == {None}
    before = shop.board.look(OFFICE).change
    shop.numbers.take_over(OFFICE, ROWS, ())
    assert shop.board.look(OFFICE).change == before, "ein zweites Mal ändert nichts"
    assert shop.numbers.still_in_files(OFFICE, ROWS, ()) == 0


def test_a_verdict_written_later_is_added_to_the_same_change(shop: Workshop) -> None:
    shop.create(0)
    shop.numbers.take_over(OFFICE, ROWS, ())
    later = (ROWS[0], replace(ROWS[1], after="8900", verdict="hat nicht geholfen"))
    assert shop.numbers.still_in_files(OFFICE, later, ()) == 1
    shop.numbers.take_over(OFFICE, later, ())
    assert len(shop.numbers.look(OFFICE).reforms) == 2
    assert shop.judged(2).verdict is Verdict.NOT_HELPED
    # Was in der Datei wieder fehlt, bleibt am Board.
    shop.numbers.take_over(OFFICE, (), ())
    assert len(shop.numbers.look(OFFICE).reforms) == 2


def test_a_filed_change_has_no_cases_to_touch(shop: Workshop) -> None:
    shop.create(0)
    shop.numbers.take_over(OFFICE, ROWS, ())
    with refused(Reason.COUNTS_ITSELF):
        shop.numbers.add_case(OFFICE, 1, "Mittwoch", 1, LEAD)
    with refused(Reason.NO_CASE):
        shop.numbers.leave_out(OFFICE, 1, 1, "Fremd.", LEAD)


@pytest.mark.parametrize(
    ("words", "verdict"),
    [
        ("wirkt", Verdict.HELPED),
        ("Geholfen, aber knapp", Verdict.HELPED),
        ("wirkt nicht", Verdict.NOT_HELPED),
        ("hat kaum geholfen", Verdict.NOT_HELPED),
        ("nicht messbar", Verdict.UNMEASURABLE),
        ("", Verdict.UNMEASURABLE),
        ("mal sehen", Verdict.UNMEASURABLE),
    ],
)
def test_a_verdict_is_read_and_never_guessed(words: str, verdict: Verdict) -> None:
    assert verdict_in(words) is verdict


# --- board.db -----------------------------------------------------------------------------------


def test_everything_survives_a_restart(tmp_path: Path, shop: Workshop) -> None:
    shop.finish(0, 20, held=3)
    own = reformed(shop, 30, replace(OWN, hint="Neu dabei: Grafik."))
    reformed(shop, 31)
    shop.numbers.leave_out(OFFICE, own, 1, "Falsch gezählt.", LEAD)
    shop.numbers.take_over(OFFICE, ROWS, ())
    again = Board(BoardFile(tmp_path), lambda: at(99))
    assert again.numbers.look(OFFICE) == shop.numbers.look(OFFICE)
    assert again.numbers.look("verein").reforms == ()


def test_an_old_file_gets_the_tables_once_and_loses_nothing(tmp_path: Path) -> None:
    """Bricht der Schritt in der Mitte ab, ist die Datei wie vorher, und der nächste Start holt ihn
    nach."""
    [old] = [number for number, step in enumerate(STEPS) if "CREATE TABLE figures" in step]
    broken_step = STEPS[old] + "CREATE TABLE figures (x);"
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        file.executescript("".join(STEPS[:old]) + f"PRAGMA user_version = {old};")
    with broken("figures"):
        BoardFile(tmp_path, (*STEPS[:old], broken_step)).changes()
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        tables = {name for (name,) in file.execute("SELECT name FROM sqlite_master")}
        assert file.execute("PRAGMA user_version").fetchone() == (old,)
    assert "card" in tables
    assert not tables & {"reform", "figures"}
    Workshop(tmp_path).create(0)
    shop = Workshop(tmp_path)
    shop.create(0)
    assert len(shop.board.look(OFFICE).contents.cards) == 2
    assert reformed(shop, 1, OWN) == 1


def test_two_at_once_get_different_numbers(tmp_path: Path, shop: Workshop) -> None:
    shop.create(0)
    together = threading.Barrier(4)

    def propose(name: str) -> None:
        board = Board(BoardFile(tmp_path, patience=30), lambda: at(5))
        together.wait()
        board.numbers.propose(OFFICE, replace(OWN, change=f"{name}."), LEAD)

    workers = [threading.Thread(target=propose, args=(f"Neu {n}",)) for n in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(30)
    found = shop.numbers.look(OFFICE).reforms
    assert sorted(each.reform.number for each in found) == [1, 2, 3, 4]
    assert len({each.reform.change for each in found}) == 4


def test_an_office_without_a_card_takes_over_its_numbers(shop: Workshop) -> None:
    """Jedes Büro arbeitet am Board, auch bevor dort eine Karte hängt."""
    shop.numbers.take_over(OFFICE, ROWS, ())
    assert len(shop.numbers.look(OFFICE).reforms) == 2


def test_who_had_an_unmeasured_card_and_what_they_did_before(shop: Workshop) -> None:
    first, second = shop.create(0), shop.create(1)
    shop.move(10, first, Column.RUNNING)
    shop.move(20, second, Column.RUNNING)
    shop.move(30, second, Column.CHECKING)
    shop.move(31, second, Column.DONE, LEAD)
    [card] = shop.numbers.unmeasured(OFFICE)
    assert (card.number, card.before) == (second, at(10))
    [stint] = card.held
    assert (stint.person, stint.since, stint.until) == (GAME.id, at(20), at(30))
    assert card.worked == card.held
    shop.move(40, first, Column.CHECKING)
    shop.move(41, first, Column.DONE, LEAD)
    [other] = [each for each in shop.numbers.unmeasured(OFFICE) if each.number == first]
    assert other.before is None
    assert other.held[0].until == at(40)
    assert sum((s.until - s.since for s in other.worked if s.until), timedelta()) == timedelta(
        minutes=20
    )
