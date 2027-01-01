"""Das Meeting zum Feierabend: Der Prüfer hält es allein am Board, dann gehen alle
(docs/adr/0069, docs/adr/0077-meeting-mit-moderator.md)."""

from collections.abc import Mapping
from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

import pytest

from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.meeting import Meetings
from officorama.board.domain.actors import Actor
from officorama.board.domain.meetings import Conclusion, running
from officorama.board.domain.meetings import Meeting as Past
from officorama.board.domain.meetings import Stage as Held
from officorama.board.domain.observations import ObservationDraft, Way
from officorama.board.domain.reforms import ReformDraft
from officorama.board.domain.refusals import DamagedError, RefusedError
from officorama.board.domain.tally import EMPTY
from officorama.buero.adapters.demo_board import DemoBoard
from officorama.buero.adapters.evening_json import evening_as_json, evening_from
from officorama.buero.application.evening import Choice, Evenings, Plan
from officorama.buero.application.evening_meeting import COMES, LIMIT, plays_for
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.evening import EXPIRES, Evening, Meeting, MeetingStage
from officorama.buero.domain.homeward import PATIENCE, Stage
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.signals import Broken
from officorama.buero.domain.starting import NoStartsError
from officorama.buero.domain.state import State
from officorama.shared.language import Language, sentence, speaking
from officorama.shared.roles import EXAMINER, LEAD
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.launch import NoClaudeError
from officorama.team.domain.team import Job, Review, Speech, SpeechKind
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.test_evening import ALL, LEADS, MAIN_TREE, MINUTE, Scene, signals_of

SECOND = timedelta(seconds=1)
CHAIRS = "du leitest es allein"
TEAM = tuple(Job(role, "") for role in ("Leitung", "Spiel", "Grafik", "Prüfer"))


class Meet(Scene):
    """Dasselbe Büro mit Team und einem Meeting von gestern."""

    def __init__(self) -> None:
        self.assignments: list[tuple[str, str]] = []
        self.refusal: Exception | None = None
        self.lost: dict[str, Trouble] = {}
        self.clock = NOON
        self.starts = True
        self.sheets = DemoBoard()
        self.completed: tuple[datetime, ...] = ()
        """Wann am Board etwas fertig wurde."""
        self.at_board = Board(self.sheets, lambda: self.now)
        self.counting = Counting(self.sheets)
        super().__init__()
        speeches = (Speech(LEAD, SpeechKind.CHANGE, "Kürzer."),)
        review = Review(1, "", "Kürzer.", speeches, self.now)
        self.team = replace(self.team, review=review)
        self.founds()

    def founds(self, *, adopted: bool = True) -> None:
        roles = OfficeRoles(own=TEAM if adopted else (), adopted=adopted)
        self.office = replace(self.office, roles=roles)

    def state(self) -> State:
        board = self.counting.tallies().get("hafen", EMPTY)
        self.board = replace(
            EMPTY,
            running_meeting=board.running_meeting,
            held_meeting=board.held_meeting,
            rules=board.rules,
            proposal=board.proposal,
            lead_decides=board.lead_decides,
            completed=self.completed,
        )
        return super().state()

    def open(self) -> None:
        self.evenings = Evenings(
            self,  # pyright: ignore[reportArgumentType]
            self.commands,
            lambda: self.late or self.state(),
            lambda: self.now,
            german,
            lambda: None,
            starting=self if self.starts else None,  # pyright: ignore[reportArgumentType]
            board=self.at_board,
            clock=lambda: self.clock,
        )

    # Was `Starting` kann

    def start(self, office: str, role: str, *, assignment: str) -> None:
        self.assignments.append((role, assignment))
        if self.refusal:
            raise self.refusal

    def failures(self, office: str) -> Mapping[str, Trouble]:
        return self.lost

    # Was geschieht

    def meets(self) -> None:
        plan = Plan(tuple(self.members), ALL, LEADS, 30, home=True, meeting=True)
        self.evenings.begin("hafen", plan)

    def all_hand_over(self) -> None:
        self.finishes(*[who for who in ("spiel", "grafik", "leitung") if who in self.members])

    def comes(self, *, assigned: bool = False) -> None:
        """Der Prüfer ist da und hat sofort angefangen, mit `assigned` liegt sein Auftrag noch im
        Briefkasten."""
        self.members["pruefer"] = replace(
            self.members["spiel"],
            id="pruefer",
            name="Prüfer",
            role=EXAMINER,
            condition=Condition.WORKING,
            since=self.now,
            mailbox="pruefer",
            sessions=("s-pruefer",),
            terminal=Terminal("pruefer", False, self.now, clears=True, leaves=True),
        )
        self.post.reports("pruefer", session="s-pruefer")
        if assigned:
            [(_, words)] = self.assignments
            self.commands.write("pruefer", words)

    def tends(self, times: int = 1) -> None:
        for _ in range(times):
            self.now += SECOND
            self.evenings.tend()

    def concludes(
        self, summary: str = "Nichts Neues.", *, who: str = "pruefer", change: str = ""
    ) -> None:
        chair = self.members[who]
        by = Actor(who, chair.name, chair.role)
        draft = ReformDraft(change, own="Rückfragen", per="Karte", before=(("Kran", 4),))
        wanted = Conclusion(summary, change=draft if change else None)
        self.at_board.meetings.conclude("hafen", wanted, [], by)

    def holds_it(
        self, summary: str = "Nichts Neues.", *, who: str = "pruefer", change: str = ""
    ) -> None:
        """Liest den Auftrag, trägt das Ergebnis ein, übergibt und ist frei."""
        self.reads(who)
        self.now += MINUTE
        self.concludes(summary, who=who, change=change)
        self.finishes(who)

    def stages_at_board(self) -> list[Held]:
        return [each.stage for each in self.at_board.meetings.every("hafen")]

    def until_measuring(self) -> None:
        self.meets()
        self.all_hand_over()
        self.tends()
        self.comes()
        self.tends()

    @property
    def evening(self) -> Evening:
        assert self.office.evening
        return self.office.evening

    @property
    def meeting(self) -> Meeting:
        assert self.evening.meeting
        return self.evening.meeting

    def everyone_leaves(self) -> list[str]:
        """Wer in welcher Reihenfolge geht, eine Runde nach der anderen."""
        order: list[str] = []
        for _ in range(3 * len(self.members)):
            self.tends()
            gone = self.goes_if_asked()
            assert len(gone) <= 1, gone
            order += gone
            if gone:
                self.now += PATIENCE
        self.tends()
        return order


@pytest.fixture
def scene() -> Meet:
    return Meet()


def test_the_examiner_holds_it_alone_then_everyone_goes_home(scene: Meet) -> None:
    scene.meets()
    scene.finishes("spiel")
    scene.tends()
    assert (scene.meeting.stage, scene.assignments) == (MeetingStage.WAITING, [])
    assert scene.post.leavings == {}  # Bis nach dem Meeting geht niemand.

    scene.finishes("grafik", "leitung")
    scene.tends(3)
    assert scene.meeting.stage is MeetingStage.CHECKING
    [(role, assignment)] = scene.assignments
    assert (role, CHAIRS in assignment) == (EXAMINER, True)
    assert scene.stages_at_board() == [Held.RUNNING]

    scene.comes()
    scene.tends(2)
    assert scene.way("pruefer").missing
    scene.holds_it()
    scene.tends()
    assert scene.meeting.stage is MeetingStage.HELD
    assert scene.words("leitung") == [LEADS]  # Von ihr braucht es nichts mehr.
    review = scene.state().offices[0].team
    assert review
    assert review.review
    assert review.review.number == 2  # Zählt weiter, wo `RUECKBLICK.md` aufhörte.
    scene.tends(2)
    assert scene.post.leavings == {}  # Die Seite spielt es noch vor.

    scene.clock += plays_for(review.review)
    order = scene.everyone_leaves()
    assert (sorted(order[:-1]), order[-1]) == (["grafik", "pruefer", "spiel"], "leitung")
    assert scene.evening.over


def test_what_lies_in_the_main_folder_never_holds_up_the_examiner(scene: Meet) -> None:
    """Er ändert keine Dateien, also gehört dort auch keine ihm."""
    scene.meets()
    scene.all_hand_over()
    scene.tends(2)
    scene.comes()
    scene.is_("pruefer", folder="D:\\Hafen")
    scene.is_("spiel", folder="D:\\Hafen")
    del scene.trees["spiel"]
    scene.main = replace(MAIN_TREE, changed=2)
    scene.tends()
    scene.holds_it()
    scene.tends()
    assert (scene.way("pruefer").unclear, len(scene.way("spiel").unclear)) == ((), 1)


@pytest.mark.parametrize(
    "words",
    [
        "evening.wrap_up",
        "evening.text_examiner",
    ],
)
@pytest.mark.parametrize("language", list(Language))
def test_whoever_hands_over_hears_that_it_belongs_on_the_board(
    words: str, language: Language
) -> None:
    text = speaking(language)(sentence(words))
    _, ends = text.split("`uebergabe`")
    assert "`melden`" in text
    assert "UEBERGABE.md" not in text
    # Was danach noch committet würde, stünde nicht mehr darin, und der Abend endete nie.
    assert "ommit" not in ends


def test_an_examiner_who_is_there_already_gets_a_message(scene: Meet) -> None:
    scene.comes()
    scene.meets()
    scene.all_hand_over()
    scene.finishes("pruefer")
    scene.tends(3)
    assert scene.assignments == []
    assert [CHAIRS in each for each in scene.words("pruefer")] == [False, True]
    assert scene.meeting.stage is MeetingStage.CHECKING  # Gelesen hat er es noch nicht.
    scene.holds_it()
    scene.tends()
    assert scene.meeting.stage is MeetingStage.HELD


def test_without_the_role_the_lead_holds_it(scene: Meet) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.all_hand_over()
    scene.tends(2)
    assert (scene.assignments, scene.meeting.stage) == ([], MeetingStage.CHECKING)
    assert CHAIRS in scene.words("leitung")[-1]
    scene.holds_it(who="leitung")
    scene.tends()
    assert scene.meeting.stage is MeetingStage.HELD


def test_a_skipped_meeting_takes_the_unread_letter_back(scene: Meet) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.all_hand_over()
    scene.tends(2)
    scene.evenings.skip_meeting("hafen")
    assert not any(CHAIRS in each for each in scene.words("leitung"))
    assert "leitung" in scene.everyone_leaves()


def test_the_result_counts_even_if_the_page_does_not_know_it_yet(scene: Meet) -> None:
    """Der Stand hinkt nach: Er ist schon fertig, das Ergebnis steht aber erst am Board."""
    scene.until_measuring()
    scene.holds_it()
    late = scene.state()
    [place] = late.offices
    assert place.board
    scene.late = replace(
        late, offices=(replace(place, board=replace(place.board, held_meeting=None)),)
    )
    scene.tends()
    assert scene.meeting.stage is MeetingStage.CHECKING
    scene.late = None
    scene.tends()
    assert scene.meeting.stage is MeetingStage.HELD


def test_an_older_one_from_a_backup_is_not_the_one_of_this_evening(scene: Meet) -> None:
    """Es kam unter einer höheren Nummer zurück, während der Prüfer noch auswertet."""
    scene.until_measuring()
    old = Past(9, scene.now - timedelta(days=1), Held.HELD)
    with scene.sheets.changing("hafen") as sheet:
        sheet.save_meeting(old)
    scene.tends()
    assert scene.meeting.stage is MeetingStage.CHECKING
    scene.holds_it()
    scene.tends()
    assert scene.meeting.stage is MeetingStage.HELD


def test_an_examiner_who_records_nothing_ends_it(scene: Meet) -> None:
    scene.until_measuring()
    scene.finishes("pruefer")
    scene.tends()
    assert scene.meeting.stage is MeetingStage.FAILED
    assert "ohne ein Ergebnis einzutragen" in scene.meeting.why
    assert scene.stages_at_board() == [Held.BROKEN]


def fails(*_: object, **__: object) -> None:
    raise DamagedError(sentence("board.unreadable"))


@pytest.mark.parametrize("step", ["every", "open"])
def test_a_broken_board_ends_the_meeting_and_not_the_evening(
    scene: Meet, monkeypatch: pytest.MonkeyPatch, step: str
) -> None:
    scene.meets()
    scene.all_hand_over()
    with monkeypatch.context() as broken:
        broken.setattr(Meetings, step, fails)
        scene.tends()
    assert scene.meeting.stage is MeetingStage.FAILED
    assert "Das Board ging gerade nicht" in scene.meeting.why
    assert scene.everyone_leaves()[-1] == "leitung"

    later = Meet()
    later.until_measuring()
    later.finishes("pruefer")
    monkeypatch.setattr(Meetings, "every", fails)
    monkeypatch.setattr(Meetings, "abandon", fails)
    later.tends()
    assert "ohne ein Ergebnis einzutragen" in later.meeting.why


def test_it_joins_a_meeting_the_user_called_himself(scene: Meet) -> None:
    number = scene.at_board.meetings.open("hafen").number
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    assert (scene.meeting.stage, scene.meeting.round) == (MeetingStage.CHECKING, number)
    assert scene.assignments == []  # Einer reicht.
    scene.comes()
    scene.tends()
    assert scene.meeting.examiner == "pruefer"
    assert scene.stages_at_board() == [Held.RUNNING]

    here = Meet()
    here.comes()
    here.at_board.meetings.open("hafen")
    here.meets()
    here.all_hand_over()
    here.finishes("pruefer")
    here.tends(2)
    assert here.meeting.examiner == "pruefer"


def test_if_that_one_just_ended_the_evening_calls_its_own(
    scene: Meet, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = scene.at_board.meetings.open("hafen")
    scene.meets()
    scene.all_hand_over()
    begins = Meetings.open

    def ends_in_between(meetings: Meetings, office: str, *more: Any) -> object:
        try:
            return begins(meetings, office, *more)
        except RefusedError:
            meetings.abandon(office, opened.number)
            raise

    monkeypatch.setattr(Meetings, "open", ends_in_between)
    scene.tends()
    assert scene.meeting.stage is MeetingStage.WAITING
    scene.tends()
    assert (scene.meeting.stage, scene.meeting.round) == (MeetingStage.CHECKING, 2)


def test_one_the_user_held_meanwhile_is_the_one_of_today(scene: Meet) -> None:
    before = scene.at_board.meetings.open("hafen")
    scene.concludes(who="leitung")
    scene.now += MINUTE
    scene.meets()
    scene.tends()
    scene.now += MINUTE
    mine = scene.at_board.meetings.open("hafen")
    scene.concludes(who="leitung")
    scene.now += MINUTE
    scene.all_hand_over()
    scene.tends()
    assert (scene.meeting.stage, scene.meeting.round) == (MeetingStage.HELD, mine.number)
    assert scene.assignments == []
    assert scene.stages_at_board() == [Held.HELD, Held.HELD]
    assert mine.number != before.number


def test_one_left_over_from_before_does_not_block_it(scene: Meet) -> None:
    scene.at_board.meetings.open("hafen")
    scene.now += LIMIT + MINUTE
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    assert scene.stages_at_board() == [Held.BROKEN, Held.RUNNING]


def test_without_the_evening_the_meeting_does_not_go_on(scene: Meet) -> None:
    scene.until_measuring()
    scene.evenings.call_off("hafen")
    assert running(scene.at_board.meetings.every("hafen")) is None

    late = Meet()
    late.until_measuring()
    late.now += EXPIRES
    late.evenings.tend()
    assert late.office.evening is None
    assert late.stages_at_board() == [Held.BROKEN]


def test_a_stage_from_before_the_update_goes_on() -> None:
    kept: dict[str, object] = {"seit": NOON.isoformat(), "nach_hause": True, "personen": {}}
    old = evening_from(kept | {"meeting": {"seit": NOON.isoformat(), "stufe": "rueckblick"}})
    assert old
    assert old.meeting
    assert old.meeting.stage is MeetingStage.CHECKING


def test_without_a_team_or_the_tick_there_is_none(scene: Meet) -> None:
    scene.begin()
    assert scene.evening.meeting is None
    scene.evenings.skip_meeting("hafen")  # Ausfallen kann nur eines, das kommt.
    scene.evenings.call_off("hafen")
    scene.evenings.skip_meeting("hafen")
    scene.founds(adopted=False)
    scene.meets()
    assert scene.evening.meeting is None


def test_the_user_can_skip_it_before_and_in_between(scene: Meet) -> None:
    scene.meets()
    scene.evenings.skip_meeting("hafen")
    scene.evenings.skip_meeting("hafen")
    assert (scene.meeting.stage, scene.meeting.why) == (MeetingStage.SKIPPED, "")
    scene.all_hand_over()
    scene.tends()
    assert scene.assignments == []
    assert len(scene.post.leavings) == 1

    late = Meet()
    late.until_measuring()
    late.evenings.skip_meeting("hafen")
    assert late.stages_at_board() == [Held.BROKEN]
    late.finishes("pruefer")
    assert "leitung" in late.everyone_leaves()


def test_a_skipped_meeting_does_not_take_back_the_evening(scene: Meet) -> None:
    scene.meets()
    scene.evenings.choose("grafik", Choice.WRAP_UP)
    scene.evenings.skip_meeting("hafen")
    assert scene.words("spiel") == [ALL]
    assert "Zwischenstand" in scene.words("grafik")[-1]
    scene.is_free("spiel")
    scene.now += PATIENCE
    scene.tends(2)
    # Ohne Übergabe von heute geht niemand, auch wenn es eine ältere gibt.
    scene.handed["spiel"] = NOON - MINUTE
    scene.tends(2)
    assert scene.missing("spiel")
    assert "spiel" not in scene.post.leavings


def test_if_the_user_wants_an_end_the_meeting_does_not_take_that_back(scene: Meet) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.all_hand_over()
    scene.tends(2)
    scene.evenings.choose("leitung", Choice.WRAP_UP)
    scene.evenings.skip_meeting("hafen")
    assert "Zwischenstand" in scene.words("leitung")[-1]
    kept = evening_from(evening_as_json(scene.evening)["feierabend"])
    assert kept == scene.evening


def test_a_skipped_meeting_still_sends_the_late_examiner_home(scene: Meet) -> None:
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    scene.evenings.skip_meeting("hafen")
    scene.comes(assigned=True)
    scene.is_("pruefer", condition=Condition.FREE, model=None)
    scene.tends()
    assert scene.words("pruefer") == []  # Er hatte noch nichts gelesen und misst nichts mehr.
    assert scene.meeting.stage is MeetingStage.SKIPPED
    assert "pruefer" in scene.everyone_leaves()
    assert scene.evening.over


def test_an_examiner_who_takes_too_long_goes_home_when_he_is_done(scene: Meet) -> None:
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    scene.now += COMES
    scene.tends()
    assert scene.meeting.stage is MeetingStage.FAILED
    scene.comes(assigned=True)
    scene.reads("pruefer")
    scene.tends()
    assert CHAIRS in scene.words("pruefer")[0]
    assert "pruefer" not in scene.post.leavings
    assert scene.way("pruefer").missing
    scene.finishes("pruefer")
    assert "pruefer" in scene.everyone_leaves()
    assert scene.evening.over


def test_an_examiner_who_comes_after_everyone_left_goes_too(scene: Meet) -> None:
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    scene.evenings.skip_meeting("hafen")
    scene.everyone_leaves()
    assert scene.evening.over
    scene.comes(assigned=True)
    scene.is_("pruefer", condition=Condition.FREE, model=None)
    scene.tends()
    assert scene.evening.over is None
    assert scene.everyone_leaves() == ["pruefer"]
    assert scene.evening.over


def test_an_examiner_the_user_starts_himself_stays(scene: Meet) -> None:
    scene.refusal = NoClaudeError()
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    scene.comes()
    assert "pruefer" not in scene.everyone_leaves()
    assert "pruefer" not in scene.evening.told
    assert scene.evening.stays == ("pruefer",)


def test_if_the_lead_knows_already_nobody_stops_her(scene: Meet) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.all_hand_over()
    scene.tends(2)
    scene.reads("leitung")
    scene.is_("leitung", condition=Condition.WORKING, since=scene.now)
    scene.evenings.skip_meeting("hafen")
    assert not scene.told("leitung").without
    assert scene.way("leitung").stage is Stage.FINISHING


@pytest.mark.parametrize(
    ("refusal", "why"),
    [
        (NoClaudeError(), "Claude Code ist auf diesem PC nicht zu finden."),
        (NoStartsError(), "Sitzungen starten kann das Büro nur unter Windows."),
        (OSError(), "Die Sitzung ließ sich nicht starten."),
        (RuntimeError(), "Die Sitzung ließ sich nicht starten."),
    ],
)
def test_if_the_examiner_does_not_start_everyone_still_goes_home(
    scene: Meet, refusal: Exception, why: str
) -> None:
    scene.refusal = refusal
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    assert (scene.meeting.stage, scene.meeting.why) == (
        MeetingStage.FAILED,
        f"Der Prüfer kam nicht. {why}",
    )
    assert scene.everyone_leaves()[-1] == "leitung"
    assert scene.evening.over
    assert len(scene.assignments) == 1


def test_where_nobody_can_be_started_it_fails_too() -> None:
    scene = Meet()
    scene.starts = False
    scene.open()
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    assert "nur unter Windows" in scene.meeting.why


@pytest.mark.parametrize("lost", [True, False])
def test_if_the_examiner_never_shows_up_it_fails(scene: Meet, *, lost: bool) -> None:
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    scene.comes()
    trouble = replace(
        scene.members["pruefer"].terminal or Terminal("pruefer", False, NOON),
        trouble=Trouble.MISSING,
    )
    scene.is_("pruefer", terminal=trouble)
    scene.tends()
    assert scene.meeting.stage is MeetingStage.CHECKING  # Er meldet sich vielleicht noch.
    if lost:
        scene.lost = {EXAMINER: Trouble.MISSING}
    else:
        scene.now += COMES
    scene.tends()
    assert scene.meeting.stage is MeetingStage.FAILED
    assert "Das Terminal ging nicht auf" in scene.meeting.why


def test_without_a_lead_the_examiner_holds_it_anyway(scene: Meet) -> None:
    del scene.members["leitung"]
    scene.until_measuring()
    scene.holds_it()
    scene.tends()
    assert scene.meeting.stage is MeetingStage.HELD


def test_without_both_there_is_none(scene: Meet) -> None:
    del scene.members["leitung"]
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    assert (scene.meeting.stage, scene.assignments) == (MeetingStage.FAILED, [])
    assert "Die Leitung ist nicht da" in scene.meeting.why
    assert scene.stages_at_board() == []
    assert sorted(scene.everyone_leaves()) == ["grafik", "spiel"]


def test_the_limit_ends_the_meeting_and_not_the_evening(scene: Meet) -> None:
    scene.until_measuring()
    broken = Broken(scene.now, "Limit erreicht.", "rate_limit")
    scene.is_("pruefer", condition=Condition.FREE, signals=signals_of(scene, broken))
    scene.tends()
    assert scene.meeting.stage is MeetingStage.FAILED
    assert scene.meeting.why.startswith("Prüfer kam nicht weiter.")
    assert scene.told("pruefer").without
    assert scene.everyone_leaves()[-1] == "leitung"
    assert scene.evening.over  # Auf den Prüfer wartet niemand mehr.


def test_nobody_waits_for_it_forever(scene: Meet) -> None:
    scene.until_measuring()
    scene.now += LIMIT
    scene.tends()
    assert "Es dauerte zu lange." in scene.meeting.why


def test_an_examiner_who_leaves_early_ends_it(scene: Meet) -> None:
    scene.until_measuring()
    scene.goes("pruefer")
    scene.tends(2)
    assert "ging, bevor ein Ergebnis dastand" in scene.meeting.why


def test_whoever_does_not_hand_over_does_not_hold_it_up_once_the_user_says_so(scene: Meet) -> None:
    scene.meets()
    scene.finishes("grafik", "leitung")
    scene.now += 60 * MINUTE
    scene.tends()
    assert scene.meeting.stage is MeetingStage.WAITING
    scene.evenings.choose("spiel", Choice.WITHOUT)
    scene.now += PATIENCE
    scene.tends()
    assert scene.meeting.stage is MeetingStage.CHECKING


def test_after_a_restart_it_goes_on_and_starts_nobody_twice(scene: Meet) -> None:
    scene.meets()
    scene.all_hand_over()
    scene.tends()
    kept = evening_from(evening_as_json(scene.evening)["feierabend"])
    assert kept == scene.evening
    scene.office = replace(scene.office, evening=kept)
    scene.open()
    scene.tends(3)
    assert len(scene.assignments) == 1
    scene.comes()
    scene.tends()
    assert scene.meeting.examiner == "pruefer"


def test_the_page_never_shows_it_longer_than_allowed(scene: Meet) -> None:
    scene.at_board.observing.notice(
        "hafen",
        [ObservationDraft(Way.WORKFLOW, "wort " * 58, "b")],
        Actor("spiel", "Spiel", "Spiel"),
    )
    for number in range(8):
        scene.at_board.observing.notice(
            "hafen",
            [ObservationDraft(Way.WORKFLOW, f"Sache {number} " + "lang " * 50, "b")],
            Actor(f"p{number}", "P", f"Rolle {number}"),
        )
    scene.until_measuring()
    scene.holds_it("x" * 600)
    scene.tends(2)
    scene.clock += timedelta(seconds=89)
    scene.tends()
    assert scene.post.leavings == {}
    scene.clock += SECOND
    scene.tends()
    assert len(scene.post.leavings) == 1


def test_a_failed_meeting_leaves_a_letter_the_chair_has_read(scene: Meet) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.all_hand_over()
    scene.tends(2)
    scene.reads("leitung")
    scene.is_("leitung", condition=Condition.WORKING, since=scene.now)
    scene.now += LIMIT
    scene.tends()
    assert scene.meeting.stage is MeetingStage.FAILED
    assert scene.told("leitung").without
    assert CHAIRS in scene.words("leitung")[-1]


def test_it_waits_since_the_evening_began(scene: Meet) -> None:
    scene.meets()
    assert scene.meeting.since == NOON


def test_a_lead_the_user_waits_for_no_longer_holds_none(scene: Meet) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.meets()
    scene.finishes("spiel", "grafik")
    scene.evenings.choose("leitung", Choice.WITHOUT)
    scene.tends()
    assert "Die Leitung ist nicht da" in scene.meeting.why
