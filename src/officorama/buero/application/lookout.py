"""Hält Ausschau nach dem, was dem Nutzer Zeit kostet, und merkt sich, was er verstanden hat."""

from collections.abc import Callable, Collection, Iterator, Mapping
from contextlib import suppress
from dataclasses import replace
from datetime import datetime, timedelta
from threading import Lock

from officorama.buero.domain.alarms import (
    Silence,
    all_colliding,
    broken_main,
    crashed,
    grown_id,
    hanging,
    left_behind,
    left_id,
    nobody_here,
    outlived,
    outlived_rule_files,
    overlap_id,
    pair_of,
    running_out,
    silence,
    spinning,
    straining,
    too_large,
    torn,
    unsaved,
)
from officorama.buero.domain.beginnings import Grown
from officorama.buero.domain.connection import Contacts
from officorama.buero.domain.overlaps import Clash
from officorama.buero.domain.readings import (
    Alert,
    Alerts,
    Limits,
    People,
    Safety,
    Usage,
)
from officorama.buero.domain.state import loads_by_person, owners_of
from officorama.buero.domain.strain import Bounds, Strains, strained, text_of
from officorama.buero.domain.taking_along import FromBefore, LeftInFile
from officorama.buero.ports.alerts import (
    Acknowledgements,
    AlertMemory,
    Overload,
    Pair,
    Remembered,
    UnknownAlertError,
)
from officorama.diagnose.domain.trouble import Crash

CALMED_DOWN = timedelta(minutes=10)
"""So lange muss der PC Luft haben, bis er mit einer neuen Warnung voll wird. So lange
darf auch ein Paar keine gemeinsame Datei haben, bis dieselbe wieder einer ist."""
REMEMBERED = timedelta(days=30)
"""So lange gilt „Verstanden“ mindestens. Bei einem Paar gilt es, solange wir es uns merken."""
KEPT = timedelta(minutes=1)
"""So oft schreiben wir höchstens auf, dass der PC noch voll ist."""


_NOTHING_LEFT = FromBefore()


class Lookout(Acknowledgements):
    """`look` ruft immer derselbe Thread."""

    def __init__(
        self,
        memory: AlertMemory,
        now: Callable[[], datetime],
        bounds: Callable[[], Bounds] = Bounds,
    ) -> None:
        self._memory = memory
        self._now = now
        self._bounds = bounds
        self._lock = Lock()
        self._remembered: Remembered | None = None
        """`None`, solange nicht gelesen."""
        self._kept: datetime | None = None
        """Bis wann aufgeschrieben ist, dass der PC voll ist."""
        self._strains: Strains = {}
        self._since: dict[str, datetime] = {}
        """Je Warnung, die es gab, seit das Programm läuft, wann sie begann."""
        self._parts: dict[str, frozenset[str]] = {}
        """Je Warnung, die für mehrere stand, die Kennungen von allen, die je darin standen."""
        self._silent: dict[str, Silence] = {}
        self._apart: dict[str, datetime] = {}
        """Je gemerktem Paar ohne gemeinsame Datei, seit wann es keine mehr hat."""

    def look(
        self,
        people: People,
        usage: Usage | None,
        limits: Limits | None,
        overlaps: Mapping[str, tuple[Clash, ...]],
        safety: Safety | None = None,
        grown: Mapping[str, tuple[Grown, ...]] | None = None,
        crash: Crash | None = None,
        contacts: Contacts | None = None,
        before: FromBefore = _NOTHING_LEFT,
        waiting: Collection[str] = (),
    ) -> Alerts:
        """Last und Limit sind `None`, wenn sie sich gerade nicht lesen lassen. In `overlaps` fehlt
        ein Büro, dessen Git wir nicht kennen. `safety` ist `None`, solange niemand nachsah.
        `grown` sind je Büro die Dateien, die zu groß geworden sind. `crash`:
        Das vorige Mal endete das Büro nicht von selbst. `contacts`: was GitHub und Forgejo zu den
        Büros sagen, die davon erzählen dürfen. `before`: was von früher noch in Dateien liegt.
        `waiting`: wer auf einen Platz für ein schweres Programm wartet.

        Wirft `OSError`, wenn wir nicht wissen, was der Nutzer schon verstanden hat.
        """
        now = self._now()
        found = [
            *self._of_people(people, usage, limits.at(now) if limits else None, waiting, now),
            *running_out(limits.at(now) if limits else None, now),
            *unsaved(safety, now),
            *crashed(crash, now),
            *broken_main(contacts or {}, now),
        ]
        machine = usage.machine if usage else None
        self._strains = strained(self._strains, machine, self._bounds(), now)
        with self._lock:
            found.extend(self._colliding(self._load(), overlaps, now))
            remembered = self._load()
            found.extend(self._too_large(remembered, grown or {}, now))
            found.extend(self._from_before(remembered, before, now))
            full = {part: strain for part, strain in self._strains.items() if strain.warns}
            if usage and full:
                since = self._overload(min(each.since for each in full.values()), now).since
                found.append(straining(since, text_of(tuple(full), usage, _names_of(people))))
            alerts = [
                replace(alert, since=self._since.setdefault(alert.id, alert.since))
                for alert in found
            ]
            return tuple(alert for alert in alerts if alert.id not in remembered.understood)

    def acknowledge(self, alert: str) -> None:
        with self._lock:
            remembered = self._load()
            meant = self._parts.get(alert, frozenset({alert}))
            if remembered.understood.keys() >= meant:
                return
            if alert not in self._since:
                raise UnknownAlertError
            now = self._now()
            lasting = {overlap_id(key, pair.since) for key, pair in remembered.pairs.items()}
            kept = {
                key: at
                for key, at in remembered.understood.items()
                if now - at < REMEMBERED or key in lasting
            }
            changed = replace(remembered, understood=kept | dict.fromkeys(meant, now))
            self._memory.save(changed)
            self._remembered = changed

    def _load(self) -> Remembered:
        if self._remembered is None:
            self._remembered = self._memory.load()
        return self._remembered

    def _overload(self, began: datetime, now: datetime) -> Overload:
        """Die von eben, wenn es noch dieselbe ist, sonst eine neue."""
        remembered = self._load()
        before = remembered.overload
        same = before if before and now - before.until < CALMED_DOWN else None
        overload = Overload(same.since if same else began, now)
        self._remembered = replace(remembered, overload=overload)
        if self._kept is None or now - self._kept >= KEPT:
            # Geht es nicht, gilt es nach einem Neustart als neu, mehr nicht.
            with suppress(OSError):
                self._memory.save(self._remembered)
                self._kept = now
        return overload

    def _colliding(
        self, remembered: Remembered, overlaps: Mapping[str, tuple[Clash, ...]], now: datetime
    ) -> list[Alert]:
        found = {
            pair_of(office, clash): (office, clash)
            for office, clashes in overlaps.items()
            for clash in clashes
        }
        self._apart = {
            key: self._apart.get(key, now)
            for key, pair in remembered.pairs.items()
            if pair.office in overlaps and key not in found
        }
        pairs = {
            key: pair
            for key, pair in remembered.pairs.items()
            if now - self._apart.get(key, now) < CALMED_DOWN
        }
        for key, (office, clash) in found.items():
            before = pairs.get(key)
            known: frozenset[str] = before.files if before else frozenset()
            if not known.issuperset(clash.files):
                pairs[key] = Pair(office, known.union(clash.files), now)
        if pairs != remembered.pairs:
            self._remembered = replace(remembered, pairs=pairs)
            # Geht es nicht, gilt es nach einem Neustart als neu.
            with suppress(OSError):
                self._memory.save(self._remembered)
        # Verstandenes zählt nicht mit: Kommt danach ein Paar dazu, steht nur dieses da.
        new: dict[str, list[tuple[Clash, datetime]]] = {}
        for key, (office, clash) in found.items():
            if clash.files and overlap_id(key, pairs[key].since) not in remembered.understood:
                new.setdefault(office, []).append((clash, pairs[key].since))
        alerts = [alert for office, each in new.items() for alert in all_colliding(office, each)]
        for alert in alerts:
            if alert.parts:
                before = self._parts.get(alert.id, frozenset())
                self._parts[alert.id] = before.union(part.id for part in alert.parts)
        return alerts

    def _too_large(
        self, remembered: Remembered, grown: Mapping[str, tuple[Grown, ...]], now: datetime
    ) -> Iterator[Alert]:
        """Je Büro eine. Kommt nach „Verstanden“ eine Datei dazu, steht nur diese da."""
        for office, files in grown.items():
            ids = {grown_id(office, file.name): file for file in files}
            new = {key: file for key, file in ids.items() if key not in remembered.understood}
            if new:
                alert = too_large(office, tuple(new.values()), now)
                self._parts[alert.id] = frozenset(new)
                yield alert

    def _from_before(
        self, remembered: Remembered, before: FromBefore, now: datetime
    ) -> Iterator[Alert]:
        """Erst soll am Board stehen, was noch gilt, auch von Rollen, die gerade niemand hat. Danach
        können die Dateien weg."""
        still: dict[str, list[LeftInFile]] = {}
        for each in before.left:
            if left_id(each.office, each.role) not in remembered.understood:
                still.setdefault(each.office, []).append(each)
        for office, left in still.items():
            offered = list(left_behind(left, now))
            yield from offered
            if not offered:
                alert = nobody_here(office, left, now)
                self._parts[alert.id] = frozenset(left_id(office, each.role) for each in left)
                yield alert
        yield from outlived((each for each in before.files if each.office not in still), now)
        yield from outlived_rule_files(before.rules, now)

    def _of_people(
        self,
        people: People,
        usage: Usage | None,
        limits: Limits | None,
        waiting: Collection[str],
        now: datetime,
    ) -> Iterator[Alert]:
        loads = loads_by_person(usage.rows, owners_of(people)) if usage else {}
        silent: dict[str, Silence] = {}
        for person in people:
            still = silence(
                self._silent.get(person.id),
                person,
                loads.get(person.id),
                queue=person.id in waiting,
            )
            if still:
                silent[person.id] = still
            yield from filter(
                None, (spinning(person), hanging(person, still), torn(person, limits, now))
            )
        self._silent = silent


def _names_of(people: People) -> dict[str | None, str]:
    return {session: person.name for person in people for session in person.all_sessions}
