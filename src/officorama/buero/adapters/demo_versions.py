"""Aktualisieren und zurückgehen in der Vorführung. Sie lädt, schreibt und beendet nichts."""

import time
from collections.abc import Callable, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from officorama.fassung.application.updating import Updating, aside
from officorama.fassung.domain.release import Asset, Release
from officorama.fassung.domain.updating import Loss, Notes, Previous, Report
from officorama.fassung.domain.version import Version
from officorama.fassung.ports.shelf import Shelf
from officorama.fassung.ports.workshop import Workshop
from officorama.shared.language import Say, sentence

OLDER, NOW, NEWER = "v0.12.4", "v0.13.0", "v0.15.0"
A_STEP = 1.5
"""Sekunden, damit jeder Schritt zu sehen ist."""


class DemoShelf(Shelf):
    """Mit `newer` gibt es zwei Releases, die noch nicht laufen."""

    def __init__(self, morning: datetime, newer: bool, say: Say) -> None:
        self._morning = morning
        self._say = say
        self._newer = newer

    def releases(self) -> Sequence[Release]:
        if not self._newer:
            return (self._release(0, NOW),)
        return (
            self._release(0, NOW),
            self._release(
                1,
                "v0.14.0",
                new=(
                    self._say(sentence("demo.news_calendar")),
                    self._say(sentence("demo.news_plants")),
                ),
                fixed=(self._say(sentence("demo.news_kettle")),),
            ),
            self._release(
                2,
                NEWER,
                new=(self._say(sentence("demo.news_window")),),
                fixed=(self._say(sentence("demo.news_names")),),
            ),
        )

    def fetch(self, version: Version, name: str, folder: Path) -> None:
        """Hier fragt niemand danach."""

    def _release(
        self, days: int, tag: str, new: tuple[str, ...] = (), fixed: tuple[str, ...] = ()
    ) -> Release:
        published = self._morning - timedelta(days=3 - days)
        return Release(
            Version.at_least(tag) or Version(0, 0, 0), published, new, fixed, Asset(tag, 1)
        )


class DemoWorkshop(Workshop):
    def __init__(self, now: Callable[[], datetime], pause: Callable[[float], None]) -> None:
        self._now = now
        self._pause = pause
        self._running = NOW
        self._notes = Notes(previous=Previous(OLDER, now() - timedelta(days=2)))

    @property
    def running(self) -> str:
        return self._running

    def notes(self) -> Notes:
        return self._notes

    def put_off(self, version: str) -> None:
        self._notes = Notes(self._notes.previous, version, self._notes.report)

    def forget_report(self) -> None:
        self._notes = Notes(self._notes.previous, self._notes.later)

    def tidy(self) -> None:
        """Hier liegt nichts herum."""

    def is_ready(self, release: Release) -> bool:
        return False

    def load(self, release: Release) -> None:
        self._pause(A_STEP)

    def set_up(self, release: Release) -> None:
        self._pause(A_STEP)

    def try_out(self, release: Release) -> None:
        self._pause(A_STEP)

    def save(self) -> str:
        self._pause(A_STEP)
        return ""

    def switch(self, release: Release, saved: str) -> None:
        self._change(str(release.version), back=False)

    def losses(self) -> Sequence[Loss]:
        """Seit der vorigen hat sich der Aufbau des Boards geändert."""
        return (Loss("board.db", 23),)

    def back(self) -> None:
        assert self._notes.previous  # noqa: S101 (`Updating` hat eben nachgesehen)
        self._change(self._notes.previous.version, back=True)

    def _change(self, version: str, *, back: bool) -> None:
        self._pause(A_STEP)
        before, self._running = self._running, version
        self._notes = Notes(
            previous=None if back else Previous(before, self._now()),
            later=before if back else None,
            report=Report(before, version, back, None),
        )


class DemoUpdating(Updating):
    """Der Neustart ist gespielt: Es bleibt dasselbe Programm."""

    def _leave(self, leave: Callable[[], None]) -> None:
        self._look()


def demo_updating(
    now: Callable[[], datetime],
    newer: bool,
    say: Say,
    run: Callable[[Callable[[], None]], None] = aside,
    pause: Callable[[float], None] = time.sleep,
) -> DemoUpdating:
    return DemoUpdating(DemoShelf(now(), newer, say), DemoWorkshop(now, pause), now, run, pause)
