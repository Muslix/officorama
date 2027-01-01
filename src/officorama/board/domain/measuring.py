"""Was sich an einer fertigen Karte messen lässt (docs/spec.md, Abschnitt 7).

Gemessen werden Karten, nie Personen. Was niemand weiß, ist `None` und nie 0.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from itertools import pairwise

from officorama.board.domain.card import Column, Contents
from officorama.board.domain.history import Entry, What


class Measure(StrEnum):
    """Die Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    DURATION = "dauer"
    """Vom ersten Nehmen bis fertig, in Sekunden wie alle Zeiten."""
    WAITING = "als_naechstes"
    RUNNING = "in_arbeit"
    CHECKING = "pruefen"
    USER = "auf_dich"
    REOPENED = "wieder_offen"
    MESSAGES = "nachrichten"
    SPENT = "verbrauch"
    READ = "gelesen"


TIMES = frozenset(
    {Measure.DURATION, Measure.WAITING, Measure.RUNNING, Measure.CHECKING, Measure.USER}
)
TOKENS = frozenset({Measure.SPENT, Measure.READ})

type Values = Mapping[Measure, float | None]


@dataclass(frozen=True, slots=True)
class Figures:
    """Was an einer fertigen Karte nur das laufende Büro messen kann. Es schreibt es einmal auf,
    denn seine Quellen vergessen nach 30 Tagen."""

    done: datetime
    """Für welches Fertigwerden das gilt: Ist sie danach noch einmal offen, gilt es nicht mehr."""
    held: float | None = None
    """So viele Sekunden war die Person angehalten, während sie daran saß."""
    messages: int | None = None
    spent: int | None = None
    """Gewichtete Tokens."""
    read: int | None = None
    """Tokens bis zur ersten Arbeit, wenn die Sitzung mit dieser Karte begann."""


@dataclass(frozen=True, slots=True)
class MeasuredCard:
    number: int
    title: str
    begun: datetime | None
    """Wann sie zum ersten Mal jemand nahm; `None`, wenn der Verlauf das nicht weiß."""
    done: datetime
    values: Values
    roles: frozenset[str] = field(default=frozenset())
    """Rollen, die daran gebaut haben."""


_LEADS_TO = {
    What.PLANNED: Column.NEXT,
    What.SHELVED: Column.IDEAS,
    What.TAKEN: Column.RUNNING,
    What.GIVEN_BACK: Column.NEXT,
    What.SUBMITTED: Column.CHECKING,
    What.APPROVED: Column.DONE,
    What.REOPENED: Column.NEXT,
    What.BOUNCED: Column.NEXT,
    What.CHECK_AGAIN: Column.CHECKING,
}
NEEDED: Collection[What] = (*_LEADS_TO, What.CREATED, What.RESTORED, What.ANSWERED)
"""Diese Einträge braucht `measured`."""


def measured(
    contents: Contents, entries: Iterable[Entry], figures: Mapping[int, Figures]
) -> tuple[MeasuredCard, ...]:
    """Alle fertigen Karten, von denen man weiß, wann sie fertig wurden, das Älteste zuerst."""
    logs: defaultdict[int, list[Entry]] = defaultdict(list)
    for entry in sorted(entries, key=lambda entry: entry.at):
        logs[entry.number].append(entry)
    found = [
        _measured(contents, number, logs, done, figures.get(number))
        for number, card in contents.cards.items()
        if card.column is Column.DONE and not card.hidden and (done := done_at(logs[number]))
    ]
    return tuple(sorted(found, key=lambda card: (card.done, card.number)))


def done_at(log: Sequence[Entry]) -> datetime | None:
    return next((entry.at for entry in reversed(log) if entry.what is What.APPROVED), None)


def _measured(
    contents: Contents,
    number: int,
    logs: Mapping[int, Sequence[Entry]],
    done: datetime,
    figures: Figures | None,
) -> MeasuredCard:
    log = [entry for entry in logs[number] if entry.at <= done]
    takes = [entry for entry in log if entry.what is What.TAKEN]
    known = figures if figures and figures.done == done else Figures(done)
    values: dict[Measure, float | None] = dict.fromkeys(Measure)
    begun = takes[0].at if takes else None
    if begun and _is_whole(log):
        spent_in = _columns(log)
        values |= {
            Measure.DURATION: _without((done - begun).total_seconds(), known.held),
            Measure.WAITING: spent_in.get(Column.NEXT),
            Measure.RUNNING: _without(spent_in[Column.RUNNING], known.held),
            Measure.CHECKING: spent_in[Column.CHECKING],
            Measure.USER: _waited_for_user(contents, number, logs, done),
            Measure.REOPENED: sum(entry.what is What.REOPENED for entry in log),
        }
    values |= {
        Measure.MESSAGES: known.messages,
        Measure.SPENT: known.spent,
        Measure.READ: known.read,
    }
    roles = frozenset(entry.who.role for entry in takes if entry.who.role)
    return MeasuredCard(number, contents.cards[number].texts.title, begun, done, values, roles)


def _is_whole(log: Sequence[Entry]) -> bool:
    """Kam sie mittendrin aus einer Sicherung, weiß der Verlauf nicht, wo sie dazwischen lag. Kam
    sie schon in Arbeit aus `AUFGABEN.md`, fehlt ihre erste Runde."""
    first = next(place for place, entry in enumerate(log) if entry.what is What.TAKEN)
    begun_before = any(entry.what in (What.SUBMITTED, What.REOPENED) for entry in log[:first])
    return not begun_before and all(entry.what is not What.RESTORED for entry in log)


def _columns(log: Sequence[Entry]) -> Mapping[Column, float]:
    """Wie lange sie in jeder Spalte lag. Eine Spalte, von der man es nicht weiß, fehlt."""
    seconds: defaultdict[Column, float] = defaultdict(float)
    steps = [entry for entry in log if entry.what in _LEADS_TO]
    if steps[0].what is What.TAKEN and log[0].what is What.CREATED:
        # Die Leitung kann sie gleich unter „Als Nächstes“ anlegen.
        seconds[Column.NEXT] += (steps[0].at - log[0].at).total_seconds()
    for step, following in pairwise(steps):
        seconds[_LEADS_TO[step.what]] += (following.at - step.at).total_seconds()
    if steps[0].what is What.TAKEN and log[0].what is not What.CREATED:
        # Wie lange sie davor schon dort lag, weiß niemand, etwa bei einer aus `AUFGABEN.md`.
        seconds.pop(Column.NEXT, None)
    return seconds


def _without(seconds: float, held: float | None) -> float | None:
    """Angehaltene Zeit zählt nicht mit. Weiß niemand, wie viel es war, stimmt auch der Rest
    nicht."""
    return None if held is None else max(0.0, seconds - held)


def _waited_for_user(
    contents: Contents, number: int, logs: Mapping[int, Sequence[Entry]], done: datetime
) -> float:
    """Wie lange an ihr eine Frage offen war. Zwei Fragen zugleich zählen einmal."""
    total, until = 0.0, None
    questions = [
        question
        for question in contents.questions.values()
        if question.card == number and not question.hidden and question.asked_at < done
    ]
    for question in sorted(questions, key=lambda question: question.asked_at):
        # Die erste Antwort zählt: Der Nutzer kann sie später noch ändern.
        answers = (each.at for each in logs[question.number] if each.what is What.ANSWERED)
        end = min(next(answers, None) or question.answered_at or done, done)
        begin = max(question.asked_at, until or question.asked_at)
        total += max(0.0, (end - begin).total_seconds())
        until = max(until or end, end)
    return total
