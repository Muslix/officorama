"""Welcher Briefkasten gehört zu welcher Sitzung, und wann ist er überflüssig?"""

from datetime import timedelta
from itertools import count
from pathlib import Path

import pytest

from officorama.steuerung.application.steering import Released, Steering, release_all
from officorama.steuerung.domain.clearing import Clearing
from officorama.steuerung.domain.inquiry import (
    AnsweredError,
    Inquiry,
    Option,
    Question,
    Reply,
    UnfitReplyError,
)
from officorama.steuerung.domain.post import introduction, text_length
from tests.claude import BEGIN, FakeClaude, FakeSession
from tests.unit.post import FakeEnclosures, FakeMailboxes


class Scene:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.post = FakeMailboxes()
        self.open()

    def open(self) -> None:
        """Startet das Büro, auch noch einmal: Es weiß dann nichts mehr von vorhin."""
        secrets = count(1)
        self.steering = Steering(
            self.post, FakeEnclosures(), self.claude.clock, lambda: f"k-{next(secrets)}"
        )

    def look(self, after: float = 1, *, complete: bool = True) -> dict[int, str]:
        """Eine Runde, so viele Sekunden nach der vorigen: je Prozess sein Briefkasten."""
        self.claude.now += timedelta(seconds=after)
        living = [each for each in self.claude.running() if each.pid in self.claude.processes]
        found = self.steering.look(living, complete=complete)
        return {pid: mailbox.id for pid, mailbox in found.items()}


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path)


@pytest.fixture
def spiel(scene: Scene) -> FakeSession:
    """Vom Büro gestartet und schon einmal gemeldet."""
    session = scene.claude.session("s-1", "Spiel")
    scene.post.reports("k-1", session="s-1")
    assert scene.look() == {session.pid: "k-1"}
    return session


def test_every_start_has_its_own_mailbox_and_password(scene: Scene) -> None:
    first, second = scene.steering.prepare({}), scene.steering.prepare({})
    assert (first.mailbox, first.settings, second.mailbox) == ("k-1", Path("k-2"), "k-3")
    assert "[Büro k-2]" in first.introduction
    assert "[Büro k-4]" in second.introduction


def test_the_introduction_survives_every_shell() -> None:
    """`claude.cmd` liest Anführungszeichen, `&` und `%` anders, ein Umbruch beendet den Befehl."""
    text = introduction("0a1b")
    assert not set(text) & set("\"'&%|<>^!`$\n")


def test_only_sessions_with_a_mailbox_can_be_steered(scene: Scene, spiel: FakeSession) -> None:
    scene.claude.session("s-9", "Von Hand gestartet")
    assert scene.look() == {spiel.pid: "k-1"}
    assert scene.steering.everyone() == ("k-1",)


def test_a_request_to_clear_is_for_one_conversation_and_has_its_own_name(
    scene: Scene, spiel: FakeSession
) -> None:
    looked = scene.claude.now
    first = scene.steering.clear("k-1", spiel.id, looked)
    second = scene.steering.clear("k-1", spiel.id, looked, "Nimm Karte 18")
    assert first != second
    assert scene.post.clearings["k-1"] == Clearing(second, "s-1", looked, "Nimm Karte 18")


def test_a_request_to_leave_is_for_one_conversation(scene: Scene, spiel: FakeSession) -> None:
    looked = scene.claude.now
    order = scene.steering.leave("k-1", spiel.id, looked)
    assert scene.post.leavings["k-1"] == Clearing(order, "s-1", looked)
    scene.steering.stay("k-1")
    assert scene.post.leavings == {}


def test_a_request_to_lift_a_marking_names_it(scene: Scene, spiel: FakeSession) -> None:
    scene.steering.unmark("k-1", "m-1")
    assert scene.post.unmarked == [("k-1", "m-1")]


@pytest.mark.parametrize("told_first", ["hook", "list"])
def test_clear_keeps_the_mailbox_whoever_knows_first(
    scene: Scene, spiel: FakeSession, told_first: str
) -> None:
    def hook() -> None:
        scene.post.reports("k-1", session="s-2")

    steps = [hook, lambda: spiel.clears("s-2")]
    for step in steps if told_first == "hook" else reversed(steps):
        step()
        assert scene.look() == {spiel.pid: "k-1"}


def test_a_mailbox_goes_a_minute_after_its_session(scene: Scene, spiel: FakeSession) -> None:
    spiel.quits()
    assert scene.look() == {}
    assert scene.steering.everyone() == ()
    scene.look(60)
    assert "k-1" in scene.post.boxes
    scene.look(1)
    assert scene.post.boxes == {}


def test_the_post_shows_every_mailbox_there_still_is(scene: Scene, spiel: FakeSession) -> None:
    letter = scene.steering.write("k-1", "Hallo")
    scene.look()
    spiel.quits()
    scene.look()
    [waiting] = (scene.steering.post() or {})["k-1"]
    assert (waiting.id, waiting.delivered) == (letter, None), "auch wenn niemand mehr da ist"
    scene.look(61)
    assert scene.steering.post() == {}


def test_nobody_knows_the_post_while_it_cannot_be_read(scene: Scene, spiel: FakeSession) -> None:
    assert scene.steering.post() == {"k-1": ()}
    scene.post.unreadable = True
    with pytest.raises(PermissionError):
        scene.look()
    assert scene.steering.post() is None
    scene.post.unreadable = False
    assert scene.look() == {spiel.pid: "k-1"}
    assert scene.steering.post() == {"k-1": ()}
    scene.open()
    assert scene.steering.post() is None, "noch nicht gelesen"


def test_a_short_gap_in_the_list_takes_nothing_away(scene: Scene, spiel: FakeSession) -> None:
    process = scene.claude.processes.pop(spiel.pid)
    scene.look(50)
    scene.claude.processes[spiel.pid] = process
    assert scene.look() == {spiel.pid: "k-1"}
    del scene.claude.processes[spiel.pid]
    scene.look(50)
    assert "k-1" in scene.post.boxes  # Die Minute beginnt von vorn.


def test_a_list_that_cannot_be_read_ends_nobody(scene: Scene, spiel: FakeSession) -> None:
    spiel.entry.unlink()
    for _ in range(3):
        assert scene.look(3600, complete=False) == {}
    assert "k-1" in scene.post.boxes


def test_what_ended_while_the_office_was_closed_is_cleaned_up(
    scene: Scene, spiel: FakeSession
) -> None:
    spiel.quits()
    scene.open()
    scene.look()
    scene.look(61)
    assert scene.post.boxes == {}


def test_resumed_by_hand_it_has_no_hooks_and_no_mailbox(scene: Scene, spiel: FakeSession) -> None:
    """Dieselbe Kennung, aber ein Prozess, der erst nach der letzten Meldung begann."""
    spiel.quits()
    scene.claude.play(10)
    spiel.resumes()
    assert scene.look() == {}
    scene.open()  # Auch wenn das Büro den alten Prozess nie gesehen hat.
    assert scene.look() == {}


def test_a_start_may_take_a_day(scene: Scene) -> None:
    """Im Terminal steht vielleicht noch die Frage, ob dem Ordner vertraut wird."""
    scene.steering.prepare({})
    scene.look(23 * 3600)
    assert "k-1" in scene.post.boxes
    scene.look(2 * 3600)
    assert scene.post.boxes == {}


def test_release_all_works_without_knowing_who_runs(scene: Scene) -> None:
    for name in ("k-1", "k-2", "k-3"):
        scene.post.reports(name)
    scene.post.hold("k-1")
    scene.post.hold("k-3")
    assert release_all(scene.post) == Released(2)
    assert [box.hold for box in scene.post.boxes.values()] == [None] * 3
    assert release_all(scene.post) == Released()


def test_one_hold_that_is_stuck_does_not_keep_the_others(scene: Scene) -> None:
    for name in ("k-1", "k-2", "k-3"):
        scene.post.reports(name)
        scene.post.hold(name)
    scene.post.broken.add("k-1")
    assert release_all(scene.post) == Released(2, failed=1)
    assert [name for name, box in scene.post.boxes.items() if box.hold] == ["k-1"]


def test_only_the_open_inquiry_takes_an_answer(scene: Scene) -> None:
    scene.post.reports("k-1")
    with pytest.raises(AnsweredError):
        scene.steering.answer("k-1", "f-1", [Reply((0,))])
    question = Question("Rot oder weiß?", options=(Option("Rot"), Option("Weiß")))
    scene.post.reports("k-1", inquiry=Inquiry("f-2", (question,), BEGIN))
    with pytest.raises(AnsweredError):
        scene.steering.answer("k-1", "f-1", [Reply((0,))])
    with pytest.raises(UnfitReplyError):
        scene.steering.answer("k-1", "f-2", [])
    assert scene.post.answered == {}
    scene.steering.answer("k-1", "f-2", [Reply((1,))])
    assert scene.post.answered == {"f-2": {"Rot oder weiß?": "Weiß"}}


def test_length_counts_like_claude_code() -> None:
    assert [text_length(text) for text in ("", "Tür", "🚀")] == [0, 3, 2]


def test_a_failed_start_gives_its_mailbox_back(scene: Scene) -> None:
    scene.steering.discard(scene.steering.prepare({}).mailbox)
    assert scene.post.boxes == {}
