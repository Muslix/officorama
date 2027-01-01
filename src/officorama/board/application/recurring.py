"""Wiederkehrende Karten in der Datenbank des Büros: anlegen, ändern, anhalten, entfernen und ans
Board legen (docs/adr/0080-wiederkehrende-karten.md). Jeder Schritt gilt ganz oder gar nicht."""

import json
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.application.rows import save_row
from officorama.board.domain.actors import THE_OFFICE, USER, Actor
from officorama.board.domain.history import OFFICE, Entry, What
from officorama.board.domain.order import placed
from officorama.board.domain.recurring import (
    Recurring,
    Seen,
    Wanted,
    added,
    changed,
    due,
    is_open,
    paused,
    seen_among,
)
from officorama.board.domain.roster import called
from officorama.board.ports.store import Sheet, Store

_STEP, _SINCE, _BEFORE = "schritt", "seit", "vorher"
"""So heißt im Verlauf, was geschah, welche es war und wie sie bis dahin war."""


class Step(StrEnum):
    CREATED = "angelegt"
    CHANGED = "geaendert"
    PAUSED = "angehalten"
    RESUMED = "geht_weiter"
    REMOVED = "entfernt"
    LAID = "hingelegt"
    PASSED = "ausgelassen"
    """Die letzte war noch nicht fertig."""
    RENAMED = "rolle_umbenannt"
    RETURNED = "zurueckgeholt"


@dataclass(frozen=True, slots=True)
class Shown:
    each: Recurring
    is_open: bool
    """Ihre letzte Karte ist noch nicht fertig: Bis dahin kommt keine neue."""


class RecurringCards:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str) -> tuple[Shown, ...]:
        with self._store.reading(office) as sheet:
            contents = sheet.contents()
            return tuple(Shown(each, is_open(each, contents)) for each in sheet.recurring())

    def add(self, office: str, wanted: Wanted) -> Recurring:
        with self._store.changing(office) as sheet:
            known = sheet.recurring()
            number = highest(known, sheet.entries(OFFICE))
            new = added(_for_today(sheet, wanted), known, number, self._now())
            self._save(sheet, new, Step.CREATED)
        return new

    def change(self, office: str, seen: Seen, wanted: Wanted) -> None:
        with self._store.changing(office) as sheet:
            known = sheet.recurring()
            old = seen_among(known, seen)
            new = changed(old, _for_today(sheet, wanted), known, self._now())
            if new is not old:
                self._save(sheet, new, Step.CHANGED, old)

    def pause(self, office: str, seen: Seen, pause: bool) -> None:
        with self._store.changing(office) as sheet:
            old = seen_among(sheet.recurring(), seen)
            new = paused(old, pause, self._now())
            if new is not old:
                self._save(sheet, new, Step.PAUSED if pause else Step.RESUMED)

    def remove(self, office: str, seen: Seen) -> None:
        """Ihre Karten bleiben am Board, und im Verlauf steht, wie sie war."""
        with self._store.changing(office) as sheet:
            old = seen_among(sheet.recurring(), seen)
            sheet.remove_recurring(old.number)
            sheet.add(noted(self._now(), USER, old, Step.REMOVED, old))

    def lay(self, office: str) -> bool:
        """Legt ans Board, was fällig ist. Die Karte und der Tag stehen im selben Schritt da: Nach
        einem Absturz oder aus einem zweiten Fenster kommt keine ein zweites Mal."""
        with self._store.changing(office) as sheet:
            now = self._now()
            wanting = [each for each in sheet.recurring() if each.is_due(now)]
            for each in wanting:
                contents = sheet.contents()
                new, card = due(each, contents, now)
                if card:
                    save_row(sheet, placed(card, contents))
                    sheet.add(Entry(card.number, now, THE_OFFICE, What.CREATED))
                step = Step.LAID if card else Step.PASSED
                self._save(sheet, new, step, actor=THE_OFFICE)
        return bool(wanting)

    def _save(
        self,
        sheet: Sheet,
        new: Recurring,
        step: Step,
        old: Recurring | None = None,
        actor: Actor = USER,
    ) -> None:
        sheet.save_recurring((new,))
        sheet.add(noted(self._now(), actor, new, step, old))


def noted(
    at: datetime, actor: Actor, each: Recurring, step: Step, old: Recurring | None = None
) -> Entry:
    before = {_STEP: step.value, _SINCE: each.since.isoformat()}
    if old:
        before[_BEFORE] = json.dumps(_as_row(old.wanted), ensure_ascii=False)
    return Entry(OFFICE, at, actor, What.RECURRING, str(each.number), before)


def highest(known: Iterable[Recurring], entries: Iterable[Entry]) -> int:
    """Die höchste Nummer, die je vergeben war, auch an eine, die es nicht mehr gibt."""
    earlier = (int(each.text) for each in entries if each.what is What.RECURRING)
    return max((*(each.number for each in known), *earlier), default=0)


def removed(entries: Iterable[Entry]) -> frozenset[datetime]:
    """Von welchen der Nutzer sich trennte: wann sie entstanden. `entries` stehen unter `OFFICE`."""
    return frozenset(
        datetime.fromisoformat(each.before[_SINCE])
        for each in entries
        if each.what is What.RECURRING and each.before[_STEP] == Step.REMOVED
    )


def _as_row(wanted: Wanted) -> dict[str, object]:
    schedule = wanted.schedule
    return {
        "titel": wanted.title,
        "beschreibung": wanted.description,
        "fertig_wenn": wanted.done_when,
        "rolle": wanted.role,
        "prioritaet": wanted.priority.value,
        "rhythmus": [schedule.every.value, schedule.day, f"{schedule.at:%H:%M}"],
    }


def _for_today(sheet: Sheet, wanted: Wanted) -> Wanted:
    """Ein Formular, das schon länger offen ist, nennt die Rolle vielleicht noch beim alten
    Namen."""
    return replace(wanted, role=called(sheet.roster(), wanted.role.strip()))
