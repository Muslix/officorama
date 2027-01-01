"""Jeder Übergang des Zustands: aus Sitzungsliste und Protokoll, mit dem Drehbuch gespielt."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.buero.domain.doing import Doing, doing
from officorama.buero.domain.readings import Activity, Condition, Pause
from officorama.shared.language import sentence
from officorama.sitzungen.adapters.transcript_files import TranscriptFiles
from officorama.sitzungen.application.following import Follower
from officorama.sitzungen.domain.journal import Work
from officorama.steuerung.domain.inquiry import Inquiry, Question
from officorama.steuerung.domain.post import Mailbox
from tests.claude import BEGIN, FakeClaude, FakeSession
from tests.unit.language import said

WORKING, WAITING, FREE = Condition.WORKING, Condition.WAITING_FOR_USER, Condition.FREE
ON_HOLD = Condition.ON_HOLD
QUESTION = {"questions": [{"question": "Rot oder blau?"}]}


class Stage:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.spiel = self.claude.session("s-1", "Spiel")
        files = TranscriptFiles(self.claude.projects, lambda path: path.open("rb"))
        self._follower = Follower(files, self.claude.clock)
        self.mailbox: Mailbox | None = None

    def now(self) -> Doing:
        [session] = self.claude.running()
        work = self._follower.read([session]).work.get("s-1", Work())
        return doing(session, work, self.mailbox)

    def holds(self) -> datetime:
        """Der Nutzer drückt „Hold“, nachdem der Zug zu Ende ist."""
        now = self.claude.clock()
        self.mailbox = Mailbox("k-1", BEGIN, hold=now, free=True)
        return now


@pytest.fixture
def stage(tmp_path: Path) -> Stage:
    return Stage(tmp_path)


def rests(spiel: FakeSession) -> None:
    spiel.finishes()
    spiel.register("idle")


def works(spiel: FakeSession) -> None:
    spiel.register("busy")
    spiel.user("Bau ein Tor")
    spiel.starts("t-1", "Edit", file_path="tor.gd")


def asks(spiel: FakeSession) -> None:
    spiel.register("busy")
    spiel.starts("frage", "AskUserQuestion", **QUESTION)


def needs_approval(spiel: FakeSession) -> None:
    spiel.register("waiting", waitingFor="permission prompt")


STEPS: dict[Condition, tuple[Callable[[FakeSession], None], ...]] = {
    FREE: (rests,),
    WORKING: (works,),
    WAITING: (asks, needs_approval),
}
TRANSITIONS = [
    (before, after)
    for start, firsts in STEPS.items()
    for end, seconds in STEPS.items()
    for before in firsts
    for after in seconds
    if start is not end
]


@pytest.mark.parametrize(
    ("before", "after"),
    TRANSITIONS,
    ids=[f"{one.__name__}-{other.__name__}" for one, other in TRANSITIONS],
)
def test_every_change_of_condition(
    stage: Stage, before: Callable[[FakeSession], None], after: Callable[[FakeSession], None]
) -> None:
    conditions = {step: name for name, steps in STEPS.items() for step in steps}
    before(stage.spiel)
    assert stage.now().condition is conditions[before]
    if before is asks:
        stage.spiel.ends("frage", "Rot")
    after(stage.spiel)
    assert stage.now().condition is conditions[after]


def test_a_tool_says_what_somebody_does_and_since_when(stage: Stage) -> None:
    stage.claude.play(5)
    works(stage.spiel)
    since = BEGIN + timedelta(seconds=5)
    assert stage.now() == Doing(
        WORKING, Activity.WRITING, sentence("doing.changes", what="tor.gd"), since=since
    )
    stage.claude.play(9)
    stage.spiel.ends("t-1")
    since = BEGIN + timedelta(seconds=9)
    assert stage.now() == Doing(WORKING, Activity.THINKING, sentence("doing.thinks"), since=since)


def test_the_list_knows_of_a_new_turn_before_the_transcript_does(stage: Stage) -> None:
    rests(stage.spiel)
    stage.claude.play(5)
    stage.spiel.register("busy")
    does = stage.now()
    assert (does.condition, does.activity) == (WORKING, Activity.THINKING)
    assert does.since == BEGIN + timedelta(seconds=5)


def test_a_turn_without_an_end_in_the_transcript_ends_with_the_list(stage: Stage) -> None:
    works(stage.spiel)
    stage.claude.play(5)
    stage.spiel.register("idle")
    assert stage.now() == Doing(FREE, since=BEGIN + timedelta(seconds=5))


def test_a_question_wins_over_a_running_tool(stage: Stage) -> None:
    works(stage.spiel)
    asks(stage.spiel)
    does = stage.now()
    assert (does.condition, does.activity, does.sentence, does.needs_approval) == (
        WAITING, Activity.NOTHING, "Rot oder blau?", False,
    )  # fmt: skip
    # Auch wenn Claude Code selbst es „Freigabe“ nennt, ist es eine Frage.
    needs_approval(stage.spiel)
    assert stage.now() == does


def test_an_approval_names_what_it_is_about(stage: Stage) -> None:
    works(stage.spiel)
    needs_approval(stage.spiel)
    does = stage.now()
    assert (said(does.sentence), does.needs_approval) == (
        "Braucht deine Freigabe: Ändert tor.gd",
        True,
    )


@pytest.mark.parametrize(
    ("reason", "sentence", "approval"),
    [
        ("sandbox request", "Braucht deine Freigabe", True),
        ("input needed", "Wartet im Terminal auf deine Antwort", False),
        ("dialog open", "Wartet im Terminal auf deine Antwort", False),
        ("etwas Neues", "Wartet im Terminal auf deine Antwort", False),
    ],
)
def test_waiting_counts_without_a_word_in_the_transcript(
    stage: Stage, reason: str, sentence: str, approval: bool
) -> None:
    """So auch bei Sitzungen, die das Büro nicht gestartet hat."""
    stage.spiel.register("waiting", waitingFor=reason)
    does = stage.now()
    assert (does.condition, said(does.sentence), does.needs_approval) == (
        WAITING,
        sentence,
        approval,
    )


def test_a_long_silent_test_is_work_and_never_waiting(stage: Stage) -> None:
    stage.spiel.user("Prüf das Tor")
    stage.spiel.starts("t-1", "Bash", command="godot --path game", description="Prüft das Tor")
    for hours in (0, 1, 5):
        stage.claude.play(hours * 3600)
        does = stage.now()
        assert (does.condition, does.activity) == (WORKING, Activity.TESTING)


def test_a_running_command_is_work_even_after_the_turn(stage: Stage) -> None:
    stage.spiel.user("Los")
    stage.spiel.finishes()
    stage.spiel.register("shell")
    does = stage.now()
    assert (does.condition, said(does.sentence)) == (WORKING, "Lässt einen Befehl laufen")


def test_an_unknown_status_counts_as_busy(stage: Stage) -> None:
    stage.spiel.finishes()
    stage.spiel.register("träumt")
    assert stage.now().condition is WORKING


def test_without_a_status_the_transcript_decides(stage: Stage) -> None:
    stage.spiel.register(None, updatedAt=None)
    assert stage.now() == Doing(FREE)
    works(stage.spiel)
    stage.spiel.register(None)
    assert stage.now().condition is WORKING
    asks(stage.spiel)
    stage.spiel.register(None)
    assert stage.now().condition is WAITING


def test_a_helper_goes_on_working_after_the_turn(stage: Stage) -> None:
    stage.spiel.user("Such das Tor")
    stage.spiel.helper("a1").starts("h-1", "Read", file_path="tor.gd")
    stage.spiel.finishes(helpers=1)
    stage.spiel.register("idle")
    does = stage.now()
    assert (does.condition, said(does.sentence)) == (WORKING, "Liest tor.gd")
    rests(stage.spiel)
    assert stage.now().condition is FREE


def test_who_rests_stands_still_as_soon_as_hold_is_pressed(stage: Stage) -> None:
    rests(stage.spiel)
    stage.claude.play(600)
    pressed = stage.holds()
    does = stage.now()
    assert (does.condition, does.pause, does.since) == (ON_HOLD, Pause.STOPPED, pressed)


def test_a_command_after_the_turn_has_to_end_before_a_hold_stands(stage: Stage) -> None:
    stage.spiel.user("Los")
    stage.spiel.finishes()
    stage.spiel.register("shell")
    stage.claude.play(600)
    stage.holds()
    does = stage.now()
    assert (does.condition, does.pause) == (WORKING, Pause.STOPPING)
    assert said(does.sentence) == "Hält an … Lässt einen Befehl laufen"
    stage.claude.play(1200)
    stage.spiel.register("idle")
    does = stage.now()
    assert (does.condition, does.pause) == (ON_HOLD, Pause.STOPPED)
    assert does.since == stage.claude.clock()


def test_a_helper_has_to_end_before_a_hold_stands(stage: Stage) -> None:
    stage.spiel.user("Such das Tor")
    stage.spiel.helper("a1").starts("h-1", "Read", file_path="tor.gd")
    stage.spiel.finishes(helpers=1)
    stage.spiel.register("idle")
    stage.claude.play(600)
    pressed = stage.holds()
    does = stage.now()
    assert (does.condition, does.pause) == (WORKING, Pause.STOPPING)
    assert said(does.sentence) == "Hält an … Liest tor.gd"
    stage.claude.play(1200)
    rests(stage.spiel)
    does = stage.now()
    assert (does.condition, does.pause) == (ON_HOLD, Pause.STOPPED)
    assert does.since
    assert does.since > pressed


def test_an_inquiry_for_the_office_is_a_question_until_the_hook_takes_it_back(
    stage: Stage,
) -> None:
    works(stage.spiel)
    now = stage.claude.clock()
    questions = (Question("Rot oder weiß?"), Question("Wo?"))
    inquiry = Inquiry("f-1", questions, now)
    stage.mailbox = Mailbox("k-1", BEGIN, inquiry=inquiry)
    assert stage.now() == Doing(WAITING, sentence="Rot oder weiß?", since=now, inquiry=inquiry)
    # „Hold“ nimmt dem Nutzer die Frage nicht weg.
    stage.mailbox = Mailbox("k-1", BEGIN, inquiry=inquiry, hold=now)
    does = stage.now()
    assert (does.condition, does.pause, does.inquiry) == (WAITING, Pause.STOPPING, inquiry)
    stage.mailbox = Mailbox("k-1", BEGIN)
    does = stage.now()
    assert (does.condition, does.inquiry) == (WORKING, None)


def test_an_inquiry_left_behind_does_not_keep_anybody_waiting(stage: Stage) -> None:
    """Der Hook wurde abgewürgt und konnte sie nicht mehr zurücknehmen."""
    inquiry = Inquiry("f-1", (Question("Rot oder weiß?"),), stage.claude.clock())
    stage.claude.play(600)
    rests(stage.spiel)
    stage.mailbox = Mailbox("k-1", BEGIN, inquiry=inquiry)
    does = stage.now()
    assert (does.condition, does.inquiry) == (FREE, None)


@pytest.mark.parametrize("status", ["idle", "busy", "shell"])
def test_what_an_ended_process_left_open_is_over(stage: Stage, status: str) -> None:
    """Mitten im Zug beendet, mit offener Frage und einem Helfer, und später fortgesetzt."""
    stage.spiel.user("Los")
    stage.spiel.helper("a1").starts("h-1", "Read", file_path="tor.gd")
    asks(stage.spiel)
    assert stage.now().condition is WAITING
    stage.spiel.quits()
    stage.spiel.entry.unlink()
    stage.claude.play(3600)
    stage.spiel.resumes()
    stage.spiel.register(status)
    does = stage.now()
    assert does.condition is (FREE if status == "idle" else WORKING)
    assert "tor.gd" not in said(does.sentence)
