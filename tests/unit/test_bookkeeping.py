"""Das Kassenbuch: Jede Antwort zählt genau einmal, was auch immer mit den Protokollen geschieht."""

import json
import sqlite3
from collections.abc import Callable, Mapping
from contextlib import closing
from datetime import date, datetime, time, timedelta
from functools import partial
from itertools import count
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, BinaryIO, cast
from zoneinfo import ZoneInfo

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Contents, Texts
from officorama.board.domain.meetings import Conclusion
from officorama.board.domain.rules import Draft
from officorama.board.domain.stints import Stint, WorkedCard
from officorama.board.domain.tally import tally
from officorama.buero.adapters.card_meter import CardMeter
from officorama.buero.adapters.counted_calls import CountedCalls
from officorama.buero.adapters.project_spending import ProjectSpending
from officorama.buero.adapters.round_meter import RoundMeter
from officorama.buero.adapters.wire import state_as_json
from officorama.buero.domain.readings import Boards, Office, Offices, People, Teams
from officorama.buero.domain.slimming import OfficeSlim, proposal, used
from officorama.buero.domain.spending import BASELINES_SHOWN, CARDS_SHOWN, Former
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.ports.sources import SourceError
from officorama.shared import places
from officorama.shared.language import sentence
from officorama.sitzungen.adapters import transcript_spending
from officorama.sitzungen.adapters.transcript_beginning import TranscriptBeginnings
from officorama.sitzungen.adapters.transcript_spending import SpendingFile, TranscriptSpending
from officorama.steuerung.domain.slim import TOOLS, Extra, Kind
from officorama.team.domain.team import Review, Team
from officorama.verbrauch.adapters import ledger_file
from officorama.verbrauch.adapters.ledger_file import NAME, LedgerFile
from officorama.verbrauch.application.bookkeeping import Bookkeeper
from officorama.verbrauch.domain.booking import KEPT, Booking, LedgerError
from officorama.verbrauch.domain.limit import Point, Window
from officorama.verbrauch.ports.ledger import Page
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.looking_back import LookingBack
from tests.claude import BEGIN, PROJECT, FakeClaude, FakeSession, line
from tests.unit.boards import FOR_GAME, GAME, LEAD
from tests.unit.history import USAGE
from tests.unit.language import german, said
from tests.unit.offices import person
from tests.unit.workshop import EXAMINER, Workshop

GOLDEN = Path(__file__).parents[1] / "golden" / "verbrauch.json"
BERLIN = ZoneInfo("Europe/Berlin")
OFFICE = Office("spiel", "Mein Spiel", PROJECT)
HOUR = 3600
DAY = 24 * HOUR
ONE = 2850
"""So viel wiegt eine Antwort mit `USAGE` von Opus 5.6."""
TEXT = {"type": "text", "text": "Hm"}


def midnight(day: date) -> datetime:
    return datetime.combine(day, time(), BERLIN)


class World:
    """Ein Büro mit seinem Kassenbuch. `restart` vergisst alles, was nur im Speicher stand."""

    def __init__(self, home: Path) -> None:
        (home / "claude").mkdir()
        self.claude = FakeClaude(home / "claude")
        self.own = home / "eigenes"
        self.offices: Offices = (OFFICE,)
        self.people: People = ()
        self.known: Mapping[str, Former] = {}
        self.looked = True
        self.teams: Teams = {}
        self.boards: Boards = {}
        self.meter: CardMeter | None = None
        self.rounds: RoundMeter | None = None
        self.opened: list[str] = []
        self.locked: set[str] = set()
        self.budget = 32 * 1024 * 1024
        self.restart()

    def restart(self) -> None:
        def open_file(path: Path) -> BinaryIO:
            self.opened.append(path.stem)
            if path.stem in self.locked:
                raise PermissionError
            return path.open("rb")

        transcripts = TranscriptSpending(self.claude.projects, open_file)
        self.source = ProjectSpending(
            Bookkeeper(transcripts, LedgerFile(self.own), self.budget),
            offices=lambda: self.offices,
            people=lambda: self.people,
            known=lambda: self.known,
            teams=lambda: self.teams,
            now=lambda: self.claude.now.astimezone(BERLIN),
            midnight=midnight,
            boards=lambda: self.boards,
            meter=self.meter,
            rounds=self.rounds,
            watched=lambda: [office.id for office in self.offices if self.looked],
        )

    def cards(self) -> list[tuple[int, str, bool, int]]:
        """Je Karte Nummer, Person, ob sie abgegeben ist, und Antworten."""
        shown = self.source.read().value.offices["spiel"].cards
        return [
            (each.number, each.person, each.ended is not None, each.consumption.answers)
            for each in shown
        ]

    def session(self, identifier: str) -> FakeSession:
        return self.claude.session(identifier, identifier)

    def at(self, second: float, action: Callable[[], object] = lambda: None) -> None:
        self.claude.now = BEGIN + timedelta(seconds=second)
        action()

    def answers(self, span: str = "today") -> dict[str, int]:
        """Antworten je Sitzung nach einer weiteren Lesung."""
        office = self.source.read().value.offices["spiel"]
        return {key: each.answers for key, each in getattr(office, span).sessions.items()}

    def everywhere(self) -> dict[str, dict[str, int]]:
        """Antworten von heute je offenem Büro und Sitzung nach einer weiteren Lesung."""
        return {
            office: {key: each.answers for key, each in spent.today.sessions.items()}
            for office, spent in self.source.read().value.offices.items()
        }

    def baselines(self) -> list[tuple[str, int]]:
        shown = self.source.read().value.offices["spiel"].baselines
        return [(each.session, each.tokens) for each in shown]

    def rows(self, table: str) -> int:
        with closing(sqlite3.connect(self.own / NAME)) as file:
            return len(file.execute(f"SELECT * FROM {table}").fetchall())  # noqa: S608


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def reviewed(at: datetime) -> Teams:
    return {"spiel": Team(review=Review(1, "", "", (), at))}


def copy_of(session: FakeSession, target: FakeSession, mark: bytes = b'{"forkedFrom":{},') -> None:
    target.write(session.path.read_bytes().replace(b"{", mark, 1))


def test_the_golden_day(world: World) -> None:
    """Zwei Tage mit allem, was beim Zählen schiefgehen kann, von Hand nachgerechnet.

    | Wer | Wann (Berlin) | Antwort | gewichtet |
    | --- | --- | --- | --- |
    | Spiel | gestern 23:30 | Opus, zwei Zeilen | 2.850 |
    | Spiel | heute 00:30, das ist in UTC noch gestern | Opus, wächst von Zeile zu Zeile | 2.850 |
    | Spiel | 10:00, nach einer Zusammenfassung | Sonnet: halb so teuer | 1.425, davon neu 675 |
    | Helfer von Spiel | 10:05 | ein unbekanntes Modell zählt wie Opus | 2.850 |
    | Neu, setzt Spiel fort | 11:00, davor alle Zeilen von Spiel noch einmal | Opus | 2.850 |

    Dazu eine Fehlermeldung (`<synthetic>`), die nichts gekostet hat, und eine Antwort von vor acht
    Tagen, die nur seit dem Rückblick zählt.
    """
    spiel = world.session("s-spiel")
    world.at(-8 * DAY, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(-10.5 * HOUR, lambda: spiel.answers(TEXT, TEXT, usage=USAGE))
    world.at(-9.5 * HOUR)
    for output in (1, 200, 20):
        message = {"id": "msg_waechst", "model": "claude-opus-5-6", "content": [TEXT]}
        spiel.write(
            line(
                spiel.row(
                    "assistant", message=message | {"usage": USAGE | {"output_tokens": output}}
                )
            )
        )
    world.at(-1, lambda: spiel.compacts(300_000))
    world.at(0, lambda: spiel.answers(TEXT, TEXT, model="claude-sonnet-5-6", usage=USAGE))
    world.at(60, lambda: spiel.api_error("Limit erreicht"))
    helper = spiel.helper("h-1")
    world.at(300, lambda: helper.answers(TEXT, model="claude-raetsel-9", usage=USAGE))
    neu = world.session("s-neu")
    world.at(HOUR)
    neu.write(spiel.path.read_bytes())
    neu.answers(TEXT, usage=USAGE)
    world.teams = reviewed(BEGIN - timedelta(days=9))
    world.known = {"s-spiel": Former("p-1", "Spiel", "Spiel")}
    world.people = (person("p-2", "spiel", name="Neu", sessions=("s-neu",)),)
    readings = Readings(world.offices, world.people, spending=world.source.read().value)
    [office] = json.loads(
        json.dumps(state_as_json(assemble(world.claude.now, readings, ()), german))
    )["bueros"]
    shown = {key: office[key] for key in ("verbrauch_heute", "verbrauch")}
    assert shown == json.loads(GOLDEN.read_text(encoding="utf-8"))


def test_nothing_counts_twice_after_a_restart(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, TEXT, usage=USAGE))
    assert world.answers() == {"s-1": 1}
    world.restart()
    assert world.answers() == {"s-1": 1}
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))
    world.restart()
    assert world.answers() == {"s-1": 2}


def test_an_answer_that_is_half_written_counts_once(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE | {"output_tokens": 1}))
    whole = spiel.path.read_bytes()
    spiel.path.write_bytes(whole + whole[:50])
    world.at(0, lambda: spiel.write(b""))
    today = world.source.read().value.offices["spiel"].today
    assert today.sessions["s-1"].weighted == ONE - 199 * 5
    world.restart()
    last = whole.replace(b'"output_tokens":1', b'"output_tokens":200')
    spiel.write(last[50:])
    today = world.source.read().value.offices["spiel"].today
    assert (today.sessions["s-1"].answers, today.sessions["s-1"].weighted) == (1, ONE)


@pytest.mark.parametrize("copy_first", [False, True])
def test_a_copied_answer_belongs_to_the_session_that_got_it(world: World, copy_first: bool) -> None:
    spiel, kopie = world.session("s-2"), world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(1, lambda: copy_of(spiel, kopie))
    world.at(2, lambda: kopie.answers(TEXT, usage=USAGE))
    if copy_first:
        world.locked = {"s-2"}
        assert world.answers() == {"s-1": 2}
        assert said(world.source.read().hint) == "ein Protokoll ist gerade nicht lesbar"
        world.locked = set()
    assert world.answers() == {"s-1": 1, "s-2": 1}
    assert world.source.read().hint is None


def test_a_transcript_that_moves_to_a_worktree_is_read_on(world: World) -> None:
    spiel = world.session("s-1")
    helper = spiel.helper("h-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(0, lambda: helper.answers(TEXT, usage=USAGE))
    assert world.answers() == {"s-1": 2}
    spiel.moves_to(PROJECT + "\\.claude\\worktrees\\tor")
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))
    world.opened.clear()
    assert world.answers() == {"s-1": 3}
    assert world.opened == ["s-1"]


def test_a_known_person_in_a_subfolder_counts_too(world: World) -> None:
    folder = PROJECT + "\\werkzeuge"
    guest = world.claude.session("s-9", "Werkzeug", folder)
    world.at(0, lambda: guest.answers(TEXT, usage=USAGE))
    world.at(0, lambda: guest.helper("h").answers(TEXT, usage=USAGE))
    assert world.answers() == {}  # So könnte auch ein ganz anderes Projekt heißen.
    world.people = (person("p", "spiel", sessions=("s-weg", "s-9"), folder=folder),)
    assert world.answers() == {"s-9": 2}


@pytest.mark.parametrize("closed", [False, True])
def test_a_subfolder_that_becomes_an_office_takes_its_sessions_along(
    world: World, closed: bool
) -> None:
    folder = PROJECT + "\\werkzeuge"
    world.at(0, lambda: world.session("s-1").answers(TEXT, usage=USAGE))
    guest = world.claude.session("s-9", "Werkzeug", folder)
    world.at(0, lambda: guest.answers(TEXT, usage=USAGE))
    world.people = (person("p", "spiel", sessions=("s-9",), folder=folder),)
    assert world.answers() == {"s-1": 1, "s-9": 1}

    tools = Office("werkzeug", "Werkzeuge", folder)
    world.offices = (tools,) if closed else (OFFICE, tools)
    world.people = (person("p", "werkzeug", sessions=("s-9",), folder=folder),)
    world.at(1, lambda: guest.answers(TEXT, usage=USAGE))
    # Schon die erste Lesung zählt sie nur noch dort, auch was vorher war.
    expected = {"spiel": {"s-1": 1}, "werkzeug": {"s-9": 2}}
    if closed:
        del expected["spiel"]
    for _ in range(2):
        assert world.everywhere() == expected


@pytest.mark.parametrize("restarts", [False, True], ids=["läuft durch", "mit Neustart"])
def test_a_subfolder_office_that_closes_and_opens_again_loses_nothing(
    world: World, restarts: bool
) -> None:
    folder = PROJECT + "\\werkzeuge"
    tools = Office("werkzeug", "Werkzeuge", folder)
    guest = world.claude.session("s-9", "Werkzeug", folder)
    helper = guest.helper("h")
    world.at(0, lambda: world.session("s-1").answers(TEXT, usage=USAGE))
    steps: list[Offices] = [(OFFICE,), (OFFICE, tools), (OFFICE,), (tools, OFFICE), (OFFICE,)]
    for step, offices in enumerate(steps, start=1):
        world.offices = offices
        home = "werkzeug" if tools in offices else "spiel"
        world.people = (person("p", home, sessions=("s-9",), folder=folder),)
        world.at(step, lambda: guest.answers(TEXT, usage=USAGE))
        world.at(step, lambda: helper.answers(TEXT, usage=USAGE))
        if restarts:
            world.restart()
        expected = {office.id: dict[str, int]() for office in offices}
        expected["spiel"]["s-1"] = 1
        expected[home]["s-9"] = 2 * step
        assert (step, world.everywhere()) == (step, expected)
    # Auch ohne neue Antwort zieht alles mit um.
    world.offices = (OFFICE, tools)
    world.people = (person("p", "werkzeug", sessions=("s-9",), folder=folder),)
    assert world.everywhere() == {"spiel": {"s-1": 1}, "werkzeug": {"s-9": 10}}
    # Und gleich nach dem Schließen, auch wenn im Stand noch niemand umgezogen ist.
    world.offices = (OFFICE,)
    assert world.everywhere() == {"spiel": {"s-1": 1, "s-9": 10}}


def test_who_left_before_the_subfolder_office_closed_counts_again_on_return(world: World) -> None:
    """Die Grenze aus ADR 0019: Dem Namen des Protokollordners sieht das obere Büro nichts an."""
    folder = PROJECT + "\\werkzeuge"
    tools = Office("werkzeug", "Werkzeuge", folder)
    guest = world.claude.session("s-9", "Werkzeug", folder)
    world.at(0, lambda: guest.answers(TEXT, usage=USAGE))
    world.offices = (OFFICE, tools)
    assert world.everywhere() == {"spiel": {}, "werkzeug": {"s-9": 1}}
    world.offices = (OFFICE,)
    assert world.everywhere() == {"spiel": {}}
    world.people = (person("p", "spiel", sessions=("s-9",), folder=folder),)
    assert world.everywhere() == {"spiel": {"s-9": 1}}


@pytest.mark.parametrize("worktree_first", [False, True])
def test_a_worktree_with_its_own_office_is_read_by_that_office_only(
    world: World, worktree_first: bool
) -> None:
    """Beide finden dieses Protokoll. Nähmen sie es sich in jeder Runde weg, läsen sie es ewig."""
    folder = PROJECT + "\\.claude\\worktrees\\tor"
    tor = Office("tor", "Tor", folder)
    guest = world.claude.session("s-9", "Tor", folder)
    world.at(0, lambda: guest.answers(TEXT, usage=USAGE))
    assert world.everywhere() == {"spiel": {"s-9": 1}}
    world.offices = (tor, OFFICE) if worktree_first else (OFFICE, tor)
    world.at(1, lambda: guest.answers(TEXT, usage=USAGE))
    assert world.everywhere() == {"spiel": {}, "tor": {"s-9": 2}}
    world.opened.clear()
    assert world.everywhere() == {"spiel": {}, "tor": {"s-9": 2}}
    assert world.opened == []
    world.offices = (OFFICE,)
    assert world.everywhere() == {"spiel": {"s-9": 2}}


INNER = {"werkzeug": PROJECT + "\\werkzeuge", "tor": PROJECT + "\\.claude\\worktrees\\tor"}


@given(st.lists(st.sampled_from([*INNER, "antwort", "neustart"]), max_size=12))
@settings(max_examples=60, deadline=None)
def test_every_answer_counts_once_however_offices_open_and_close(steps: list[str]) -> None:
    """Der Name eines Büros heißt: Es eröffnet oder schließt. Gelesen wird nach jedem Schritt."""
    with TemporaryDirectory() as home:
        world = World(Path(home))
        folders = {"spiel": PROJECT} | INNER
        sessions = {
            name: world.claude.session(f"s-{name}", name, folders[name]) for name in folders
        }
        world.people = tuple(
            person(name, "spiel", sessions=(f"s-{name}",), folder=folder)
            for name, folder in folders.items()
        )
        answers = 0
        for second, step in enumerate(["antwort", *steps]):
            if step == "antwort":
                answers += 1
                for session in sessions.values():
                    world.at(second, lambda each=session: each.answers(TEXT, usage=USAGE))
            elif step == "neustart":
                world.restart()
            elif any(office.id == step for office in world.offices):
                world.offices = tuple(office for office in world.offices if office.id != step)
            else:
                world.offices = (*world.offices, Office(step, step, folders[step]))
            expected = {office.id: dict[str, int]() for office in world.offices}
            for name in folders:
                expected[name if name in expected else "spiel"][f"s-{name}"] = answers
            assert world.everywhere() == expected


def test_two_folders_with_the_same_transcripts_do_not_take_them_from_each_other(
    world: World,
) -> None:
    """Claude Code legt „Mein Spiel“ und „Mein-Spiel“ in denselben Ordner."""
    twin = Office("zwilling", "Zwilling", PROJECT.replace(" ", "-"))
    world.at(0, lambda: world.session("s-1").answers(TEXT, usage=USAGE))
    world.offices = (OFFICE, twin)
    for _ in range(2):
        assert world.everywhere() == {"spiel": {"s-1": 1}, "zwilling": {}}
    assert world.opened.count("s-1") == 2  # Einmal, ob es eine Kopie ist, einmal zum Lesen.


def test_what_did_not_change_is_not_opened(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    world.opened.clear()
    assert world.answers() == {"s-1": 1}
    assert world.opened == []


def test_days_begin_at_midnight_in_germany_also_when_the_clock_changes(world: World) -> None:
    spiel = world.session("s-1")
    # In der Nacht zum 25.10.2026 wird um drei Uhr die Uhr eine Stunde zurückgestellt.
    for hour, minute in ((23, 59), (0, 0)):
        day = 24 if hour else 25
        world.claude.now = datetime(2026, 10, day, hour, minute, tzinfo=BERLIN)
        spiel.answers(TEXT, usage=USAGE)
    world.claude.now = datetime(2026, 10, 25, 23, 59, tzinfo=BERLIN)
    assert (world.answers(), world.answers("week")) == ({"s-1": 1}, {"s-1": 2})
    week = world.source.read().value.offices["spiel"].week
    assert week.since == datetime(2026, 10, 19, tzinfo=BERLIN)
    world.claude.now = datetime(2026, 10, 31, 12, tzinfo=BERLIN)
    assert (world.answers(), world.answers("week")) == ({}, {"s-1": 1})


def test_an_earlier_review_reads_further_back(world: World) -> None:
    spiel = world.session("s-1")
    world.at(-20 * DAY, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    assert world.answers("week") == {"s-1": 1}
    world.teams = reviewed(BEGIN - timedelta(days=21))
    assert world.answers("review") == {"s-1": 2}
    assert world.answers("week") == {"s-1": 1}
    # Ein neuer Rückblick braucht weniger, was gebucht ist, bleibt gebucht.
    world.teams = reviewed(BEGIN - timedelta(hours=1))
    assert world.answers("review") == {"s-1": 1}
    world.teams = reviewed(BEGIN - timedelta(days=100))
    review = world.source.read().value.offices["spiel"].review
    assert review
    assert review.since == midnight(BEGIN.date() - KEPT + timedelta(days=1))
    assert review.sessions["s-1"].answers == 2


def test_after_thirty_days_it_is_forgotten(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    world.at(40 * DAY)
    world.answers()
    assert (world.rows("answer"), world.rows("transcript")) == (0, 0)


def test_a_long_history_is_read_in_pieces(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(transcript_spending, "LARGEST_BITE", 2000)
    monkeypatch.setattr(places, "LARGEST_BITE", 2000)
    world.budget = 4000
    world.restart()
    for name in ("s-1", "s-2"):
        session = world.session(name)
        for second in range(20):
            world.at(second, lambda each=session: each.answers(TEXT, usage=USAGE))
    seen = [sum(world.answers().values())]
    reading = world.source.read()
    assert said(reading.hint) == "liest ältere Protokolle noch ein, die Zahlen steigen noch"
    assert world.source.interval == 3
    while world.source.interval == 3:
        seen.append(sum(world.answers().values()))
    assert seen == sorted(seen)
    assert seen[0] < 40
    assert world.answers() == {"s-1": 20, "s-2": 20}
    assert (world.source.interval, world.source.read().hint) == (10, None)


def test_the_beginning_of_a_big_transcript_is_skipped(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transcript_spending, "CLOSE_ENOUGH", 1000)
    spiel = world.session("s-1")
    for hour in range(-300, 1):
        world.at(hour * HOUR, lambda: spiel.answers(TEXT, usage=USAGE))
    size = spiel.path.stat().st_size
    without_time = b'{"timestamp":"gestern um drei"}\n' + b"{}\n" * 100
    spiel.write(without_time * (size // len(without_time)))
    # Ab dem 22.12. um 0 Uhr, das sind 154 Stunden und die Antwort von eben.
    assert world.answers("week") == {"s-1": 155}
    with spiel.path.open("rb") as file:
        since = midnight(BEGIN.date() - timedelta(days=6))
        entrance = transcript_spending._entrance(file, 2 * size, since)  # pyright: ignore[reportPrivateUsage]
    # 146 der 301 Zeilen sind älter.
    assert 0.45 < entrance.offset / size < 146 / 301


def test_the_new_reading_after_a_compaction_is_known_after_a_restart(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.compacts(300_000))
    assert world.answers() == {}
    world.restart()
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(2, lambda: spiel.answers(TEXT, usage=USAGE))
    today = world.source.read().value.offices["spiel"].today
    assert (today.sessions["s-1"].weighted, today.sessions["s-1"].reread) == (2 * ONE, 1350)


def test_the_baseline_is_the_context_of_the_first_answer(world: World) -> None:
    old, spiel, late = (world.session(name) for name in ("s-alt", "s-1", "s-2"))
    world.at(-9 * DAY, lambda: old.answers(TEXT, usage=USAGE))
    world.at(0, lambda: spiel.user("Bau ein Tor"))
    assert world.baselines() == []  # Noch keine Antwort.
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE | {"cache_read_input_tokens": 40_000}))
    world.at(2, lambda: spiel.helper("h-1").answers(TEXT, usage=USAGE))
    world.restart()
    assert world.baselines() == [("s-1", 41_100)]
    world.at(3, lambda: spiel.answers(TEXT, usage=USAGE | {"cache_read_input_tokens": 90_000}))
    world.at(4, lambda: late.answers(TEXT, usage=USAGE))
    # Eine Abzweigung beginnt mit dem Gespräch der anderen. Das sagt nichts über ihre Grundlast.
    world.at(5, lambda: copy_of(spiel, world.session("s-3")))
    assert world.baselines() == [("s-2", 11_100), ("s-1", 41_100)]
    assert world.rows("first") == 2
    world.at(40 * DAY)
    world.answers()
    assert world.rows("first") == 0


def test_only_the_newest_sessions_show_their_baseline(world: World) -> None:
    for number in range(BASELINES_SHOWN + 3):
        session = world.session(f"s-{number}")
        world.at(number, lambda each=session: each.answers(TEXT, usage=USAGE))
    state = assemble(
        world.claude.now, Readings(world.offices, spending=world.source.read().value), ()
    )
    shown = [
        each["sitzung"]
        for each in cast("Any", state_as_json(state, german))["bueros"][0]["verbrauch"]["grundlast"]
    ]
    assert shown == [f"s-{number}" for number in range(BASELINES_SHOWN + 2, 2, -1)]


def test_every_call_of_a_tool_counts_once(world: World) -> None:
    ledger = LedgerFile(world.own)
    assert ledger.used("spiel") is None
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.starts("a", "Read", file_path="tor.gd"))
    world.at(1, lambda: spiel.starts("b", "Skill", skill="kartenstil"))
    world.at(2, lambda: spiel.calls("c", "Skill", skill="kartenstil"))
    world.at(3, lambda: spiel.helper("h-1").starts("d", "mcp__blender__bild"))
    world.at(4, lambda: spiel.starts("e", "Agent", subagent_type="Explore", prompt="Such"))
    world.at(5, lambda: copy_of(spiel, world.session("s-2")))
    for _ in range(2):
        world.answers()
        world.restart()
    counted = ledger.used("spiel")
    assert counted is not None
    assert counted.sessions == {
        "s-1": {
            ("Read", ""): 1,
            ("Skill", "kartenstil"): 2,
            ("mcp__blender__bild", ""): 1,
            ("Agent", "Explore"): 1,
        }
    }
    assert counted.since == midnight(BEGIN.date() - timedelta(days=6))
    world.at(40 * DAY)
    world.answers()
    assert world.rows("use") == 0


def test_the_transcripts_lead_to_a_proposal(world: World) -> None:
    """Blender braucht nur die Grafik, den Baukasten zwei. Die Notizen braucht niemand."""
    grafik, spiel = world.session("s-1"), world.session("s-2")
    world.at(0, lambda: grafik.starts("a", "mcp__blender__bild"))
    world.at(1, lambda: grafik.starts("b", "Skill", skill="baukasten:plan"))
    world.at(2, lambda: spiel.starts("c", "Skill", skill="baukasten:plan"))
    world.at(3, lambda: spiel.helper("h-1").starts("d", "WebFetch", url="https://example.org"))
    world.answers()
    counted = CountedCalls(LedgerFile(world.own).used, dict).calls("spiel")
    assert counted is not None
    blender, notes = (Extra(Kind.SERVER, name) for name in ("blender", "notizen"))
    kit = Extra(Kind.PLUGIN, "baukasten@laden")
    there = {blender, notes, kit, *TOOLS}
    usage = used(there, counted.sessions, {"s-1": "Grafik", "s-2": "Spiel"})
    assert proposal(usage, ["Grafik", "Spiel"]) == OfficeSlim(
        True, frozenset({kit, Extra(Kind.TOOL, "internet")}), {"Grafik": frozenset({blender})}
    )


def test_the_calls_go_along_when_the_session_belongs_to_another_office(world: World) -> None:
    folder = PROJECT + "\\werkzeuge"
    guest = world.claude.session("s-9", "Werkzeug", folder)
    world.at(0, lambda: guest.starts("a", "Monitor"))
    world.people = (person("p", "spiel", sessions=("s-9",), folder=folder),)
    world.answers()
    world.offices = (OFFICE, Office("werkzeuge", "Werkzeuge", folder))
    world.people = ()
    world.answers()
    counts = {}
    for office in ("spiel", "werkzeuge"):
        counted = LedgerFile(world.own).used(office)
        counts[office] = counted and dict(counted.sessions)
    assert counts == {"spiel": {}, "werkzeuge": {"s-9": {("Monitor", ""): 1}}}


def test_the_model_that_answered_last_comes_first(world: World) -> None:
    spiel = world.session("s-1")
    models = ("claude-sonnet-5-5", "claude-opus-5-6", "claude-sonnet-5-6", "claude-opus-5-6", "")
    for second, model in enumerate(models):
        world.at(second, partial(spiel.answers, TEXT, model=model, usage=USAGE))
    spending = world.source.read().value.offices["spiel"]
    assert spending.models == ("claude-opus-5-6", "claude-sonnet-5-6", "claude-sonnet-5-5")


def test_two_who_open_a_new_ledger_at_once_empty_it_only_once(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verbrauch und Limit teilen sich die Datei und beginnen im selben Augenblick."""
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    version, asked = ledger_file._version, count()  # pyright: ignore[reportPrivateUsage]

    def version_then(file: sqlite3.Connection) -> int:
        """Der zweite fragt zum ersten Mal, bevor der erste fertig ist."""
        return version(file) if next(asked) else 0

    monkeypatch.setattr(ledger_file, "_version", version_then)
    assert LedgerFile(world.own).sums("spiel", BEGIN).sessions["s-1"].answers == 1


def test_a_shorter_file_starts_anew_and_counts_nothing_twice(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))
    world.at(2, lambda: spiel.answers(TEXT, usage=USAGE))
    whole = spiel.path.read_bytes()
    assert world.answers() == {"s-1": 3}
    spiel.path.write_bytes(whole.splitlines(keepends=True)[2])
    world.at(3, lambda: spiel.answers(TEXT, usage=USAGE))
    assert world.answers() == {"s-1": 4}


def test_a_file_that_vanishes_while_we_read_is_no_failure(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))

    class Vanishing(TranscriptSpending):
        def files(self, project: str, sessions: Mapping[str, str]) -> list[SpendingFile]:
            found = super().files(project, sessions)
            spiel.path.unlink(missing_ok=True)
            return found

    transcripts = Vanishing(world.claude.projects, lambda path: path.open("rb"))
    source = ProjectSpending(
        Bookkeeper(transcripts, LedgerFile(world.own)),
        lambda: world.offices,
        lambda: (),
        dict,
        dict,
        lambda: BEGIN,
        midnight,
    )
    assert source.read().hint is None


def test_what_the_present_sessions_read_before_they_worked(tmp_path: Path) -> None:
    """Es zählt die jetzige Sitzung einer Person, und nur, wer in einem Büro sitzt."""
    world, project = World(tmp_path), tmp_path / "spiel"
    (project / "docs").mkdir(parents=True)
    (project / "docs" / "STATUS.md").write_text("x" * 12_000, encoding="utf-8")
    office = Office("spiel", "Mein Spiel", str(project))
    sessions = {name: world.session(name) for name in ("alt", "neu", "fern", "stumm")}
    for name, session in sessions.items():
        if name != "stumm":
            read = {"type": "tool_use", "id": "a", "name": "Read"}
            session.answers(read | {"input": {"file_path": "docs/STATUS.md"}}, usage=USAGE)
    people = (
        person("p1", folder=str(project), sessions=("alt", "neu")),
        person("p2", folder="E:\\Woanders", sessions=("fern",)),
        person("p3", folder=str(project), sessions=("stumm",)),
        person("p4", sessions=("fern",)),
    )
    files = TranscriptBeginnings(world.claude.projects, lambda path: path.open("rb"))
    source = ProjectSpending(
        Bookkeeper(
            TranscriptSpending(world.claude.projects, lambda path: path.open("rb")),
            LedgerFile(world.own),
        ),
        lambda: (office,),
        lambda: people,
        lambda: {"neu": Former("p1", "Kran", "Spiel")},
        dict,
        lambda: world.claude.now.astimezone(BERLIN),
        midnight,
        files.of,
    )
    assert source.grown() == {}
    spending = source.read().value
    assert [start.session for start in spending.offices["spiel"].starts] == ["neu"]
    # Ohne gelesenes Ergebnis steht noch keine Datei fest.
    assert source.grown() == {}
    sessions["neu"].ends("a", "x" * 12_000)
    sessions["neu"].answers(
        {"type": "text", "text": "Gelesen."}, usage=USAGE | {"input_tokens": 9000}
    )
    source.read()
    [file] = source.grown()["spiel"]
    assert (file.name, file.size) == ("docs/STATUS.md", 12_000)


def test_when_nothing_was_written_the_next_reading_makes_up_for_it(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Bricht es zwischen Buchen und Lesezeichen ab, gilt keines von beiden."""
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))
    enter = ledger_file._enter  # pyright: ignore[reportPrivateUsage]

    def enter_and_break(
        file: sqlite3.Connection, office: str, page: Page, booking: Booking
    ) -> None:
        enter(file, office, page, booking)
        file.execute("ABGEBROCHEN")

    monkeypatch.setattr(ledger_file, "_enter", enter_and_break)
    with pytest.raises(SourceError, match=r"verbrauch.db lässt sich nicht schreiben"):
        world.source.read()
    assert world.rows("answer") == 1
    monkeypatch.setattr(ledger_file, "_enter", enter)
    assert world.answers() == {"s-1": 2}


def test_a_damaged_ledger_is_set_aside_and_filled_again(world: World) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    (world.own / NAME).write_bytes(b"kaputt" * 1000)
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))
    with pytest.raises(SourceError):
        world.source.read()
    assert (world.own / "verbrauch.defekt.db").is_file()
    assert world.answers() == {"s-1": 2}


@pytest.mark.parametrize("more", [False, True], ids=["nur ein neuer Tag", "neue Antwort"])
def test_when_somebody_else_begins_a_new_ledger_everything_is_read_again(
    world: World, more: bool
) -> None:
    """Die Quelle „Limit“ benutzt dieselbe Datei und legt sie auch beiseite."""
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    assert world.answers("week") == {"s-1": 1}
    (world.own / NAME).unlink()
    LedgerFile(world.own).add(Window.WEEK, Point(BEGIN, 50, BEGIN + timedelta(days=1)))
    world.at(DAY, (lambda: spiel.answers(TEXT, usage=USAGE)) if more else lambda: None)
    with pytest.raises(SourceError, match=r"^verbrauch\.db fängt neu an$"):
        world.source.read()
    assert world.answers("week") == {"s-1": 2 if more else 1}


def test_a_damaged_ledger_that_is_in_use_is_set_aside_later(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Windows benennt keine Datei um, die gerade jemand offen hat."""
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    (world.own / NAME).write_bytes(b"kaputt" * 1000)
    world.at(1, lambda: spiel.answers(TEXT, usage=USAGE))

    def in_use(*_: object) -> None:
        raise PermissionError

    with monkeypatch.context() as patch:
        patch.setattr("officorama.shared.database.os.replace", in_use)
        with pytest.raises(SourceError, match="lässt sich nicht schreiben"):
            world.source.read()
    with pytest.raises(SourceError):
        world.source.read()
    assert (world.own / "verbrauch.defekt.db").is_file()
    assert world.answers() == {"s-1": 2}


def test_a_new_price_list_counts_everything_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    spiel = world.session("s-1")
    world.at(0, lambda: spiel.answers(TEXT, usage=USAGE))
    world.answers()
    with closing(sqlite3.connect(world.own / NAME)) as file, file:
        file.execute("UPDATE answer SET weighted = 1")
        file.execute("INSERT INTO level VALUES ('woche', 1, 2, 3)")
    monkeypatch.setattr(ledger_file, "_VERSION", 7)
    world.restart()
    today = world.source.read().value.offices["spiel"].today
    assert today.sessions["s-1"].weighted == ONE
    assert world.rows("level") == 1


def board(*cards: tuple[int, tuple[Stint, ...]]) -> Boards:
    worked = [WorkedCard(number, f"Karte {number}", stints) for number, stints in cards]
    return {"spiel": tally(Contents({}, {}), 1, worked=worked)}


def stint(person: str, since: float, until: float | None = None) -> Stint:
    def at(second: float) -> datetime:
        return BEGIN + timedelta(seconds=second)

    return Stint(person, at(since), None if until is None else at(until))


def test_a_card_costs_what_its_people_used_while_they_had_it(world: World) -> None:
    """Auch über ein Leeren hinweg, denn die neue Sitzung gehört derselben Person."""
    world.known = {
        "alt": Former("p1", "Kran", "Spiel"),
        "neu": Former("p1", "Kran", "Spiel"),
        "anders": Former("p2", "Möwe", "Grafik"),
    }
    old, new, other = (world.session(each) for each in ("alt", "neu", "anders"))
    for second, session in ((5, old), (12, old), (14, other), (20, old), (25, new), (35, new)):
        world.at(second, partial(session.answers, TEXT, usage=USAGE))
    # Die Antwort bei 20 fällt schon hinter das Abgeben.
    world.boards = board((1, (stint("p1", 10, 20),)), (2, (stint("p1", 22),)))
    assert world.cards() == [(2, "p1", False, 2), (1, "p1", True, 1)]
    world.at(40, lambda: new.answers(TEXT, usage=USAGE))
    assert world.cards()[0] == (2, "p1", False, 3)
    # Eine zweite Runde zählt dazu, auch wenn sie jemand anderes macht.
    world.boards = board((1, (stint("p1", 10, 20), stint("p2", 13, 15))))
    assert world.cards() == [(1, "p2", True, 2)]


def test_only_what_a_card_cost_this_week_counts(world: World) -> None:
    world.known = {"s-1": Former("p1", "Kran", "Spiel")}
    session, day = world.session("s-1"), 86_400
    for second in (0, 8 * day):
        world.at(second, lambda: session.answers(TEXT, usage=USAGE))
    world.boards = board((1, (stint("p1", -5),)), (2, (stint("p1", -9, -7),)))
    assert world.cards() == [(1, "p1", False, 1)]


def test_only_the_newest_cards_are_shown(world: World) -> None:
    world.boards = board(*((number, (stint("p1", number, number + 1),)) for number in range(20)))
    assert [number for number, *_ in world.cards()] == list(range(19, 19 - CARDS_SHOWN, -1))
    readings = Readings((OFFICE,), spending=world.source.read().value)
    state = assemble(world.claude.now, readings, ())
    [first, *_] = cast("Any", state_as_json(state, german))["bueros"][0]["verbrauch"]["karten"]
    assert (first["nummer"], first["titel"], first["name"]) == (19, "Karte 19", None)


def test_if_the_ledger_starts_anew_the_cards_wait(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.boards = board((1, (stint("p1", 0),)))
    world.cards()

    def fails(*_: object) -> None:
        raise LedgerError(sentence("file.starts_over", file=NAME))

    monkeypatch.setattr(LedgerFile, "between", fails)
    world.boards = board((1, (stint("p1", 1),)))
    with pytest.raises(SourceError):
        world.source.read()
    monkeypatch.undo()
    assert world.cards() == [(1, "p1", False, 0)]


class Finished:
    """Eine fertige Karte, an der eine Person zwei Antworten bekam, vom Protokoll bis ins Board."""

    people: Mapping[str, Former] = {
        "s-1": Former(GAME.id, "Kran", "Spiel"),
        "s-2": Former(LEAD.id, "Leitung", "Leitung"),
    }

    def __init__(self, home: Path) -> None:
        self.home, self.world, self.shop = home, World(home), Workshop(home / "board")
        world, shop = self.world, self.shop
        world.known = self.people
        self.mine, self.other = world.session("s-1"), world.session("s-2")
        for second, session in (
            (0, self.mine),
            (100, self.mine),
            (110, self.other),
            (400, self.mine),
        ):
            world.at(second, partial(session.answers, TEXT, usage=USAGE))
        shop.now = BEGIN - timedelta(minutes=10)
        draft = Draft(Texts("Kran"), Column.NEXT, meant_for=FOR_GAME)
        number = shop.board.create("spiel", draft, USER)
        for minute, step in ((-5, Column.RUNNING), (5, Column.CHECKING), (15, Column.DONE)):
            shop.now = BEGIN + timedelta(minutes=minute)
            shop.board.move("spiel", number, step, LEAD if step is Column.DONE else GAME)
        world.at(1500)
        self.restart()

    def restart(self) -> None:
        self.world.meter = CardMeter(
            self.shop.board.numbers,
            LookingBack(HistoryFile(self.home / "verlauf")),
            LedgerFile(self.world.own).doubts,
            lambda: self.world.claude.now,
        )
        self.world.restart()
        self.world.boards = Counting(self.shop.store).tallies()

    def read(self) -> list[int | None]:
        """Der Verbrauch, der nach einer weiteren Lesung am Board steht; leer, solange keiner
        festgehalten ist."""
        self.world.source.read()
        with self.shop.store.reading("spiel") as sheet:
            return [each.spent for each in sheet.figures().values()]


@pytest.fixture
def finished(tmp_path: Path) -> Finished:
    return Finished(tmp_path)


def test_a_finished_card_keeps_what_it_took_once_every_log_is_read(finished: Finished) -> None:
    """Solange noch Protokolle fehlen, wäre die Zahl zu klein, und sie gälte für immer."""
    finished.world.budget = 1
    finished.restart()
    assert finished.read() == []
    assert finished.world.source.read().hint, "es fehlen noch welche"
    finished.world.budget = 32 * 1024 * 1024
    finished.restart()
    assert finished.read() == [2 * ONE]


def test_right_after_a_start_a_card_waits_for_the_people(finished: Finished) -> None:
    finished.world.known = {}
    assert finished.read() == []
    finished.world.known = finished.people
    assert finished.read() == [2 * ONE]


def test_who_was_there_last_time_is_not_enough_to_measure(finished: Finished) -> None:
    """Der gespeicherte Stand kennt die Sitzung nicht, mit der sie nach einem `/clear`
    weitermachte. Erst die erste Runde ordnet sie zu."""
    world = finished.world
    later = world.session("s-3")
    world.at(200, lambda: later.answers(TEXT, usage=USAGE))
    world.at(1500)
    world.looked = False
    assert finished.read() == []
    world.looked, world.known = True, {**finished.people, "s-3": finished.people["s-1"]}
    assert finished.read() == [3 * ONE]


@pytest.mark.parametrize(
    ("second", "spent"), [(200, None), (600, 2 * ONE)], ids=["während der Karte", "danach"]
)
def test_a_session_nobody_knows_makes_the_sum_unknown(
    finished: Finished, second: int, spent: int | None
) -> None:
    """Ihre Person machte `/clear` und ging, während das Büro zu war."""
    stranger = finished.world.session("s-3")
    finished.world.at(second, lambda: stranger.answers(TEXT, usage=USAGE))
    finished.world.at(1500)
    assert finished.read() == [spent]


def test_a_locked_log_of_nobody_holds_up_only_its_own_office(finished: Finished) -> None:
    """Vielleicht gehört es der, die an der Karte saß. In einem anderen Büro nicht."""
    world = finished.world
    yard = Office("werft", "Werft", "D:\\Projekte\\werft")
    world.offices = (OFFICE, yard)
    far = world.claude.session("s-8", "Fern", yard.folder)
    near = world.session("s-9")
    for session in (far, near):
        world.at(600, partial(session.answers, TEXT, usage=USAGE))
    world.at(1500)
    world.locked = {"s-8", "s-9"}
    assert finished.read() == []
    world.locked = {"s-8"}
    assert finished.read() == [2 * ONE]


def test_what_moved_to_an_office_of_its_own_is_missing_in_the_sum(finished: Finished) -> None:
    """Die Leitung machte eine zweite Runde. Was die erste kostete, zog mit ihrem Unterordner um."""
    world, shop = finished.world, finished.shop
    for minute, step in ((1, Column.NEXT), (2, Column.RUNNING), (8, Column.CHECKING)):
        shop.now = BEGIN + timedelta(minutes=15 + minute)
        shop.board.move("spiel", 1, step, LEAD, reason="Wackelt.")
    shop.now = BEGIN + timedelta(minutes=30)
    shop.board.move("spiel", 1, Column.DONE, USER)
    world.at(1100, lambda: finished.other.answers(TEXT, usage=USAGE))
    world.at(2000)
    folder = PROJECT + "\\werkzeuge"
    finished.mine.moves_to(folder)
    world.offices = (OFFICE, Office("werkzeug", "Werkzeuge", folder))
    finished.restart()
    assert finished.read() == [None]


def test_a_card_waits_while_the_log_of_its_person_is_locked(finished: Finished) -> None:
    """Auch, wenn ein Teil davon schon gebucht ist: Dann stünde eine zu kleine Zahl da."""
    world = finished.world
    meter, world.meter = world.meter, None
    world.restart()
    world.source.read()
    world.at(200, lambda: finished.mine.answers(TEXT, usage=USAGE))
    world.at(1500)
    world.meter, world.locked = meter, {"s-1"}
    world.restart()
    assert finished.read() == []
    world.locked = set()
    assert finished.read() == [3 * ONE]


def test_a_card_waits_while_the_log_of_its_person_moves(
    finished: Finished, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(SpendingFile, "read", _gone)
        assert finished.read() == []
    assert finished.read() == [2 * ONE]


def test_a_card_does_not_wait_for_the_log_of_somebody_else(finished: Finished) -> None:
    """Eine Datei, die für immer gesperrt ist, hielte sonst alles auf."""
    finished.world.locked = {"s-2"}
    assert finished.read() == [2 * ONE]


@pytest.mark.parametrize(
    ("days", "spent"), [(20, 2 * ONE), (31, None)], ids=["nach dem Urlaub", "vergessen"]
)
def test_a_card_is_measured_as_long_as_the_ledger_knows_it(
    finished: Finished, days: int, spent: int | None
) -> None:
    finished.world.locked = {"s-1"}
    assert finished.read() == []
    finished.world.at(days * DAY)
    if spent:
        finished.world.locked = set()
    finished.restart()
    assert finished.read() == [spent]


class Held:
    """Ein gehaltenes Meeting, das zwei Antworten kostete, vom Protokoll bis ins Board."""

    people: Mapping[str, Former] = {
        "s-1": Former(EXAMINER.id, "Prüfer", "Prüfer"),
        "s-2": Former(GAME.id, "Kran", "Spiel"),
    }

    def __init__(self, home: Path) -> None:
        self.world, self.shop = World(home), Workshop(home / "board")
        world, shop = self.world, self.shop
        world.known = self.people
        leader, other = world.session("s-1"), world.session("s-2")
        answers = ((0, leader), (100, leader), (110, other), (200, leader), (400, leader))
        for second, session in answers:
            world.at(second, partial(session.answers, TEXT, usage=USAGE))
        shop.now = BEGIN + timedelta(seconds=50)
        shop.board.meetings.open("spiel")
        shop.now = BEGIN + timedelta(seconds=300)
        shop.board.meetings.conclude("spiel", Conclusion("Nichts Neues."), (), EXAMINER)
        world.at(1500)
        self.restart()

    def restart(self) -> None:
        self.world.rounds = RoundMeter(
            self.shop.board.meetings, dict, lambda: self.world.claude.now
        )
        self.world.restart()
        self.world.boards = Counting(self.shop.store).tallies()

    def read(self) -> tuple[bool, int | None]:
        """Ob es nach einer weiteren Lesung gemessen ist, und was am Board steht."""
        self.world.source.read()
        [held] = self.shop.board.meetings.every("spiel")
        return held.measured, held.spent


@pytest.fixture
def held(tmp_path: Path) -> Held:
    return Held(tmp_path)


def test_what_a_meeting_cost_is_what_its_leader_spent_meanwhile(held: Held) -> None:
    """Nur ihre Antworten, nur aus dieser Zeit, und erst, wenn jedes Protokoll gelesen ist."""
    held.world.budget = 1
    held.restart()
    assert held.read() == (False, None), "es fehlen noch welche"
    held.world.budget = 32 * 1024 * 1024
    held.restart()
    assert held.read() == (True, 2 * ONE)


def test_right_after_a_start_a_meeting_waits_for_the_people(held: Held) -> None:
    held.world.known = {}
    assert held.read() == (False, None)
    held.world.known = held.people
    assert held.read() == (True, 2 * ONE)


@pytest.mark.parametrize("gone", [False, True], ids=["gesperrt", "zieht um"])
def test_a_meeting_waits_for_the_log_of_its_leader(
    held: Held, monkeypatch: pytest.MonkeyPatch, gone: bool
) -> None:
    world = held.world
    if gone:
        with monkeypatch.context() as patch:
            patch.setattr(SpendingFile, "read", _gone)
            assert held.read() == (False, None)
    else:
        world.locked = {"s-1"}
        assert held.read() == (False, None)
        world.locked = set()
    assert held.read() == (True, 2 * ONE)


def _gone(*_: object) -> None:
    raise FileNotFoundError


def test_a_meeting_does_not_wait_for_the_log_of_somebody_else(held: Held) -> None:
    """Eine Datei, die für immer gesperrt ist, hielte sonst alles auf."""
    held.world.locked = {"s-2"}
    assert held.read() == (True, 2 * ONE)


@pytest.mark.parametrize(
    ("days", "spent"), [(20, 2 * ONE), (31, None)], ids=["nach dem Urlaub", "vergessen"]
)
def test_a_meeting_is_measured_as_long_as_the_ledger_knows_it(
    held: Held, days: int, spent: int | None
) -> None:
    held.world.known = {}
    assert held.read() == (False, None)
    held.world.at(days * DAY)
    held.world.known = held.people
    held.restart()
    assert held.read() == (True, spent)
