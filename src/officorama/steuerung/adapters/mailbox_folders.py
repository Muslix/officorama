"""Die Briefkästen unter `%LOCALAPPDATA%\\Officorama\\post`, je Start einer Sitzung ein Ordner.

Der Hook (`hook.py`) arbeitet im selben Ordner. Damit sich beide nie in die Quere kommen, schreibt
jede Datei nur einer von ihnen, und eine Nachricht wechselt den Besitzer durch Umbenennen.
"""

import json
import os
import shutil
from collections.abc import Iterator, Mapping, Sequence
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

from pydantic import BaseModel, Field, ValidationError

from officorama.shared.language import Language
from officorama.steuerung.adapters.clearing import AFTERWARDS, LEAVE, LEFT, ORDER
from officorama.steuerung.adapters.clearing import ANSWER as ANSWERED
from officorama.steuerung.adapters.hook import (
    ANSWER,
    APPROVAL,
    BROKEN,
    DELIVERED,
    FREE,
    HALTED,
    HOLD,
    INQUIRY,
    INTRODUCTION,
    LETTER,
    PASSWORD,
    QUIET,
    REPLY,
    SESSION,
    WAITING,
)
from officorama.steuerung.adapters.hook_file import settings_for
from officorama.steuerung.adapters.marking import MARKED, UNMARK
from officorama.steuerung.domain.clearing import Cleared, Clearing, Outcome
from officorama.steuerung.domain.enclosures import without_enclosures
from officorama.steuerung.domain.inquiry import AnsweredError, Inquiry, Option, Question
from officorama.steuerung.domain.post import (
    Asks,
    DeliveredError,
    Letter,
    Mailbox,
    Marking,
    NotSteerableError,
    UnknownLetterError,
    introduced_in,
    introduction,
)
from officorama.steuerung.ports.mailboxes import Mailboxes

HOOKS = "hooks.json"
SHOWN = 8
"""So viele zugestellte Nachrichten zeigen wir noch."""


class MailboxFolders(Mailboxes):
    def __init__(self, root: Path) -> None:
        self._root = root
        self._writing = Lock()
        self._texts: dict[Path, dict[str, str]] = {}
        """Je Ordner die Texte, die wir schon gelesen haben. Sie ändern sich nie."""

    def create(
        self,
        mailbox: str,
        password: str,
        slim: Mapping[str, object],
        entry: Sequence[str] = (),
        language: Language = Language.GERMAN,
    ) -> Path:
        folder = self._root / mailbox
        for name in (WAITING, DELIVERED):
            (folder / name).mkdir(parents=True)
        (folder / PASSWORD).write_text(password, encoding="utf-8")
        (folder / INTRODUCTION).write_text(introduction(password, language), encoding="utf-8")
        # Wer eben gestartet ist, wartet auf eine Eingabe.
        (folder / FREE).touch()
        settings = folder / HOOKS
        settings.write_text(
            json.dumps(settings_for(folder, slim, entry), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        return settings

    def language(self, mailbox: str) -> Language:
        return introduced_in(_text(self._root / mailbox / INTRODUCTION))

    def all(self) -> tuple[Mailbox, ...]:
        try:
            folders = sorted(self._root.iterdir())
        except FileNotFoundError:
            return ()
        self._texts = {path: texts for path, texts in self._texts.items() if path in folders}
        return tuple(filter(None, map(self._read, folders)))

    def write(self, mailbox: str, text: str, at: datetime, quiet: bool = False) -> str:
        folder = self._root / mailbox
        with self._writing:
            try:
                letter = _new_letter(folder, at) + (QUIET if quiet else "")
                draft = folder / f"{letter}.neu"
                draft.write_bytes(text.encode())
                os.replace(draft, folder / WAITING / f"{letter}.txt")
            except FileNotFoundError:
                raise NotSteerableError from None
        return letter

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        return (self._root / mailbox / DELIVERED / f"{letter}.txt").exists()

    def withdraw(self, mailbox: str, letter: str) -> tuple[str, ...]:
        folder = self._root / mailbox
        if not LETTER.fullmatch(f"{letter}.txt"):
            raise UnknownLetterError
        path = folder / WAITING / f"{letter}.txt"
        _, enclosures = without_enclosures(_text(path))
        try:
            path.unlink()
        except FileNotFoundError:
            delivered = self.is_delivered(mailbox, letter)
            raise (DeliveredError if delivered else UnknownLetterError) from None
        # Erst danach: Ziehen zwei ihre Nachricht zugleich zurück, sieht es der zweite.
        return tuple(name for name in enclosures if not self._mentioned(name))

    def inquiry(self, mailbox: str) -> Inquiry | None:
        folder = self._root / mailbox
        if not folder.is_dir():
            raise NotSteerableError
        return _inquiry(folder / INQUIRY)

    def answer(self, mailbox: str, inquiry: str, answers: Mapping[str, str]) -> None:
        path = self._root / mailbox / REPLY
        with self._writing:
            before = _parsed(_Reply, path)
            if before and before.id == inquiry and before.answers.keys() == answers.keys():
                raise AnsweredError
            # Nicht durch Umbenennen: Das scheitert unter Windows, während der Hook darin liest.
            # Liest er eine halbe Antwort, wartet er einfach weiter.
            try:
                path.write_text(json.dumps({"id": inquiry, "answers": answers}), encoding="utf-8")
            except FileNotFoundError:
                raise NotSteerableError from None

    def clear(self, mailbox: str, wanted: Clearing, at: datetime) -> None:
        folder = self._root / mailbox
        with self._writing:
            try:
                letter = None
                if wanted.afterwards:
                    letter = _new_letter(folder, at)
                    (folder / f"{letter}{AFTERWARDS}").write_bytes(wanted.afterwards.encode())
                _order(folder / ORDER, wanted, letter)
            except FileNotFoundError:
                raise NotSteerableError from None

    def leave(self, mailbox: str, wanted: Clearing) -> None:
        with self._writing:
            try:
                _order(self._root / mailbox / LEAVE, wanted, None)
            except FileNotFoundError:
                raise NotSteerableError from None

    def stay(self, mailbox: str) -> None:
        with self._writing:
            (self._root / mailbox / LEAVE).unlink(missing_ok=True)

    def unmark(self, mailbox: str, marking: str) -> None:
        path = self._root / mailbox / UNMARK
        with self._writing:
            try:
                draft = path.with_name(f"{path.name}.neu")
                draft.write_text(marking, encoding="utf-8")
                os.replace(draft, path)
            except FileNotFoundError:
                raise NotSteerableError from None

    def hold(self, mailbox: str) -> None:
        try:
            (self._root / mailbox / HOLD).open("x").close()
        except FileExistsError:
            return
        except FileNotFoundError:
            raise NotSteerableError from None

    def release(self, mailbox: str) -> None:
        (self._root / mailbox / HOLD).unlink(missing_ok=True)

    def remove(self, mailbox: str) -> None:
        shutil.rmtree(self._root / mailbox, ignore_errors=True)

    def _mentioned(self, enclosure: str) -> bool:
        """Eine Nachricht an alle nennt in jedem Briefkasten dieselben Anhänge."""
        # Erst die wartenden: Wird eine währenddessen zugestellt, steht sie danach dort.
        return any(
            enclosure in _text(path)
            for place in (WAITING, DELIVERED)
            for path in self._root.glob(f"*/{place}/*.txt")
        )

    def _read(self, folder: Path) -> Mailbox | None:
        changed = _since(folder)
        if changed is None or not folder.is_dir():
            return None
        approval, answer = _since(folder / APPROVAL), _since(folder / ANSWER)
        broken, freed = _since(folder / BROKEN), _since(folder / FREE)
        return Mailbox(
            id=folder.name,
            changed=changed,
            session=_text(folder / SESSION) or None,
            reported=_since(folder / SESSION),
            hold=_since(folder / HOLD),
            halted=_since(folder / HALTED),
            free=freed is not None,
            freed=freed,
            marking=_marking(folder / MARKED),
            asks=Asks.APPROVAL if approval else Asks.ANSWER if answer else None,
            asked=approval or answer,
            inquiry=_inquiry(folder / INQUIRY),
            broken=broken,
            error=_text(folder / BROKEN) if broken else "",
            cleared=_cleared(folder / ANSWERED),
            left=_cleared(folder / LEFT),
            letters=tuple(self._letters(folder)),
        )

    def _letters(self, folder: Path) -> Iterator[Letter]:
        # Erst die wartenden: Wird eine währenddessen zugestellt, steht sie in beiden Listen und
        # fehlt nicht.
        waiting = _names(folder / WAITING)
        delivered = _names(folder / DELIVERED)
        known, self._texts[folder] = self._texts.get(folder, {}), {}
        for name in (*delivered[-SHOWN:], *(each for each in waiting if each not in delivered)):
            path = folder / (DELIVERED if name in delivered else WAITING) / name
            text = known.get(name) or _text(path)
            written = LETTER.fullmatch(name)
            if not text or not written:  # Eben zurückgezogen, oder keine von uns.
                continue
            self._texts[folder][name] = text
            words, enclosures = without_enclosures(text)
            yield Letter(
                id=path.stem,
                text=words,
                written=datetime.fromtimestamp(int(written[2]) / 1000, UTC),
                delivered=_since(path) if name in delivered else None,
                enclosures=len(enclosures),
                quiet=path.stem.endswith(QUIET),
            )


class _Option(BaseModel):
    label: str
    description: str = ""


class _Question(BaseModel):
    question: str
    options: tuple[_Option, ...]
    multiple: bool = Field(alias="multiSelect", default=False)


class _Asked(BaseModel):
    id: str
    questions: tuple[_Question, ...] = Field(min_length=1)


class _Reply(BaseModel):
    id: str
    answers: dict[str, str]


class _Cleared(BaseModel):
    id: str
    outcome: Outcome = Field(alias="ergebnis")


def _order(path: Path, wanted: Clearing, letter: str | None) -> None:
    order = {
        "id": wanted.id,
        "sitzung": wanted.session,
        "gesehen": wanted.looked.timestamp(),
        "danach": letter,
    }
    draft = path.with_name(f"{path.name}.neu")
    draft.write_text(json.dumps(order), encoding="utf-8")
    os.replace(draft, path)


def _marking(path: Path) -> Marking | None:
    since, known = _since(path), _text(path)
    return Marking(known, since) if since and known else None


def _cleared(path: Path) -> Cleared | None:
    found = _parsed(_Cleared, path)
    return found and Cleared(found.id, found.outcome)


def _inquiry(path: Path) -> Inquiry | None:
    """`None`, wenn keine offen ist, und auch, solange der Hook sie gerade erst schreibt."""
    at, asked = _since(path), _parsed(_Asked, path)
    if at is None or asked is None:
        return None
    return Inquiry(
        id=asked.id,
        questions=tuple(
            Question(
                each.question,
                tuple(Option(option.label, option.description) for option in each.options),
                each.multiple,
            )
            for each in asked.questions
        ),
        at=at,
    )


def _parsed[T: BaseModel](kind: type[T], path: Path) -> T | None:
    text = _text(path)
    try:
        return kind.model_validate_json(text) if text else None
    except ValidationError:
        return None


def _new_letter(folder: Path, at: datetime) -> str:
    return f"{_next_number(folder):06d}-{int(at.timestamp() * 1000)}"


def _next_number(folder: Path) -> int:
    # Zuerst die wartenden: So fehlt auch die nicht, die gerade zugestellt wird.
    names = [*os.listdir(folder / WAITING), *os.listdir(folder / DELIVERED)]
    # Auch die, die erst nach dem Leeren gilt: Sonst hieße die nächste vielleicht genauso.
    names += [f"{path.stem}.txt" for path in folder.glob(f"*{AFTERWARDS}")]
    ours = filter(None, map(LETTER.fullmatch, names))
    return max((int(found[1]) for found in ours), default=0) + 1


def _names(folder: Path) -> list[str]:
    try:
        return sorted(os.listdir(folder))
    except OSError:
        return []


def _since(path: Path) -> datetime | None:
    """Seit wann es diese Datei gibt; `None`, wenn es sie nicht gibt."""
    try:
        return datetime.fromtimestamp(path.stat().st_mtime, UTC)
    except OSError:
        return None


def _text(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace", newline="")
    except OSError:
        return ""
