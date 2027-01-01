"""Zeiträume und Fehlertexte."""

from datetime import UTC, datetime, timedelta

import pytest

from officorama.verlauf.domain.failures import Change, changes, without_numbers
from officorama.verlauf.domain.period import Period

NOON = datetime(2026, 12, 28, 12, tzinfo=UTC)
HOUR = timedelta(hours=1)


def test_a_period_has_its_beginning_but_not_its_end() -> None:
    period = Period(NOON, NOON + HOUR)
    assert NOON in period
    assert NOON + HOUR not in period
    assert NOON + HOUR in Period(NOON + HOUR, NOON + 2 * HOUR)
    with pytest.raises(ValueError, match="endet, bevor er beginnt"):
        Period(NOON, NOON)


def test_the_period_before_touches_but_does_not_overlap() -> None:
    period = Period(NOON, NOON + HOUR)
    before = period.before()
    assert (before.begin, before.end) == (NOON - HOUR, NOON)
    assert not before.overlaps(period)
    assert Period(NOON - HOUR, NOON + HOUR / 2).overlaps(period)


def test_errors_are_the_same_but_for_their_numbers() -> None:
    assert without_numbers("Zeile 12, Adresse 0xFF3a") == without_numbers("Zeile 7, Adresse 0x01")
    assert without_numbers("") == "(ohne Text)"


def test_errors_are_new_back_stayed_or_gone() -> None:
    found = changes({"alt": 4, "bleibt": 1}, {"bleibt": 2, "neu": 1, "zurück": 9}, {"zurück", "x"})
    assert [(each.text, each.change, each.before, each.after) for each in found] == [
        ("neu", Change.NEW, 0, 1),
        ("zurück", Change.BACK, 0, 9),
        ("bleibt", Change.STAYED, 1, 2),
        ("alt", Change.GONE, 4, 0),
    ]
