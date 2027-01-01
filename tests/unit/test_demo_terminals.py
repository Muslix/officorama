"""In der Vorführung lassen sich Terminals zeigen und verstecken wie am echten PC."""

import time

import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building
from officorama.buero.domain.readings import Condition
from officorama.buero.ports.terminals import TerminalRoom
from officorama.steuerung.domain.background import Trouble
from officorama.steuerung.domain.launch import NoWindowError
from officorama.steuerung.domain.models import PRESET
from tests.unit.post import FakeMailboxes
from tests.unit.test_app import Office as Page
from tests.unit.test_app import running
from tests.unit.test_demo_starts import HARBOUR, Demo
from tests.unit.test_dispatch_web import QUICK


def room(day: Demo) -> TerminalRoom:
    assert day.sources.terminals
    return day.sources.terminals


def seen(day: Demo) -> dict[str, bool | None]:
    """Je Person mit eigenem Terminal, ob es zu sehen ist."""
    return {key: each.terminal.visible for key, each in day.read()[0].items() if each.terminal}


def test_everybody_the_office_started_has_a_hidden_terminal() -> None:
    day = Demo()
    day.now = 62
    before = seen(day)
    assert set(before.values()) == {False}
    assert "mondhafen-spiel" in before
    assert "mondhafen-tester" not in before
    room(day).show("mondhafen-spiel")
    assert room(day).hidden() == len(before) - 1
    assert seen(day)["mondhafen-spiel"] is True
    room(day).hide("mondhafen-spiel")
    assert seen(day) == before
    assert (room(day).show_all(), room(day).show_all()) == (len(before), 0)
    assert room(day).hide_all() == len(before)
    with pytest.raises(NoWindowError):
        room(day).show("mondhafen-tester")


def test_somebody_does_not_answer_until_the_user_looks_into_the_terminal() -> None:
    day = Demo()
    day.now = 145
    people, _ = day.read()
    person = people["vereinsseite-termine"]
    assert person.terminal
    assert (person.condition, person.steerable) == (Condition.WAITING_FOR_USER, False)
    assert (person.terminal.trouble, person.terminal.visible) == (Trouble.SILENT, False)


def test_a_click_into_the_terminal_stops_somebody_until_the_user_lifts_it() -> None:
    day, who = Demo(), "vereinsseite-startseite"
    assert day.sources.controls
    day.now = 157
    person = day.read()[0][who]
    assert person.terminal
    assert (person.condition, person.stuck) == (Condition.FREE, ())
    assert person.terminal.marked
    day.now = 159
    person = day.read()[0][who]
    assert (len(person.untouched), person.stuck) == (1, ())
    day.now = 163
    person = day.read()[0][who]
    assert person.stuck == person.untouched
    assert person.answered is None or person.answered < person.letters[-1].written
    assert person.terminal
    assert person.terminal.marked
    day.sources.controls.unmark(who, person.terminal.marked)
    person = day.read()[0][who]
    assert person.terminal
    assert (person.terminal.marked, person.stuck) == (None, ())
    assert person.answered
    assert person.answered > person.letters[-1].written


def test_on_hold_nobody_stands_still_in_the_demo() -> None:
    day, who = Demo(), "vereinsseite-startseite"
    assert day.sources.controls
    day.now = 163
    day.sources.controls.hold(who)
    assert day.read()[0][who].stuck == ()


@pytest.mark.parametrize("background", [True, False])
def test_the_choice_holds_for_the_next_start(background: bool) -> None:
    day = Demo()
    day.now = 10
    assert room(day).in_background()
    room(day).start_in_background(background)
    assert room(day).in_background() is background
    day.starts.start("mondhafen", HARBOUR, PRESET, "Prüfer (Mondhafen)")
    assert ("mondhafen-neu-1" in seen(day)) is background


def test_the_page_lifts_a_marking_and_nothing_else() -> None:
    route = "personen/vereinsseite-startseite/markierung/aufheben"
    with running(Building(*demo(standing_at=163), QUICK)) as (client, _, _):
        page = Page(client, FakeMailboxes())

        def shown() -> tuple[bool, bool, list[str]]:
            state = client.get("/api/stand").json()
            [person] = [
                each
                for office in state["bueros"]
                for each in office["personen"]
                if each["id"] == "vereinsseite-startseite"
            ]
            calls = [each["art"] for each in state["fuer_dich"] if each["person"] == person["id"]]
            return person["markiert"], person["post"][0]["ohne_zug"], calls

        assert shown() == (True, True, ["terminal"])
        assert page.says(route)[0] == 204
        end = time.monotonic() + 5
        while shown()[0]:
            assert time.monotonic() < end
            time.sleep(0.01)
        assert shown() == (False, False, [])
        assert page.says(route)[0] == 204  # Ein zweiter Klick tut nichts.
        assert page.says("personen/niemand/markierung/aufheben")[0] == 404
