"""Tagesverlauf, Suche und Abwesenheit als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from datetime import datetime

from officorama.buero.domain.absence import Absence
from officorama.buero.domain.readings import Condition, Offices
from officorama.verlauf.domain.days import Day, Findings, ProjectDay
from officorama.verlauf.domain.recording import Mark, MarkKind, Said

type Json = dict[str, object]

_SHOWN = (MarkKind.COMMIT, MarkKind.COMPACTION, MarkKind.MEETING)


def day_as_json(offices: Offices, day: Day) -> Json:
    return {
        "tag": day.period.begin.date().isoformat(),
        "von": _time(day.period.begin),
        "bis": _time(day.period.end),
        "erster_tag": day.first.date().isoformat() if day.first else None,
        "aufgezeichnet": [
            {"von": _time(span.begin), "bis": _time(span.end)} for span in day.recorded
        ],
        "bueros": [
            _office(office.id, project)
            for office, project in zip(offices, day.projects, strict=True)
        ],
        "namen": dict(day.names),
    }


def findings_as_json(offices: Offices, findings: Findings) -> Json:
    ids = {office.folder: office.id for office in offices}
    return {
        "treffer": [{"buero": ids[each.project], **_entry(each)} for each in findings.found],
        "mehr": findings.more,
        "namen": dict(findings.names),
    }


def commits_as_json(findings: Findings) -> Json:
    return {
        "commits": [_entry(each) for each in findings.found],
        "namen": dict(findings.names),
    }


def absence_as_json(absence: Absence) -> Json:
    return {
        "seit": _time(absence.since),
        "bis": _time(absence.until),
        "fertig": [
            {
                "buero": done.office,
                "person": done.mark.person,
                "titel": done.mark.text,
                "zeit": _time(done.mark.at),
            }
            for done in absence.done
        ],
        "fragen": [
            {
                "art": notice.kind.value,
                "buero": notice.office,
                "person": notice.person,
                "text": notice.text,
                "seit": _time(notice.since),
            }
            for notice in absence.questions
        ],
        "warnungen": [
            {
                "buero": warning.office,
                "person": warning.mark.person,
                "text": warning.mark.text,
                "zeit": _time(warning.mark.at),
                "vorbei": warning.over,
            }
            for warning in absence.warnings
        ],
        "verbrauch": None
        if absence.spent is None
        else {"gewichtet": absence.spent.weighted, "antworten": absence.spent.answers},
        "namen": dict(absence.names),
    }


def _office(identifier: str, day: ProjectDay) -> Json:
    """Wer den ganzen Tag weg war, fehlt."""
    present = [each for each in day.stretches if each.condition != Condition.AWAY.value]
    entries = [*day.said, *(mark for mark in day.marks if mark.kind in _SHOWN)]
    return {
        "id": identifier,
        "personen": [
            {
                "id": person,
                "zeiten": [
                    {
                        "zustand": each.condition,
                        "von": _time(each.begin),
                        "bis": _time(each.end),
                    }
                    for each in present
                    if each.person == person
                ],
            }
            for person in dict.fromkeys(each.person for each in present)
        ],
        "marken": [_entry(each) for each in sorted(entries, key=lambda each: each.at)],
    }


def _entry(entry: Said | Mark) -> Json:
    if isinstance(entry, Said):
        return {
            "art": "nachricht",
            "id": entry.id,
            "zeit": _time(entry.at),
            "von": entry.sender,
            "an": entry.recipient,
            "text": entry.text,
            "gekuerzt": entry.cut,
        }
    return {
        "art": entry.kind.value,
        "zeit": _time(entry.at),
        "person": entry.person,
        "text": entry.text,
    }


def _time(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")
