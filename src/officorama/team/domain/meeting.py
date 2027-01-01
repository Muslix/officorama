"""Meetings und Änderungen aus `RUECKBLICK.md` und `PRUEFUNG.md`, für die Übernahme aufs Board."""

import re
from datetime import date, datetime, time

from officorama.shared.language import Language
from officorama.team.domain.markdown import (
    Row,
    Title,
    chapters,
    content,
    prose,
    rows,
    says_nothing,
    sections,
    words,
)
from officorama.team.domain.numbers import DIGITS
from officorama.team.domain.team import Check, Round

_GOOD = Title(
    "Lief gut",  # kein Text: Überschriften in den Dateien, wie alle hier.
    "Lief gut",  # kein Text: ebenso.
    ("Was lief gut", "Gut"),  # kein Text: ebenso.
    english=Title("Went well", "Went well", ("What went well",)),
)
_BAD = Title(
    "Lief schlecht",  # kein Text: ebenso.
    "Lief schlecht",  # kein Text: ebenso.
    ("Was lief schlecht", "Schlecht"),  # kein Text: ebenso.
    english=Title("Went badly", "Went badly", ("What went badly", "Went wrong", "What went wrong")),
)
_CHANGE = Title(
    "Änderung für die nächste Runde",  # kein Text: ebenso.
    "Änderung",  # kein Text: ebenso.
    ("Änderung", "Die Änderung"),  # kein Text: ebenso.
    english=Title("Change for the next round", "Change", ("Change", "The change")),
)
_ROUND = re.compile(
    r"\W*(?:(?:nummer|nr\.?|runde|rückblick|rueckblick|(?P<english>number|no\.?|round|review))\s*)+"
    rf"(?P<number>{DIGITS})\W*(?P<day>.*)$",
    re.I,
)
_DAY = re.compile(
    r"(?<!\d)(?:(\d{1,2})\.\s*(\d{1,2})\.\s*(\d{4})|(\d{4})-(\d{1,2})-(\d{1,2}))(?!\d)"
)
_PENDING = {
    words(text)
    for text in (
        *("offen", "noch offen", "ausstehend"),  # kein Text: So steht es in der Datei.
        *("steht aus", "steht noch aus", "folgt"),  # kein Text: ebenso.
        *("open", "still open", "pending", "outstanding", "to follow", "to be decided"),
    )
}


def read_rounds(text: str, changed: datetime) -> tuple[Round, ...]:
    """Jede Runde einmal, nach ihrer Nummer. Steht eine zweimal da, gilt die untere. `changed`: wann
    sich die Datei zuletzt änderte."""
    parts = sections(content(text))
    found: dict[int, Round] = {}
    for index, part in enumerate(parts):
        heading = _ROUND.match(part.title)
        if not heading:
            continue
        end = next(
            (i for i in range(index + 1, len(parts)) if parts[i].level <= part.level), len(parts)
        )
        said = chapters(parts[index:end], (_GOOD, _BAD, _CHANGE))
        number = int(heading["number"])
        found[number] = Round(
            number=number,
            held=_held(heading["day"], changed),
            good=prose(said[_GOOD]),
            bad=prose(said[_BAD]),
            change=prose(said[_CHANGE]),
            language=Language.ENGLISH if heading["english"] else Language.GERMAN,
        )
    return tuple(found[number] for number in sorted(found))


def _held(text: str, changed: datetime) -> datetime:
    """Die Datei änderte sich fast nur bei einem Rückblick, also ist ihre Zeit auch seine. Steht in
    der Überschrift ein früherer Tag, gilt dessen Beginn."""
    day = _day(text)
    if day is None or day >= changed.date():
        return changed
    return datetime.combine(day, time(), changed.tzinfo)


def _day(text: str) -> date | None:
    found = _DAY.search(text)
    if not found:
        return None
    day, month, year, *iso = found.groups()
    try:
        return date(int(year), int(month), int(day)) if year else date(*map(int, iso))
    except ValueError:  # Den 31.02. gibt es nicht.
        return None


def read_checks(text: str) -> tuple[Check, ...]:
    """Alle Zeilen, auch die noch nicht beurteilten."""
    return tuple(_check(row) for row in rows(content(text)))


def _check(row: Row) -> Check:
    number = re.search(DIGITS, row.text("Rückblick", "Nummer", "Nr"))  # kein Text: Spalten.
    verdict = row.text("Urteil")
    return Check(
        int(number[0]) if number else None,
        row.text("Änderung"),  # kein Text: Spalte.
        row.text("Woran gemessen", "Gemessen an", "Woran"),
        row.text("Vorher"),  # kein Text: So heißt die Spalte in der Datei.
        row.text("Nachher"),  # kein Text: ebenso.
        "" if says_nothing(verdict) or words(verdict) in _PENDING else verdict,
    )
