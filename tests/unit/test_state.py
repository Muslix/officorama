from dataclasses import replace
from datetime import datetime, timedelta

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.domain.card import Column
from officorama.board.domain.tally import EMPTY, CardInBrief, OpenQuestion, Tally
from officorama.buero.domain.events import USER, Arrival, Message
from officorama.buero.domain.marks import marks
from officorama.buero.domain.readings import (
    MESSAGES_KEPT,
    Alert,
    Condition,
    GodotPlaces,
    Load,
    Machine,
    NamedLoad,
    Office,
    Program,
    Usage,
)
from officorama.buero.domain.spending import Consumption, OfficeSpending, Span, Spending
from officorama.buero.domain.state import Assignment, NoticeKind, Readings, assemble
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.team.domain.team import Stage, Task, Team
from tests.unit.language import german
from tests.unit.offices import NOON, person

HARBOUR = Office("hafen", "Hafen", "D:\\Hafen")
CLUB = Office("verein", "Verein", "D:\\Verein")
MACHINE = Machine(50, 9000, 32000, 20, 1000, 12000)


def task(number: str, who: str, stage: Stage = Stage.RUNNING) -> Task:
    return Task(number, f"Aufgabe {number}", who, "", "", stage)


def test_every_office_has_only_its_own_people_team_and_places() -> None:
    state = assemble(
        NOON,
        Readings(
            offices=(HARBOUR, CLUB),
            people=(person("a"), person("b", "verein"), person("c", "geschlossen")),
            usage=Usage(godot={"hafen": GodotPlaces(("a", None))}),
            teams={"hafen": Team()},
            boards={"hafen": replace(EMPTY, completed=(NOON, NOON))},
            spending=Spending(
                {
                    "verein": OfficeSpending(
                        today=Span(
                            NOON, {"b": Consumption(answers=3), "fort": Consumption(answers=6)}
                        ),
                        week=Span(NOON),
                    )
                }
            ),
        ),
        (),
    )
    harbour, club = state.offices
    assert [member.person.id for member in harbour.members] == ["a"]
    assert [member.person.id for member in club.members] == ["b"]
    assert (harbour.godot.seats, club.godot.seats) == (("a", None), ())
    assert (harbour.team, club.team) == (Team(done_since_review=2), None)
    # Das Büro zählt auch Sitzungen von heute mit, die es nicht mehr gibt.
    assert club.spending
    assert club.members[0].consumption == Consumption(answers=3)
    assert club.spending.today.total == Consumption(answers=9)
    # Das andere ist noch nicht gelesen. Das ist etwas anderes als kein Verbrauch.
    assert (harbour.members[0].consumption, harbour.spending) == (None, None)


@pytest.mark.parametrize(
    "readings",
    [
        Readings(usage=Usage(godot={"hafen": GodotPlaces((None, None))})),
        Readings(usage=Usage(blender=frozenset({"hafen"}))),
        Readings(rendered={"hafen"}),
    ],
    ids=["Godot", "Blender", "jemand renderte"],
)
def test_the_render_desk_stands_where_godot_or_blender_is_used(readings: Readings) -> None:
    harbour, club = assemble(NOON, replace(readings, offices=(HARBOUR, CLUB)), ()).offices
    assert (harbour.renders, club.renders) == (True, False)


def test_the_card_in_progress_wins_over_the_title_of_the_session() -> None:
    board = replace(EMPTY, running=(CardInBrief(2, "Kran", "a"), CardInBrief(3, "Kai", "b")))
    people = (
        person("a", role="Spiel", title="Titel"),
        person("b", title="Titel"),
        person("c", role="Grafik", title="Leuchtturm"),
        person("d"),
        # Der Titel wiederholt nur die Rolle, also steht hier keine Aufgabe.
        person("e", role="Tester", title="Tester (Hafen)"),
    )
    readings = Readings(offices=(HARBOUR,), people=people, boards={"hafen": board})
    state = assemble(NOON, readings, ())
    assert [member.assignment for member in state.offices[0].members] == [
        Assignment("2", "Kran"),
        Assignment("3", "Kai"),
        Assignment(None, "Leuchtturm"),
        None,
        None,
    ]


def test_without_a_measurement_the_load_is_unknown_and_not_zero() -> None:
    state = assemble(NOON, Readings(offices=(HARBOUR,), people=(person("a"),)), ())
    assert state.machine is None
    assert state.offices[0].load is None
    assert state.offices[0].members[0].load is None


@given(st.lists(st.tuples(st.sampled_from(["a", "b", "c", "fremd", None]), st.integers(0, 1000))))
def test_the_load_of_all_offices_and_the_rest_is_the_load_of_the_machine(
    rows: list[tuple[str | None, int]],
) -> None:
    usage = Usage(
        MACHINE, tuple(NamedLoad("x", Load(ram, ram, ram, ram), session) for session, ram in rows)
    )
    people = (person("a"), person("b", "verein"), person("c", "geschlossen"))
    state = assemble(NOON, Readings(offices=(HARBOUR, CLUB), people=people, usage=usage), ())
    offices = sum(office.load.ram_mb for office in state.offices if office.load)
    others = sum(row.load.ram_mb for row in state.other_loads)
    assert offices + others == sum(ram for _, ram in rows)


def test_several_rows_of_one_session_count_together_with_their_programs() -> None:
    rows = (
        NamedLoad(
            "x",
            Load(3, 30, 0, 1, (Program("Claude", 1, 1, 10, 0), Program("Godot", 1, 2, 20, 0))),
            "a",
        ),
        NamedLoad("x", Load(4, 5, 6, 2, (Program("Godot", 1, 4, 5, 6),)), "a"),
    )
    state = assemble(
        NOON, Readings(offices=(HARBOUR,), people=(person("a"),), usage=Usage(MACHINE, rows)), ()
    )
    assert state.offices[0].members[0].load == Load(
        7, 35, 6, 3, (Program("Claude", 1, 1, 10, 0), Program("Godot", 2, 6, 25, 6))
    )


SILENT = Terminal("k-1", False, NOON, Trouble.SILENT)


def test_for_you_collects_everything_from_all_offices_oldest_first() -> None:
    def ago(minutes: int) -> datetime:
        return NOON - timedelta(minutes=minutes)

    waiting = Condition.WAITING_FOR_USER
    state = assemble(
        NOON,
        Readings(
            offices=(HARBOUR, CLUB),
            people=(
                person("a", condition=waiting, sentence="Rot oder weiß?", since=ago(5)),
                person("b", "verein", condition=waiting, needs_approval=True, since=ago(9)),
                person("c", condition=waiting, terminal=SILENT, since=ago(4)),
                person("e", terminal=replace(SILENT, trouble=None)),
                person("d", "geschlossen", condition=waiting),
            ),
            boards={"hafen": replace(EMPTY, asked=(OpenQuestion(1, "Bei Sturm?", ago(7)),))},
            alerts=(
                Alert("w1", None, None, "Limit reicht nicht.", ago(1)),
                Alert("w2", "verein", None, "Dieselbe Datei.", ago(2)),
                Alert("w3", "geschlossen", None, "Dieselbe Datei.", ago(3)),
            ),
        ),
        (),
    )
    assert [(notice.kind, notice.office, notice.person) for notice in state.for_you] == [
        (NoticeKind.APPROVAL, "verein", "b"),
        (NoticeKind.TASK, "hafen", None),
        (NoticeKind.QUESTION, "hafen", "a"),
        (NoticeKind.TERMINAL, "hafen", "c"),
        (NoticeKind.WARNING, "verein", None),
        (NoticeKind.WARNING, None, None),
    ]


def test_everybody_sees_the_finished_cards_that_were_theirs() -> None:
    done = (CardInBrief(1, "Kran", "a"), CardInBrief(2, "Kai", "b"), CardInBrief(3, "Tor", "a"))
    people = (person("a", role="Spiel"), person("b", role="Grafik"), person("c", "verein"))
    readings = Readings(
        offices=(HARBOUR, CLUB), people=people, boards={"hafen": replace(EMPTY, done=done)}
    )
    state = assemble(NOON, readings, ())
    found = {member.person.id: member.done for office in state.offices for member in office.members}
    assert found == {
        "a": (Assignment("1", "Kran"), Assignment("3", "Tor")),
        "b": (Assignment("2", "Kai"),),
        "c": (),
    }


def test_a_person_remembers_only_the_latest_messages_of_their_own() -> None:
    def message(number: int, sender: str = "a", recipient: str = "b") -> Message:
        return Message("hafen", NOON, sender, recipient, f"Nummer {number}")

    one = person("a").after([message(1), message(2, "b", "c"), Arrival("hafen", NOON, "a")])
    assert one.messages == (message(1),)
    assert one.after([message(3, "b", "c")]) is one
    more = [message(number, USER, "a") for number in range(2, 20)]
    assert one.after(more).messages == tuple(more[-MESSAGES_KEPT:])


def test_before_the_board_was_read_nobody_knows_what_there_is_to_do() -> None:
    readings = Readings(
        offices=(HARBOUR,),
        people=(person("a", role="Spiel"),),
        teams={"hafen": Team(done_since_review=4)},
        boards=None,
    )
    state = assemble(NOON, readings, ())
    [office] = state.offices
    assert state.for_you == ()
    assert (office.members[0].assignment, office.members[0].done) == (None, ())
    assert list(marks(state, (), german)) == []
    assert (office.board, office.team and office.team.done_since_review) == (None, 0)


def test_who_works_on_what_stands_at_the_board() -> None:
    board = Tally(
        0,
        dict.fromkeys(Column, 0),
        0,
        1,
        running=(CardInBrief(12, "Kran", "a"),),
        done=(CardInBrief(9, "Kai", "a"), CardInBrief(8, "Tor", "b")),
    )
    people = (person("a", role="Spiel"), person("b", role="Spiel", title="Baut weiter"))
    readings = Readings(offices=(HARBOUR,), people=people, boards={"hafen": board})
    state = assemble(NOON, readings, ())
    assert state.for_you == ()
    first, second = state.offices[0].members
    assert (first.assignment, first.done) == (Assignment("12", "Kran"), (Assignment("9", "Kai"),))
    assert (second.assignment, second.done) == (
        Assignment(None, "Baut weiter"),
        (Assignment("8", "Tor"),),
    )
