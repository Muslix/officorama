"""Blättert im Verlauf zurück. Alles hier wirft `HistoryError`."""

from collections.abc import Callable, Sequence
from datetime import datetime, timedelta

from officorama.verlauf.application.recorder import REMEMBERED
from officorama.verlauf.domain.days import (
    Day,
    Findings,
    News,
    ProjectDay,
    matching,
    recorded,
    within,
)
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import Footprint, Mark, MarkKind, Said, moment_in
from officorama.verlauf.ports.storage import Shelf

FOUND = 100
"""So viele Treffer zeigt eine Suche höchstens."""


class LookingBack:
    def __init__(self, shelf: Shelf) -> None:
        self._shelf = shelf

    def day(self, projects: Sequence[str], period: Period) -> Day:
        """Je Projekt, in derselben Reihenfolge."""
        shelf = self._shelf
        return Day(
            period,
            tuple(
                ProjectDay(
                    project,
                    within(shelf.stretches(period, project), period),
                    tuple(shelf.said(project, period)),
                    tuple(shelf.marks(project, period)),
                )
                for project in projects
            ),
            recorded=recorded(shelf.stretches(period), shelf.measured(period), period),
            first=shelf.first(),
            names=shelf.names(),
        )

    def search(self, projects: Sequence[str], words: str, now: datetime) -> Findings:
        """In allen Nachrichten und Commits, die noch da sind."""
        entries: list[Said | Mark] = []
        for project in projects:
            entries += self._shelf.said(project, _remembered(now))
            entries += self._commits(project, now)
        return matching(entries, words, FOUND, self._shelf.names())

    def commits(
        self, projects: Sequence[str], wanted: Callable[[str], bool], now: datetime
    ) -> Findings:
        """Alle, deren Titel gemeint ist, das Neueste zuerst."""
        found = [
            mark
            for project in projects
            for mark in self._commits(project, now)
            if wanted(mark.text)
        ]
        found.sort(key=lambda mark: mark.at, reverse=True)
        return Findings(tuple(found), names=self._shelf.names())

    def _commits(self, project: str, now: datetime) -> list[Mark]:
        marks = self._shelf.marks(project, _remembered(now))
        return [mark for mark in marks if mark.kind is MarkKind.COMMIT]

    def message(self, projects: Sequence[str], message: str) -> Said | None:
        """Zu `Said.id`; `None`, wenn sie nicht mehr da ist."""
        at = moment_in(message)
        if at is None:
            return None
        then = Period(at, at + timedelta(milliseconds=1))
        said = (each for project in projects for each in self._shelf.said(project, then))
        return next((each for each in said if each.id == message), None)

    def footprints(self, project: str, since: datetime, now: datetime) -> Sequence[Footprint]:
        """Was seine Leute seitdem an Arbeitsspeicher brauchten."""
        return self._shelf.footprints(project, Period(since, now + timedelta(seconds=1)))

    def news(self, projects: Sequence[str], since: datetime, now: datetime) -> News:
        """Alle Marken seitdem, je Projekt das Älteste zuerst."""
        if since >= now:
            return News()
        period = Period(since, now + timedelta(seconds=1))
        marks = (mark for project in projects for mark in self._shelf.marks(project, period))
        return News(tuple(marks), self._shelf.names())


def _remembered(now: datetime) -> Period:
    """Alles, was noch da ist."""
    return Period(now - REMEMBERED - timedelta(days=1), now + timedelta(days=1))
