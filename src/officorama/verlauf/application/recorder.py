"""Schreibt den Verlauf mit, solange das Büro läuft."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date, timedelta

from officorama.verlauf.domain.recording import (
    Chapter,
    HistoryError,
    Look,
    Mark,
    Notebook,
    Said,
    beginning,
)
from officorama.verlauf.ports.storage import Diary

REMEMBERED = timedelta(days=30)


class Recorder:
    def __init__(self, diary: Diary) -> None:
        self._diary = diary
        self._notebook = Notebook()
        self._messages: list[Said] = []
        self._marks: dict[tuple[str, str, str], Mark] = {}
        """Noch nicht gespeichert."""
        self._known: dict[tuple[str, str, str], Mark] = {}
        """Auch die gespeicherten von heute. Der Stand nennt alles mit jedem Blick noch einmal."""
        self._tidied: date | None = None

    def see(self, look: Look, messages: Sequence[Said] = (), marks: Sequence[Mark] = ()) -> None:
        """Etwa alle zwei Sekunden. Gespeichert wird, wenn eine Minute voll ist.

        Scheitert das, kommen Nachrichten und Marken mit der nächsten Minute noch einmal.
        """
        chapter = self._notebook.add(look)
        try:
            self._save(chapter)
        finally:
            for mark in marks:
                self._note(mark)
            self._messages += (replace(each, text=beginning(each.text)) for each in messages)
        if self._tidied != look.at.date():
            self._diary.forget(look.at - REMEMBERED)
            self._tidied = look.at.date()
            self._known = dict(self._marks)

    def flush(self) -> None:
        """Speichert auch die angefangene Minute: bevor jemand liest und bevor das Büro schließt."""
        self._save(self._notebook.take())

    def _note(self, mark: Mark) -> None:
        key = (mark.project, mark.kind.value, mark.key)
        known = self._known.get(key)
        current = known.seen_again(mark) if known else mark
        if current != known:
            self._known[key] = self._marks[key] = current

    def _save(self, chapter: Chapter | None) -> None:
        if chapter:
            messages, self._messages = self._messages, []
            marks, self._marks = self._marks, {}
            try:
                self._diary.save(chapter, tuple(messages), tuple(marks.values()))
            except HistoryError:
                # Nur dann: Was sonst schiefgeht, ginge mit denselben Texten immer wieder schief.
                self._messages, self._marks = messages, marks
                raise
