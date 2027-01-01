"""Datum und Uhrzeit als Satz: Wie sie dastehen, entscheidet die Sprache wie bei jedem Text."""

from datetime import datetime

from officorama.shared.language import Sentence, sentence

_MONTHS = (
    sentence("date.january"),
    sentence("date.february"),
    sentence("date.march"),
    sentence("date.april"),
    sentence("date.may"),
    sentence("date.june"),
    sentence("date.july"),
    sentence("date.august"),
    sentence("date.september"),
    sentence("date.october"),
    sentence("date.november"),
    sentence("date.december"),
)


def _day(at: datetime) -> str | Sentence:
    """Auf Deutsch immer zwei Stellen, auf Englisch „1 Dec“."""
    return str(at.day) if at.day >= 10 else sentence("date.below_ten", digit=str(at.day))


def day_of(at: datetime) -> Sentence:
    """„28.12.“"""
    return sentence("date.day", day=_day(at), month=_MONTHS[at.month - 1])


def full_day_of(at: datetime) -> Sentence:
    """„28.12.2026“"""
    return sentence("date.full_day", day=_day(at), month=_MONTHS[at.month - 1], year=f"{at:%Y}")


def clock_of(at: datetime) -> Sentence:
    """„28.12. 12:11“"""
    return sentence("date.clock", day=day_of(at), time=f"{at:%H:%M}")


def full_clock_of(at: datetime) -> Sentence:
    """„28.12.2026 12:11“"""
    return sentence("date.clock", day=full_day_of(at), time=f"{at:%H:%M}")
