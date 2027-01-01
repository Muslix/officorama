"""Eine Sitzung hat etwas abgeholt und rührt sich nicht, oder in ihrem Terminal ist etwas markiert
(Spec 8, TB-173)."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.buero.domain.readings import Condition, Person
from officorama.buero.domain.state import Notice, NoticeKind, Readings, assemble
from officorama.steuerung.application.backstage import MARKED_AFTER
from officorama.steuerung.domain.post import BEGINS_WITHIN, Letter, Marking
from officorama.steuerung.ports.terminals import Background
from tests.claude import FakeSession
from tests.unit.language import said
from tests.unit.test_people import GAME, World

SECOND = timedelta(seconds=1)


class Scene(World):
    """„Spiel“ ist fertig und frei, und das Büro hat sie im Hintergrund gestartet."""

    def __init__(self, home: Path) -> None:
        super().__init__(home)
        self.orders.write(
            "k-1", "", [], "", None, Background("s-1", self.claude.now, "Spiel", "Ende")
        )
        self.computer.consoles[70] = False
        self.orders.reports("k-1", window=70, held=True)
        self.spiel: FakeSession = self.claude.session("s-1", "Spiel")
        self.spiel.user("Bau ein Tor")
        self.spiel.says("Fertig.")
        self.spiel.finishes()
        self.spiel.register("idle")
        self.post.reports("k-1", session="s-1", free=True, freed=self.claude.now)
        self.see()

    def later(self, time: timedelta) -> None:
        self.claude.now += time

    def fetches(self, *words: str, quiet: bool = False) -> datetime:
        """Ihr Wächter holt ab, was das Büro schrieb. Wann, sagt der Briefkasten."""
        self.later(SECOND)
        now = self.claude.now
        box = self.post.boxes["k-1"]
        new = [
            Letter(f"{len(box.letters) + number}", text, now, delivered=now, quiet=quiet)
            for number, text in enumerate(words, 1)
        ]
        self.post.reports("k-1", letters=(*box.letters, *new))
        return now

    def see(self) -> Person:
        """Was jetzt gilt, ohne dass Zeit vergeht."""
        self.later(-SECOND)
        return self.look()["Spiel"]

    def notices(self) -> tuple[Notice, ...]:
        readings = Readings((GAME,), self.people, checkouts={GAME.id: None})
        return assemble(self.claude.now, readings, ()).for_you


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path)


def test_fetched_and_no_turn_for_two_minutes(scene: Scene) -> None:
    fetched = scene.fetches("Nimm Grün")
    scene.later(BEGINS_WITHIN - SECOND)
    person = scene.see()
    assert (person.condition, person.untouched, person.stuck) == (Condition.FREE, ("1",), ())
    assert scene.notices() == ()
    scene.later(SECOND)
    assert scene.see().stuck == ("1",)
    [notice] = scene.notices()
    assert (notice.kind, notice.person, notice.since) == (
        NoticeKind.TERMINAL, person.id, fetched,
    )  # fmt: skip
    assert "Esc" in said(notice.text)
    # Der Nutzer drückt dort Esc, und sie beginnt ihren Zug: Der Hook nimmt `frei` weg.
    scene.post.reports("k-1", free=False, freed=None)
    person = scene.see()
    assert (person.untouched, person.stuck, scene.notices()) == ((), (), ())


def test_a_turn_begins_just_before_the_deadline(scene: Scene) -> None:
    scene.fetches("Nimm Grün")
    scene.later(BEGINS_WITHIN - SECOND)
    scene.post.reports("k-1", free=False, freed=None)
    scene.see()
    scene.later(timedelta(minutes=5))
    # Die Sitzungsliste nennt sie vielleicht noch frei. Ihr Hook weiß es besser.
    assert scene.see().stuck == ()
    scene.post.reports("k-1", free=True, freed=scene.claude.now)
    scene.later(timedelta(minutes=5))
    assert (scene.see().stuck, scene.notices()) == ((), ())


def test_a_turn_only_the_transcript_knows_counts_too(scene: Scene) -> None:
    scene.fetches("Nimm Grün")
    scene.later(SECOND)
    scene.spiel.user("Nimm Grün")
    scene.spiel.says("Ist grün.")
    scene.spiel.finishes()
    scene.later(BEGINS_WITHIN)
    assert scene.see().stuck == ()


def test_whoever_ends_no_longer_stands_still(scene: Scene) -> None:
    scene.fetches("Nimm Grün")
    scene.later(BEGINS_WITHIN)
    assert scene.see().stuck
    scene.spiel.quits()
    person = scene.see()
    assert (person.condition, person.untouched, person.stuck) == (Condition.AWAY, (), ())
    assert scene.notices() == ()


def test_on_hold_nobody_has_to_move(scene: Scene) -> None:
    scene.fetches("Nimm Grün")
    scene.post.reports("k-1", hold=scene.claude.now)
    scene.later(BEGINS_WITHIN)
    assert (scene.see().stuck, scene.notices()) == ((), ())
    scene.post.reports("k-1", hold=None)
    assert scene.see().stuck == ("1",)


def test_a_restart_of_the_office_forgets_nothing(scene: Scene) -> None:
    fetched = scene.fetches("Nimm Grün")
    scene.later(timedelta(minutes=1))
    scene.see()
    scene.open()
    assert scene.see().stuck == ()
    scene.later(timedelta(minutes=1))
    assert scene.see().stuck == ("1",)
    [before] = scene.notices()
    scene.open()
    scene.see()
    [after] = scene.notices()
    assert (after, after.since) == (before, fetched)


def test_two_messages_at_once_are_one_call(scene: Scene) -> None:
    scene.fetches("Nimm Grün", "Oder Blau")
    scene.later(BEGINS_WITHIN)
    assert scene.see().stuck == ("1", "2")
    [first] = scene.notices()
    scene.fetches("Und Rot")
    scene.later(BEGINS_WITHIN)
    assert scene.see().stuck == ("1", "2", "3")
    assert scene.notices() == (first,)


def test_what_came_before_the_last_turn_or_wakes_nobody_does_not_count(scene: Scene) -> None:
    scene.fetches("Nimm Grün")
    scene.later(SECOND)
    scene.post.reports("k-1", freed=scene.claude.now)
    scene.fetches("Nur ein Hinweis", quiet=True)
    scene.later(BEGINS_WITHIN)
    person = scene.see()
    assert (person.untouched, person.stuck) == ((), ())


def test_a_marking_shows_after_a_few_seconds_but_calls_nobody(scene: Scene) -> None:
    def marked() -> str | None:
        person = scene.see()
        assert person.terminal
        return person.terminal.marked

    scene.post.reports("k-1", marking=Marking("m-1", scene.claude.now))
    scene.later(MARKED_AFTER - SECOND)
    assert marked() is None
    scene.later(SECOND)
    assert marked() == "m-1"
    # Vielleicht kopiert der Nutzer gerade etwas.
    assert scene.notices() == ()
    scene.fetches("Nimm Grün")
    scene.later(BEGINS_WITHIN)
    scene.see()
    [notice] = scene.notices()
    assert "markiert" in said(notice.text)
    # Ohne sein Startskript weiß niemand, ob die Meldung noch stimmt.
    scene.orders.reports("k-1", held=False)
    assert marked() is None


def test_nobody_gets_the_marking_of_another_window(scene: Scene) -> None:
    box = scene.post.boxes.pop("k-1")
    marking = Marking("m-1", scene.claude.now)
    scene.post.boxes["k-2"] = replace(box, id="k-2", marking=marking)
    scene.later(MARKED_AFTER)
    person = scene.see()
    assert person.terminal is None or person.terminal.marked is None
