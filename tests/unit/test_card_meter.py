"""Was das laufende Büro an einer fertigen Karte misst und einmal für immer aufschreibt: Verlauf und
Kassenbuch vergessen es nach 30 Tagen. Das Erwartete steht in docs/spec.md, Abschnitt 7."""

from collections.abc import Collection, Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Contents
from officorama.board.domain.history import Entry, What
from officorama.board.domain.measuring import Figures, Measure
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.stints import Stint
from officorama.board.domain.tally import tally
from officorama.buero.adapters.card_meter import SETTLES, CardMeter, Ledger
from officorama.buero.domain.readings import Condition, Office
from officorama.buero.domain.spending import Consumption
from officorama.shared.language import sentence
from officorama.sitzungen.domain.beginning import Beginning
from officorama.sitzungen.domain.fit import Doubt
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.looking_back import LookingBack
from officorama.verlauf.domain.recording import Chapter, HistoryError, Present, Said, Stretch
from tests.unit.boards import GAME, LEAD
from tests.unit.workshop import OFFICE, Workshop, at

HARBOUR = Office(OFFICE, "Hafen", "D:\\Hafen")
WORKING, HOLD = str(Condition.WORKING), str(Condition.ON_HOLD)


class Watch:
    """Ein Büro, das lief: Verlauf, Kassenbuch und Board."""

    def __init__(self, folder: Path) -> None:
        self.shop = Workshop(folder)
        self.history = HistoryFile(folder)
        self.now = at(5000)
        self.doubts: dict[str, Doubt] = {}
        self.meter = CardMeter(
            self.shop.numbers, LookingBack(self.history), lambda: self.doubts, lambda: self.now
        )
        self.answers: list[tuple[str, float]] = []
        """Wer in welcher Minute eine Antwort bekam. Jede wiegt 100."""
        self.firsts: list[tuple[str, str, datetime]] = []
        self.beginnings: dict[str, Beginning] = {}
        self.reach = at(-1000)
        self.owners = {"s-1": GAME.id, "s-2": LEAD.id}
        self.strange: list[float] = []
        """In welchen Minuten eine Sitzung antwortete, die niemandem gehört."""
        self.unread: set[str] = set()

    def saw(self, *stretches: tuple[str, float, float], person: str = GAME.id) -> None:
        rows = tuple(Stretch(person, how, at(begin), at(end)) for how, begin, end in stretches)
        who = Present(person, HARBOUR.folder, person, WORKING)
        self.history.save(Chapter((who,), rows, ()), (), ())

    def said(self, minute: float, sender: str = GAME.id) -> None:
        said = Said(at(minute), HARBOUR.folder, sender, LEAD.id, "Fertig.")
        self.history.save(Chapter((), (), ()), (said,), ())

    def ledger(self) -> Ledger:
        def spent(stints: Collection[Stint]) -> Consumption:
            count = sum(
                stint.person == who and stint.since <= at(minute) < (stint.until or at(9999))
                for stint in stints
                for who, minute in self.answers
            )
            return Consumption(answers=count, weighted=100 * count)

        def missing(stints: Collection[Stint]) -> bool:
            return any(
                stint.since <= at(minute) < (stint.until or at(9999))
                for stint in stints
                for minute in self.strange
            )

        return Ledger(
            self.reach,
            spent,
            missing,
            lambda: self.firsts,
            self.beginnings.get,
            self.owners,
            self.unread,
        )

    def measure(self) -> Mapping[int, Figures]:
        self.meter.measure(HARBOUR, Counting(self.shop.store).tallies(), self.ledger())
        with self.shop.store.reading(OFFICE) as sheet:
            return sheet.figures()

    def finish(self, taken: float = 10, submitted: float = 40, done: float = 50) -> int:
        number = self.shop.create(taken - 5)
        self.shop.move(taken, number, Column.RUNNING)
        self.shop.move(submitted, number, Column.CHECKING)
        self.shop.move(done, number, Column.DONE, LEAD)
        return number


@pytest.fixture
def watch(tmp_path: Path) -> Watch:
    return Watch(tmp_path)


def test_a_card_is_measured_once_when_it_is_done(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 20), (HOLD, 20, 30), (WORKING, 30, 60))
    watch.answers = [(GAME.id, 12), (GAME.id, 35), (GAME.id, 45), (LEAD.id, 12)]
    for minute in (5, 15, 39, 45):
        watch.said(minute)
    watch.said(16, LEAD.id)
    watch.firsts = [(GAME.id, "s-1", at(9))]
    watch.beginnings = {"s-1": Beginning(base=1000, read=30_000, files=(), done=True)}
    expected = Figures(at(50), held=600, messages=2, spent=200, read=30_000)
    assert watch.measure() == {number: expected}
    # Später vergessen die Quellen es. Was am Board steht, bleibt.
    watch.answers = []
    watch.shop.create(60)
    assert watch.measure() == {number: expected}


def test_on_hold_while_the_office_was_closed_is_on_hold(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 15), (HOLD, 15, 20), (HOLD, 25, 30), (WORKING, 30, 60))
    assert watch.measure()[number].held == 15 * 60


@pytest.mark.parametrize("before", [WORKING, HOLD])
def test_nobody_knows_who_was_held_while_the_office_was_closed(watch: Watch, before: str) -> None:
    number = watch.finish(submitted=400, done=410)
    watch.saw((WORKING, 0, 12), (before, 12, 15), (WORKING, 395, 420))
    watch.answers = [(GAME.id, 12), (GAME.id, 200)]
    assert watch.measure()[number] == Figures(at(410), spent=200)
    [card] = watch.shop.numbers.look(OFFICE).cards
    assert (card.values[Measure.DURATION], card.values[Measure.RUNNING]) == (None, None)
    # War es erst nach dem Abgeben zu, saß niemand mehr daran.
    other = Watch(watch.shop.store._path.parent / "zwei")  # pyright: ignore[reportPrivateUsage]
    number = other.finish(submitted=20, done=410)
    other.saw((WORKING, 0, 30), (WORKING, 395, 420))
    assert other.measure()[number].held == 0


def test_nobody_knows_who_was_held_if_the_office_stayed_closed(watch: Watch) -> None:
    """Abgeben und Fertigwerden schreibt das Board auch, wenn das Büro zu ist."""
    number = watch.finish()
    watch.saw((WORKING, 0, 20))
    assert watch.measure()[number].held is None


def test_a_card_given_back_in_the_same_moment_was_held_for_no_time(watch: Watch) -> None:
    number = watch.shop.create(5)
    watch.shop.move(10, number, Column.RUNNING)
    watch.shop.move(10, number, Column.CHECKING)
    watch.shop.move(15, number, Column.NEXT, LEAD)
    watch.shop.move(20, number, Column.RUNNING)
    watch.shop.move(40, number, Column.CHECKING)
    watch.shop.move(50, number, Column.DONE, LEAD)
    watch.saw((HOLD, 0, 25), (WORKING, 25, 60))
    assert watch.measure()[number].held == 5 * 60


def test_only_the_time_somebody_had_the_card_counts_as_held(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 5), (HOLD, 5, 12), (WORKING, 12, 38), (HOLD, 38, 60))
    watch.saw((HOLD, 0, 60), person=LEAD.id)
    assert watch.measure()[number].held == 4 * 60


def test_before_the_office_watched_nobody_knows_who_was_held(watch: Watch) -> None:
    number = watch.finish()
    watch.answers = [(GAME.id, 30)]
    assert watch.measure()[number] == Figures(at(50), spent=100)
    other = Watch(watch.shop.store._path.parent / "zwei")  # pyright: ignore[reportPrivateUsage]
    number = other.finish()
    other.saw((WORKING, 20, 60))
    assert other.measure()[number].held is None


def test_messages_are_unknown_if_somebody_worked_unseen(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 15), (WORKING, 30, 36))
    watch.said(12)
    watch.answers = [(GAME.id, 12), (GAME.id, 20)]
    figures = watch.measure()[number]
    assert (figures.messages, figures.spent) == (None, 200)


def test_messages_are_known_if_nobody_worked_while_it_was_closed(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 15), (WORKING, 15.5, 16), (WORKING, 30, 36))
    watch.said(12)
    watch.answers = [(GAME.id, 12)]
    assert watch.measure()[number].messages == 1


def test_older_than_the_ledger_there_is_no_spending(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    watch.answers = [(GAME.id, 30)]
    watch.reach = at(11)
    figures = watch.measure()[number]
    assert (figures.spent, figures.messages, figures.held) == (None, None, 0)


def test_what_was_read_belongs_to_the_card_the_session_began_with(watch: Watch) -> None:
    first, second = watch.finish(10, 20, 25), watch.finish(30, 40, 45)
    watch.saw((WORKING, 0, 60))
    watch.firsts = [(GAME.id, "s-1", at(9)), (LEAD.id, "s-2", at(8)), (GAME.id, "s-3", at(99))]
    watch.beginnings = {"s-1": Beginning(base=1, read=7, files=(), done=True)}
    found = watch.measure()
    assert (found[first].read, found[second].read) == (7, None)


@pytest.mark.parametrize("beginning", [None, Beginning(base=1, read=7, files=(), done=False)])
def test_a_beginning_nobody_knows_is_missing(watch: Watch, beginning: Beginning | None) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    watch.firsts = [(GAME.id, "s-1", at(9))]
    watch.beginnings = {"s-1": beginning} if beginning else {}
    assert watch.measure()[number].read is None


def test_a_card_nobody_took_has_nothing_to_measure(watch: Watch) -> None:
    number = watch.shop.create(0)
    with watch.shop.store.changing(OFFICE) as sheet:
        card = sheet.contents().cards[number]
        sheet.save_cards([replace(card, column=Column.DONE)])
        sheet.add(Entry(number, at(9), LEAD, What.APPROVED))
    assert watch.measure() == {number: Figures(at(9))}


def test_a_card_open_again_is_measured_anew(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 45), (WORKING, 45.5, 200))
    watch.answers = [(GAME.id, 30), (GAME.id, 65)]
    assert watch.measure()[number].spent == 100
    watch.shop.move(60, number, Column.NEXT, LEAD)
    watch.shop.move(61, number, Column.RUNNING)
    watch.shop.move(70, number, Column.CHECKING)
    watch.shop.move(80, number, Column.DONE, LEAD)
    assert watch.measure()[number] == Figures(at(80), held=0, messages=0, spent=200)


def test_it_waits_until_the_last_answer_is_surely_there(watch: Watch) -> None:
    number = watch.finish()
    watch.answers = [(GAME.id, 30)]
    watch.now = at(50) + SETTLES - timedelta(seconds=1)
    assert watch.measure() == {}
    watch.answers.append((GAME.id, 39))
    watch.now = at(50) + SETTLES
    assert watch.measure()[number].spent == 200


def test_it_waits_until_the_people_are_loaded(watch: Watch) -> None:
    """Nach dem Start steht das Board manchmal schon da und die Personen noch nicht."""
    number = watch.finish()
    watch.answers = [(GAME.id, 30)]
    owners, watch.owners = watch.owners, {}
    assert watch.measure() == {}, "nicht messbar stünde für immer da"
    watch.owners = owners
    assert watch.measure()[number].spent == 100


def test_it_waits_for_the_log_of_everybody_who_had_the_card(watch: Watch) -> None:
    """Andere Karten und die Protokolle anderer hält das nicht auf."""
    mine = watch.finish()
    theirs = watch.shop.create(60)
    watch.shop.move(61, theirs, Column.RUNNING, LEAD)
    watch.shop.move(62, theirs, Column.CHECKING, LEAD)
    watch.shop.move(63, theirs, Column.DONE, USER)
    watch.answers = [(GAME.id, 30), (LEAD.id, 61)]
    watch.unread = {"s-1"}
    assert [(each, found.spent) for each, found in watch.measure().items()] == [(theirs, 100)]
    watch.unread = {"s-3"}
    assert mine not in watch.measure(), "niemand weiß, wem es gehört: vielleicht ihr"
    watch.unread = {"s-2"}
    assert watch.measure()[mine].spent == 100


def test_while_it_waits_it_does_not_read_the_board_again(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = watch.finish()
    watch.answers = [(GAME.id, 30)]
    watch.unread = {"s-1"}
    assert watch.measure() == {}
    with monkeypatch.context() as patched:
        patched.setattr(watch.shop.numbers, "unmeasured", None)
        assert watch.measure() == {}
        watch.unread = set()
        assert watch.measure()[number].spent == 100


def test_a_card_open_again_while_it_waits_counts_once_it_is_done_again(watch: Watch) -> None:
    number = watch.finish()
    watch.answers = [(GAME.id, 30), (GAME.id, 65)]
    watch.unread = {"s-1"}
    assert watch.measure() == {}
    watch.shop.move(60, number, Column.NEXT, LEAD)
    watch.unread = set()
    assert watch.measure() == {}
    watch.shop.move(61, number, Column.RUNNING)
    watch.shop.move(70, number, Column.CHECKING)
    watch.shop.move(80, number, Column.DONE, LEAD)
    assert watch.measure()[number] == Figures(at(80), spent=200)


def test_it_does_not_wait_for_what_the_ledger_has_forgotten(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    watch.owners, watch.unread = {}, {"s-1"}
    watch.reach = at(11)
    assert watch.measure()[number] == Figures(at(50), held=0)


def test_without_everybody_who_had_it_the_sum_would_be_too_small(watch: Watch) -> None:
    """Eine von beiden hat das Büro vergessen. Was die andere verbrauchte, ist nicht alles."""
    number = watch.finish()
    watch.shop.move(60, number, Column.NEXT, LEAD)
    watch.shop.move(61, number, Column.RUNNING, LEAD)
    watch.shop.move(70, number, Column.CHECKING, LEAD)
    watch.shop.move(80, number, Column.DONE, USER)
    watch.saw((WORKING, 0, 100))
    watch.answers = [(GAME.id, 30), (LEAD.id, 65)]
    watch.owners = {"s-2": LEAD.id}
    figures = watch.measure()[number]
    assert (figures.spent, figures.messages, figures.held) == (None, None, 0)


def test_the_user_needs_no_session_to_have_a_card(watch: Watch) -> None:
    number = watch.finish()
    watch.shop.move(60, number, Column.NEXT, LEAD)
    watch.shop.move(61, number, Column.RUNNING, USER)
    watch.shop.move(70, number, Column.CHECKING, USER)
    watch.shop.move(80, number, Column.DONE, USER)
    watch.answers = [(GAME.id, 30)]
    assert watch.measure()[number].spent == 100


@pytest.mark.parametrize(
    ("session", "office", "minute", "spent"),
    [
        ("s-1", OFFICE, 30, None),
        ("s-1", OFFICE, 5, 100),
        ("s-2", OFFICE, 30, 100),
        ("s-3", OFFICE, 30, None),
        ("s-3", "werft", 30, 100),
    ],
    ids=["ihr fehlten Tokens", "davor", "jemand anderem", "niemand weiß, wem", "anderes Büro"],
)
def test_if_tokens_were_missing_the_sum_is_unknown(
    watch: Watch, session: str, office: str, minute: float, spent: int | None
) -> None:
    """Die Nachrichten kennt der Verlauf trotzdem."""
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    watch.said(15)
    watch.answers = [(GAME.id, 30)]
    watch.doubts = {session: Doubt(office, at(minute))}
    figures = watch.measure()[number]
    assert (figures.spent, figures.messages) == (spent, 1)


@pytest.mark.parametrize(("minute", "spent"), [(25, None), (45, 100)], ids=["dabei", "danach"])
def test_if_nobody_knows_who_answered_meanwhile_the_sum_is_unknown(
    watch: Watch, minute: float, spent: int | None
) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    watch.said(15)
    watch.answers = [(GAME.id, 30)]
    watch.strange = [minute]
    figures = watch.measure()[number]
    assert (figures.spent, figures.messages) == (spent, 1), "das Büro war offen und sah jede"


def test_messages_are_unknown_if_perhaps_she_worked_unseen(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 15), (WORKING, 30, 60))
    watch.said(12)
    watch.answers = [(GAME.id, 12)]
    watch.strange = [20]
    assert watch.measure()[number].messages is None


def test_what_was_read_is_unknown_if_perhaps_another_session_began(watch: Watch) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    watch.firsts = [(GAME.id, "s-1", at(2))]
    watch.beginnings = {"s-1": Beginning(base=1, read=7, files=(), done=True)}
    watch.strange = [8]
    assert watch.measure()[number].read is None


def test_a_board_that_cannot_be_read_is_tried_again(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))
    boards = Counting(watch.shop.store).tallies()

    def broken(_: str) -> None:
        raise BoardError(sentence("cards.file_no_place", file="board.db"))

    with monkeypatch.context() as patched:
        patched.setattr(watch.shop.numbers, "unmeasured", broken)
        watch.meter.measure(HARBOUR, boards, watch.ledger())
    assert watch.measure()[number].held == 0


def test_a_history_that_cannot_be_read_waits_for_the_next_look(
    watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = watch.finish()
    watch.saw((WORKING, 0, 60))

    def broken(*_: object) -> None:
        raise HistoryError(sentence("file.starts_over", file="verlauf.db"))

    with monkeypatch.context() as patched:
        patched.setattr(HistoryFile, "stretches", broken)
        assert watch.measure() == {}
    assert watch.measure()[number].held == 0


def test_without_a_board_there_is_nothing_to_do(watch: Watch) -> None:
    watch.meter.measure(HARBOUR, {}, watch.ledger())
    empty = {OFFICE: tally(Contents({}, {}), 1)}
    watch.meter.measure(HARBOUR, empty, watch.ledger())
