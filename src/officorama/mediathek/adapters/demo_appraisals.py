"""Was der Nutzer der Vorführung schon gesehen hat: alles, was älter ist als einen Tag. Seine
Urteile von damals stehen in `medien/<Projekt>/urteile.json`. Auf die Platte schreibt sie nichts."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from pydantic import BaseModel, Field, TypeAdapter

from officorama.mediathek.adapters.demo_media import MEDIA, folder_of, words_in
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.domain.media import Kind, is_below
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.verdicts import Memo, Note, Opinion, Verdict, stamp_of
from officorama.mediathek.ports.appraisals import AppraisalMemory
from officorama.shared.language import Language

VERDICTS = "urteile.json"
AWAY = timedelta(days=1)


class _Row(BaseModel):
    folder: str = Field(alias="ordner")
    opinion: Opinion = Field(alias="art")
    words: str = Field(alias="text")
    hours_ago: float = Field(alias="vor_stunden")


_ROWS = TypeAdapter(tuple[_Row, ...])


class DemoAppraisals(AppraisalMemory):
    def __init__(
        self,
        browsing: Browsing,
        now: Callable[[], datetime],
        media: Path = MEDIA,
        language: Language = Language.GERMAN,
    ) -> None:
        self._browsing = browsing
        self._now = now
        self._media = media
        self._language = language

    def load(self, place: str) -> Memo | None:
        now, notes = self._now(), dict[str, Note]()
        for key, entry in self._browsing.known(place, Order()).entries.items():
            changed = datetime.fromtimestamp(entry.changed_ns / 1e9, now.tzinfo)
            verdict = self._verdict(place, entry.folder, now)
            if changed < now - AWAY:
                notes[key] = Note(stamp_of(entry), verdict=verdict)
            elif entry.kind is Kind.SPRITE:
                # Den gab es gestern schon, nur sah er anders aus.
                notes[key] = Note("", verdict=verdict)
        return Memo(notes)

    def save(self, place: str, memo: Memo) -> None: ...

    def _verdict(self, place: str, folder: str, now: datetime) -> Verdict | None:
        words = words_in(self._media, self._language)
        written = folder_of(self._media, place, words) / VERDICTS
        for row in _ROWS.validate_json(written.read_bytes()) if written.is_file() else ():
            if is_below(folder, row.folder):
                at = now - timedelta(hours=row.hours_ago)
                said = words.get(row.words, row.words)
                return Verdict(row.opinion, at, said, sent=at)
        return None
