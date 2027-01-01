"""Wer wann an welcher Karte saß: Danach zählt der Verbrauch je Karte (docs/spec.md, 3.7)."""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.card import Contents
from officorama.board.domain.history import RECEIVER, Entry, What

BEGINS = (What.TAKEN, What.PASSED_ON)
ENDS = (What.SUBMITTED, What.GIVEN_BACK)


@dataclass(frozen=True, slots=True)
class Stint:
    person: str
    """Kennung."""
    since: datetime
    until: datetime | None
    """`None`, solange sie noch daran sitzt."""


@dataclass(frozen=True, slots=True)
class WorkedCard:
    number: int
    title: str
    stints: tuple[Stint, ...]
    """Das Älteste zuerst, ohne Überschneidung, auch nicht mit denen derselben Person an anderen
    Karten."""


def worked_cards(contents: Contents, entries: Iterable[Entry]) -> tuple[WorkedCard, ...]:
    """Hat jemand mehrere Karten, sitzt er an der, die er zuletzt nahm. Eine ausgeblendete zählt
    nicht. `entries` sind die aus `BEGINS` und `ENDS`, in beliebiger Reihenfolge."""
    by_person: defaultdict[str, list[tuple[int, Stint]]] = defaultdict(list)
    for number, log in _by_card(entries).items():
        for stint in stints_of(contents, number, log):
            by_person[stint.person].append((number, stint))
    found: defaultdict[int, list[Stint]] = defaultdict(list)
    for held in by_person.values():
        for number, stint in _one_at_a_time(held):
            found[number].append(stint)
    return tuple(
        WorkedCard(
            number,
            contents.cards[number].texts.title,
            tuple(sorted(stints, key=lambda stint: stint.since)),
        )
        for number, stints in sorted(found.items())
        if not contents.cards[number].hidden
    )


def last_begun(contents: Contents, entries: Iterable[Entry]) -> Mapping[tuple[int, str], datetime]:
    """Je Karte und Person, wann sie sie zuletzt bekam: selbst genommen oder vom Nutzer
    weitergegeben. `entries` wie bei `worked_cards`."""
    return {
        (number, stint.person): stint.since
        for number, log in _by_card(entries).items()
        for stint in stints_of(contents, number, log)
    }


def stints_of(contents: Contents, number: int, log: Sequence[Entry]) -> Iterable[Stint]:
    """Wer sie wann hatte, das Älteste zuerst, auch neben anderen Karten."""
    for place, entry in enumerate(log):
        if entry.what not in BEGINS:
            continue
        after = log[place + 1] if place + 1 < len(log) else None
        person = entry.who.id
        if entry.what is What.PASSED_ON:
            # Ältere Einträge nennen nur seinen Namen. Wer sie abgibt oder noch hat, war es.
            if RECEIVER in entry.before:
                person = entry.before[RECEIVER]
            elif after and not after.who.is_user:
                person = after.who.id
            elif builders := contents.cards[number].builders:
                person = builders[-1].id
            else:
                continue
        yield Stint(person, entry.at, after.at if after else None)


def _by_card(entries: Iterable[Entry]) -> Mapping[int, list[Entry]]:
    """Je Karte das Älteste zuerst."""
    by_card: defaultdict[int, list[Entry]] = defaultdict(list)
    for entry in sorted(entries, key=lambda entry: entry.at):
        by_card[entry.number].append(entry)
    return by_card


def _one_at_a_time(held: list[tuple[int, Stint]]) -> Iterable[tuple[int, Stint]]:
    """Schneidet aus jeder Strecke heraus, was in eine später begonnene fällt."""
    edges = sorted(
        {stint.since for _, stint in held} | {stint.until for _, stint in held if stint.until}
    )
    for place, since in enumerate(edges):
        until = edges[place + 1] if place + 1 < len(edges) else None
        there = [
            (stint.since, number, stint.person)
            for number, stint in held
            if stint.since <= since and (stint.until is None or stint.until > since)
        ]
        if there:
            _, number, person = max(there)
            yield number, Stint(person, since, until)
