"""Wiederkehrende Karten als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from collections.abc import Iterable

from officorama.board.application.recurring import Shown
from officorama.board.domain.recurring import Every, Recurring
from officorama.buero.adapters.wire_board import Json


def recurring_as_json(each: Recurring) -> Json:
    wanted, schedule = each.wanted, each.wanted.schedule
    return {
        "nummer": each.number,
        "titel": wanted.title,
        "beschreibung": wanted.description,
        "fertig_wenn": wanted.done_when,
        "rolle": wanted.role or None,
        "prioritaet": wanted.priority.value,
        "jeden": schedule.every.value,
        "tag": None if schedule.every is Every.DAY else schedule.day,
        "um": schedule.at.isoformat("minutes"),
        "angehalten": each.paused,
        "naechste": each.next_day and each.next_day.isoformat(),
        "karte": each.card,
        "seit": each.since.isoformat(),
        "fassung": each.version,
    }


def shown_as_json(shown: Iterable[Shown]) -> Json:
    return {"karten": [recurring_as_json(one.each) | {"offen": one.is_open} for one in shown]}
