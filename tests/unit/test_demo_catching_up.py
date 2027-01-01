"""Aufholen in der Vorführung: Wie lange die erfundene Sitzung dafür braucht (ADR 0066)."""

from dataclasses import replace
from datetime import timedelta

import pytest

from officorama.buero.adapters.demo_catching_up import TAKES, DemoCatchingUp
from officorama.shared.language import Language, sentence, speaking
from officorama.steuerung.domain.post import Letter
from tests.unit.offices import NOON, person


def test_whoever_was_asked_needs_two_minutes_and_is_done_once() -> None:
    wanted = sentence("catchup.ask", state="3 Commits dahinter", main="main", branch="licht")
    asked = Letter("1", speaking(Language.GERMAN)(wanted), NOON, delivered=NOON)
    somebody = person(letters=(asked,))
    demo = DemoCatchingUp()
    assert list(demo.through(somebody, ["licht"], NOON + TAKES - timedelta(seconds=1))) == []
    assert list(demo.through(somebody, ["licht"], NOON + TAKES)) == ["licht"]
    assert list(demo.through(somebody, ["licht"], NOON + 2 * TAKES)) == []


@pytest.mark.parametrize("language", Language)
def test_only_a_request_that_was_read_counts(language: Language) -> None:
    wanted = sentence("catchup.ask", state="3 Commits dahinter", main="main", branch="licht")
    other = Letter("1", "Wie weit bist du?", NOON, delivered=NOON)
    waiting = Letter("2", speaking(language)(wanted), NOON)
    read = replace(waiting, delivered=NOON)
    demo, later = DemoCatchingUp(), NOON + 2 * TAKES
    assert list(demo.through(person(letters=(other, waiting)), ["nebel", "licht"], later)) == []
    assert list(demo.through(person(letters=(other, read)), ["nebel", "licht"], later)) == ["licht"]
