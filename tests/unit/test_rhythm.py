"""Wann „Feierabend“ ein Meeting vorschlägt."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from officorama.buero.adapters.office_entries import offices_as_json, offices_from, rewritten
from officorama.buero.domain.known_settings import MEETING_DECIDES, MEETING_TASKS, MEETINGS
from officorama.buero.domain.rhythm import Rhythm, advice
from officorama.team.domain.team import Review, Team
from tests.unit.language import german
from tests.unit.offices import NOON


def team(done: int, days: float | None = 1) -> Team:
    held = days is not None and Review(1, "", "", (), NOON - timedelta(days=days))
    return Team(done_since_review=done, review=held or None)


@pytest.mark.parametrize(
    ("rhythm", "done", "days", "hold", "why"),
    [
        (Rhythm.EVENING, 3, 1, True, "sind 3 Aufgaben fertig."),
        (Rhythm.EVENING, 2, 1, False, "Heute lohnt es sich kaum."),
        (Rhythm.EVENING, 1, None, False, "ist erst eine Aufgabe fertig."),
        (Rhythm.TASKS, 4, 1, False, "Meeting ist nach 5."),
        (Rhythm.TASKS, 5, 1, True, "sind 5 Aufgaben fertig."),
        (Rhythm.WEEK, 9, 6, False, "noch keine Woche her"),
        (Rhythm.WEEK, 9, 7, True, "sind 9 Aufgaben fertig."),
        (Rhythm.WEEK, 2, 7, False, "Heute lohnt es sich kaum."),
        (Rhythm.WEEK, 4, None, True, "sind 4 Aufgaben fertig."),
        (Rhythm.BUTTON, 9, 9, False, "nur Meeting, wenn du es willst"),
    ],
)
def test_the_office_suggests_it_when_it_is_worth_it(
    rhythm: Rhythm, done: int, days: float | None, hold: bool, why: str
) -> None:
    found = advice(rhythm, 5, team(done, days), NOON)
    assert found.hold is hold
    assert why in german(found.why)


def test_the_days_are_those_of_the_user_and_not_of_this_computer() -> None:
    """In seiner Zeitzone war das Meeting am 22., nicht am 21."""
    at = datetime.fromisoformat("2026-12-28T12:00+01:00")
    held = datetime.fromisoformat("2026-12-21T23:30+00:00")
    found = replace(team(9), review=Review(1, "", "", (), held))
    assert not advice(Rhythm.WEEK, 5, found, at).hold
    assert advice(Rhythm.WEEK, 5, found, at + timedelta(days=1)).hold


def test_the_choice_is_kept_and_taken_along() -> None:
    raw = [{"ordner": "D:\\Hafen", "name": "Hafen", "wandfarbe": "himmel"}]
    [office] = offices_from(raw)
    assert (office.meetings, MEETINGS.read(office)) == (Rhythm.EVENING, "feierabend")
    chosen = MEETINGS.write(office, "woche")
    [row] = rewritten(raw, (chosen,))
    assert row["meeting"] == "woche"
    assert offices_from([row])[0].meetings is Rhythm.WEEK
    assert offices_as_json((office,))[0]["meeting"] == "feierabend"
    assert "meeting" not in rewritten([row], (office,))[0]
    assert offices_from([{**raw[0], "meeting": ["?"]}])[0].meetings is Rhythm.EVENING


def test_who_decides_afterwards_is_kept_and_taken_along() -> None:
    raw = [{"ordner": "D:\\Hafen", "name": "Hafen", "wandfarbe": "himmel"}]
    [office] = offices_from(raw)
    assert (office.lead_decides, MEETING_DECIDES.read(office)) == (False, "nutzer")
    chosen = MEETING_DECIDES.write(office, "leitung")
    [row] = rewritten(raw, (chosen,))
    assert row["meeting_entscheidet"] == "leitung"
    assert offices_from([row])[0].lead_decides
    assert offices_as_json((office,))[0]["meeting_entscheidet"] == "nutzer"
    assert "meeting_entscheidet" not in rewritten([row], (office,))[0]
    # Was nicht zu verstehen ist, überlässt der Leitung nichts.
    assert not offices_from([{**raw[0], "meeting_entscheidet": ["leitung"]}])[0].lead_decides


def test_after_how_many_tasks_is_a_setting_of_the_office() -> None:
    raw = [{"ordner": "D:\\Hafen", "name": "Hafen", "wandfarbe": "himmel"}]
    [office] = offices_from(raw)
    assert (office.meeting_after, office.due, MEETING_TASKS.read(office)) == (None, 5, 5)
    chosen = MEETING_TASKS.write(office, 8)
    assert not advice(Rhythm.TASKS, chosen.due, team(7), NOON).hold
    assert advice(Rhythm.TASKS, chosen.due, team(8), NOON).hold
    [row] = rewritten(raw, (chosen,))
    assert (row["meeting_ab"], offices_from([row])[0].due) == (8, 8)
    assert offices_as_json((office,))[0]["meeting_ab"] == 5
    # Auch die Fünf bleibt stehen, wenn er sie wählt: Dann kommt keine Zahl aus der Datei mehr.
    assert rewritten(raw, (MEETING_TASKS.write(office, 5),))[0]["meeting_ab"] == 5
    assert "meeting_ab" not in rewritten(raw, (office,))[0]
    for wrong in (0, 1001, "viele", None):
        assert offices_from([{**raw[0], "meeting_ab": wrong}])[0].meeting_after is None
