"""Der Tagesabschluss: was geschafft ist, wo es weitergeht, und „Weitermachen“
(docs/adr/0069)."""

from dataclasses import replace
from datetime import date, datetime, timedelta

import pytest

from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.history import Entry, What
from officorama.board.domain.meetings import Conclusion
from officorama.board.domain.reforms import ReformDraft
from officorama.board.domain.refusals import DamagedError
from officorama.board.domain.rule import Decision
from officorama.buero.application.day_ending import AGAIN, DayEnding
from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.day_end import (
    KEPT,
    DayEnd,
    DayEnds,
    Finished,
    Ran,
    Step,
    day_begins,
    day_of,
    merged,
    to_resume,
)
from officorama.buero.domain.day_summary import LONGEST_STEP
from officorama.buero.domain.evening import EXPIRES, MeetingStage
from officorama.buero.domain.homeward import PATIENCE
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.spending import Consumption
from officorama.buero.domain.squads import Squad
from officorama.buero.domain.starting import NoStartsError
from officorama.buero.domain.state import State
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Language, sentence
from officorama.sitzungen.domain.journal import UsedModel
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.team.domain.handover import next_step
from officorama.team.domain.team import Job
from officorama.verlauf.domain.days import News
from officorama.verlauf.domain.recording import Mark, MarkKind
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.test_evening import MINUTE
from tests.unit.test_evening_meeting import Meet

TODAY = date(2026, 12, 28)
HOUR = timedelta(hours=1)


class Night(Meet):
    """Dasselbe Büro mit Meeting, das seinen Tagesabschluss aufschreibt. Es ist zugleich alles,
    was `DayEnding` sonst noch braucht."""

    def __init__(self) -> None:
        self.saved: DayEnds = {}
        self.saves = 0
        self.locked = False
        self.unread = False
        self.entries: list[Entry] = []
        self.marks: list[Mark] = []
        self.spends: Consumption | None = Consumption(1200, 3)
        self.brought: list[Squad] = []
        self.refuses_start: Exception | None = None
        self.resumed: list[str] = []
        self.busy: set[str] = set()
        super().__init__()

    def open(self) -> None:
        super().open()
        self.ending = self.day_ending()

    def day_ending(self, *, bare: bool = False) -> DayEnding:
        return DayEnding(
            self,
            None if bare else self,  # pyright: ignore[reportArgumentType]
            None if bare else self,  # pyright: ignore[reportArgumentType]
            self,  # pyright: ignore[reportArgumentType]
            self,  # pyright: ignore[reportArgumentType]
            self.evenings,
            None if bare else self,  # pyright: ignore[reportArgumentType]
            self.state,
            german,
            lambda: self.clock,
        )

    # Speicher, Board, Verlauf, Starten, Team, Zustellen

    def load(self) -> DayEnds:
        if self.locked:
            raise PermissionError
        return self.saved

    def save(self, ends: DayEnds) -> None:
        if self.locked:
            raise PermissionError
        self.saved, self.saves = ends, self.saves + 1

    def handovers(self, office: str) -> list[Entry]:
        if self.unread:
            raise DamagedError(sentence("board.unreadable"))
        return self.entries

    def news(self, offices: object, since: datetime) -> News:
        if self.unread:
            raise SourceError("Verlauf")
        return News(tuple(each for each in self.marks if each.at >= since), {"spiel": "Spiel"})

    def spent(self, offices: object, since: datetime) -> Consumption | None:
        return self.spends

    def is_busy(self, office: str, role: str) -> bool:
        return role in self.busy or any(
            each.role == role and each.condition is not Condition.AWAY
            for each in self.members.values()
        )

    def bring(self, office: str, squad: Squad) -> None:
        if self.refuses_start:
            raise self.refuses_start
        self.brought.append(squad)

    def resume(self, office: str) -> None:
        self.resumed.append(office)

    # Was geschieht

    def writes(self, who: str, text: str, number: int = 0) -> None:
        role = self.members[who].role
        self.entries.append(
            Entry(
                number, self.now, Actor(who, self.members[who].name, role), What.HANDED_OVER, text
            )
        )

    def tends(self, times: int = 1) -> None:
        for _ in range(times):
            super().tends()
            self.ending.tend()

    def hands_over(self, who: str) -> None:
        super().hands_over(who)
        if not any(each.who.id == who for each in self.entries):
            self.writes(who, "Alles gesagt.")

    def goes_home(self) -> None:
        for _ in range(3 * len(self.members)):
            self.tends()
            if self.goes_if_asked():
                self.now += PATIENCE
        assert self.evening.over

    @property
    def end(self) -> DayEnd:
        return self.saved["hafen"][-1]

    def step(self, who: str) -> Step:
        [found] = [each for each in self.end.steps if each.person == who]
        return found


@pytest.fixture
def night() -> Night:
    return Night()


def finished(night: Night, text: str = "Der Kran hält", *, project: str = "D:\\Hafen") -> Mark:
    return Mark(night.now, project, MarkKind.DONE, text, "spiel", text)


# Der nächste Schritt aus einer Übergabe


@pytest.mark.parametrize(
    ("handover", "step"),
    [
        (
            "# Übergabe\n\n## Nächster Schritt\n\n50 Kisten verladen.\n\n## Rückblick\nGut.",
            "50 Kisten verladen.",
        ),
        ("## Next step\n\nLoad 50 crates.", "Load 50 crates."),
        ("Der Kran steht. Nächster Schritt: ihn drehen.", "ihn drehen."),
        ("Alles fertig.\nDer nächste Schritt ist der Nebel.", "der Nebel."),
        ("Done. My next steps are fog and rain.", "fog and rain."),
        (
            "Nächster Schritt: ihn drehen,\ndann laden.\n\nAchtung: Der Port 8080 ist belegt.",
            "ihn drehen, dann laden.",
        ),
        ("**Nächster Schritt:**\n\n- Nebel\n- Regen\n\nTests sind grün.", "Nebel. Regen"),
        ("## Nächster Schritt\n\nLaden.\n\nDann drehen.\n\n## Rest\nX", "Laden. Dann drehen."),
        ("Weiter so. Nächster Schritt: laden.\n\nAchtung: Port belegt.", "laden."),
        ("Next steps:\n\n- Fog\n- Rain\n\nThe tests are green.", "- Fog - Rain"),
        ("Der Kran steht, der Rest fehlt.", ""),
        ("Im nächsten Schritt war er kaputt.", ""),
        ("", ""),
    ],
)
def test_the_next_step_is_found_the_way_people_write_it(handover: str, step: str) -> None:
    assert next_step(handover) == step


# Aufschreiben


def test_a_whole_evening_ends_with_one_page(night: Night) -> None:
    night.marks = [finished(night), finished(night, "Fremdes", project="D:\\Anderes")]
    night.is_("spiel", condition=Condition.WORKING)
    night.meets()
    night.writes("spiel", "Er hält. Nächster Schritt: 50 Kisten verladen.", 14)
    night.writes("grafik", "Das Licht ist da. Nächster Schritt: Das Licht färben.")
    night.all_hand_over()
    night.tends()
    assert (night.end.complete, night.end.meeting) == (False, MeetingStage.CHECKING)
    night.comes()
    night.tends()
    night.holds_it()
    night.tends(2)
    night.clock += HOUR
    night.goes_home()
    end = night.end
    assert (end.day, end.begun, end.complete, end.ready, end.running) == (
        TODAY,
        NOON,
        True,
        True,
        (),
    )
    assert end.done == (Finished(NOON, "Der Kran hält", "Spiel"),)
    assert (end.spent, end.meeting, end.change) == (1200, MeetingStage.HELD, "")
    assert night.step("spiel").text == "50 Kisten verladen."
    assert night.step("grafik").text == "Das Licht färben."
    assert not any(each.owes for each in end.steps)
    assert (night.step("leitung").text, night.step("pruefer").hired) == ("Alles gesagt.", True)
    assert night.ending.latest() == {"hafen": end}
    assert night.ending.of("hafen") == (end, (TODAY,))


def test_whoever_did_not_hand_over_is_said_to_owe_it(night: Night) -> None:
    """Der Schritt aus einer älteren Übergabe hilft trotzdem, und er sagt, von wann er ist."""
    night.now -= HOUR
    night.writes("spiel", "Nächster Schritt: Kisten zählen.")
    night.now += HOUR
    night.begin()
    night.finishes("grafik")
    night.tends()
    spiel = night.step("spiel")
    assert (spiel.owes, spiel.text, spiel.written) == (True, "Kisten zählen.", NOON - HOUR)
    assert (night.step("grafik").owes, night.step("leitung").owes) == (False, True)
    assert not night.end.complete


def test_whoever_was_not_woken_owes_nothing(night: Night) -> None:
    night.hands_over("grafik")
    night.is_free("grafik")
    night.begin()
    night.tends()
    assert not night.step("grafik").owes


def test_a_handover_at_the_board_without_a_step_is_quoted_and_cut(night: Night) -> None:
    night.begin()
    night.writes("spiel", "Alles   läuft.\nNur der Kran nicht.", 14)
    night.writes("grafik", "x" * (LONGEST_STEP + 5), 15)
    night.tends()
    assert night.step("spiel").text == "Alles läuft. Nur der Kran nicht."
    assert night.step("grafik").text == "x" * (LONGEST_STEP - 1) + "…"


def test_what_waits_for_the_user_is_a_question(night: Night) -> None:
    night.is_(
        "grafik",
        condition=Condition.WAITING_FOR_USER,
        sentence=sentence("waiting.on_you"),
    )
    night.begin()
    night.tends()
    assert len(night.end.questions) == 1
    assert night.end.running
    assert not night.end.ready


@pytest.mark.parametrize("lead_decides", [False, True])
def test_a_proposal_is_a_question_only_if_the_user_decides(
    night: Night, *, lead_decides: bool
) -> None:
    meetings = night.at_board.meetings
    meetings.entrust("hafen", lead_decides=lead_decides)
    meetings.open("hafen")
    draft = ReformDraft("Hol zuerst main", own="Konflikte", per="Karte", before=(("Kran", 4),))
    chair = Actor("pruefer", "Prüfer", "Prüfer")
    meetings.conclude("hafen", Conclusion("So.", change=draft), [], chair)
    night.begin()
    night.tends()
    assert list(night.end.questions) == ([] if lead_decides else ["Hol zuerst main"])


def test_without_history_and_board_it_says_so_instead_of_guessing(night: Night) -> None:
    night.unread = True
    night.begin()
    night.tends()
    assert (night.end.done, night.end.spent) == (None, None)
    bare = night.day_ending(bare=True)
    night.saved = {}
    bare.tend()
    assert (night.end.done, night.end.spent) == (None, None)


def test_what_was_known_before_stays_when_the_history_breaks(night: Night) -> None:
    night.marks = [finished(night)]
    night.begin()
    night.tends()
    night.unread = True
    night.clock += AGAIN
    night.tends()
    assert (night.end.done, night.end.spent) == ((Finished(NOON, "Der Kran hält", "Spiel"),), 1200)


def test_it_writes_only_when_something_changed(night: Night) -> None:
    night.begin()
    night.tends(3)
    before = night.saves
    night.tends(3)
    assert night.saves == before
    night.clock += AGAIN  # Verbrauch und Fertiges ändern sich auch so.
    night.spends = Consumption(5000, 9)
    night.tends()
    assert (night.saves, night.end.spent) == (before + 1, 5000)


def test_a_full_disk_stops_nothing_and_is_tried_again(night: Night) -> None:
    night.begin()
    night.locked = True
    night.tends()
    assert (night.saved, night.ending.latest()) == ({}, {})
    night.locked = False
    night.tends()
    assert night.end.day == TODAY


def test_it_is_only_complete_when_everyone_has_left(night: Night) -> None:
    """Am 31.12.2026 waren alle fertig, und keine Sitzung ging (TB-175)."""
    del night.members["leitung"]
    night.begin()
    night.finishes("spiel", "grafik")
    night.tends()
    assert set(night.stages().values()) == {"geht"}
    assert not night.end.complete
    night.goes("spiel")
    night.tends()
    assert not night.end.complete
    night.goes("grafik")
    night.tends()
    assert night.end.complete


def test_if_everyone_should_stay_being_done_is_enough(night: Night) -> None:
    night.begin(home=False)
    night.finishes("spiel", "grafik")
    night.tends()
    assert not night.end.complete
    night.finishes("leitung")
    night.tends()
    assert night.end.complete


def test_the_next_day_does_not_change_yesterday(night: Night) -> None:
    del night.members["leitung"]
    night.begin()
    night.finishes("spiel", "grafik")
    night.goes_home()
    end = night.end
    assert end.complete
    night.now += 15 * HOUR
    night.marks = [finished(night, "Heute")]
    night.clock += 15 * HOUR
    night.ending.tend()
    assert night.end == end


def test_a_second_office_is_named_where_something_still_runs(night: Night) -> None:
    night.begin()
    other = replace(night.state().offices[0].office, id="werft", name="Werft", evening=None)
    whole = night.state

    def two() -> State:
        state = whole()
        [place] = state.offices
        return replace(state, offices=(place, replace(place, office=other, members=())))

    night.state = two
    night.ending = night.day_ending()
    night.ending.tend()
    assert night.end.running
    assert all(each.startswith("Hafen: ") for each in night.end.running)
    assert list(night.saved) == ["hafen"]


# Tage


@pytest.mark.parametrize(
    ("at", "day"), [("2026-12-28T23:30", 28), ("2026-12-29T01:30", 28), ("2026-12-29T05:00", 29)]
)
def test_whoever_stops_after_midnight_ends_the_day_before(at: str, day: int) -> None:
    moment = datetime.fromisoformat(f"{at}+01:00")
    assert day_of(moment).day == day
    assert day_begins(moment) == datetime.fromisoformat(f"2026-12-{day}T05:00+01:00")


def test_each_day_has_one_and_old_ones_go() -> None:
    days: tuple[DayEnd, ...] = ()
    for number in range(KEPT + 3):
        at = NOON + timedelta(days=number)
        days = merged(days, DayEnd(day_of(at), at, at))
    assert len(days) == KEPT
    assert days[0].day == TODAY + timedelta(days=3)


def test_a_second_evening_keeps_whoever_was_not_there_anymore() -> None:
    """Mittags gingen alle mit Meeting, nachmittags war nur Grafik noch einmal da."""
    spiel, lead = Step("a", "A", "Spiel", text="Kisten."), Step("l", "L", "Leitung", text="Plan.")
    someone = Step("n", "N", None, text="Weiter.")
    noon = DayEnd(
        TODAY,
        NOON,
        NOON,
        steps=(lead, spiel, Step("b", "B", "Grafik", text="Alt."), someone),
        meeting=MeetingStage.HELD,
        change="Kürzer.",
    )
    grafik = Step("c", "C", "grafik", text="Neu.")
    late = DayEnd(TODAY, NOON + 6 * HOUR, NOON + 6 * HOUR, steps=(grafik,), complete=True)
    [end] = merged((noon,), late)
    assert end.steps == (grafik, lead, spiel, someone)
    assert (end.begun, end.complete) == (late.begun, True)
    assert (end.meeting, end.change) == (MeetingStage.HELD, "Kürzer.")
    assert [each.person for each in to_resume(end, ())] == ["c", "l", "a"]
    assert merged((end,), late) == (end,)  # Auch die nächste Runde vergisst nichts.


def test_an_examiner_hired_for_the_meeting_replaces_nobody() -> None:
    """Mittags ging der Prüfer des Teams, abends holte das Büro einen eigenen."""
    ours = Step("p", "P", "Prüfer", text="Messen.")
    noon = DayEnd(TODAY, NOON, NOON, steps=(ours,))
    grafik, hired = Step("c", "C", "Grafik"), Step("h", "H", "Prüfer", hired=True)
    [end] = merged((noon,), DayEnd(TODAY, NOON + HOUR, NOON + HOUR, steps=(grafik, hired)))
    assert end.steps == (grafik, hired, ours)
    assert [each.person for each in to_resume(end, ())] == ["c", "p"]


@pytest.mark.parametrize(
    ("stage", "change", "expected"),
    [
        (MeetingStage.SKIPPED, "", "Kürzer."),
        (MeetingStage.FAILED, "", "Kürzer."),
        (MeetingStage.HELD, "Länger.", "Länger."),
        (MeetingStage.HELD, "", ""),
    ],
)
def test_what_an_earlier_meeting_decided_holds_until_the_next_one(
    stage: MeetingStage, change: str, expected: str
) -> None:
    noon = DayEnd(TODAY, NOON, NOON, meeting=MeetingStage.HELD, change="Kürzer.")
    late = DayEnd(TODAY, NOON + HOUR, NOON + HOUR, meeting=stage, change=change, why="So.")
    [end] = merged((noon,), late)
    assert (end.meeting, end.change, end.why) == (stage, expected, "So.")


def test_whoever_the_state_forgot_stays_on_the_page() -> None:
    gone, here = Step("a", "A", "Spiel", text="Weiter."), Step("b", "B", "Grafik")
    before = DayEnd(TODAY, NOON, NOON, steps=(gone, here))
    [end] = merged((before,), replace(before, steps=(here,)))
    assert end.steps == (here, gone)


def test_each_role_comes_once_and_only_if_it_is_missing() -> None:
    steps = (
        Step("a", "A", "Spiel"),
        Step("b", "B", "spiel"),
        Step("c", "C", None),
        Step("d", "D", "Prüfer", hired=True),
        Step("e", "E", "Leitung"),
    )
    end = DayEnd(TODAY, NOON, NOON, steps=steps)
    assert [each.person for each in to_resume(end, ["leitung"])] == ["a"]


# Weitermachen


def ended(night: Night) -> None:
    """Der Abend ist vorbei, ohne Meeting."""
    night.begin()
    night.writes("spiel", "Nächster Schritt: 50 Kisten verladen.", 14)
    night.finishes("spiel", "grafik", "leitung")
    night.goes_home()


def test_the_next_morning_everyone_continues_where_they_stopped(night: Night) -> None:
    ended(night)
    night.now += 20 * HOUR
    night.open()  # Das Büro war über Nacht zu.
    night.ending.carry_on("hafen")
    [squad] = night.brought
    assert {each.role for each in squad.members} == {"Leitung", "Spiel", "Grafik"}
    [spiel] = [each for each in squad.members if each.role == "Spiel"]
    assert spiel.relieves == Actor("spiel", "Spiel", "Spiel")
    assert not spiel.resume
    assert "50 Kisten verladen." in spiel.task
    [grafik] = [each for each in squad.members if each.role == "Grafik"]
    assert "Kisten" not in grafik.task
    assert night.office.evening is None
    assert night.resumed == ["hafen"]


def comes_back_afresh(night: Night, who: str) -> None:
    """Der Nutzer startet diese Rolle noch einmal, als `neu`. Damit endet der Feierabend."""
    night.members["neu"] = replace(
        night.members[who],
        id="neu",
        condition=Condition.WORKING,
        since=night.now,
        mailbox="neu",
        sessions=("s-neu",),
        terminal=Terminal("neu", False, night.now, clears=True, leaves=True),
    )
    night.post.reports("neu", session="s-neu")
    night.tends()
    assert night.office.evening is None


def test_after_two_evenings_on_one_day_the_whole_team_continues(night: Night) -> None:
    night.meets()
    night.writes("spiel", "Nächster Schritt: 50 Kisten verladen.", 14)
    night.all_hand_over()
    night.tends()
    night.comes()
    night.tends()
    night.holds_it(change="Kürzer.")
    night.at_board.meetings.decide("hafen", 1, Decision.CONFIRM, USER)
    night.tends(2)
    night.clock += HOUR
    night.goes_home()

    # Nachmittags holt der Nutzer nur Grafik noch einmal, mit einer neuen Sitzung.
    night.now += HOUR
    comes_back_afresh(night, "grafik")
    night.begin(["neu"])
    night.writes("neu", "Nächster Schritt: Das Licht färben.")
    night.finishes("neu")
    night.goes_home()

    night.now += 20 * HOUR
    night.open()
    night.ending.carry_on("hafen")
    [squad] = night.brought
    tasks = {each.role: each.task for each in squad.members}
    assert set(tasks) == {"Leitung", "Spiel", "Grafik"}
    assert "50 Kisten verladen." in tasks["Spiel"]
    assert "Das Licht färben." in tasks["Grafik"]
    assert [
        each.relieves.id for each in squad.members if each.relieves and each.role == "Grafik"
    ] == ["neu"]


def the_morning_after(night: Night, *, dropped: bool) -> dict[str, list[str]]:
    """Abends wird eine Regel nur für Grafik beschlossen, morgens geht es weiter. Je Rolle, was im
    Einstieg der frischen Sitzung gilt."""
    night.meets()
    night.all_hand_over()
    night.tends()
    night.comes()
    night.tends()
    night.holds_it(change="Kürzer.")
    night.at_board.meetings.decide("hafen", 1, Decision.CONFIRM, USER, roles=["Grafik"])
    night.tends(2)
    night.clock += HOUR
    night.goes_home()
    assert night.end.change == "Kürzer."
    if dropped:
        night.at_board.meetings.decide("hafen", 1, Decision.DROP, USER)
    night.now += 20 * HOUR
    night.open()
    night.ending.carry_on("hafen")
    [squad] = night.brought
    assert not any("Kürzer." in each.task for each in squad.members)
    return {
        each.role: [
            rule.text
            for rule in night.at_board.guidelines.look("hafen").for_(
                Actor(f"neu-{each.role}", each.role, each.role)
            )
        ]
        for each in squad.members
    }


def test_only_whom_a_rule_is_for_hears_of_it_the_next_morning(night: Night) -> None:
    heard = the_morning_after(night, dropped=False)
    assert heard == {"Leitung": [], "Spiel": [], "Grafik": ["Kürzer."]}


def test_a_rule_dropped_overnight_reaches_nobody(night: Night) -> None:
    heard = the_morning_after(night, dropped=True)
    assert heard == {"Leitung": [], "Spiel": [], "Grafik": []}


def test_an_examiner_who_came_too_late_does_not_come_again(night: Night) -> None:
    night.meets()
    night.all_hand_over()
    night.tends()
    night.evenings.skip_meeting("hafen")
    night.comes(assigned=True)
    night.finishes("pruefer")
    night.goes_home()
    assert night.step("pruefer").hired
    night.ending.carry_on("hafen")
    assert "Prüfer" not in {each.role for each in night.brought[0].members}


def test_the_page_stays_after_the_evening_expired(night: Night) -> None:
    ended(night)
    night.now += EXPIRES + HOUR
    night.open()
    night.tends()
    assert night.office.evening is None
    night.ending.carry_on("hafen")
    assert len(night.brought) == 1


def test_an_english_project_hears_it_in_english(night: Night) -> None:
    ended(night)
    night.office = replace(night.office, language=Language.ENGLISH)
    night.ending.carry_on("hafen")
    task = night.brought[0].members[0].task
    assert "Guten Morgen" not in task
    assert "Good morning" in task


def test_whoever_is_already_here_does_not_come_twice(night: Night) -> None:
    ended(night)
    night.busy = {"Spiel"}
    night.ending.carry_on("hafen")
    assert {each.role for each in night.brought[0].members} == {"Leitung", "Grafik"}
    night.busy = {"Spiel", "Leitung", "Grafik"}
    night.refuses("schon da", lambda: night.ending.carry_on("hafen"))
    assert len(night.brought) == 1


def test_nothing_changes_if_nobody_can_start(night: Night) -> None:
    ended(night)
    night.refuses_start = NoStartsError()
    with pytest.raises(NoStartsError):
        night.ending.carry_on("hafen")
    assert night.office.evening
    assert night.resumed == []


def test_there_has_to_be_an_end_to_carry_on_from(night: Night) -> None:
    with pytest.raises(UnknownOfficeError):
        night.ending.carry_on("werft")
    night.refuses("noch keinen", lambda: night.ending.carry_on("hafen"))
    night.begin()
    night.refuses("noch Feierabend", lambda: night.ending.carry_on("hafen"))
    assert night.brought == []


def test_how_it_ended_is_written_down_before_the_evening_goes(night: Night) -> None:
    ended(night)
    night.saved = {"hafen": (replace(night.end, complete=False),)}
    night.ending = night.day_ending(bare=True)
    night.ending.carry_on("hafen")
    assert night.end.complete


def test_a_full_disk_does_not_keep_anybody_from_carrying_on(night: Night) -> None:
    ended(night)
    night.clock += HOUR
    ends = night.saved
    night.ending = night.day_ending()
    assert night.ending.latest() == {"hafen": ends["hafen"][-1]}
    night.locked = True
    night.writes("grafik", "Nächster Schritt: Neu.")
    night.ending.carry_on("hafen")
    assert len(night.brought) == 1


def test_older_days_can_be_read_again(night: Night) -> None:
    ended(night)
    old = replace(night.end, day=TODAY - timedelta(days=1))
    night.saved = {"hafen": (old, night.end)}
    night.ending = night.day_ending()
    assert night.ending.of("hafen", old.day) == (old, (old.day, TODAY))
    assert night.ending.of("hafen", date(2026, 1, 1)) == (None, (old.day, TODAY))
    assert night.ending.of("werft") == (None, ())


def test_a_failed_meeting_says_why_on_the_page(night: Night) -> None:
    night.meets()
    night.all_hand_over()
    night.tends()
    night.now += 5 * MINUTE
    night.tends(2)
    assert night.end.meeting is MeetingStage.FAILED
    assert "Prüfer" in night.end.why
    assert night.end.change == ""


# Mit welchem Modell

SONNET = ModelChoice("sonnet", "medium")
FABLE = ModelChoice("claude-fable-5-2", "high")


def runs(night: Night, model: str, effort: str | None = "high", who: str = "spiel") -> None:
    night.is_(who, model=UsedModel(model, effort, night.now))


def chooses(night: Night, choice: ModelChoice, role: str = "Spiel") -> None:
    night.office = replace(night.office, models=night.office.models.chosen(role, choice))


def models(night: Night) -> dict[str, ModelChoice | None]:
    """Womit jeder am nächsten Morgen startet; `None`: mit dem Modell seiner Rolle."""
    night.now += 20 * HOUR
    night.open()
    night.ending.carry_on("hafen")
    return {each.role: each.model for each in night.brought[-1].members}


@pytest.mark.parametrize(
    ("model", "effort", "starts"),
    [
        ("claude-fable-5-2", "high", FABLE),
        ("claude-fable-5-2", None, ModelChoice("claude-fable-5-2", "medium")),
        ("claude-sonnet-5-6", "max", ModelChoice("sonnet", "max")),  # Nur der Aufwand ist eigen.
        ("claude-sonnet-5-6", "medium", None),
        ("<synthetic>", "high", None),
    ],
)
def test_the_model_of_the_evening_comes_back(
    night: Night, model: str, effort: str | None, starts: ModelChoice | None
) -> None:
    chooses(night, SONNET)
    runs(night, model, effort)
    ended(night)
    assert models(night) == {"Leitung": None, "Spiel": starts, "Grafik": None}


@pytest.mark.parametrize("choice", [PRESET, FABLE, ModelChoice("sonnet", "low")])
def test_a_choice_for_the_role_after_the_evening_is_the_newer_one(
    night: Night, choice: ModelChoice
) -> None:
    chooses(night, SONNET)
    runs(night, "claude-fable-5-2", "max")
    ended(night)
    chooses(night, choice)
    assert models(night)["Spiel"] is None


def test_a_choice_while_the_evening_still_runs_is_newer_too(night: Night) -> None:
    runs(night, "claude-fable-5-2")
    night.begin()
    night.tends()
    chooses(night, SONNET)
    night.finishes("spiel", "grafik", "leitung")
    night.goes_home()
    assert night.step("spiel").chosen == Ran("opus", "xhigh")
    assert models(night)["Spiel"] is None


def test_a_renamed_role_keeps_the_model_of_the_evening(night: Night) -> None:
    chooses(night, SONNET)
    runs(night, "claude-fable-5-2")
    ended(night)
    night.office = replace(
        night.office,
        models=OfficeModels(roles={"Bau": SONNET}),
        roles=OfficeRoles(changed=(Change("Spiel", "Bau", "baut"),)),
    )
    night.team = replace(night.team, jobs=(Job("Bau", "baut"),))
    assert models(night)["Spiel"] == FABLE


def test_an_older_page_without_models_starts_as_before(night: Night) -> None:
    runs(night, "claude-fable-5-2")
    ended(night)
    steps = tuple(replace(each, ran=None, chosen=None) for each in night.end.steps)
    night.saved = {"hafen": (replace(night.end, steps=steps),)}
    assert set(models(night).values()) == {None}


def test_a_second_evening_remembers_the_latest_model() -> None:
    opus, fable, sonnet = (Ran(name, "high") for name in ("opus", "fable", "sonnet"))

    def after(first: Step, second: Step, later: timedelta = HOUR) -> Step:
        before = DayEnd(TODAY, NOON, NOON, steps=(first,))
        [end] = merged((before,), DayEnd(TODAY, NOON + later, NOON + HOUR, steps=(second,)))
        return end.steps[0]

    step = Step("a", "A", "Spiel", ran=fable, chosen=opus)
    again = replace(step, ran=sonnet, chosen=sonnet)
    assert after(step, again) == again
    # Nicht mehr zu lesen: Es bleibt, was zuletzt bekannt war, und womit es zu vergleichen ist.
    assert after(step, replace(step, ran=None, chosen=sonnet)) == step
    # Derselbe Abend: Was sie zuletzt benutzte, aber verglichen mit der Wahl beim Klick.
    assert after(step, again, timedelta()) == replace(step, ran=sonnet)
    assert after(Step("a", "A", "Spiel"), step, timedelta()) == step
    # In einer anderen Rolle zählt nichts von vorher.
    other = replace(step, role="Grafik", ran=None, chosen=sonnet)
    assert after(step, other, timedelta()) == other


def test_after_two_evenings_everyone_has_the_model_they_ran_last(night: Night) -> None:
    runs(night, "claude-fable-5-2")
    runs(night, "claude-fable-5-2", who="grafik")
    ended(night)
    night.now += HOUR
    comes_back_afresh(night, "grafik")
    runs(night, "claude-sonnet-5-6", who="neu")
    night.begin(["neu"])
    night.finishes("neu")
    night.goes_home()
    assert models(night) == {
        "Spiel": FABLE,
        "Leitung": None,
        "Grafik": ModelChoice("claude-sonnet-5-6", "high"),
    }
