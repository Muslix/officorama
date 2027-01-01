"""Fehlen einer Sitzung Tokens, bleibt ihre Summe unbekannt, auch wenn sie längst zu Ende ist."""

from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

import pytest

from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Column, Contents, Texts
from officorama.board.domain.rules import Draft
from officorama.board.domain.stints import Stint, WorkedCard
from officorama.board.domain.tally import tally
from officorama.buero.adapters.card_meter import CardMeter
from officorama.buero.adapters.claude_fit import ClaudeFit
from officorama.buero.adapters.project_spending import ProjectSpending
from officorama.buero.adapters.recorded_days import RecordedDays
from officorama.buero.adapters.wire import state_as_json
from officorama.buero.domain.offers import crews_of
from officorama.buero.domain.readings import Boards, Condition, Office
from officorama.buero.domain.state import OfficeState, Readings, State, assemble
from officorama.shared.language import sentence
from officorama.sitzungen.adapters.transcript_probe import TranscriptProbe
from officorama.sitzungen.adapters.transcript_spending import TranscriptSpending
from officorama.sitzungen.application.fitting import Fitting
from officorama.sitzungen.domain.fit import Doubt, Fit
from officorama.team.domain.team import Team
from officorama.verbrauch.adapters import ledger_file
from officorama.verbrauch.adapters.ledger_file import LedgerFile
from officorama.verbrauch.application.bookkeeping import Bookkeeper
from officorama.verbrauch.domain.booking import KEPT, LedgerError
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.looking_back import LookingBack
from tests.claude import BEGIN, FakeSession, line
from tests.unit.boards import FOR_GAME, LEAD
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.test_fit import NEW, USAGE, Pc
from tests.unit.test_people import GAME
from tests.unit.workshop import Workshop

BERLIN = ZoneInfo("Europe/Berlin")
CLUB = Office("verein", "Verein", "D:\\Projekte\\verein")
TEXT = {"type": "text", "text": "Fertig"}
WITHOUT_OUTPUT = {key: value for key, value in USAGE.items() if key != "output_tokens"}


def midnight(day: date) -> datetime:
    return datetime.combine(day, time(), BERLIN)


class Till(Pc):
    """Ein PC mit Kassenbuch und zwei Büros. `restart` vergisst, was nur im Speicher stand."""

    def __init__(self, home: Path) -> None:
        super().__init__(home)
        self.offices = (GAME, CLUB)
        self.own = home / "eigenes"
        self.boards: Boards = {}
        self.meter: CardMeter | None = None
        self.restart()

    def restart(self) -> None:
        self.open()
        self.ledger = LedgerFile(self.own)
        fitting = Fitting(TranscriptProbe(self.claude.projects, self._open))
        self.source = ClaudeFit(fitting, self.sessions.seen, self.claude.clock, self.ledger)
        self.spending = ProjectSpending(
            Bookkeeper(TranscriptSpending(self.claude.projects, self._open), self.ledger),
            offices=lambda: tuple(self.offices),
            people=lambda: self.people,
            known=self.staff.known,
            teams=dict,
            now=lambda: self.claude.now.astimezone(BERLIN),
            midnight=midnight,
            boards=lambda: self.boards,
            meter=self.meter,
            watched=self.staff.watched,
        )

    def state(self) -> State:
        self.look()
        readings = Readings(
            tuple(self.offices), self.people, spending=self.spending.read().value, fit=self.fit
        )
        return assemble(self.claude.now, readings, ())

    def office(self, name: str = "spiel") -> OfficeState:
        return next(each for each in self.state().offices if each.office.id == name)

    def sums(self, name: str = "spiel") -> tuple[int | None, int | None]:
        """Antworten heute und in sieben Tagen; `None`, wenn die Summe unbekannt ist."""
        spending = self.office(name).spending
        assert spending
        return (
            spending.today.total.answers if spending.today.total else None,
            spending.week.total.answers if spending.week.total else None,
        )

    def absent(self, since: datetime, *offices: Office) -> int | None:
        """Antworten, die „Während du weg warst“ nennt."""
        days = RecordedDays(
            None,  # pyright: ignore[reportArgumentType]
            lambda: None,
            self.ledger.sums,
            self.ledger.doubts,
            self.claude.clock,
            midnight,
            lambda _: None,
            self.staff.known,
        )
        spent = days.spent(offices or tuple(self.offices), since)
        return spent.answers if spent else None

    def ends(self, session: FakeSession) -> None:
        session.quits()
        assert self.check() == ()


@pytest.fixture
def pc(tmp_path: Path) -> Till:
    return Till(tmp_path)


def worked(pc: Till, name: str, office: Office = GAME) -> FakeSession:
    session = pc.claude.session(f"s-{name}", name, office.folder)
    session.register("busy", version=NEW)
    session.user("Bau ein Tor")
    session.answers(TEXT, usage=USAGE)
    return session


def test_the_sum_stays_unknown_after_the_session_ended_and_after_a_restart(pc: Till) -> None:
    game, _club = worked(pc, "Spiel"), worked(pc, "Verein", CLUB)
    assert (pc.check(), pc.sums(), pc.sums("verein")) == ((), (1, 1), (1, 1))
    assert pc.absent(BEGIN) == 2
    game.answers(TEXT, usage=WITHOUT_OUTPUT)
    assert [part.value for part in pc.check()] == ["tokens"]
    assert (pc.sums(), pc.sums("verein")) == ((None, None), (1, 1))
    pc.ends(game)
    [member] = pc.office().members
    assert member.person.condition is Condition.AWAY
    assert (member.person.context, member.consumption) == (None, None)
    for _ in range(2):
        assert (pc.sums(), pc.sums("verein")) == ((None, None), (1, 1))
        assert pc.office().spending.baselines == ()  # pyright: ignore[reportOptionalMemberAccess]
        assert (pc.absent(BEGIN), pc.absent(BEGIN, CLUB)) == (None, 1)
        pc.restart()
        assert pc.check() == ()


def test_the_page_gets_no_number_that_is_too_small(pc: Till) -> None:
    game = worked(pc, "Spiel")
    game.answers(TEXT, usage=WITHOUT_OUTPUT)
    pc.check()
    pc.ends(game)
    state = cast("dict[str, Any]", state_as_json(pc.state(), german))
    office = state["bueros"][0]
    spans = [office["verbrauch"][span]["personen"] for span in ("heute", "sieben_tage")]
    assert (office["verbrauch_heute"], spans) == (None, [None, None])
    assert office["personen"][0]["verbrauch_heute"] is None


def test_the_next_day_counts_again_but_the_week_does_not(pc: Till) -> None:
    game = worked(pc, "Spiel")
    game.answers(TEXT, usage=WITHOUT_OUTPUT)
    pc.check()
    pc.ends(game)
    pc.claude.now += timedelta(days=1)
    worked(pc, "Grafik")
    pc.check()
    assert pc.sums() == (1, None)
    assert pc.absent(midnight(pc.claude.now.date())) == 1
    pc.claude.now += timedelta(days=7)
    assert pc.sums() == (0, 0)


def test_the_doubt_goes_along_when_a_subfolder_becomes_an_office(pc: Till) -> None:
    inner = Office("teil", "Teil", f"{GAME.folder}\\teil")
    game = worked(pc, "Teil", inner)
    game.answers(TEXT, usage=WITHOUT_OUTPUT)
    pc.check()
    assert pc.sums() == (None, None)
    pc.ends(game)
    pc.offices = (GAME, CLUB, inner)
    assert pc.sums("teil") == (None, None)
    assert pc.absent(BEGIN, inner) is None


def test_rows_nobody_understands_are_missing_in_the_sum_too(pc: Till) -> None:
    game = worked(pc, "Spiel")
    for _ in range(5):
        game.write(line({"type": "assistant"}))
    assert [part.value for part in pc.check()] == ["protokolle"]
    pc.ends(game)
    assert pc.sums() == (None, None)


def test_a_card_costs_an_unknown_amount_when_tokens_are_missing(pc: Till) -> None:
    game, _art = worked(pc, "Spiel"), worked(pc, "Grafik")
    pc.check()
    people = {person.name: person.id for person in pc.people}
    cards = [
        WorkedCard(number, name, (Stint(people[name], BEGIN, None),))
        for number, name in ((1, "Spiel"), (2, "Grafik"))
    ]
    pc.boards = {"spiel": tally(Contents({}, {}), 1, worked=cards)}

    def costs() -> dict[str, bool]:
        spending = pc.office().spending
        assert spending
        return {card.title: spent is not None for _, card, spent in spending.cards}

    assert costs() == {"Spiel": True, "Grafik": True}
    game.answers(TEXT, usage=WITHOUT_OUTPUT)
    pc.check()
    pc.ends(game)
    assert costs() == {"Spiel": False, "Grafik": True}


@pytest.mark.parametrize("gone", [False, True], ids=["sie läuft noch", "sie ist gegangen"])
def test_a_card_finished_after_clear_while_the_office_was_closed(
    pc: Till, tmp_path: Path, gone: bool
) -> None:
    """Gespeichert ist nur ihre Sitzung von davor. Erst die erste Runde ordnet die neue zu, und ist
    sie gegangen, tut das niemand mehr. Der Anteil von davor allein wäre zu klein."""
    game, shop = worked(pc, "Spiel"), Workshop(tmp_path / "board")
    pc.look()
    [person] = pc.people
    her = Actor(person.id, "Spiel", "Spiel")
    shop.now = BEGIN - timedelta(minutes=5)
    number = shop.board.create("spiel", Draft(Texts("Tor"), Column.NEXT, meant_for=FOR_GAME), USER)
    shop.board.move("spiel", number, Column.RUNNING, her)
    # Jetzt ist das Büro zu.
    pc.claude.now = BEGIN + timedelta(minutes=1)
    game.clears("s-neu")
    game.answers(TEXT, usage=USAGE)
    shop.now = BEGIN + timedelta(minutes=5)
    shop.board.move("spiel", number, Column.CHECKING, her)
    shop.board.move("spiel", number, Column.DONE, LEAD)
    if gone:
        game.quits()
    pc.claude.now = BEGIN + timedelta(minutes=10)
    history = LookingBack(HistoryFile(tmp_path / "verlauf"))
    pc.meter = CardMeter(shop.numbers, history, pc.ledger.doubts, pc.claude.clock)
    pc.boards = Counting(shop.store).tallies()
    pc.restart()

    def measured() -> list[int | None]:
        today = pc.spending.read().value.offices["spiel"].today
        assert today.sessions.keys() == {"s-Spiel", "s-neu"}
        with shop.store.reading("spiel") as sheet:
            return [each.spent for each in sheet.figures().values()]

    # Die Quelle „Team“ war schneller und hat den gespeicherten Stand geladen.
    pc.staff.arrange(crews_of((GAME,), {"spiel": Team()}))
    assert (pc.staff.known().keys(), pc.staff.watched()) == ({"s-Spiel"}, frozenset())
    assert measured() == []
    pc.look()
    parts = pc.spending.read().value.offices["spiel"].today.sessions.values()
    both = sum(part.weighted for part in parts)
    assert measured() == [None if gone else both]


def test_until_somebody_looked_nothing_is_known(pc: Till) -> None:
    worked(pc, "Spiel")
    pc.fit = Fit(doubts=None)
    office = pc.office()
    assert (office.spending, office.members[0].consumption) == (None, None)


def test_a_doubt_that_could_not_be_written_is_made_up_for(
    pc: Till, monkeypatch: pytest.MonkeyPatch
) -> None:
    game = worked(pc, "Spiel")
    game.answers(TEXT, usage=WITHOUT_OUTPUT)

    def locked(*_: object) -> None:
        raise LedgerError(sentence("file.unwritable", file="verbrauch.db"))

    with monkeypatch.context() as broken:
        broken.setattr(pc.ledger, "doubt", locked)
        broken.setattr(pc.ledger, "doubts", locked)
        pc.check()
        pc.ends(game)
        assert pc.fit.doubts is None
    assert pc.ledger.doubts() == {}
    pc.check()
    assert pc.fit.doubts
    assert pc.ledger.doubts().keys() == pc.fit.doubts.keys() == {"s-Spiel"}


def test_a_known_doubt_holds_while_the_ledger_is_locked(
    pc: Till, monkeypatch: pytest.MonkeyPatch
) -> None:
    pc.check()
    game = worked(pc, "Spiel")
    game.answers(TEXT, usage=WITHOUT_OUTPUT)

    def locked(_: object) -> None:
        raise LedgerError(sentence("file.unwritable", file="verbrauch.db"))

    monkeypatch.setattr(pc.ledger, "doubt", locked)
    pc.check()
    pc.ends(game)
    assert pc.fit.doubts
    assert pc.sums() == (None, None)


def test_the_latest_doubt_counts_in_whatever_order_they_come(tmp_path: Path) -> None:
    ledger = LedgerFile(tmp_path)
    late, early = Doubt("spiel", NOON), Doubt("verein", NOON - timedelta(hours=1))
    for doubt in (late, early, late):
        ledger.doubt({"s-1": doubt})
    assert ledger.doubts() == {"s-1": late}
    ledger.forget(NOON - KEPT)
    assert ledger.doubts() == {"s-1": late}
    ledger.forget(NOON + timedelta(seconds=1))
    assert ledger.doubts() == {}


def test_who_checked_a_newer_version_reads_everything_again(
    pc: Till, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mit dem neuen `TESTED` kommt auch das neue Lesen. Eine neue Preisliste ändert nichts."""
    game = worked(pc, "Spiel")
    game.answers(TEXT, usage=WITHOUT_OUTPUT)
    pc.check()
    pc.ends(game)
    monkeypatch.setattr(ledger_file, "_VERSION", 7)
    pc.restart()
    pc.check()
    assert pc.sums() == (None, None)
    monkeypatch.setattr(ledger_file, "TESTED", NEW)
    monkeypatch.setattr(ledger_file, "_VERSION", 8)
    pc.restart()
    pc.check()
    assert pc.sums() == (2, 2)
