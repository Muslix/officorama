"""Ein festes Team starten: einer nach dem anderen, nie zwei mit derselben Rolle (ADR 0039)."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest

from officorama.board.domain.actors import Actor
from officorama.buero.application.mustering import Mustering, SquadComingError, waited
from officorama.buero.application.starting import ON_THE_WAY, Starting
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.muster import PATIENCE, SHOWN_FOR, Muster
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.readings import Condition, Office
from officorama.buero.domain.squads import Squad, SquadMember, SquadRefusedError
from officorama.buero.domain.starting import Earlier
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.launch import (
    NetworkFolderError,
    NoClaudeError,
    StillRunningError,
    UnclearSessionsError,
    WindowOpenError,
)
from officorama.steuerung.domain.models import PRESET, ModelChoice
from tests.unit.offices import person
from tests.unit.test_starting import Scene, talk

SONNET = ModelChoice("sonnet", "medium")
ALL = Squad(
    "Alle",
    (
        SquadMember("Spiel", SONNET, task="Bau den Kran"),
        SquadMember("Grafik", resume=True),
        SquadMember("Leitung"),
        SquadMember("Tester"),
    ),
)
EVERYBODY = ("Leitung", "Spiel", "Grafik", "Tester")


class Stage(Scene):
    """Das Büro mit dem Team „Alle“; `now` geht nur weiter, wenn der Test es will."""

    def __init__(self) -> None:
        super().__init__()
        self.offices: tuple[Office, ...] = (replace(self.office, squads=(ALL,)),)
        self.starting = self.newly_opened()
        self.mustering = self.mustered()

    def newly_opened(self) -> Starting:
        return Starting(
            self.starts, lambda: self.offices, lambda: self.people, dict, lambda: self.now
        )

    def mustered(self) -> Mustering:
        return Mustering(self.starting, lambda: self.offices, dict, lambda: self.now)

    def begin(self, *roles: str) -> None:
        self.mustering.begin("hafen", "Alle", roles or EVERYBODY)

    def step(self, seconds: float = 1) -> None:
        self.now += timedelta(seconds=seconds)
        self.mustering.step()

    def comes(self, role: str) -> None:
        self.people = (*self.people, person(f"p-{role}", role=role))

    def calls(self, role: str, trouble: Trouble, name: str = "p-x") -> None:
        """Ihr Fenster ist bestellt, aber eine Sitzung ist darin nicht zu sehen."""
        terminal = Terminal(name, visible=False, since=self.now, trouble=trouble)
        caller = person(name, role=role, condition=Condition.WAITING_FOR_USER)
        self.people = (*self.people, replace(caller, terminal=terminal))

    @property
    def started(self) -> list[str | None]:
        return [role for _, role in self.starts.places]

    @property
    def stands(self) -> dict[str, str]:
        muster = self.mustering.shown().get("hafen")
        return {each.role: each.turnout.value for each in muster.recruits} if muster else {}

    def why(self, role: str) -> str | None:
        [why] = [each.why for each in self.mustering.shown()["hafen"].recruits if each.role == role]
        return why.key if why else None


@pytest.fixture
def stage() -> Stage:
    return Stage()


def test_the_lead_comes_first_and_the_next_waits_until_the_one_before_is_here(stage: Stage) -> None:
    stage.begin()
    assert stage.stands == dict.fromkeys(EVERYBODY, "wartet")
    assert list(stage.stands) == ["Leitung", "Spiel", "Grafik", "Tester"]
    for count, role in enumerate(EVERYBODY, 1):
        stage.step()
        stage.step()
        assert stage.started == list(EVERYBODY[:count])
        assert stage.stands[role] == "startet"
        stage.comes(role)
    stage.step()
    assert stage.stands == dict.fromkeys(EVERYBODY, "da")
    assert stage.starts.models == [PRESET, SONNET, PRESET, PRESET]
    assert stage.starts.assignments == ["", "Bau den Kran", "", ""]
    # Gelungenes steht noch einen Moment da und verschwindet dann von selbst.
    stage.step(SHOWN_FOR.total_seconds() - 1)
    assert stage.stands
    stage.step()
    assert stage.stands == {}


def test_whoever_does_not_report_holds_up_the_others_only_for_a_while(stage: Stage) -> None:
    stage.begin("Leitung", "Spiel")
    stage.step()
    stage.step(PATIENCE.total_seconds() - 1)
    assert stage.started == ["Leitung"]
    stage.step()
    assert stage.stands == {"Leitung": "still", "Spiel": "startet"}
    stage.comes("Leitung")
    stage.comes("Spiel")
    stage.step()
    assert stage.stands == {"Leitung": "da", "Spiel": "da"}


def test_two_are_here_already_and_one_cannot_start(stage: Stage) -> None:
    """Die anderen kommen trotzdem, und „Noch einmal“ gilt nur für den einen."""
    stage.comes("Leitung")
    stage.comes("Grafik")
    stage.begin()
    assert stage.stands["Leitung"] == stage.stands["Grafik"] == "war_da"
    stage.starts.fails = NoClaudeError()
    stage.step()
    assert (stage.stands["Spiel"], stage.why("Spiel")) == ("gescheitert", "muster.no_claude")
    stage.starts.fails = None
    stage.step()
    assert stage.started == ["Tester"]
    stage.comes("Tester")
    stage.step(SHOWN_FOR.total_seconds() * 2)
    assert stage.stands["Spiel"] == "gescheitert"  # bleibt, bis der Nutzer es gesehen hat
    for role in ("Spiel", "Tester", "Fremd"):
        stage.mustering.retry("hafen", role)
    assert stage.stands == {
        "Leitung": "war_da",
        "Spiel": "wartet",
        "Grafik": "war_da",
        "Tester": "da",
    }
    stage.step()
    assert stage.started == ["Tester", "Spiel"]


@pytest.mark.parametrize(
    ("error", "why"),
    [
        (StillRunningError(), "muster.still_running"),
        (WindowOpenError(), "muster.window_open"),
        (UnclearSessionsError(), "muster.unclear"),
        (NetworkFolderError(), "muster.network_folder"),
        (UnknownOfficeError(), "muster.no_folder"),
        (OSError("voll"), "muster.not_started"),
        (ValueError("unerwartet"), "muster.not_started"),
    ],
)
def test_whatever_goes_wrong_is_said_and_stops_nobody_else(
    stage: Stage, error: Exception, why: str
) -> None:
    stage.starts.fails = error
    stage.begin("Leitung", "Spiel")
    stage.step()
    assert (stage.stands["Leitung"], stage.why("Leitung")) == ("gescheitert", why)
    stage.starts.fails = None
    stage.step()
    assert stage.started == ["Spiel"]
    # Wer es gelesen hat, räumt es weg, aber nicht mittendrin.
    with pytest.raises(SquadComingError):
        stage.mustering.dismiss("hafen")
    stage.comes("Spiel")
    stage.step()
    stage.mustering.dismiss("hafen")
    assert stage.stands == {}
    stage.mustering.dismiss("hafen")


LOST = [(Trouble.FAILED, "terminal.failed"), (Trouble.MISSING, "terminal.missing")]


@pytest.mark.parametrize(("trouble", "why"), LOST)
@pytest.mark.parametrize("closed", [False, True])
def test_a_start_that_fails_in_the_background_says_why_and_can_be_repeated(
    stage: Stage, trouble: Trouble, why: str, *, closed: bool
) -> None:
    """Der Fehler kommt erst, wenn das Fenster schon bestellt ist (ADR 0037)."""
    stage.begin("Leitung", "Spiel")
    stage.step()
    stage.calls("Leitung", trouble)
    stage.step()
    assert (stage.stands["Leitung"], stage.why("Leitung")) == ("gescheitert", why)
    stage.step()
    assert stage.started == ["Leitung", "Spiel"]  # Die anderen warten deshalb nicht.
    stage.comes("Spiel")
    stage.step(SHOWN_FOR.total_seconds() - 15)
    if closed:  # Der Nutzer hat den Fehler gelesen und das Fenster zugemacht.
        stage.people = stage.people[1:]
    stage.mustering.retry("hafen", "Leitung")
    stage.step()
    assert stage.started == ["Leitung", "Spiel", "Leitung"]
    # Das alte Fenster ist vielleicht noch offen. Es sagt nichts über den neuen Versuch.
    stage.step()
    assert stage.stands == {"Leitung": "startet", "Spiel": "da"}
    stage.comes("Leitung")
    stage.step()
    assert stage.stands == {"Leitung": "da", "Spiel": "da"}


def test_the_second_try_can_fail_too(stage: Stage) -> None:
    stage.begin("Leitung")
    stage.step()
    stage.calls("Leitung", Trouble.FAILED, "p-1")
    stage.step()
    stage.mustering.retry("hafen", "Leitung")
    stage.step()
    stage.calls("Leitung", Trouble.FAILED, "p-2")
    stage.step()
    assert (stage.stands, stage.why("Leitung")) == ({"Leitung": "gescheitert"}, "terminal.failed")


def test_whoever_reports_first_and_fails_then_has_failed(stage: Stage) -> None:
    stage.begin("Leitung", "Spiel")
    stage.step()
    stage.comes("Leitung")
    stage.step()
    assert stage.stands["Leitung"] == "da"
    stage.people = ()
    stage.calls("Leitung", Trouble.FAILED)
    stage.step()
    assert stage.stands["Leitung"] == "gescheitert"


def test_a_question_in_the_terminal_is_no_failure(stage: Stage) -> None:
    """Dort läuft Claude Code. Ein zweiter Start wäre einer zu viel."""
    stage.begin("Leitung")
    stage.step()
    stage.now += PATIENCE
    stage.calls("Leitung", Trouble.SILENT)
    stage.step()
    assert stage.stands == {"Leitung": "still"}
    stage.mustering.retry("hafen", "Leitung")
    stage.now += ON_THE_WAY
    stage.mustering.dismiss("hafen")
    stage.begin("Leitung")
    assert (stage.stands, stage.started) == ({"Leitung": "war_da"}, ["Leitung"])


@pytest.mark.parametrize(("trouble", "_why"), LOST)
def test_a_failed_start_leaves_the_role_free_for_the_next_click(
    stage: Stage, trouble: Trouble, _why: str
) -> None:
    """Auch nach „Fertig“, und auch wenn das Büro inzwischen neu geöffnet wurde."""
    stage.begin("Leitung")
    stage.step()
    stage.calls("Leitung", trouble)
    stage.step()
    stage.mustering.dismiss("hafen")
    stage.starts.earlier_starts = {"Leitung": stage.now - timedelta(seconds=2)}
    for reopened in (False, True):
        if reopened:
            stage.starting = stage.newly_opened()
            stage.mustering = stage.mustered()
        assert not stage.starting.is_busy("hafen", "Leitung")
    stage.calls("Spiel", trouble, "p-y")
    stage.begin("Leitung")
    stage.step()
    assert stage.started == ["Leitung", "Leitung"]
    # Der neue Start ist unterwegs, da kommt kein dritter.
    assert stage.starting.is_busy("hafen", "Leitung")


def test_the_start_is_to_be_seen_at_every_moment(
    stage: Stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Der Stand geht hinaus, wann er will, auch während jemand nachsieht."""
    stage.begin("Leitung")
    seen, meanwhile = Muster.seen, list[bool]()

    def spied(muster: Muster, *facts: Any) -> Muster:
        meanwhile.append("hafen" in stage.mustering.shown())
        return seen(muster, *facts)

    monkeypatch.setattr(Muster, "seen", spied)
    stage.step()
    assert meanwhile == [True]


def test_cancelled_halfway_only_whoever_is_on_the_way_still_comes(stage: Stage) -> None:
    stage.begin()
    stage.step()
    stage.mustering.cancel("hafen")
    assert stage.stands == {
        "Leitung": "startet",
        "Spiel": "abgebrochen",
        "Grafik": "abgebrochen",
        "Tester": "abgebrochen",
    }
    stage.comes("Leitung")
    stage.step(60)
    stage.step()
    assert stage.started == ["Leitung"]
    assert stage.stands["Leitung"] == "da"
    for unknown in (
        lambda: stage.mustering.cancel("turm"),
        lambda: stage.mustering.retry("turm", "Spiel"),
        lambda: stage.mustering.dismiss("turm"),
    ):
        with pytest.raises(UnknownOfficeError):
            unknown()
    # Danach kommt auf einen neuen Klick der Rest.
    stage.begin()
    stage.step()
    assert stage.started == ["Leitung", "Spiel"]


def test_without_a_start_there_is_nothing_to_cancel_or_repeat(stage: Stage) -> None:
    stage.mustering.cancel("hafen")
    stage.mustering.retry("hafen", "Spiel")
    stage.step()
    assert (stage.stands, stage.started) == ({}, [])


def test_a_double_click_starts_nobody_twice(stage: Stage) -> None:
    stage.begin()
    with pytest.raises(SquadComingError):
        stage.begin()
    stage.step()
    with pytest.raises(SquadComingError):
        stage.begin()
    assert stage.started == ["Leitung"]


def test_whoever_was_started_by_hand_meanwhile_does_not_come_twice(stage: Stage) -> None:
    stage.begin("Leitung", "Spiel")
    stage.starting.start("hafen", "Leitung")
    stage.step()
    assert stage.stands["Leitung"] == "war_da"
    stage.comes("Spiel")
    stage.step()
    assert stage.stands == {"Leitung": "war_da", "Spiel": "war_da"}
    assert stage.started == ["Leitung"]


def test_after_a_restart_of_the_office_nothing_goes_on_by_itself(stage: Stage) -> None:
    stage.begin("Leitung", "Spiel")
    stage.step()
    # Neu geöffnet: Den Ablauf gibt es nicht mehr, wer eben startete, steht in personen.json.
    stage.starts.earlier_starts = {"Leitung": stage.now}
    stage.starting = stage.newly_opened()
    stage.mustering = stage.mustered()
    stage.step()
    assert (stage.stands, stage.started) == ({}, ["Leitung"])
    stage.begin("Leitung", "Spiel")
    assert stage.stands["Leitung"] == "war_da"
    stage.step()
    assert stage.started == ["Leitung", "Spiel"]
    # Kam sie doch nicht, darf sie nach einer Weile noch einmal.
    stage.now += ON_THE_WAY
    assert not stage.starting.is_busy("hafen", "Leitung")


def test_a_role_that_is_gone_does_not_start_and_says_so(stage: Stage) -> None:
    [office] = stage.offices
    stage.offices = (replace(office, roles=OfficeRoles(hidden=("Spiel",))),)
    stage.comes("Leitung")
    stage.begin("Leitung", "Spiel")
    stage.step()
    assert (stage.stands["Spiel"], stage.why("Spiel")) == ("gescheitert", "muster.no_role")
    assert stage.started == []


def test_the_last_conversation_goes_on_or_a_new_one_begins_and_says_so(stage: Stage) -> None:
    def begins(*talks: Earlier) -> tuple[str | None, bool]:
        stage.starts.talks = talks
        stage.people = ()
        stage.mustering = stage.mustered()
        stage.now += ON_THE_WAY
        stage.begin("Grafik")
        stage.step()
        [grafik] = stage.mustering.shown()["hafen"].recruits
        return stage.starts.started[-1][2], grafik.fresh

    assert begins(talk("neu", "Grafik"), talk("alt", "Grafik")) == ("neu", False)
    # Das neueste läuft noch, unter welchem Namen auch immer: Nie dasselbe Gespräch zweimal.
    stage.starts.live = {"neu"}
    assert begins(talk("neu", "Grafik"), talk("alt", "Grafik")) == ("alt", False)
    assert begins(talk("neu", "Grafik"), talk("s-1", "Spiel")) == (None, True)
    assert begins() == (None, True)


def test_a_conversation_that_vanishes_at_the_last_moment_begins_anew(
    stage: Stage, monkeypatch: pytest.MonkeyPatch
) -> None:
    answers: list[Iterable[Earlier]] = [[talk("weg", "Grafik")], []]

    def earlier(*_: object) -> Iterable[Earlier]:
        return answers.pop(0)

    monkeypatch.setattr(stage.starts, "earlier", earlier)
    stage.begin("Grafik")
    stage.step()
    assert stage.starts.started[-1][2] is None
    assert stage.mustering.shown()["hafen"].recruits[0].fresh


def test_what_cannot_begin_at_all_says_so_and_starts_nobody(stage: Stage) -> None:
    with pytest.raises(SquadRefusedError) as error:
        stage.begin("Fremd")
    assert error.value.why.key == "squad.nobody"
    with pytest.raises(SquadRefusedError) as error:
        stage.mustering.begin("hafen", "Gelöscht", EVERYBODY)
    assert error.value.why.key == "squad.unknown"
    with pytest.raises(UnknownOfficeError):
        stage.mustering.begin("turm", "Alle", EVERYBODY)
    [office] = stage.offices
    stage.offices = (replace(office, found=False),)
    with pytest.raises(NoFolderError):
        stage.begin()
    assert stage.stands == {}


def test_a_closed_office_ends_the_start(stage: Stage) -> None:
    stage.begin()
    stage.step()
    stage.offices = ()
    stage.step()
    assert (stage.stands, stage.started) == ({}, ["Leitung"])


def test_somebody_away_leaves_the_role_free(stage: Stage) -> None:
    stage.people = (person("p1", role="Leitung", condition=Condition.AWAY),)
    stage.begin("Leitung")
    stage.step()
    assert stage.started == ["Leitung"]


def test_dismissed_just_before_the_next_look(stage: Stage) -> None:
    stage.comes("Leitung")
    stage.begin("Leitung")
    reported = stage.starting.reported

    def seen(office: str) -> frozenset[str]:
        stage.mustering.dismiss(office)
        return reported(office)

    stage.starting.reported = seen
    stage.step()
    assert stage.stands == {}


def test_a_team_that_is_saved_nowhere_comes_the_same_way(stage: Stage) -> None:
    """So kommt am nächsten Tag das Team von gestern, und jeder löst den von gestern ab."""
    old = Actor("p-alt", "Kräne", "Spiel")
    squad = Squad("Gestern", (SquadMember("Spiel", task="Weiter.", relieves=old),))
    stage.mustering.bring("hafen", squad)
    with pytest.raises(SquadComingError):
        stage.mustering.bring("hafen", squad)
    stage.step()
    assert (stage.started, stage.starts.assignments) == (["Spiel"], ["Weiter."])
    assert stage.starts.relieved == [(old,)]
    with pytest.raises(UnknownOfficeError):
        stage.mustering.bring("werft", squad)


def test_waiting_does_not_follow_the_clock_of_the_computer() -> None:
    first = waited()
    assert timedelta() <= waited() - first < timedelta(seconds=5)
