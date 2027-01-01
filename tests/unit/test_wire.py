"""Der Stand hat genau den Aufbau, der in docs/spec.md, Abschnitt 5, als Beispiel steht."""

import json
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest

from officorama.board.application.counting import Counting
from officorama.buero.adapters.demo import SCRIPT, Day
from officorama.buero.adapters.demo_board import filled_board
from officorama.buero.adapters.demo_helpers import demo_helpers
from officorama.buero.adapters.demo_script import load_script
from officorama.buero.adapters.wire import event_as_json, load_hour_as_json, state_as_json
from officorama.buero.domain.events import (
    Arrival,
    Departure,
    MeetingBegins,
    Message,
    TaskDone,
)
from officorama.buero.domain.handovers import HandoverStand
from officorama.buero.domain.load_hour import LoadHour, shared
from officorama.buero.domain.readings import Alert, Checkout, Limits, Office
from officorama.buero.domain.state import Readings, SourceStatus, assemble
from officorama.git.domain.repository import Commit, Repository
from officorama.plaetze.domain.line import Line, Waiting
from officorama.shared.language import Language, speaking
from officorama.sitzungen.domain.tokens import NAMELESS
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.post import Letter
from tests.unit.language import german
from tests.unit.offices import NOON, person

SPEC = Path(__file__).parents[2] / "docs" / "spec.md"


def example(route: str = "/api/stand", method: str = "GET") -> Any:
    """Was laut Abschnitt 5 auf `GET <route>` kommt. Gesucht nach dem Absatz darüber und nicht nach
    der Nummer: Die verschiebt sich mit jedem neuen Beispiel."""
    section = SPEC.read_text(encoding="utf-8").partition("\n## 5.")[2].partition("\n## 6.")[0]
    blocks = re.findall(r"((?:.+\n)+)\n```json\n((?:.*\n)*?)```", section)
    wanted = re.compile(rf"`{method} {re.escape(route)}(?!/)")
    [found] = [block for above, block in blocks if wanted.search(above)]
    return json.loads(found)


def differences(expected: object, actual: object, path: str = "stand") -> Iterator[str]:
    if actual is None:
        return
    if isinstance(expected, dict):
        assert isinstance(actual, dict), path
        wanted, given = cast("dict[str, object]", expected), cast("dict[str, object]", actual)
        if wanted.keys() != given.keys():
            yield f"{path}: {sorted(wanted.keys() ^ given.keys())}"
        for key in wanted.keys() & given.keys():
            yield from differences(wanted[key], given[key], f"{path}.{key}")
    elif isinstance(expected, list):
        assert isinstance(actual, list), path
        for item in cast("list[object]", actual):
            yield from differences(cast("list[object]", expected)[0], item, f"{path}[]")
    elif isinstance(expected, str) and " | " in expected:
        if actual not in expected.split(" | "):
            yield f"{path}: {actual}"
    elif isinstance(expected, (int, float)) and not isinstance(expected, bool):
        assert isinstance(actual, (int, float)), path
    else:
        assert type(expected) is type(actual), path


def example_state() -> Any:
    """Die Einstellungen legt erst der Server dazu (`test_settings_web.py`)."""
    state = example()
    del state["einstellungen"]
    return state


def demo_state(second: int) -> object:
    script = load_script(SCRIPT)
    day = Day(script)
    readings = Readings(
        offices=day.offices(second),
        people=day.people(second),
        usage=day.usage(second),
        teams=day.teams(second),
        boards=Counting(filled_board(script)).tallies(),
        spending=day.spending(second),
        limits=day.limits(second),
        alerts=day.alerts(second),
        checkouts=day.checkouts(second),
        helpers=demo_helpers(script, day.time, second),
    )
    sources = (SourceStatus("Last"), SourceStatus("Team", "BRETT.md fehlt", NOON))
    state = state_as_json(assemble(day.time(second), readings, sources), german)
    return json.loads(json.dumps(state))


def test_the_demo_matches_the_example_at_any_time() -> None:
    for second in range(0, 180, 3):
        assert list(differences(example_state(), demo_state(second))) == []


def test_the_hour_of_load_matches_its_example_and_looks_like_the_state() -> None:
    def keys(value: object) -> set[str]:
        assert isinstance(value, dict)
        return set(cast("dict[str, object]", value))

    day = Day(load_script(SCRIPT))
    hour = LoadHour()
    hour.add(day.time(62), day.usage(62))
    moments = shared(hour.until(day.time(62)), day.offices(62), day.people(62))
    actual = json.loads(json.dumps(load_hour_as_json(moments)))
    [wanted] = example("/api/last")["momente"]
    [moment] = actual["momente"]
    assert (keys(moment), keys(moment["rechner"])) == (keys(wanted), keys(wanted["rechner"]))
    assert moment["zeit"] == "2026-12-28T15:02:00+01:00"
    # In der angehaltenen Vorführung ist der letzte Augenblick genau der Stand.
    state = cast("Any", demo_state(62))
    people = {each["id"]: each["last"] for office in state["bueros"] for each in office["personen"]}
    assert moment["personen"] == people
    assert moment["andere_last"] == state["andere_last"]
    assert [each["sitzung"] for each in moment["andere_last"]] == ["rezepte", None, None]
    assert keys(wanted["personen"]["<person>"]) == keys(people["mondhafen-spiel"])


def test_the_empty_state_matches_the_example() -> None:
    state = state_as_json(assemble(NOON, Readings(), ()), german)
    assert list(differences(example_state(), state)) == []
    assert (state["bueros"], state["rechner"], state["limits"]) == ([], None, None)
    assert state["zeit"] == "2026-12-28T12:00:00+00:00"


@pytest.mark.parametrize(
    ("visible", "word"), [(None, "fehlt"), (True, "sichtbar"), (False, "versteckt")]
)
def test_a_terminal_is_there_seen_or_missing(visible: bool | None, word: str) -> None:
    readings = Readings(
        offices=(Office("hafen", "Hafen", "D:\\Hafen"),),
        people=(person(terminal=Terminal("k-1", visible, NOON)),),
    )
    state = json.loads(json.dumps(state_as_json(assemble(NOON, readings, ()), german)))
    assert state["bueros"][0]["personen"][0]["terminal"] == word


@pytest.mark.parametrize(
    ("trouble", "lost"),
    [(None, False), (Trouble.SILENT, False), (Trouble.FAILED, True), (Trouble.MISSING, True)],
)
def test_where_a_start_failed_there_is_no_session(trouble: Trouble | None, *, lost: bool) -> None:
    readings = Readings(
        offices=(Office("hafen", "Hafen", "D:\\Hafen"),),
        people=(person(terminal=Terminal("k-1", visible=True, since=NOON, trouble=trouble)),),
    )
    state = json.loads(json.dumps(state_as_json(assemble(NOON, readings, ()), german)))
    assert state["bueros"][0]["personen"][0]["ohne_sitzung"] is lost


def test_unknown_values_are_null() -> None:
    nobody = replace(person("p1"), desk=None)
    readings = Readings(
        offices=Day(load_script(SCRIPT)).offices(0),
        people=(replace(nobody, office="mondhafen"),),
        limits=Limits(None, None, NOON),
        alerts=(Alert("w1", None, None, "Limit reicht nicht.", NOON),),
    )
    state = json.loads(json.dumps(state_as_json(assemble(NOON, readings, ()), german)))
    [shown] = state["bueros"][0]["personen"]
    unknown = {key for key, value in shown.items() if value is None}
    assert unknown == {
        "rolle", "tisch", "hold", "aufgabe", "last", "modell", "kontext", "verbrauch_heute",
        "commits_heute", "uebergabe", "abloesung", "geantwortet", "rueckfrage", "terminal",
            "naechste_karte", "zugestellt", "wartet_auf_platz",
            "frisch", "entsorgt",
    }  # fmt: skip
    assert (state["bueros"][0]["verbrauch"], state["bueros"][0]["verbrauch_heute"]) == (None, None)
    assert (state["limits"]["woche"], state["limits"]["fuenf_stunden"]) == (None, None)
    [warning] = state["fuer_dich"]
    assert (warning["art"], warning["buero"], warning["person"]) == ("warnung", None, None)


def test_an_overlap_is_told_in_words_and_with_its_addressee() -> None:
    state = cast("Any", demo_state(90))
    notices = {each["an"]: each for each in state["fuer_dich"]}
    assert notices.keys() == {None, "person", "leitung"}
    assert notices[None]["vorschlag"] is None
    assert notices["leitung"]["text"].startswith("Hier ändern Greta (leuchtturm) und Jonas")
    assert notices["leitung"]["vorschlag"].startswith("Zwei ändern gerade dieselben Dateien: ")
    people = {each["id"]: each["ueberschneidungen"] for each in state["bueros"][0]["personen"]}
    [shared] = people["mondhafen-industrie"]
    assert (shared["mit"], len(shared["dateien"]), shared["weitere"]) == (
        "Greta (leuchtturm)", 5, 3,
    )  # fmt: skip
    assert people["mondhafen-spiel"] == []


def test_the_example_names_every_stand_of_a_handover() -> None:
    [office] = example()["bueros"]
    [shown] = office["personen"]
    stands = shown["uebergabe"]["stand"].split(" | ")
    assert stands == [stand.value for stand in HandoverStand]


def test_commits_have_a_short_title_and_a_time() -> None:
    day = Day(load_script(SCRIPT))
    checkout = Checkout(Repository(NOON, commits=(Commit("1", NOON, "Kran " * 50),)))
    readings = Readings(offices=day.offices(0), checkouts={"mondhafen": checkout})
    state = json.loads(json.dumps(state_as_json(assemble(NOON, readings, ()), german)))
    harbour, club = state["bueros"]
    [commit] = harbour["commits_heute_team"]
    assert (commit["id"], len(commit["titel"]), commit["gekuerzt"]) == ("1", 140, True)
    assert commit["zeit"] == "2026-12-28T12:00:00+00:00"
    assert club["commits_heute_team"] is None  # Noch nicht gelesen ist nicht „keine“.


def test_events_name_their_kind_office_and_time() -> None:
    base = {"buero": "hafen", "zeit": "2026-12-28T12:00:00+00:00"}
    assert [
        event_as_json(event)
        for event in (
            Message("hafen", NOON, "du", "p1", "", enclosures=2),
            Arrival("hafen", NOON, "p1"),
            Departure("hafen", NOON, "p1"),
            TaskDone("hafen", NOON, None, "Kran"),
            MeetingBegins("hafen", NOON),
        )
    ] == [
        {"art": "nachricht", **base, "von": "du", "an": "p1", "text": "", "anhaenge": 2},
        {"art": "kommt", **base, "person": "p1"},
        {"art": "geht", **base, "person": "p1"},
        {"art": "fertig", **base, "person": None, "titel": "Kran"},
        {"art": "meeting_beginnt", **base},
    ]


def test_only_the_beginning_of_a_message_leaves_the_server() -> None:
    def text(length: int) -> object:
        return event_as_json(Message("hafen", NOON, "p1", "p2", "x" * length))["text"]

    assert text(140) == "x" * 140
    assert text(141) == "x" * 139 + "…"


def test_the_state_says_where_the_rest_of_a_text_is_missing() -> None:
    long, short = "Kran" * 50, "Der Kran\nhält."
    letters = (Letter("1", long, NOON), Letter("2", short, NOON))
    messages = (Message("hafen", NOON, "p2", "p1", long), Message("hafen", NOON, "du", "p1", short))
    readings = Readings(
        offices=(Office("hafen", "Hafen", "D:\\Hafen"),),
        people=(person("p1", letters=letters, messages=messages),),
    )
    state = json.loads(json.dumps(state_as_json(assemble(NOON, readings, ()), german)))
    [shown] = state["bueros"][0]["personen"]
    for given, kept in ((shown["post"], letters), (shown["nachrichten"], messages)):
        assert [(row["id"], row["gekuerzt"]) for row in given] == [
            (kept[1].id, False), (kept[0].id, True),
        ]  # fmt: skip
        assert given[0]["text"] == short
        assert (len(given[1]["text"]), given[1]["text"][-1]) == (140, "…")


def test_half_an_emoji_does_not_stop_the_state() -> None:
    """So steht es im Protokoll, wenn jemand einen Text mitten darin abgeschnitten hat."""
    event = event_as_json(Message("hafen", NOON, "p1", "p2", "Los \ud83d"))
    assert event["text"] == "Los \ufffd"


def test_a_model_without_a_name_is_told_in_the_language_of_the_surface() -> None:
    day = Day(load_script(SCRIPT))
    readings = Readings(offices=day.offices(62), spending=day.spending(62))
    state = assemble(day.time(62), readings, ())
    office = state.offices[0]
    assert office.spending
    spending = replace(office.spending, unknown_models=(NAMELESS, "claude-neu"))
    state = replace(state, offices=(replace(office, spending=spending),))
    named: dict[Language, object] = {}
    for language in Language:
        said = cast("Any", state_as_json(state, speaking(language)))
        named[language] = said["bueros"][0]["verbrauch"]["unbekannte_modelle"]
    assert named == {
        Language.GERMAN: ["ohne Namen", "claude-neu"],
        Language.ENGLISH: ["no name", "claude-neu"],
    }


@pytest.mark.parametrize(
    ("program", "count", "sign"),
    [("Godot", 1, "ein_platz"), ("godot", 2, "beide_plaetze"), ("Blender", 1, None)],
)
def test_who_waits_for_a_slot_is_at_the_machine_the_person_and_the_sign(
    program: str, count: int, sign: str | None
) -> None:
    waiting = (Waiting(program, "p1", 1, count), Waiting(program, "", 2))
    readings = Readings(
        offices=(Office("hafen", "Hafen", ""),),
        people=(person("p1"), person("p2")),
        slots=(Line(program, 2, 1, waiting),),
    )
    state = json.loads(json.dumps(state_as_json(assemble(NOON, readings, ()), german)))
    slot = {"programm": program, "rang": 1, "anzahl": count}
    script = {"person": None, "programm": program, "rang": 2, "anzahl": 1}
    assert state["plaetze"] == [
        {
            "programm": program,
            "plaetze": 2,
            "belegt": 1,
            "warten": [{"person": "p1", **slot}, script],
        }
    ]
    [office] = state["bueros"]
    assert [each["wartet_auf_platz"] for each in office["personen"]] == [slot, None]
    assert office["godot_schlange"] == sign
