"""Das Wissen eines Büros: Entscheidungen, Techniken und Stolperfallen (docs/adr/0052-wissen.md)."""

import contextlib
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Question
from officorama.board.domain.history import Entry, What
from officorama.board.domain.insight import Insight
from officorama.board.domain.knowledge import (
    Found,
    InsightDraft,
    confirmed,
    from_file,
    insight_of,
    noted,
    origins,
    outdated,
    read,
    remembered,
)
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.board.ports.store import Sheet, Store


@dataclass(frozen=True, slots=True)
class TakenOver:
    count: int
    left: tuple[str, ...]
    """Was nicht hineinpasst, etwa weil es zu lang ist, und darum in der Datei bleibt."""


class Knowledge:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now

    def look(self, office: str, number: int) -> Insight:
        """Auch einen ausgeblendeten. Zählt nicht als gelesen."""
        with self._store.reading(office) as sheet:
            return insight_of(sheet.contents(), number, hidden=True)

    def read(self, office: str, number: int) -> Insight:
        """Eine Sitzung liest ihn ganz."""
        insight = self.look(office, number)
        seen = read(insight, self._now())
        if seen is not insight:
            # Lässt es sich gerade nicht merken, liest sie ihn trotzdem.
            with (
                contextlib.suppress(BoardError, RefusedError),
                self._store.changing(office) as sheet,
            ):
                sheet.save_insights((read(insight_of(sheet.contents(), number), seen.read),))
        return insight

    def note(self, office: str, draft: InsightDraft, actor: Actor) -> int:
        with self._store.changing(office) as sheet:
            new = noted(draft, actor, self._now(), sheet.contents())
            pin(sheet, new, actor)
        return new[0].number

    def outdate(self, office: str, number: int, actor: Actor) -> None:
        with self._store.changing(office) as sheet:
            insight = insight_of(sheet.contents(), number)
            new = outdated(insight, actor)
            if new != insight:
                sheet.save_insights((new,))
                sheet.add(Entry(number, self._now(), actor, What.OUTDATED))

    def confirm(self, office: str, number: int, actor: Actor) -> None:
        with self._store.changing(office) as sheet:
            at = self._now()
            sheet.save_insights((confirmed(insight_of(sheet.contents(), number), actor, at),))
            sheet.add(Entry(number, at, actor, What.CONFIRMED))

    def take_over(self, office: str, found: Iterable[Found]) -> TakenOver:
        """Der Nutzer holt, was in den Dateien des Projekts steht. Was schon da ist, kommt kein
        zweites Mal, auch wenn es inzwischen überholt ist."""
        count, left = 0, list[str]()
        with self._store.changing(office) as sheet:
            for each in found:
                contents = sheet.contents()
                if each.origin in origins(contents):
                    continue
                try:
                    new = from_file(each, contents)
                except RefusedError:
                    left.append(each.draft.title)
                    continue
                sheet.save_insights((new,))
                sheet.add(Entry(new.number, self._now(), USER, What.CREATED))
                count += 1
        return TakenOver(count, tuple(left))


def remember(sheet: Sheet, question: Question, reason: str | None, at: datetime) -> None:
    """Im selben Schritt wie die Antwort: Beides gilt oder nichts."""
    pin(sheet, remembered(question, reason, at, sheet.contents()), USER)


def pin(sheet: Sheet, insights: Sequence[Insight], actor: Actor) -> None:
    """Der erste ist neu, der zweite, wenn es ihn gibt, durch ihn ersetzt."""
    if not insights:
        return
    sheet.save_insights(insights)
    new, *old = insights
    sheet.add(Entry(new.number, new.at, actor, What.CREATED))
    for each in old:
        sheet.add(Entry(each.number, new.at, actor, What.REPLACED, str(new.number)))
