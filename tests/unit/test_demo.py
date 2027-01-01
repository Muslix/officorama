"""Die Vorführung zeigt jede Zeile der Tabelle in docs/spec.md, Abschnitt 2, ohne Widerspruch."""

from collections.abc import Callable
from itertools import pairwise

import pytest

from officorama.board.application.board import Board
from officorama.board.domain.actors import USER as THE_USER
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Column
from officorama.board.domain.measuring import Measure
from officorama.board.domain.meetings import Stage
from officorama.buero.adapters.demo import SCRIPT, Day, demo
from officorama.buero.adapters.demo_board import conclude, filled_board
from officorama.buero.adapters.demo_post import STEP
from officorama.buero.adapters.demo_script import load_script
from officorama.buero.domain.events import (
    USER,
    Arrival,
    Departure,
    Event,
    MeetingBegins,
    Message,
    TaskDone,
)
from officorama.buero.domain.handovers import Handover, HandoverStand
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import (
    Activity,
    Addressee,
    Alert,
    Condition,
    Desk,
    Pause,
    Person,
)
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.reach import Reach, Tip
from officorama.last.domain.programs import CODEX
from officorama.last.domain.usage import MORE, OTHERS, WINDOWS, WSL
from officorama.shared.language import Language
from officorama.steuerung.domain.enclosures import UnknownEnclosureError
from officorama.steuerung.domain.inquiry import AnsweredError, Inquiry, Reply, UnfitReplyError
from officorama.steuerung.domain.post import (
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
)
from officorama.team.domain.team import SpeechKind
from tests.unit.language import german, said

DAY = Day(load_script(SCRIPT))
SECONDS = range(DAY.duration)
HARBOUR, CLUB = "mondhafen", "vereinsseite"


def someone(matches: Callable[[Person], bool]) -> bool:
    return any(matches(person) for second in SECONDS for person in DAY.people(second))


def events[T: Event](kind: type[T]) -> list[tuple[int, T]]:
    """Ereignisse eines Durchlaufs mit ihrer Sekunde."""
    return [
        (second, event)
        for second in SECONDS
        for event in DAY.events(second - 1, second)
        if isinstance(event, kind)
    ]


def state(second: float, day: Day = DAY) -> State:
    readings = Readings(
        offices=day.offices(second),
        people=day.people(second),
        usage=day.usage(second),
        teams=day.teams(second),
        checkouts=day.checkouts(second),
        boards=day.boards(second),
    )
    return assemble(day.time(second), readings, ())


def present(second: int) -> dict[str, Person]:
    return {
        person.id: person for person in DAY.people(second) if person.condition is not Condition.AWAY
    }


def test_two_offices_with_six_and_two_people() -> None:
    people = DAY.people(60)
    assert [office.id for office in DAY.offices(60)] == [HARBOUR, CLUB]
    assert [person.office for person in people] == [HARBOUR] * 6 + [CLUB] * 2
    assert set(DAY.teams(60)) == {HARBOUR, CLUB}
    assert set(DAY.usage(60).godot) == {HARBOUR}


@pytest.mark.parametrize("activity", [kind for kind in Activity if kind is not Activity.NOTHING])
def test_every_activity_is_shown(activity: Activity) -> None:
    assert someone(lambda person: person.activity is activity)


@pytest.mark.parametrize("condition", [each for each in Condition if each is not Condition.UNKNOWN])
def test_every_condition_is_shown(condition: Condition) -> None:
    assert someone(lambda person: person.condition is condition)


def test_everybody_comes_and_goes() -> None:
    comes = {event.person for _, event in events(Arrival)}
    assert comes == {event.person for _, event in events(Departure)}
    assert len(comes) == 9
    assert (present(0), present(DAY.duration - 1)) == ({}, {})


def test_somebody_cleans_the_room_of_the_club() -> None:
    club, somebody = "vereinsseite", "vereinsseite-putzkraft"
    [outfits] = [each.outfits for each in DAY.offices(70) if each.id == club]
    assert outfits == {"Putzkraft": Outfit.CLEANING}
    tidied = [present(second)[somebody].tidied for second in (70, 80, 97, 99)]
    assert tidied == [None, DAY.time(79), DAY.time(79), DAY.time(98)]
    assert present(110)[somebody].condition is Condition.WORKING
    assert present(113)[somebody].condition is Condition.FREE


def test_blender_renders_while_the_person_goes_on_working() -> None:
    def programs(second: int) -> set[str]:
        rows = DAY.usage(second).rows
        [row] = [row for row in rows if row.session == f"{HARBOUR}-grafik"]
        return {program.name for program in row.load.programs}

    assert present(35)[f"{HARBOUR}-grafik"].activity is Activity.WRITING
    assert "Blender" in programs(35)
    assert "Blender" not in programs(45)
    assert present(75)[f"{HARBOUR}-grafik"].activity is Activity.RENDERING
    assert "Blender" in programs(75)
    assert "Blender" not in programs(85)


def test_codex_runs_for_the_person_who_started_it() -> None:
    def running(second: int) -> dict[str | None, int]:
        rows = DAY.usage(second).rows
        found = [(row.session, each) for row in rows for each in row.load.programs]
        return {session: each.count for session, each in found if each.name == CODEX}

    seconds = [second for second in SECONDS if running(second)]
    assert seconds
    for second in seconds:
        assert running(second) == {f"{HARBOUR}-performance": 1}
        assert present(second)[f"{HARBOUR}-performance"].condition is Condition.WORKING


def test_a_compaction_is_counted_and_empties_the_context() -> None:
    def game(second: float) -> Person:
        return next(person for person in DAY.people(second) if person.id == f"{HARBOUR}-spiel")

    before, after = game(39.9), game(40)
    assert before.context
    assert after.context
    assert after.compactions == before.compactions + 1
    assert after.context.tokens < before.context.tokens / 4
    assert after.context.full_at == pytest.approx(before.context.tokens, abs=1000)


def test_messages_shortly_after_each_other_to_an_absent_person_and_from_the_user() -> None:
    messages = events(Message)
    assert any(
        one.sender == two.sender and one.recipient != two.recipient and later - earlier <= 3
        for (earlier, one), (later, two) in pairwise(messages)
    )
    assert any(event.recipient not in present(second) for second, event in messages)
    assert [event.sender for _, event in messages].count(USER) == 2
    assert {event.office for _, event in messages} == {HARBOUR, CLUB}


def test_every_message_goes_to_somebody_the_page_knows() -> None:
    for second, event in events(Message):
        known = {person.id for person in DAY.people(second)}
        assert event.recipient in known
        assert event.sender in known | {USER}


def test_questions_and_approvals_wait_for_the_user_and_a_warning_shows_up() -> None:
    waiting = [
        [person for person in DAY.people(second) if person.condition is Condition.WAITING_FOR_USER]
        for second in SECONDS
    ]
    assert max(len(people) for people in waiting) == 2
    assert {person.needs_approval for people in waiting for person in people} == {True, False}
    assert {person.office for people in waiting for person in people} == {HARBOUR, CLUB}
    warned = {
        office: [
            second
            for second in SECONDS
            if any(alert.office == office and alert.person for alert in DAY.alerts(second))
        ]
        for office in (HARBOUR, CLUB)
    }
    # Ab 138 steht eine Übergabe nur in der Datei, siehe `nur_in_datei`.
    harbour = [*range(70, 98), *range(138, 142)]
    assert warned == {HARBOUR: harbour, CLUB: list(range(88, 140))}


def test_two_change_the_same_files_and_both_cards_say_so() -> None:
    warned = [second for second in SECONDS if any(_overlaps(second))]
    assert warned == [*range(86, 99), *range(142, 156)]
    [alert] = _overlaps(90)
    assert (alert.office, alert.since) == (HARBOUR, DAY.time(86))
    text = said(alert.text)
    assert "Greta (leuchtturm)" in text
    assert "und 3 weitere" in text
    assert "STATUS.md" not in text
    [office, _] = state(90).offices
    cards = [member.person.id for member in office.members if member.shared_work]
    assert cards == [f"{HARBOUR}-grafik", f"{HARBOUR}-industrie"]


def test_many_pairs_of_branches_are_one_warning() -> None:
    [alert] = _overlaps(150)
    assert said(alert.text) == (
        "5 Paare von Branches stoßen zusammen, am häufigsten prototyp-schleuse."
    )
    assert len(alert.parts) == 5


def _overlaps(second: int) -> list[Alert]:
    return [alert for alert in DAY.alerts(second) if alert.id.startswith("dateien:")]


def test_files_that_grew_too_large_are_a_warning_and_who_read_them_is_shown() -> None:
    lead = [
        second
        for second in SECONDS
        if any(alert.id.startswith("gross:") for alert in DAY.alerts(second))
    ]
    assert lead == list(range(160, 174))
    [alert] = [alert for alert in DAY.alerts(165) if alert.addressee is Addressee.LEAD]
    assert (alert.office, alert.since) == (HARBOUR, DAY.time(160))
    assert "docs/STATUS.md (41 KB)" in said(alert.text)
    readings = Readings(DAY.offices(62), DAY.people(62), spending=DAY.spending(62))
    seen = assemble(DAY.time(62), readings, ())
    [harbour, club] = [office.spending for office in seen.offices]
    assert harbour
    assert club
    first = harbour.starts[0]
    assert (first.owner.name, first.start.files[0].name) == ("Sophie", "docs/STATUS.md")
    assert not all(each.start.done for each in harbour.starts)
    assert len(club.starts) == 1


def test_the_warning_for_the_whole_pc_belongs_to_no_office() -> None:
    warned = [
        second for second in SECONDS if any(alert.office is None for alert in DAY.alerts(second))
    ]
    assert warned
    for second in warned:
        working = [row for row in DAY.people(second) if row.condition is Condition.WORKING]
        assert len(working) > 4


def test_a_warning_stays_away_once_it_is_understood_and_comes_again_tomorrow() -> None:
    sources, _ = demo(standing_at=100)
    assert sources.acknowledgements
    [circle, *_] = [alert.id for alert in DAY.alerts(75)]
    [torn] = [alert.id for alert in sources.alerts.read().value]
    sources.acknowledgements.acknowledge(torn)
    sources.acknowledgements.acknowledge(torn)
    assert sources.alerts.read().value == ()
    with pytest.raises(UnknownAlertError):
        sources.acknowledgements.acknowledge(circle)
    [tomorrow] = [alert.id for alert in DAY.alerts(100 + DAY.duration)]
    assert tomorrow != torn


def test_somebody_is_idle_long_enough_for_the_coffee_corner() -> None:
    assert someone(
        lambda person: (
            person.condition is Condition.FREE
            and any(
                later.id == person.id
                and later.since == person.since
                and (DAY.time(second) - later.since).total_seconds() > 600
                for second in SECONDS
                for later in DAY.people(second)
            )
        )
    )


def test_the_meeting_brings_a_new_review_and_the_count_begins_anew() -> None:
    [(begins, _)] = events(MeetingBegins)
    before, during = (state(second).offices[0].team for second in (begins - 1, begins))
    assert before
    assert during
    assert len([person for person in present(begins) if person.startswith(HARBOUR)]) == 6
    assert (before.done_since_review, during.done_since_review) == (3, 0)
    assert before.review
    assert during.review
    assert during.review.number == before.review.number + 1
    kinds = [speech.kind for speech in during.review.speeches]
    assert kinds == [SpeechKind.VERDICT, *[SpeechKind.REVIEW] * 5, SpeechKind.CHANGE]
    assert None in [speech.text for speech in during.review.speeches]


def test_a_new_note_for_the_board_stands_in_the_file_first() -> None:
    def notes(second: int) -> int:
        return len(DAY.teams(second)[HARBOUR].leftover.notes)

    [(_, first), *_] = events(TaskDone)
    assert first.title == "Der Kran hält die Kiste auch über dem Wasser"
    assert notes(100) == notes(80) + 1


def test_the_light_for_going_home_is_green_only_when_all_is_done() -> None:
    closings = [state(second).closing for second in SECONDS]
    ready = [second for second in SECONDS if closings[second].ready]
    # Bis Sekunde 4 ist zwar schon jemand da, aber noch niemand arbeitet.
    assert ready == [0, 1, 2, 3, *range(172, DAY.duration)]
    reasons = " ".join(german(row.reason) for closing in closings for row in closing.obstacles)
    for kind in (
        "arbeitet noch.",
        "wartet auf deine Antwort.",
        "wartet auf deine Freigabe.",
        "steht auf Hold.",
        "läuft noch Godot.",
        "läuft noch Blender.",
        "noch nicht committet.",
        "noch nicht gepusht.",
        "keine Übergabe geschrieben.",
    ):
        assert kind in reasons


def test_every_age_of_a_handover_is_on_a_card_and_the_light_says_the_same() -> None:
    shown: set[tuple[HandoverStand, bool]] = set()
    for second in SECONDS:
        now = state(second)
        harbour, club = now.offices
        owing: set[str] = set()
        for member in harbour.members:
            assert member.handover
            shown.add((member.handover.stand, bool(member.handover.commits_since)))
            if member.handover.commits_since:
                owing.add(member.person.id)
        missing = "seit dem letzten Commit keine Übergabe geschrieben."
        assert owing == {
            row.person for row in now.closing.obstacles if german(row.reason).endswith(missing)
        }
        # Dort gibt es kein Git und nur für die Putzkraft eine Rolle.
        assert {member.handover for member in club.members if member.person.role is None} <= {None}
        assert {member.handover for member in club.members if member.person.role} <= {
            Handover(HandoverStand.NO_GIT)
        }
    known = (HandoverStand.WRITTEN, HandoverStand.NONE)
    assert shown == {(stand, owes) for stand in known for owes in (True, False)}


def test_everybody_with_git_commits_something_and_the_team_too() -> None:
    harbour, club = state(DAY.duration - 1).offices
    assert all(member.commits for member in harbour.members)
    assert harbour.team_commits
    assert club.team_commits is None  # Ein Ordner ohne Git ist normal.
    assert {member.commits for member in club.members} == {None}
    # Der nächste Durchlauf ist ein neuer Tag, da hat noch niemand etwas fertig.
    tomorrow = state(DAY.duration + 21).offices[0]
    assert (tomorrow.members[0].commits, tomorrow.team_commits) == ((), ())


def test_the_rows_add_up_to_the_machine_and_nothing_exceeds_it() -> None:
    for second in SECONDS:
        usage = DAY.usage(second)
        machine, loads = usage.machine, [row.load for row in usage.rows]
        assert machine
        assert machine.cpu == pytest.approx(sum(load.cpu for load in loads))
        assert machine.gpu == pytest.approx(sum(load.gpu for load in loads))
        assert max(machine.cpu, machine.gpu) <= 100
        assert machine.ram_mb == sum(load.ram_mb for load in loads) <= machine.ram_total_mb
        assert machine.vram_mb == sum(load.vram_mb for load in loads) <= machine.vram_total_mb


def test_whoever_tests_has_a_godot_place_and_nobody_else() -> None:
    for second in SECONDS:
        testing = {p.id for p in DAY.people(second) if p.activity is Activity.TESTING}
        assert testing == {person for person in DAY.usage(second).godot[HARBOUR].seats if person}


def test_somebody_waits_only_while_a_slot_is_missing() -> None:
    shown: set[tuple[str, int]] = set()
    for second in SECONDS:
        for line in DAY.slot_lines(second):
            if line.waiting:
                [waits] = line.waiting
                shown.add((line.program, waits.count))
                assert line.taken + waits.count > line.most == 2
    assert shown == {("Blender", 1), ("Godot", 1), ("Godot", 2)}


def test_the_third_who_wants_blender_starts_as_soon_as_one_ends() -> None:
    def rendering(second: int) -> set[str]:
        rows = DAY.usage(second).rows
        return {
            str(row.session)
            for row in rows
            if any(program.name == "Blender" for program in row.load.programs)
        }

    def waiting(second: int) -> list[str]:
        return [each.person for line in DAY.slot_lines(second) for each in line.waiting]

    spiel, grafik, industrie = (f"{HARBOUR}-{who}" for who in ("spiel", "grafik", "industrie"))
    assert waiting(32) == []
    assert all(spiel in waiting(second) for second in range(33, 44))
    assert rendering(43) == {grafik, industrie}
    assert (rendering(44), spiel in waiting(44)) == ({spiel, industrie}, False)


def test_the_load_names_what_belongs_to_no_office() -> None:
    known = {person.id for person in DAY.people(60)}
    others = {row.name: row for row in DAY.usage(60).rows if row.session not in known}
    assert list(others) == ["Rezepte sortieren", WSL, OTHERS]
    assert others["Rezepte sortieren"].session
    counts = {program.name: program.count for program in others[OTHERS].load.programs}
    assert counts[WINDOWS] == 0
    assert counts[MORE] > 1


def test_standing_still_the_demo_knows_the_hour_before() -> None:
    def busiest(second: float) -> tuple[int, str | None]:
        sources, now = demo(standing_at=second)
        assert all(at < now() for at, _ in sources.earlier)
        _, usage = max(sources.earlier, key=lambda each: max(row.load.gpu for row in each[1].rows))
        row = max(usage.rows, key=lambda row: row.load.gpu)
        return len(sources.earlier), row.session

    # Eine halbe Minute zwischen zwei Messungen. Vor Beginn des Tages gibt es nichts.
    assert busiest(62) == (120, f"{HARBOUR}-grafik")
    assert busiest(30.2) == (60, f"{HARBOUR}-grafik")
    assert demo(standing_at=180)[0].earlier == ()
    assert demo()[0].earlier == ()


def test_consumption_only_grows_and_no_span_exceeds_a_longer_one() -> None:
    for earlier, later in pairwise(SECONDS):
        before, after = DAY.spending(earlier).offices, DAY.spending(later).offices
        for office, spending in after.items():
            for key, row in before[office].today.sessions.items():
                assert row.answers <= spending.today.sessions[key].answers
            for key, row in spending.today.sessions.items():
                assert row.answers <= spending.week.sessions[key].answers
                assert row.reread <= row.weighted


def test_a_new_office_has_used_nothing_and_that_is_known() -> None:
    day = Day(load_script(SCRIPT))
    new = day.attached.open("E:\\Projekte\\Neu hier")
    spending = day.spending(36).offices[new]
    assert (spending.today.sessions, spending.week.sessions, spending.review) == ({}, {}, None)
    assert day.spending(36).offices[HARBOUR] == DAY.spending(36).offices[HARBOUR]


def test_a_review_starts_the_count_anew() -> None:
    team = load_script(SCRIPT).offices[0].team
    assert team
    first, second = team.reviews
    before = DAY.spending(second.since - 1).offices[HARBOUR].review
    after = DAY.spending(second.since + 3).offices[HARBOUR].review
    assert before
    assert after
    assert (before.since, after.since) == (first.held, DAY.time(second.since))
    assert max(row.answers for row in after.sessions.values()) <= 3
    assert DAY.spending(0).offices[CLUB].review is None


def test_some_sessions_are_gone_and_some_nobody_knows() -> None:
    spending = DAY.spending(60)
    here = {person.id for person in DAY.people(60)}
    gone = set(spending.offices[HARBOUR].week.sessions) - here
    assert {spending.known[key].name for key in gone if key in spending.known} == {"Kisten zählen"}
    assert len(gone) == 2


def test_the_next_round_is_the_next_day_and_the_clock_never_runs_back() -> None:
    duration = DAY.duration
    assert (DAY.time(duration) - DAY.time(0)).days == 1
    assert DAY.time(62).strftime("%H:%M") == "15:02"
    assert DAY.people(duration + 60)[0].since > DAY.people(60)[0].since
    assert len(DAY.events(0, 2 * duration)) == 2 * len(DAY.events(0, duration))
    limits = DAY.limits(60)
    assert limits.week
    assert limits.week.resets_at > limits.measured == DAY.time(60)


def test_standing_still_gives_the_same_picture_without_events() -> None:
    now = 1000.0

    def clock() -> float:
        nonlocal now
        now += 7
        return now

    sources, time = demo(standing_at=62, clock=clock)
    first = [source.read() for source in (sources.people, sources.usage, sources.teams)]
    second = [source.read() for source in (sources.people, sources.usage, sources.teams)]
    assert first == second
    assert all(reading.events == () for reading in first)
    assert time() == DAY.time(62)


def test_running_delivers_every_event_exactly_once() -> None:
    now = 0.0
    sources, _ = demo(clock=lambda: now)
    seen: list[Event] = []
    done: list[Event] = []
    while now < 2 * DAY.duration:
        now += 0.7
        seen += sources.people.read().events + sources.teams.read().events
        done += sources.boards.read().events
    # Fertig wird etwas am Board nur einmal: Dort bleibt es auch am nächsten Tag fertig.
    expected = [event for event in DAY.events(0, now) if not isinstance(event, TaskDone)]
    assert len(seen) == len(expected)
    assert set(seen) == set(expected)
    titles = [event.title for event in done if isinstance(event, TaskDone)]
    assert titles == [
        "Der Kran hält die Kiste auch über dem Wasser",
        "Keine Ruckler mehr bei Nacht",
        "Förderband vom Kai zur Halle",
        "Laternen am Kai",
    ]


def test_what_stands_in_the_file_is_not_at_the_board() -> None:
    now = 0.0
    sources, _ = demo(clock=lambda: now, with_board=False)
    before = sources.teams.read().value[HARBOUR]
    assert before
    assert "| " in before.leftover.sheet
    now = 85.0
    assert not any(isinstance(event, TaskDone) for event in sources.teams.read().events)
    # Am Board stehen dann nur die Übergaben.
    tally = sources.boards.read().value[HARBOUR]
    assert set(tally.columns.values()) == {0}
    assert {each.by.role for each in tally.handed} == {"Leveldesign", "Coder", "Tester"}


def test_what_the_user_moved_away_the_demo_leaves_alone() -> None:
    now = 0.0
    sources, _ = demo(clock=lambda: now)
    assert sources.board
    sources.board.give_back(HARBOUR, 12, THE_USER)
    now = 85.0
    tally = sources.boards.read().value[HARBOUR]
    assert (tally.columns[Column.NEXT], len(tally.done)) == (4, 3)


def test_an_examiner_without_a_meeting_records_nothing() -> None:
    """Der Nutzer brach es ab, während er noch auswertete, oder im Drehbuch steht keines."""
    script = load_script(SCRIPT)
    store = filled_board(script)
    board = Board(store, lambda: DAY.time(0))
    conclude(board, script, HARBOUR, Actor("p", "Prüfer", "Prüfer"))
    board.meetings.open(CLUB)
    conclude(board, script, CLUB, Actor("p", "Prüfer", "Prüfer"))
    assert not board.meetings.every(HARBOUR)
    assert [each.stage for each in board.meetings.every(CLUB)] == [Stage.RUNNING]


def test_the_examiner_costs_something_in_the_demo_too() -> None:
    script = load_script(SCRIPT)
    board = Board(filled_board(script), lambda: DAY.time(0))
    board.meetings.open(HARBOUR)
    conclude(board, script, HARBOUR, Actor("p", "Prüfer", "Prüfer"))
    [held] = board.meetings.every(HARBOUR)
    assert held.measured
    assert held.spent


@pytest.mark.parametrize("language", Language)
def test_on_request_there_were_already_three_meetings(language: Language) -> None:
    """Eines ohne Messwert und eine Änderung, die nicht half: So ist alles davon zu sehen."""
    sources, _ = demo(clock=lambda: 0.0, language=language, after_meetings=True)
    assert sources.board
    last, worth = sources.board.meetings.worth(HARBOUR)
    assert last
    assert worth
    assert (last.number, worth.unknown) == (3, 1)
    assert (worth.helped, worth.not_helped, worth.open) == (0, 1, 1)
    # Sonst bleibt es bei der gespielten Runde aus dem Drehbuch.
    sources, _ = demo(clock=lambda: 0.0, language=language)
    assert sources.board
    assert sources.board.meetings.worth(HARBOUR) == (None, None)


def test_a_role_from_the_user_moves_somebody_to_another_desk() -> None:
    day = Day(load_script(SCRIPT))
    before = {person.id: person for person in day.people(62)}

    def given(role: str | None) -> dict[str, tuple[str | None, Desk | None]]:
        day.give_role(f"{HARBOUR}-tester", role)
        return {person.id: (person.role, person.desk) for person in day.people(62)}

    unchanged = {key: (person.role, person.desk) for key, person in before.items()}
    assert given("Ton") == unchanged | {f"{HARBOUR}-tester": ("Ton", Desk.FREE_1)}
    # Am Tisch der Grafik sitzt schon jemand.
    assert given("grafik") == unchanged | {f"{HARBOUR}-tester": ("Grafik", Desk.FREE_1)}
    assert given(None) == unchanged
    with pytest.raises(UnknownPersonError):
        day.give_role("niemand", "Ton")


def test_the_card_shows_the_messages_of_the_day_until_now() -> None:
    def said(second: float, key: str) -> list[str]:
        [found] = [one for one in DAY.people(second) if one.id == f"{HARBOUR}-{key}"]
        return [message.text.split(",")[0] for message in found.messages]

    assert said(29, "spiel") == []
    assert said(62, "spiel") == [
        "Der Greifer ist umgebaut",
        "Nach dem Laden lässt der Kran die Kiste fallen",
    ]
    assert said(64, "industrie")[-1] == "Ja"
    assert said(DAY.duration + 29, "spiel") == []  # Am nächsten Tag beginnt alles von vorn.


def test_the_demo_shows_a_hold_and_a_message_from_the_office() -> None:
    def shown(second: int, who: str) -> Person:
        return present(second)[f"{HARBOUR}-{who}"]

    assert shown(63, "industrie").letters == ()
    [letter] = shown(65, "industrie").letters
    assert (letter.text, letter.delivered) == ("Ja, die alte Halle kann weg.", DAY.time(64))
    assert [shown(second, "performance").pause for second in (93, 95)] == [None, Pause.STOPPED]


def test_a_hold_lets_the_step_finish_and_frees_the_programs() -> None:
    day, spiel = Day(load_script(SCRIPT)), f"{HARBOUR}-spiel"

    def look(second: float) -> Person:
        return next(person for person in day.people(second) if person.id == spiel)

    before = look(62)
    assert (before.condition, before.activity) == (Condition.WORKING, Activity.TESTING)
    day.hold(spiel, 62)
    stopping = look(62 + STEP / 2)
    assert (stopping.condition, stopping.pause) == (Condition.WORKING, Pause.STOPPING)
    assert said(stopping.sentence) == f"Hält an … {said(before.sentence)}"
    assert spiel in day.usage(62 + STEP / 2).godot[HARBOUR].seats
    day.hold(spiel, 63)  # Es zählt der erste Knopfdruck.
    stopped = look(62 + STEP)
    assert (stopped.condition, stopped.activity, stopped.pause, stopped.since) == (
        Condition.ON_HOLD, Activity.NOTHING, Pause.STOPPED, day.time(62 + STEP),
    )  # fmt: skip
    assert spiel not in day.usage(62 + STEP).godot[HARBOUR].seats
    assert look(100).since == stopped.since
    assert "Kevin steht auf Hold." in {
        german(row.reason) for row in state(100, day).closing.obstacles if row.person == spiel
    }
    day.release(spiel, 101)
    assert (look(101).condition, look(101).pause) == (Condition.WORKING, None)


def test_a_hold_also_stops_blender() -> None:
    day, grafik = Day(load_script(SCRIPT)), f"{HARBOUR}-grafik"

    def programs(second: float) -> set[str]:
        [row] = [row for row in day.usage(second).rows if row.session == grafik]
        return {program.name for program in row.load.programs}

    day.hold(grafik, 72)
    assert "Blender" in programs(72)
    assert "Blender" not in programs(72 + STEP)


def test_who_rests_stands_at_once_and_a_question_stays_open() -> None:
    day = Day(load_script(SCRIPT))
    for key in ("leitung", "grafik"):
        day.hold(f"{HARBOUR}-{key}", 62)
    people = {person.id: person for person in day.people(62)}
    leader, artist = people[f"{HARBOUR}-leitung"], people[f"{HARBOUR}-grafik"]
    assert (leader.condition, leader.pause, leader.since) == (
        Condition.ON_HOLD, Pause.STOPPED, day.time(62),
    )  # fmt: skip
    assert (artist.condition, artist.pause) == (Condition.WAITING_FOR_USER, Pause.STOPPING)


def test_the_hold_of_the_script_can_be_released() -> None:
    day, person = Day(load_script(SCRIPT)), f"{HARBOUR}-performance"

    def look(second: float) -> tuple[Condition, Pause | None]:
        found = next(each for each in day.people(second) if each.id == person)
        return found.condition, found.pause

    day.release(person, 90)  # Zu früh, das ändert nichts.
    assert look(95) == (Condition.ON_HOLD, Pause.STOPPED)
    day.release(person, 96)
    assert look(96) == (Condition.WORKING, None)
    day.hold(person, 97)
    assert look(97 + STEP) == (Condition.ON_HOLD, Pause.STOPPED)
    assert look(107) == (Condition.ON_HOLD, Pause.STOPPED)  # Im Drehbuch arbeitet sie wieder.


def test_a_new_session_knows_nothing_of_the_old_hold_and_letters() -> None:
    day, person = Day(load_script(SCRIPT)), f"{HARBOUR}-leitung"
    day.hold(person, 62)
    day.write(person, "Bis morgen", 62)
    [leader] = [each for each in day.people(day.duration + 62) if each.id == person]
    assert (leader.condition, leader.pause, leader.letters) == (Condition.FREE, None, ())


def test_a_message_waits_for_the_end_of_the_step_and_of_the_hold() -> None:
    day, spiel = Day(load_script(SCRIPT)), f"{HARBOUR}-spiel"

    def letters(second: float) -> list[tuple[str, bool]]:
        [found] = [person for person in day.people(second) if person.id == spiel]
        return [(letter.text, letter.delivered is not None) for letter in found.letters]

    first = day.write(spiel, "Nimm Grün", 62)
    wrong = day.write(spiel, "Nimm Rot", 63)
    assert letters(63) == [("Nimm Grün", False), ("Nimm Rot", False)]
    day.withdraw(spiel, wrong, 63)
    with pytest.raises(UnknownLetterError):
        day.withdraw(spiel, wrong, 63)
    assert letters(62 + STEP) == [("Nimm Grün", True)]
    with pytest.raises(DeliveredError):
        day.withdraw(spiel, first, 67)
    day.hold(spiel, 67)
    day.write(spiel, "Danach Blau", 68)
    assert letters(80) == [("Nimm Grün", True), ("Danach Blau", False)]
    day.release(spiel, 81)
    assert letters(81) == [("Nimm Grün", True), ("Danach Blau", True)]


def test_a_message_from_the_script_has_arrived() -> None:
    day, person = Day(load_script(SCRIPT)), f"{HARBOUR}-industrie"
    [letter] = [each.letters[0] for each in day.people(65) if each.id == person]
    with pytest.raises(DeliveredError):
        day.withdraw(person, letter.id, 65)


def test_an_answer_from_the_office_ends_the_question() -> None:
    day, artist = Day(load_script(SCRIPT)), f"{HARBOUR}-grafik"

    def look(second: float) -> Person:
        return next(each for each in day.people(second) if each.id == artist)

    inquiry = look(52).inquiry
    assert inquiry
    assert (inquiry.at, inquiry.questions[0].text) == (look(52).since, look(52).sentence)
    for wrong in (inquiry.id + "0", ""):
        with pytest.raises(AnsweredError):
            day.answer(artist, wrong, [Reply((0,))], 52)
    with pytest.raises(UnfitReplyError):
        day.answer(artist, inquiry.id, [Reply((0,), "oder blau")], 52)
    assert look(52).inquiry == inquiry
    day.answer(artist, inquiry.id, [Reply((0,))], 53)
    person = look(53)
    assert (person.condition, person.activity, said(person.sentence), person.since) == (
        Condition.WORKING, Activity.THINKING, "Denkt nach", day.time(53),
    )  # fmt: skip
    assert person.inquiry is None
    with pytest.raises(AnsweredError):
        day.answer(artist, inquiry.id, [Reply((1,))], 54)
    # Am nächsten Tag fragt sie wieder, und die alte Antwort gilt nicht.
    tomorrow = look(day.duration + 52).inquiry
    assert tomorrow
    assert tomorrow.id != inquiry.id


def test_the_demo_shows_one_question_and_several_at_once() -> None:
    asked = {
        tuple(question.multiple for question in person.inquiry.questions)
        for second in SECONDS
        for person in DAY.people(second)
        if person.inquiry
    }
    assert asked == {(False,), (False, True)}


def test_an_answer_counts_even_while_the_demo_stands_still() -> None:
    sources, _ = demo(standing_at=52)
    assert sources.controls
    artist = f"{HARBOUR}-grafik"

    def inquiry() -> Inquiry | None:
        people = sources.people.read().value
        return next(each.inquiry for each in people if each.id == artist)

    asked = inquiry()
    assert asked
    sources.controls.answer(artist, asked.id, [Reply(text="Gestreift")])
    assert inquiry() is None


def test_the_demo_steers_only_who_is_there_and_steerable() -> None:
    sources, _ = demo(standing_at=62)
    assert sources.controls
    everyone = sources.controls.everyone()
    assert set(everyone) == {
        *(f"{HARBOUR}-{key}" for key in ("leitung", "spiel", "grafik", "industrie", "performance")),
        f"{CLUB}-startseite",
    }
    assert {person.mailbox for person in sources.people.read().value} == {*everyone, None}
    assert {*(sources.controls.post() or {})} == {*everyone}
    for person in (f"{HARBOUR}-tester", "niemand"):
        with pytest.raises(NotSteerableError):
            sources.controls.hold(person)
    leader = f"{HARBOUR}-leitung"
    letter = sources.controls.write(leader, "Guten Tag")
    sources.controls.withdraw(leader, letter)
    sources.controls.hold(leader)
    sources.controls.release(leader)
    [found] = [person for person in sources.people.read().value if person.id == leader]
    assert (found.condition, found.letters) == (Condition.FREE, ())
    gone = [person for person in DAY.people(DAY.duration - 1) if person.steerable]
    assert gone == []


def test_a_message_from_the_office_is_heard_once_when_it_arrives() -> None:
    now = 0.0
    sources, time = demo(clock=lambda: now)
    now = 62.0
    sources.people.read()
    assert sources.controls
    spiel = f"{HARBOUR}-spiel"
    green = sources.controls.write(spiel, "Nimm Grün")
    withdrawn = sources.controls.write(spiel, "Nimm Rot")
    assert sources.people.read().events == ()
    sources.controls.withdraw(spiel, withdrawn)
    now += STEP
    reading = sources.people.read()
    heard = Message(HARBOUR, time(), USER, spiel, "Nimm Grün", letter=green)
    assert [event for event in reading.events if event.at == time()] == [heard]
    [person] = [each for each in reading.value if each.id == spiel]
    assert person.messages[-1] == heard
    assert heard not in sources.people.read().events


def test_an_enclosure_goes_with_a_message_and_is_heard_without_a_word() -> None:
    sources, time = demo(standing_at=62)
    sources.people.read()
    assert sources.controls
    leader = f"{HARBOUR}-leitung"
    first, second = (sources.controls.enclose(file, b"Zeile") for file in ("a.log", "b.log"))
    assert first != second
    with pytest.raises(UnknownEnclosureError):
        sources.controls.write(leader, "Guten Tag", [first, "1-a.png"])
    letter = sources.controls.write(leader, "", [first, second])
    reading = sources.people.read()
    assert reading.events == (Message(HARBOUR, time(), USER, leader, "", 2, letter),)
    [person] = [each for each in reading.value if each.id == leader]
    assert (person.letters[-1].text, person.letters[-1].enclosures) == ("", 2)


def test_a_message_is_heard_even_while_the_demo_stands_still() -> None:
    sources, time = demo(standing_at=62)
    sources.people.read()
    assert sources.controls
    leader = f"{HARBOUR}-leitung"
    letter = sources.controls.write(leader, "Guten Tag")
    heard = Message(HARBOUR, time(), USER, leader, "Guten Tag", letter=letter)
    assert sources.people.read().events == (heard,)
    assert sources.people.read().events == ()


def test_a_finished_card_cost_the_same_wherever_it_is_shown() -> None:
    script = load_script(SCRIPT)
    figures = Board(filled_board(script), lambda: script.begin).numbers.look(HARBOUR).cards
    spent = {card.number: card for card in DAY.spending(62).offices[HARBOUR].cards}
    assert len(figures) == 3
    for card in figures:
        assert card.values[Measure.SPENT] == spent[card.number].consumption.weighted


def test_a_finished_card_hangs_in_every_backup_where_it_was_that_day() -> None:
    script = load_script(SCRIPT)
    [board] = [office.board for office in script.offices if office.board]
    for card in board.cards:
        if not (measured := card.measured):
            continue
        for earlier in board.earlier:
            hours = earlier.days_ago * 24 + 4.8  # Um kurz nach neun.
            there = card.number not in earlier.without
            assert there == (hours <= measured.taken + 2)
            if there:
                expected = Column.DONE if hours < measured.done else Column.RUNNING
                assert earlier.columns.get(card.number, card.column) is expected


def test_what_was_handed_in_on_a_branch_that_is_gone_never_arrives() -> None:
    sources, _ = demo(standing_at=62)
    [office] = [each for each in sources.offices.read().value if each.id == "mondhafen"]
    assert sources.git
    gone, kept = Tip("0" * 40, "weg"), Tip("0" * 40, "karte-9-container")
    found = sources.git.reached(office, [gone, kept])
    assert (found[gone].reach, found[kept].reach) == (Reach.NEVER, Reach.WAITING)
