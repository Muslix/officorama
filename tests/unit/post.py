"""Briefkästen und Anhänge im Speicher. Die Hooks spielt der Test selbst."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from officorama.shared.language import Language
from officorama.steuerung.domain.clearing import Clearing
from officorama.steuerung.domain.enclosures import (
    Stored,
    UnknownEnclosureError,
    without_enclosures,
)
from officorama.steuerung.domain.inquiry import AnsweredError, Inquiry
from officorama.steuerung.domain.post import Letter, Mailbox, NotSteerableError, UnknownLetterError
from officorama.steuerung.ports.enclosures import Enclosures
from officorama.steuerung.ports.mailboxes import Mailboxes
from tests.claude import BEGIN


class FakeEnclosures(Enclosures):
    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.full = False
        """Auf der Platte ist kein Platz mehr."""

    def keep(self, name: str, data: bytes) -> None:
        if self.full:
            raise OSError
        self.files[name] = data

    def path(self, name: str) -> str:
        if name not in self.files:
            raise UnknownEnclosureError
        return f"C:\\Büro\\anhang\\{name}"

    def all(self) -> Sequence[Stored]:
        return tuple(Stored(name, len(data)) for name, data in self.files.items())

    def remove(self, name: str) -> None:
        self.files.pop(name, None)


class FakeMailboxes(Mailboxes):
    def __init__(self) -> None:
        self.boxes: dict[str, Mailbox] = {}
        self.broken: set[str] = set()
        """Diese lassen sich gerade nicht beschreiben."""
        self.unreadable = False
        self.clearings: dict[str, Clearing] = {}
        """Je Briefkasten die letzte Bitte, den Kontext zu leeren."""
        self.leavings: dict[str, Clearing] = {}
        """Je Briefkasten die letzte Bitte, die Sitzung zu beenden."""
        self.entries: list[tuple[str, ...]] = []
        """Je Start der Befehl für den Einstieg."""
        self.slims: list[Mapping[str, object]] = []
        """Je Start, was seine Einstellungen abschalten."""
        self.languages: dict[str, Language] = {}
        """Je Start, in welcher Sprache das Büro sie begrüßte."""
        self.unmarked: list[tuple[str, str]] = []
        """Welche Markierungen das Büro aufheben ließ, je mit dem Briefkasten."""
        self.answered: dict[str, Mapping[str, str]] = {}
        """Je Rückfrage die Antworten, die das Büro hingelegt hat."""

    def reports(self, mailbox: str, **values: object) -> None:
        """Die Hooks der Sitzung melden etwas, etwa `session="s-1"`."""
        known = self.boxes.get(mailbox) or Mailbox(mailbox, BEGIN, reported=BEGIN)
        self.boxes[mailbox] = replace(known, **values)  # pyright: ignore[reportArgumentType]

    def create(
        self,
        mailbox: str,
        password: str,
        slim: Mapping[str, object],
        entry: Sequence[str] = (),
        language: Language = Language.GERMAN,
    ) -> Path:
        self.languages[mailbox] = language
        self.slims.append(slim)
        self.entries.append(tuple(entry))
        self.boxes[mailbox] = Mailbox(mailbox, BEGIN, free=True)
        return Path(password)

    def language(self, mailbox: str) -> Language:
        return self.languages.get(mailbox, Language.GERMAN)

    def all(self) -> Sequence[Mailbox]:
        if self.unreadable:
            raise PermissionError
        return tuple(self.boxes.values())

    def write(self, mailbox: str, text: str, at: datetime, quiet: bool = False) -> str:
        box = self._box(mailbox)
        letter = Letter(f"{len(box.letters) + 1}", text, at, quiet=quiet)
        self.boxes[mailbox] = replace(box, letters=(*box.letters, letter))
        return letter.id

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        box = self.boxes.get(mailbox)
        return box is not None and any(each.id == letter and each.delivered for each in box.letters)

    def withdraw(self, mailbox: str, letter: str) -> tuple[str, ...]:
        box = self._box(mailbox)
        taken = next((each for each in box.letters if each.id == letter), None)
        if taken is None:
            raise UnknownLetterError
        left = tuple(each for each in box.letters if each.id != letter)
        if left == box.letters:
            raise UnknownLetterError
        self.boxes[mailbox] = replace(box, letters=left)
        return without_enclosures(taken.text)[1]

    def inquiry(self, mailbox: str) -> Inquiry | None:
        return self._box(mailbox).inquiry

    def answer(self, mailbox: str, inquiry: str, answers: Mapping[str, str]) -> None:
        self._box(mailbox)
        if inquiry in self.answered:
            raise AnsweredError
        self.answered[inquiry] = answers

    def clear(self, mailbox: str, wanted: Clearing, at: datetime) -> None:
        self._box(mailbox)
        self.clearings[mailbox] = wanted

    def leave(self, mailbox: str, wanted: Clearing) -> None:
        self._box(mailbox)
        self.leavings[mailbox] = wanted

    def stay(self, mailbox: str) -> None:
        self._box(mailbox)
        self.leavings.pop(mailbox, None)

    def unmark(self, mailbox: str, marking: str) -> None:
        self._box(mailbox)
        self.unmarked.append((mailbox, marking))

    def hold(self, mailbox: str) -> None:
        self.boxes[mailbox] = replace(self._box(mailbox), hold=BEGIN)

    def release(self, mailbox: str) -> None:
        self.boxes[mailbox] = replace(self._box(mailbox), hold=None)

    def remove(self, mailbox: str) -> None:
        del self.boxes[mailbox]

    def _box(self, mailbox: str) -> Mailbox:
        if mailbox in self.broken:
            raise PermissionError
        if mailbox not in self.boxes:
            raise NotSteerableError
        return self.boxes[mailbox]
