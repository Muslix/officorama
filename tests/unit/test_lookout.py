"""Warnungen von der Zeile im Protokoll bis zum Satz: Jede kommt, wenn sie soll, und sonst nicht.

Gespielt mit `tests/claude.py`. Die Zeit ist gestellt, ein Blick alle zwei Sekunden dauert nichts.
"""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from itertools import count
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.buero.adapters.own_files import AlertsFile, PeopleFile, PlacesFile
from officorama.buero.adapters.session_people import SessionPeople
from officorama.buero.adapters.watched_alerts import WatchedAlerts
from officorama.buero.application.lookout import CALMED_DOWN, KEPT, REMEMBERED, Lookout
from officorama.buero.application.staff import Staff
from officorama.buero.domain.alarms import SILENT
from officorama.buero.domain.beginnings import Grown
from officorama.buero.domain.overlaps import Clash, Party
from officorama.buero.domain.readings import (
    Addressee,
    Alert,
    Checkout,
    GodotPlaces,
    Limit,
    Limits,
    Load,
    Machine,
    NamedLoad,
    Office,
    Person,
    Program,
    Safety,
    Usage,
)
from officorama.buero.domain.signals import LATE
from officorama.buero.domain.strain import Bounds, Part, levels
from officorama.buero.ports.alerts import AlertMemory, Overload, Pair, Remembered, UnknownAlertError
from officorama.buero.ports.sources import SourceError
from officorama.git.domain.repository import Overlap, Repository, Strand
from officorama.last.domain.usage import MORE
from officorama.shared.language import sentence
from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_files import TranscriptFiles
from officorama.sitzungen.application.following import Follower
from officorama.sitzungen.application.running import RunningSessions
from officorama.steuerung.application.backstage import Backstage
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.post import Asks
from tests.claude import BEGIN, PROJECT, FakeClaude, FakeHelper, FakeSession
from tests.unit.language import said
from tests.unit.offices import person as somebody
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.terminals import FakeOrders, FakeTerminals

GAME = Office("spiel", "Mein Spiel", PROJECT)
MACHINE = Machine(cpu=10, ram_mb=1, ram_total_mb=2, gpu=0, vram_mb=0, vram_total_mb=1)
LOOK = 2.0
"""Sekunden zwischen zwei Blicken."""


class World:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.home = home
        self.post = FakeMailboxes()
        self.programs: dict[str, tuple[Program, ...]] = {}
        """Je Sitzung, was für sie läuft, neben Claude selbst."""
        self.unmeasured = False
        self.waiting: set[str] = set()
        """Wer auf einen Platz für ein schweres Programm wartet."""
        self.machine = MACHINE
        self.limits: Limits | None = None
        self.locked = False
        self.people: tuple[Person, ...] = ()
        self.overlaps: tuple[Overlap, ...] = ()
        self.safety: Safety | None = None
        self._numbers = count(1)
        self.open()

    def open(self) -> None:
        """Startet das Büro, auch noch einmal."""
        self.lookout = Lookout(AlertsFile(self.home / "eigenes"), self.claude.clock)
        files = TranscriptFiles(self.claude.projects, self._read)
        self._source = SessionPeople(
            RunningSessions(RegistryFiles(self.claude.registry), self.claude),
            Follower(files, self.claude.clock),
            Staff(
                PeopleFile(self.home / "eigenes"),
                PlacesFile(self.home / "eigenes"),
                self.claude.clock,
                lambda: f"p{next(self._numbers)}",
            ),
            lambda: (GAME,),
            Steering(self.post, FakeEnclosures(), self.claude.clock, lambda: "geheim"),
            dict,
            Backstage(FakeOrders(), FakeTerminals(), self.claude.clock),
        )
        self.alerts = WatchedAlerts(
            self.lookout,
            lambda: self.people,
            self._usage,
            lambda: self.limits,
            lambda: (GAME,),
            lambda: {"spiel": Checkout(Repository(self.claude.now, overlaps=self.overlaps))},
            lambda: self.safety,
            waiting=lambda: self.waiting,
        )

    def look(self, after: float = LOOK) -> list[Alert]:
        self.claude.now += timedelta(seconds=after)
        self.people = self._source.read().value
        return list(self.alerts.read().value)

    def watch(self, during: timedelta) -> list[Alert]:
        """Sieht so lange zu und liefert, was am Ende gilt."""
        alerts: list[Alert] = []
        for _ in range(int(during.total_seconds() / LOOK)):
            alerts = self.look()
        return alerts

    def computes(self) -> None:
        """Für jede Sitzung rechnet ein Programm, dann hängt keine."""
        godot = Program("Godot", 1, cpu=6, ram_mb=900, gpu=0)
        self.programs = {each.id: (godot,) for each in self.claude.running()}

    def _read(self, path: Path) -> BinaryIO:
        if self.locked:
            raise PermissionError(path)
        return path.open("rb")

    def _usage(self) -> Usage | None:
        if self.unmeasured:
            return None
        claude = Program("Claude", 1, cpu=2.5, ram_mb=300, gpu=3)
        rows = tuple(
            NamedLoad(
                each.name, Load(1, 1, 0, 0, (claude, *self.programs.get(each.id, ()))), each.id
            )
            for each in self.claude.running()
        )
        return Usage(self.machine, rows, {"spiel": GodotPlaces((None, None))})


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


@pytest.fixture
def spiel(world: World) -> FakeSession:
    session = world.claude.session("s-1", "Spiel")
    session.user("Bau ein Tor")
    assert world.look() == []
    return session


def fails(session: FakeSession, call: str, tool: str = "Bash", text: str = "Exit code 1") -> None:
    session.calls(call, tool)
    session.ends(call, text, failed=True)


def works(session: FakeSession | FakeHelper, call: str, tool: str = "Read") -> None:
    session.calls(call, tool)
    session.ends(call)


# Im Kreis


def test_the_same_tool_failing_five_times_is_going_in_circles(
    world: World, spiel: FakeSession
) -> None:
    for turn in range(4):
        fails(spiel, f"b{turn}")
        assert world.look() == []
    fails(spiel, "b4", text="Exit code 1\nParse Error: Unexpected indent.")
    [alert] = world.look()
    assert (alert.office, alert.person) == ("spiel", "p1")
    assert said(alert.text) == (
        "Dreht sich im Kreis: Bash ist 5-mal nacheinander gescheitert, zuletzt mit "
        "„Exit code 1 Parse Error: Unexpected indent“."
    )
    assert alert.suggestion


def test_half_of_the_last_calls_failing_is_going_in_circles(
    world: World, spiel: FakeSession
) -> None:
    for turn in range(5):
        fails(spiel, f"f{turn}", tool=f"Tool{turn}")
        works(spiel, f"w{turn}")
    assert world.look() == []
    fails(spiel, "f5", "mcp__godot__run_scene", text="")
    [alert] = world.look()
    assert said(alert.text) == (
        "Dreht sich im Kreis: 6 der letzten 11 Aufrufe sind gescheitert, zuletzt run scene (godot)."
    )


def test_ordinary_failures_are_no_circle(world: World, spiel: FakeSession) -> None:
    """Vier Fehlschläge am Stück, und der Test bleibt lange rot, während sie liest und ändert."""
    for turn in range(4):
        fails(spiel, f"f{turn}")
        assert world.look() == []
    for turn in range(6):
        works(spiel, f"w{turn}", "Bash")
    for turn in range(20):
        works(spiel, f"r{turn}")
        works(spiel, f"e{turn}", "Edit")
        works(spiel, f"s{turn}", "Edit")
        fails(spiel, f"t{turn}")
        assert world.look() == []


def test_what_the_user_stopped_or_a_neighbour_took_along_is_no_failure(
    world: World, spiel: FakeSession
) -> None:
    helper = spiel.helper("a1")
    for turn in range(9):
        spiel.calls(f"n{turn}", "Bash")
        spiel.ends(f"n{turn}", "The user doesn't want to proceed with this", failed=True)
        fails(spiel, f"p{turn}", text="<tool_use_error>Sibling tool call errored</tool_use_error>")
        helper.calls(f"h{turn}", "Bash")
        helper.ends(f"h{turn}", "Exit code 1", failed=True)
    assert world.look() == []


def in_circles(world: World, session: FakeSession, name: str = "k") -> Alert:
    for turn in range(5):
        fails(session, f"{name}{turn}")
    [alert] = world.look()
    return alert


def test_the_circle_ends_when_it_works_again(world: World, spiel: FakeSession) -> None:
    first = in_circles(world, spiel)
    works(spiel, "w1")
    fails(spiel, "f1", "Grep", "No files found")
    [still] = world.look()
    assert (still.id, still.since) == (first.id, first.since)
    assert "Grep" in said(still.text)
    for turn in range(3):
        works(spiel, f"g{turn}")
    assert world.look() == []
    # Ein neuer Kreis ist ein neuer Anlass.
    assert in_circles(world, spiel, "n").id != first.id


def ends_normally(spiel: FakeSession) -> None:
    spiel.finishes()


def is_interrupted(spiel: FakeSession) -> None:
    spiel.interrupted()


def hears_from_the_user(spiel: FakeSession) -> None:
    spiel.user("Lass das")


@pytest.mark.parametrize("ending", [ends_normally, is_interrupted, hears_from_the_user])
def test_the_circle_ends_with_a_word_or_the_turn(
    world: World, spiel: FakeSession, ending: Callable[[FakeSession], None]
) -> None:
    in_circles(world, spiel)
    ending(spiel)
    assert world.look() == []


def test_a_circle_from_before_the_restart_of_the_session_is_over(
    world: World, spiel: FakeSession
) -> None:
    in_circles(world, spiel)
    spiel.quits()
    world.look()
    spiel.resumes()
    spiel.register("busy")
    assert world.look() == []


# Hängt


def test_half_an_hour_of_silence_within_a_turn_hangs(world: World, spiel: FakeSession) -> None:
    spiel.starts("a", "Bash", description="Wartet auf den Server")
    assert world.watch(SILENT - timedelta(seconds=10)) == []
    [alert] = world.watch(timedelta(seconds=20))
    assert said(alert.text) == (
        "Hängt vielleicht: Seit 10:00 Uhr kommt nichts Neues, und kein Programm rechnet für diese "
        "Session. Eine Nachricht liest sie erst nach dem laufenden Schritt. Hängt der, brich ihn "
        "im Terminal mit Esc ab."
    )
    assert alert.suggestion
    [later] = world.watch(timedelta(minutes=5))
    assert later == alert  # Dieselbe, nicht nach jeder Messung eine neue.
    spiel.ends("a")
    assert world.look() == []


def test_a_long_test_in_godot_does_not_hang(world: World, spiel: FakeSession) -> None:
    """Zwei Stunden ohne eine Zeile, und Godot rechnet mal viel, mal kaum."""
    spiel.starts("a", "Bash", description="Prüft alle Spielstände")
    for minute in range(120):
        busy = minute % 25 == 0
        godot = Program("Godot", 1, cpu=6 if busy else 0.1, ram_mb=900, gpu=0)
        world.programs = {"s-1": (godot,)}
        assert world.watch(timedelta(minutes=1)) == []


@pytest.mark.parametrize("gpu", [0, 40])
def test_what_computes_on_either_chip_counts(world: World, spiel: FakeSession, gpu: float) -> None:
    spiel.starts("a", "Bash")
    world.programs = {"s-1": (Program("Blender", 1, cpu=0.2, ram_mb=900, gpu=gpu),)}
    assert bool(world.watch(SILENT + timedelta(minutes=1))) is (gpu == 0)


def waits_for_a_slot(world: World, _spiel: FakeSession) -> None:
    world.waiting = {"p1"}


def is_unmeasured(world: World, _spiel: FakeSession) -> None:
    world.unmeasured = True


def cannot_be_read(world: World, spiel: FakeSession) -> None:
    """Es kam etwas dazu, aber wir sehen nicht, was."""
    world.locked = True
    works(spiel, "b")


def is_on_hold(world: World, _spiel: FakeSession) -> None:
    world.post.reports("k-1", session="s-1")
    world.post.hold("k-1")


def asks_for_approval(world: World, _spiel: FakeSession) -> None:
    world.post.reports("k-1", session="s-1", asks=Asks.APPROVAL, asked=world.claude.now)


def asks_the_user(_world: World, spiel: FakeSession) -> None:
    spiel.calls("q", "AskUserQuestion", questions=[{"question": "Rot oder weiß?"}])


def runs_a_command_after_the_turn(_world: World, spiel: FakeSession) -> None:
    spiel.finishes()
    spiel.register("shell")


def is_idle(_world: World, spiel: FakeSession) -> None:
    spiel.register("idle")


@pytest.mark.parametrize(
    "happens",
    [
        waits_for_a_slot,
        is_unmeasured,
        cannot_be_read,
        is_on_hold,
        asks_for_approval,
        asks_the_user,
        runs_a_command_after_the_turn,
        is_idle,
    ],
)
def test_waiting_for_a_reason_does_not_hang(
    world: World, spiel: FakeSession, happens: Callable[[World, FakeSession], None]
) -> None:
    spiel.starts("a", "Bash")
    world.look()
    happens(world, spiel)
    assert world.watch(2 * SILENT) == []


def test_a_helper_that_writes_keeps_the_session_alive(world: World, spiel: FakeSession) -> None:
    spiel.starts("a", "Agent")
    helper = spiel.helper("h1")
    for turn in range(6):
        works(helper, f"h{turn}")
        assert world.watch(timedelta(minutes=20)) == []


def test_a_night_asleep_is_no_silence(world: World, spiel: FakeSession) -> None:
    spiel.starts("a", "Bash")
    world.look()
    assert world.look(after=9 * 3600) == []
    assert world.watch(timedelta(minutes=29)) == []


# Abgerissen


def breaks(session: FakeSession, text: str, code: str = "") -> None:
    session.api_error(text, code=code)
    session.finishes()
    session.register("idle")


@pytest.mark.parametrize(
    ("text", "code", "words"),
    [
        (
            "API Error: 529 Overloaded.",
            "server_error",
            "Abgerissen, weil bei Claude selbst etwas ausfiel: „API Error: 529 Overloaded“.",
        ),
        ("API Error: 500", "", "Abgerissen: „API Error: 500“."),
        ("", "etwas_neues", "Abgerissen: Der letzte Zug endete mit einem Fehler."),
        ("", "billing_error", "Abgerissen, weil mit der Abrechnung des Kontos etwas nicht stimmt."),
        (
            "You've hit your limit · resets 3pm",
            "rate_limit",
            "Abgerissen, weil Claude keine weiteren Anfragen annahm: „You've hit your limit · "
            "resets 3pm“.",
        ),
    ],
)
def test_an_api_error_leaves_the_session_standing(
    world: World, spiel: FakeSession, text: str, code: str, words: str
) -> None:
    breaks(spiel, text, code)
    [alert] = world.look()
    assert (said(alert.text), alert.person) == (words, "p1")
    assert alert.suggestion
    spiel.user("Mach weiter")
    spiel.register("busy")
    assert world.look() == []


def limits(percent: float, short: float, /, **values: object) -> Limits:
    base = Limits(
        week=Limit(percent, BEGIN + timedelta(days=2, hours=3)),
        five_hours=Limit(short, BEGIN + timedelta(hours=4)),
        measured=BEGIN,
    )
    return replace(base, **values)  # pyright: ignore[reportArgumentType]


@pytest.mark.parametrize(
    ("known", "when"),
    [
        (limits(40, 100), "um 14:00 Uhr"),
        (limits(100, 60), "am Mittwoch um 13:00 Uhr"),
        (limits(100, 100), "am Mittwoch um 13:00 Uhr"),
    ],
)
@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("", "rate_limit"),
        ("Claude usage limit reached.", ""),
        ("You've hit your limit · resets 2pm", "rate_limit"),
    ],
)
def test_after_the_limit_it_says_when_work_goes_on(
    world: World, spiel: FakeSession, known: Limits, when: str, text: str, code: str
) -> None:
    world.limits = known
    breaks(spiel, text, code)
    [alert] = world.look()
    assert said(alert.text) == f"Abgerissen, weil das Limit erreicht war, weiter geht es {when}."


SESSION_LIMIT = "You've hit your session limit · resets 2pm"
WEEKLY_LIMIT = "You've hit your weekly limit · resets Wed 1pm"
SPEND_LIMIT = "You've hit your monthly spend limit"


@pytest.mark.parametrize(
    ("known", "text", "when"),
    [
        # Die Statuszeile hinkt nach: Der letzte Stand vor dem Fehler ist noch keine 100 %.
        (limits(91, 97), SESSION_LIMIT, "um 14:00 Uhr"),
        (limits(97, 91), WEEKLY_LIMIT, "am Mittwoch um 13:00 Uhr"),
        (limits(100, 97), SESSION_LIMIT, "am Mittwoch um 13:00 Uhr"),
        (limits(91, 97), f"{SPEND_LIMIT} · your session limit resets 2pm", "um 14:00 Uhr"),
    ],
)
def test_the_message_says_which_limit_it_was(
    world: World, spiel: FakeSession, known: Limits, text: str, when: str
) -> None:
    world.limits = known
    breaks(spiel, text, "rate_limit")
    [alert] = world.look()
    assert said(alert.text) == f"Abgerissen, weil das Limit erreicht war, weiter geht es {when}."


@pytest.mark.parametrize(
    ("known", "text"),
    [
        (limits(91, 0, five_hours=None), "You've hit your limit · resets 2pm"),
        (limits(91, 0, five_hours=None), SESSION_LIMIT),
        (limits(91, 97), "You've hit your limit · resets 2pm"),
        (limits(0, 100, week=None), WEEKLY_LIMIT),
        # Auf diese Zeiten zu warten hilft nicht: Hier fehlt etwas anderes.
        (limits(100, 100), "Server is temporarily limiting requests (not your usage limit)"),
        (limits(100, 100), "You've hit your Opus limit · resets 3:45pm"),
        (limits(100, 100), SPEND_LIMIT),
    ],
)
def test_a_time_that_may_be_wrong_is_not_named(
    world: World, spiel: FakeSession, known: Limits, text: str
) -> None:
    world.limits = known
    breaks(spiel, text, "rate_limit")
    [alert] = world.look()
    assert said(alert.text) == f"Abgerissen, weil Claude keine weiteren Anfragen annahm: „{text}“."


@pytest.mark.parametrize("text", [SESSION_LIMIT, "You've hit your limit · resets 2pm", ""])
@pytest.mark.parametrize("new", [None, Limit(97, BEGIN + timedelta(hours=9))])
def test_once_the_limit_is_reset_no_other_one_takes_its_place(
    world: World, spiel: FakeSession, text: str, new: Limit | None
) -> None:
    """Die Woche steht bei 91 %. Wer später zurückkommt, könnte die Sitzung gleich anstoßen."""
    world.limits = limits(91, 100)
    breaks(spiel, text, "rate_limit")
    [alert] = world.look()
    assert "weiter geht es um 14:00 Uhr" in said(alert.text)
    world.limits = limits(91, 0, five_hours=new)
    [later] = world.look(after=timedelta(hours=4, minutes=30).total_seconds())
    assert later.id == alert.id
    assert "weiter geht es" not in said(later.text)
    assert text in said(later.text)


def test_the_hook_knows_of_a_broken_turn_without_the_transcript(
    world: World, spiel: FakeSession
) -> None:
    world.post.reports("k-1", session="s-1", free=True)
    world.look()
    world.post.reports("k-1", broken=world.claude.now, error="authentication_failed")
    spiel.finishes()
    spiel.register("idle")
    [alert] = world.look(after=LATE.total_seconds())
    assert said(alert.text) == "Abgerissen, weil die Anmeldung bei Claude nicht mehr gilt."
    world.post.reports("k-1", reported=world.claude.now + timedelta(seconds=1))  # `/clear`
    assert world.look() == []


def test_the_hook_and_the_transcript_mean_the_same_broken_turn(
    world: World, spiel: FakeSession
) -> None:
    """Der Hook ist manchmal schneller als die Zeile im Protokoll."""
    spiel.finishes()
    spiel.register("idle")
    world.post.reports("k-1", session="s-1", broken=world.claude.now, error="server_error")
    assert world.look() == []
    breaks(spiel, "API Error: 500")
    [alert] = world.look()
    assert world.watch(2 * LATE) == [alert]


def test_the_reason_comes_from_the_hook_when_the_transcript_does_not_name_it(
    world: World, spiel: FakeSession
) -> None:
    world.post.reports("k-1", session="s-1", broken=BEGIN, error="server_error")
    breaks(spiel, "API Error: 500")
    [alert] = world.look()
    assert said(alert.text) == (
        "Abgerissen, weil bei Claude selbst etwas ausfiel: „API Error: 500“."
    )


def has_nothing_to_say(spiel: FakeSession) -> None:
    spiel.api_error("No response requested.")


def says_something_itself(spiel: FakeSession) -> None:
    spiel.api_error("Kein Fehler", real=False)


@pytest.mark.parametrize(
    "ending", [ends_normally, is_interrupted, has_nothing_to_say, says_something_itself]
)
def test_an_ordinary_end_is_not_broken(
    world: World, spiel: FakeSession, ending: Callable[[FakeSession], None]
) -> None:
    ending(spiel)
    spiel.register("idle")
    assert world.look() == []


def test_a_session_resumed_after_an_error_starts_clean(world: World, spiel: FakeSession) -> None:
    breaks(spiel, "API Error: 500")
    assert world.look()
    spiel.quits()
    assert world.look() == []
    spiel.resumes()
    assert world.look() == []


# Der ganze PC

MINUTES = timedelta(minutes=3)
FREE = Machine(cpu=20, ram_mb=3000, ram_total_mb=10_000, gpu=99, vram_mb=900, vram_total_mb=10_000)
"""Rechnet die Grafikkarte, wartet niemand darauf."""


def row(number: int, *programs: Program) -> NamedLoad:
    return NamedLoad(f"Session {number}", Load(0, 0, 0, 0, programs), f"s-{number}")


def _blender(ram: int, vram: int) -> Program:
    return Program("Blender", 1, 20, ram, 50, vram)


FULL = Usage(
    replace(FREE, vram_mb=9600), (row(1, _blender(900, 5300)), row(2, _blender(4000, 4300)))
)
"""Zwei schwere Sitzungen."""


class Notes(AlertMemory):
    """Was aufgeschrieben ist, ohne Datei."""

    def __init__(self) -> None:
        self.remembered = Remembered({})
        self.saved = 0
        self.locked = False

    def load(self) -> Remembered:
        return self.remembered

    def save(self, remembered: Remembered) -> None:
        if self.locked:
            raise PermissionError
        self.remembered = remembered
        self.saved += 1


class Team:
    """Nur Personen, ohne Protokolle."""

    def __init__(self) -> None:
        self.now = BEGIN
        self.notes = Notes()
        self.bounds = Bounds()
        self.open()

    def open(self) -> None:
        self.lookout = Lookout(self.notes, lambda: self.now, lambda: self.bounds)

    def load(self, usage: Usage | None, after: timedelta = timedelta(seconds=LOOK)) -> list[Alert]:
        """Was gilt, wenn der PC so voll ist."""
        self.now += after
        kevin = somebody("p1", name="Kevin", sessions=("s-1",))
        return list(self.lookout.look((kevin,), usage, None, {}))

    def watch(self, during: timedelta, usage: Usage | None) -> list[Alert]:
        """Sieht so lange zu und liefert, was am Ende gilt."""
        alerts: list[Alert] = []
        for _ in range(int(during.total_seconds() / LOOK)):
            alerts = self.load(usage)
        return alerts

    def compare(
        self, *files: str, after: timedelta = timedelta(seconds=2), office: str = "hafen"
    ) -> list[Alert]:
        """Was gilt, wenn zwei Branches diese Dateien beide ändern."""
        self.now += after
        kran, licht = (Party(Strand(branch), None) for branch in ("kran", "licht"))
        clashes = (Clash(kran, licht, files),) if files else ()
        return list(self.lookout.look((), None, None, {office: clashes}))

    def start(self, *sizes: tuple[str, int], office: str = "hafen") -> list[Alert]:
        """Was gilt, wenn Sitzungen beim Anfangen diese zu großen Dateien lesen, in KB."""
        self.now += timedelta(seconds=2)
        files = tuple(Grown(name, size * 1024) for name, size in sizes)
        return list(self.lookout.look((), None, None, {}, grown={office: files}))


def test_seven_light_sessions_are_no_warning() -> None:
    team = Team()
    light = tuple(row(number, Program("Claude", 2, 2, 300, 0)) for number in range(7))
    assert team.watch(MINUTES, Usage(FREE, light)) == []


def test_two_heavy_ones_are_a_warning_after_a_minute() -> None:
    team = Team()
    begin = team.now + timedelta(seconds=LOOK)
    assert team.watch(timedelta(seconds=60), FULL) == []
    [alert] = team.load(FULL)
    assert (alert.office, alert.person, alert.suggestion) == (None, None, None)
    assert alert.since == begin
    assert said(alert.text) == (
        "Der PC ist fast voll: Speicher der Grafikkarte. Am meisten braucht Blender bei Kevin."
    )


def test_a_short_peak_is_no_warning() -> None:
    team = Team()
    for _ in range(5):
        assert team.watch(timedelta(seconds=58), FULL) == []
        assert team.load(Usage(FREE)) == []


def test_it_goes_only_after_a_clear_relief() -> None:
    team = Team()
    [alert] = team.watch(MINUTES, FULL)
    assert team.load(Usage(replace(FREE, cpu=71))) == []  # Ein anderer Teil ist etwas anderes.
    [alert] = team.watch(MINUTES, FULL)
    barely = replace(FREE, vram_mb=7100)
    assert team.watch(MINUTES, Usage(barely)) == [
        replace(alert, text=sentence("alert.strain", parts=sentence("alert.strain_vram")))
    ]
    assert team.load(Usage(replace(FREE, vram_mb=6900))) == []
    assert team.watch(MINUTES, Usage(barely)) == []  # Unter der Schwelle beginnt keine neue.


def test_a_full_computer_is_one_occasion_until_it_had_room_for_a_while() -> None:
    team = Team()
    [alert] = team.watch(MINUTES, FULL)
    team.load(Usage(FREE))
    [same] = team.watch(MINUTES, FULL)
    assert same.id == alert.id
    team.load(Usage(FREE), after=CALMED_DOWN)
    [again] = team.watch(MINUTES, FULL)
    assert again.id != alert.id


def test_several_full_parts_are_one_warning_about_the_fullest() -> None:
    team = Team()
    machine = Machine(cpu=92, ram_mb=99, ram_total_mb=100, gpu=100, vram_mb=0, vram_total_mb=0)
    rows = (
        row(1, Program("Blender", 1, 80, 20, 0)),
        NamedLoad("Übriges", Load(0, 0, 0, 0), None),
        NamedLoad("Anderes", Load(0, 0, 0, 0, (Program("Spiel", 1, 5, 60, 0),)), None),
        NamedLoad("Windows", Load(0, 0, 0, 0, (Program(MORE, 9, 5, 90, 0),)), None),
    )
    [alert] = team.watch(MINUTES, Usage(machine, rows))
    assert said(alert.text) == (
        "Der PC ist fast voll: Prozessor, Arbeitsspeicher. Am meisten braucht Spiel."
    )


def test_without_a_measurement_it_does_not_warn() -> None:
    team = Team()
    assert team.watch(MINUTES, None) == []
    assert team.watch(MINUTES, Usage()) == []
    team.watch(timedelta(seconds=50), FULL)
    # Was in der Lücke war, weiß niemand: Die Minute beginnt von vorn.
    assert team.load(FULL, after=timedelta(seconds=30)) == []
    assert team.watch(timedelta(seconds=58), FULL) == []
    assert len(team.load(FULL)) == 1


def test_what_cannot_be_measured_is_never_full() -> None:
    assert levels(Machine(5, 0, 0, 0, 0, 0)) == {Part.CPU: 5}


def test_the_user_decides_what_full_is_and_how_long() -> None:
    team = Team()
    team.bounds = Bounds(50, timedelta(seconds=10))
    half = Usage(replace(FREE, ram_mb=5000))
    assert team.watch(timedelta(seconds=10), half) == []
    [alert] = team.load(half)
    assert said(alert.text) == "Der PC ist fast voll: Arbeitsspeicher."


def test_a_full_computer_is_the_same_unless_the_office_was_closed_for_long() -> None:
    team = Team()
    [alert] = team.watch(MINUTES, FULL)
    team.open()
    [same] = team.watch(MINUTES, FULL)
    assert (same.id, same.since) == (alert.id, alert.since)
    team.open()
    team.now += CALMED_DOWN
    [again] = team.watch(MINUTES, FULL)
    assert again.id != alert.id


def test_a_lasting_strain_is_written_down_only_now_and_then() -> None:
    team = Team()
    team.watch(timedelta(seconds=62) + 10 * KEPT - timedelta(seconds=LOOK), FULL)
    assert team.notes.saved == 10


def test_a_strain_that_cannot_be_written_down_is_said_anyway() -> None:
    team = Team()
    team.notes.locked = True
    [alert] = team.watch(MINUTES, FULL)
    team.notes.locked = False
    assert team.load(FULL) == [alert]
    assert team.notes.remembered.overload == Overload(alert.since, team.now)


def test_two_with_the_same_file_are_one_warning_until_another_file_joins() -> None:
    team = Team()
    [alert] = team.compare("a.gd", "b.gd")
    assert team.compare("a.gd", "b.gd") == [alert]
    # Weniger ist nichts Neues, und was schon dabei war, auch nicht.
    [fewer] = team.compare("b.gd")
    assert (fewer.id, fewer.since) == (alert.id, alert.since)
    assert team.compare("a.gd", "b.gd", after=2 * CALMED_DOWN) == [alert]
    [more] = team.compare("b.gd", "c.gd")
    assert (more.id != alert.id, more.since) == (True, team.now)
    assert [again.id for again in team.compare("a.gd", "b.gd", "c.gd")] == [more.id]
    assert team.notes.saved == 2


def test_an_understood_overlap_comes_back_only_with_another_file() -> None:
    team = Team()
    [alert] = team.compare("a.gd")
    team.lookout.acknowledge(alert.id)
    assert team.compare("a.gd") == []
    team.open()
    assert team.compare("a.gd", after=REMEMBERED) == []
    [more] = team.compare("a.gd", "b.gd")
    assert more.id != alert.id


def test_an_understood_overlap_stays_understood_as_long_as_it_lasts() -> None:
    team = Team()
    [alert] = team.compare("a.gd")
    team.lookout.acknowledge(alert.id)
    team.compare("a.gd", after=REMEMBERED)
    # Eine andere Warnung zu verstehen räumt auf, was zu alt ist.
    [other] = team.compare("b.gd", office="verein")
    team.lookout.acknowledge(other.id)
    assert team.compare("a.gd") == []
    # Ist das Paar vorbei, wird auch das vergessen.
    team.compare()
    team.compare(after=CALMED_DOWN)
    [later] = team.compare("c.gd", office="verein", after=REMEMBERED)
    team.lookout.acknowledge(later.id)
    assert alert.id not in team.notes.remembered.understood


def test_the_same_file_again_after_it_was_merged_is_a_new_occasion() -> None:
    team = Team()
    [alert] = team.compare("a.gd")
    team.lookout.acknowledge(alert.id)
    # Kurz weg, etwa weil jemand eine Änderung zurücknimmt: noch derselbe Anlass.
    assert team.compare() == []
    assert team.compare(after=CALMED_DOWN - timedelta(seconds=1)) == []
    assert team.compare("a.gd") == []
    assert team.compare() == []
    assert team.compare(after=CALMED_DOWN) == []
    assert team.notes.remembered.pairs == {}
    [again] = team.compare("a.gd")
    assert again.id != alert.id


def test_a_pair_is_not_over_while_its_git_cannot_be_read() -> None:
    team = Team()
    [alert] = team.compare("a.gd")
    for _ in range(3):
        team.compare(office="verein", after=CALMED_DOWN)
    assert team.compare("a.gd") == [alert]


def test_an_overlap_that_cannot_be_written_down_is_said_anyway() -> None:
    team = Team()
    team.notes.locked = True
    [alert] = team.compare("a.gd")
    assert team.compare("a.gd") == [alert]


def test_several_pairs_are_understood_together_and_only_a_new_one_comes_back() -> None:
    team = Team()
    pairs = [Clash(branch("portal"), branch(f"b{number}"), ("a.gd",)) for number in range(6)]

    def look(*clashes: Clash) -> list[Alert]:
        team.now += timedelta(seconds=LOOK)
        return list(team.lookout.look((), None, None, {"hafen": clashes}))

    [several] = look(*pairs[:5])
    assert len(several.parts) == 5
    assert look(*pairs[:5]) == [several]
    # Geht das erste Paar, ist das kein neuer Anlass. Kommt eines dazu, schon.
    assert [alert.id for alert in look(*pairs[1:5])] == [several.id]
    [more] = look(*pairs)
    assert more.id != several.id
    team.lookout.acknowledge(several.id)
    [left] = look(*pairs)
    assert left.id == more.parts[5].id
    team.lookout.acknowledge(more.id)
    team.lookout.acknowledge(more.id)
    assert look(*pairs) == []
    team.open()
    assert look(*pairs) == []


def test_a_pair_nobody_works_on_for_a_while_is_no_new_occasion() -> None:
    """Uncommittetes zählt nur, solange jemand da ist. Wer nach der Pause weitermacht, ist kein
    neuer Anlass."""
    team = Team()
    [alert] = team.compare("a.gd")
    team.lookout.acknowledge(alert.id)
    resting = Clash(branch("kran"), branch("licht"), ())
    for _ in range(3):
        team.now += CALMED_DOWN
        assert team.lookout.look((), None, None, {"hafen": (resting,)}) == ()
    assert team.compare("a.gd") == []


STATUS, RULES = ("docs/STATUS.md", 41), ("CLAUDE.md", 14)


def test_a_file_that_grew_too_large_is_one_warning_with_a_message_to_the_lead() -> None:
    team = Team()
    assert team.start() == []
    [alert] = team.start(STATUS)
    assert (alert.office, alert.person, alert.addressee) == ("hafen", None, Addressee.LEAD)
    assert said(alert.text) == (
        "Sessions lesen beim Anfangen eine Datei, die über 10 KB groß ist: docs/STATUS.md (41 KB)."
    )
    assert alert.suggestion
    letter = said(alert.suggestion)
    for part in ("docs/STATUS.md (41 KB)", "Karte", "Doku zu dem Code", "Archiv", "Übergaben"):
        assert part in letter
    # Sie wächst weiter: Das ist noch derselbe Anlass.
    [larger] = team.start(("docs/STATUS.md", 44))
    assert (larger.id, larger.since) == (alert.id, alert.since)


def test_large_files_are_understood_together_and_only_a_new_one_comes_back() -> None:
    team = Team()
    [both] = team.start(STATUS, RULES)
    assert "2 Dateien" in said(both.text)
    team.lookout.acknowledge(both.id)
    team.open()
    assert team.start(STATUS, RULES) == []
    assert team.start(RULES) == []
    [new] = team.start(STATUS, RULES, ("docs/team/ABLAUF.md", 12))
    assert said(new.text).endswith(": docs/team/ABLAUF.md (12 KB).")
    # Im anderen Büro ist es eine andere Datei.
    assert len(team.start(STATUS, office="verein")) == 1


def test_many_large_files_are_not_all_named() -> None:
    [alert] = Team().start(*((f"docs/{number}.md", 20) for number in range(7)))
    assert said(alert.text).endswith("docs/4.md (20 KB) und 2 weitere.")


def branch(name: str) -> Party:
    return Party(Strand(name), None)


def test_an_overlap_and_a_full_computer_are_both_remembered() -> None:
    team = Team()
    team.watch(MINUTES, FULL)
    clash = Clash(Party(Strand("kran"), None), Party(Strand("licht"), None), ("a.gd",))
    alerts = team.lookout.look((), FULL, None, {"hafen": (clash,)})
    assert len(alerts) == 2
    assert team.notes.remembered.overload
    assert [pair.files for pair in team.notes.remembered.pairs.values()] == [frozenset({"a.gd"})]


def test_a_limit_that_will_not_last_is_said_once_per_window(world: World) -> None:
    def soon(shift: timedelta) -> Limits:
        week = Limit(80, BEGIN + timedelta(days=2) + shift, 2, BEGIN + timedelta(days=1) + shift)
        return limits(0, 0, week=week)

    world.limits = soon(timedelta())
    [alert] = world.look()
    assert (alert.office, alert.person, alert.suggestion) == (None, None, None)
    assert said(alert.text) == (
        "Das Wochenlimit ist bei diesem Tempo am Dienstag um 10:00 Uhr aufgebraucht, neu beginnt "
        "es erst am Mittwoch um 10:00 Uhr."
    )
    # Von Messung zu Messung schwanken die Zeiten, und mal reicht es knapp.
    world.limits = soon(timedelta(seconds=-40))
    assert world.look() == [alert]
    world.limits = limits(80, 0)
    assert world.look() == []
    world.limits = soon(timedelta(seconds=30))
    assert world.look() == [alert]


def test_a_used_up_limit_says_when_it_starts_again(world: World) -> None:
    full = Limit(100, BEGIN + timedelta(hours=2), 0, BEGIN)
    world.limits = limits(0, 0, five_hours=full)
    [alert] = world.look()
    assert said(alert.text) == "Das 5-Stunden-Limit ist aufgebraucht, weiter geht es um 12:00 Uhr."
    world.claude.now += timedelta(hours=3)
    assert world.look() == []


def test_a_limit_that_lasts_is_no_warning(world: World) -> None:
    world.limits = limits(97, 99)
    assert world.look() == []
    world.limits = limits(0, 0, week=None, five_hours=None)
    assert world.look() == []


# Verstanden


def goes_in_circles(world: World, spiel: FakeSession) -> None:
    world.computes()
    in_circles(world, spiel)


def hangs(_world: World, spiel: FakeSession) -> None:
    spiel.starts("a", "Bash")


def hangs_behind_a_helper(world: World, spiel: FakeSession) -> None:
    """Der Helfer schreibt zwanzig Minuten lang, dann ist auch er still."""
    spiel.starts("a", "Agent")
    helper = spiel.helper("h1")
    for turn in range(4):
        works(helper, f"h{turn}")
        world.watch(timedelta(minutes=5))
    helper.starts("offen", "Bash")


def breaks_off(_world: World, spiel: FakeSession) -> None:
    breaks(spiel, "API Error: 500")


def breaks_off_for_the_hook(world: World, spiel: FakeSession) -> None:
    spiel.finishes()
    spiel.register("idle")
    world.post.reports("k-1", session="s-1", broken=world.claude.now, error="server_error")


def fills_the_computer(world: World, _spiel: FakeSession) -> None:
    world.computes()
    world.machine = replace(MACHINE, cpu=99)


def runs_out(world: World, _spiel: FakeSession) -> None:
    world.computes()
    soon = Limit(80, BEGIN + timedelta(days=2), 2, BEGIN + timedelta(days=1))
    world.limits = limits(0, 0, week=soon)


def both_change_a_file(world: World, _spiel: FakeSession) -> None:
    world.computes()
    world.overlaps = (Overlap(Strand("agent/kran"), Strand("agent/licht"), conflicts=("a.gd",)),)


@pytest.mark.parametrize(
    "happens",
    [
        both_change_a_file,
        goes_in_circles,
        hangs,
        hangs_behind_a_helper,
        breaks_off,
        breaks_off_for_the_hook,
        fills_the_computer,
        runs_out,
    ],
)
def test_the_same_cause_is_the_same_warning_after_a_restart(
    world: World, spiel: FakeSession, happens: Callable[[World, FakeSession], None]
) -> None:
    happens(world, spiel)
    long_enough = SILENT + timedelta(minutes=1)
    [alert] = world.watch(long_enough)
    world.open()
    [again] = world.watch(long_enough)
    assert (again.id, again.text) == (alert.id, alert.text)
    world.lookout.acknowledge(alert.id)
    world.open()
    assert world.watch(long_enough) == []


def test_what_is_understood_does_not_come_back(world: World, spiel: FakeSession) -> None:
    alert = in_circles(world, spiel)
    world.lookout.acknowledge(alert.id)
    world.lookout.acknowledge(alert.id)  # Zweimal gedrückt schadet nicht.
    fails(spiel, "noch-einer")
    assert world.look() == []
    world.open()
    world.look()
    world.lookout.acknowledge(alert.id)
    works(spiel, "w1")
    works(spiel, "w2")
    works(spiel, "w3")
    assert in_circles(world, spiel, "n").id != alert.id


def test_only_what_was_shown_can_be_understood(world: World, spiel: FakeSession) -> None:
    alert = in_circles(world, spiel)
    with pytest.raises(UnknownAlertError):
        world.lookout.acknowledge("kreis:p1:gestern")
    # Eben verschwunden, während der Nutzer drückt: auch gut.
    spiel.user("Lass das")
    assert world.look() == []
    world.lookout.acknowledge(alert.id)


def test_what_cannot_be_saved_is_not_understood() -> None:
    team = Team()
    team.notes.locked = True
    [alert] = team.watch(MINUTES, FULL)
    with pytest.raises(PermissionError):
        team.lookout.acknowledge(alert.id)
    assert team.load(FULL) == [alert]


def test_a_backup_that_is_too_old(world: World) -> None:
    full = sentence("backup.full", folder="E:\\")
    begin = world.claude.now
    good = begin - timedelta(days=2, hours=23)
    world.safety = Safety(good, None)
    assert world.look() == []
    world.safety = Safety(good, full, begin)
    assert world.look() == []  # Einmal klappt es eben nicht.
    [alert] = world.look(timedelta(hours=1).total_seconds())
    assert (alert.office, alert.person, alert.since) == (None, None, good + timedelta(days=3))
    assert said(alert.text) == (
        "Die letzte gute Sicherung des Boards ist 3 Tage alt: im Ordner E:\\ ist kein Platz mehr."
    )
    [same] = world.look(timedelta(days=1).total_seconds())
    assert same.id == alert.id
    world.lookout.acknowledge(alert.id)
    assert world.look() == []
    world.open()  # Auch nach einem Neustart.
    assert world.look() == []
    world.safety = Safety(good + timedelta(days=1), full, begin)
    [other] = world.look(timedelta(days=1).total_seconds())  # Ein neuer Anlass.
    assert other.id != alert.id
    world.safety = Safety(world.claude.now)
    assert world.look() == []


def test_never_a_single_backup(world: World) -> None:
    begin = world.claude.now
    world.safety = Safety(None, sentence("backup.no_folder", folder="E:\\"), begin)
    [alert] = world.look()
    assert said(alert.text).startswith("Vom Board gibt es noch keine Sicherung: den Ordner E:")
    assert world.look() == [alert]
    world.safety = Safety()
    assert world.look() == []


def test_after_a_month_nobody_needs_to_remember() -> None:
    team = Team()
    team.notes.remembered = Remembered({"alt": BEGIN - REMEMBERED, "neu": BEGIN})
    [alert] = team.watch(MINUTES, FULL)
    team.lookout.acknowledge(alert.id)
    assert team.notes.remembered.understood == {"neu": BEGIN, alert.id: team.now}


@pytest.mark.parametrize("overload", [None, Overload(BEGIN, BEGIN + KEPT)])
def test_the_file_keeps_everything(tmp_path: Path, overload: Overload | None) -> None:
    pairs = {"0a1b": Pair("spiel", frozenset({"b.gd", "a.gd"}), BEGIN)}
    AlertsFile(tmp_path).save(Remembered({"kreis:p1:1": BEGIN}, overload, pairs))
    assert AlertsFile(tmp_path).load() == Remembered({"kreis:p1:1": BEGIN}, overload, pairs)


def test_a_file_from_before_the_overlaps_still_counts(tmp_path: Path) -> None:
    before = '{"verstanden": {"kreis:p1:1": "2026-12-28T10:00:00Z"}, "gedraenge": null}'
    (tmp_path / "warnungen.json").write_text(before, encoding="utf-8")
    assert AlertsFile(tmp_path).load().understood.keys() == {"kreis:p1:1"}


def test_a_broken_file_starts_again(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    (tmp_path / "warnungen.json").write_text("kaputt", encoding="utf-8")
    assert AlertsFile(tmp_path).load() == Remembered({})
    assert "warnungen.json" in caplog.text


def test_without_knowing_what_is_understood_nothing_is_claimed(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def locked(_file: AlertsFile) -> Remembered:
        raise PermissionError

    monkeypatch.setattr(AlertsFile, "load", locked)
    with pytest.raises(SourceError, match="nicht lesbar"):
        world.alerts.read()
