"""Was der Nutzer nach einem Meeting bestätigt, hört jeder, für den es gilt, einmal und leise
(docs/adr/0077-meeting-mit-moderator.md). Board und Briefkästen sind die echten Regeln."""

import logging
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.application.meeting import Meetings
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.meetings import Conclusion
from officorama.board.domain.reforms import Reform, ReformDraft
from officorama.board.domain.refusals import DamagedError, Reason, RefusedError
from officorama.board.domain.rule import Decision, Rule
from officorama.buero.application.commands import Commands
from officorama.buero.application.ruling import TRY_AGAIN, Ruling
from officorama.buero.domain.readings import Condition
from officorama.shared.language import Language, sentence
from officorama.steuerung.application.steering import Steering
from tests.unit.post import FakeEnclosures
from tests.unit.test_dispatching import World as DispatchWorld

EXAMINER = Actor("p", "Prüfer", "Prüfer")
CHANGE = ReformDraft(
    "Hol zuerst main", own="Konflikte", per="Karte", before=(("Kai", 2), ("Mole", 4))
)
HINT = "So arbeiten wir ab jetzt: Hol zuerst main."


class World(DispatchWorld):
    """`a` ist Spiel, `g` ist Grafik. Die Regel gilt für Grafik."""

    def __init__(self, folder: Path) -> None:
        self.mute: set[str] = set()
        super().__init__(folder)
        self.comes("g", "Grafik")

    def restart(self) -> None:
        super().restart()
        steering = Steering(self.post, FakeEnclosures(), self.clock, lambda: "geheim")
        commands = Commands(steering, lambda: (self.office,), self.people, mute=lambda: self.mute)
        self.ruling = Ruling(self.board, commands, self.readings, self.clock)

    def proposes(self, *roles: str) -> None:
        self.board.meetings.open("hafen")
        wanted = Conclusion("Konflikte kosten Zeit.", change=CHANGE, roles=roles or ("Grafik",))
        self.board.meetings.conclude("hafen", wanted, [], EXAMINER)

    def decides(self, decision: Decision = Decision.CONFIRM) -> None:
        self.board.meetings.decide("hafen", 1, decision, USER)

    def agrees(self, *roles: str) -> None:
        self.proposes(*roles)
        self.decides()

    def hears(self, who: str = "g") -> list[str]:
        return [letter.text for letter in self.letters(who)]

    @property
    def reform(self) -> Reform:
        return self.board.numbers.look("hafen").reforms[0].reform

    @property
    def rule(self) -> Rule:
        assert self.reform.rule
        return self.reform.rule

    def knows(self) -> list[str]:
        return [each.who.id for each in self.rule.reached]


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_only_whom_it_is_for_hears_it_quietly_and_it_counts_from_then_on(world: World) -> None:
    world.proposes()
    assert not world.ruling.tend()
    assert world.letters("g") == ()  # Ohne den Nutzer gilt nichts.

    world.decides()
    assert not world.ruling.tend()  # Zugestellt ist es noch nicht.
    world.ruling.tend()
    [letter] = world.letters("g")
    assert letter.quiet
    assert letter.text.startswith(HINT)
    assert (world.letters(), world.knows()) == ((), [])

    world.later(600)
    world.reads("g")
    assert world.ruling.tend()
    assert world.knows() == ["g"]
    assert world.reform.since == world.now  # Davor kann sie nichts bewirkt haben.
    assert not world.ruling.tend()
    assert len(world.hears()) == 1


def test_said_yes_the_lead_the_note_does_not_claim_the_user_did(world: World) -> None:
    lead = Actor("l", "Lotse", "Leitung")
    world.board.meetings.entrust("hafen", lead_decides=True)
    world.proposes()
    world.board.meetings.decide("hafen", 1, Decision.CONFIRM, lead)
    world.ruling.tend()
    world.ruling.tend()
    [text] = world.hears()
    assert text.startswith(HINT)
    assert "Die Leitung hat das nach dem Meeting bestätigt" in text
    assert "ändert nichts daran, was du darfst" in text


def test_who_comes_later_reads_it_in_the_entry_or_hears_it_then(world: World) -> None:
    world.agrees()
    world.comes("h", "Grafik")
    world.board.meetings.begun_by("hafen", world.actor("h"), {1})
    world.ruling.tend()
    assert (len(world.hears()), world.hears("h")) == (1, [])


def test_a_dropped_rule_is_taken_back_from_whoever_knew_it(world: World) -> None:
    world.comes("h", "Grafik")
    world.agrees()
    world.ruling.tend()
    world.reads("g")
    world.ruling.tend()
    world.decides(Decision.DROP)
    world.ruling.tend()
    assert world.hears("h") == []  # Hatte es noch nicht gelesen und erfährt gar nichts.
    assert world.hears()[1].startswith("Änderung 1 gilt nicht mehr: Hol zuerst main.")
    assert [each.id for each in world.rule.owed] == ["g"]
    world.reads("g")
    assert world.ruling.tend()
    assert world.rule.owed == ()
    assert not world.ruling.tend()


def test_after_a_restart_nobody_hears_it_twice(world: World) -> None:
    world.agrees()
    world.ruling.tend()
    world.office = replace(world.office, language=Language.ENGLISH)
    world.restart()
    world.ruling.tend()
    assert len(world.hears()) == 1
    world.reads("g")
    assert world.ruling.tend()
    assert world.knows() == ["g"]


def test_what_the_user_withdraws_does_not_come_back(world: World) -> None:
    world.agrees()
    world.ruling.tend()
    [letter] = world.letters("g")
    world.ruling.withdrawn("a", letter.id)
    world.commands.withdraw("g", letter.id)
    world.ruling.withdrawn("g", letter.id)
    world.ruling.tend()
    assert (world.hears(), world.knows()) == ([], [])
    world.board.meetings.spare("hafen", 1, "g")  # Zweimal ist wie einmal.
    assert world.rule.spared == ("g",)
    world.restart()
    world.ruling.tend()
    assert (world.hears(), world.knows()) == ([], [])
    # Der Einstieg sagt es trotzdem, und dann zählt es.
    world.board.meetings.begun_by("hafen", world.actor("g"), {1})
    assert world.knows() == ["g"]


def test_nor_does_a_withdrawn_note_that_it_is_over(world: World) -> None:
    world.agrees()
    world.board.meetings.reach("hafen", 1, [world.actor("g")])
    world.decides(Decision.DROP)
    world.ruling.tend()
    [letter] = world.letters("g")
    world.commands.withdraw("g", letter.id)
    world.ruling.withdrawn("g", letter.id)
    world.restart()
    world.ruling.tend()
    assert (world.hears(), world.rule.owed) == ([], ())


def test_if_the_board_cannot_note_it_it_holds_until_the_restart(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(*_: object) -> None:
        raise DamagedError(sentence("board.unreadable"))

    world.agrees()
    world.ruling.tend()
    [letter] = world.letters("g")
    world.commands.withdraw("g", letter.id)
    with monkeypatch.context() as patch:
        patch.setattr(Meetings, "spare", broken)
        world.ruling.withdrawn("g", letter.id)
    world.ruling.tend()
    assert world.hears() == []


def test_who_does_not_listen_is_left_alone(world: World) -> None:
    world.mute.add("g")
    world.set("g", mute=True)
    world.agrees()
    world.ruling.tend()
    assert world.hears() == []


def test_a_mailbox_that_fails_is_tried_again_after_a_while(world: World) -> None:
    world.agrees()
    world.post.broken.add("k-g")
    world.ruling.tend()
    world.post.broken.clear()
    world.ruling.tend()
    assert world.hears() == []
    world.now += TRY_AGAIN
    world.ruling.tend()
    assert len(world.hears()) == 1


@pytest.mark.parametrize("end", ["weg", "gelesen", "gestört"])
def test_who_leaves_in_between(world: World, monkeypatch: pytest.MonkeyPatch, end: str) -> None:
    world.agrees()
    world.ruling.tend()
    world.set("g", condition=Condition.AWAY)
    if end == "weg":
        world.post.remove("k-g")
        world.set("g", mailbox=None)
    elif end == "gelesen":  # Zwischen Nachsehen und Herausnehmen.
        world.reads("g")

        def not_yet(*_: object) -> bool:
            return False

        monkeypatch.setattr(world.post, "is_delivered", not_yet)
    else:
        world.post.broken.add("k-g")
    assert world.ruling.tend() is (end == "gelesen")
    assert world.knows() == (["g"] if end == "gelesen" else [])


def test_a_board_that_is_new_or_broken_stops_nobody(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    world.agrees()
    world.ruling.tend()
    world.reads("g")

    def unknown(*_: object) -> None:
        raise RefusedError(Reason.NO_CHANGE, number=1)

    with monkeypatch.context() as new:
        new.setattr(Meetings, "reach", unknown)
        assert world.ruling.tend()
        assert world.knows() == []
    assert world.ruling.tend()
    assert (world.knows(), len(world.hears())) == (["g"], 1)

    world.comes("h", "Grafik")
    world.ruling.tend()
    world.reads("h")

    def broken(*_: object) -> None:
        raise DamagedError(sentence("board.unreadable"))

    monkeypatch.setattr(Meetings, "reach", broken)
    with caplog.at_level(logging.WARNING):
        assert not world.ruling.tend()
    assert "Regeln weitergeben" in caplog.text


def test_changes_nobody_decided_in_a_meeting_are_no_rules(world: World) -> None:
    world.add()
    world.board.numbers.propose("hafen", CHANGE, EXAMINER)
    assert world.shown().board
    assert not world.ruling.tend()
    assert world.hears() == []
