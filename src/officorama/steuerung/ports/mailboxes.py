"""Wo die Briefkästen liegen."""

from collections.abc import Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Protocol

from officorama.shared.language import Language
from officorama.steuerung.domain.clearing import Clearing
from officorama.steuerung.domain.inquiry import Inquiry
from officorama.steuerung.domain.post import Mailbox


class Mailboxes(Protocol):
    """Wer einen Briefkasten nennt, den es nicht gibt, bekommt `NotSteerableError`.

    Alles andere, was nicht geht, wirft `OSError`; dann ist nichts geschehen.
    """

    def create(
        self,
        mailbox: str,
        password: str,
        slim: Mapping[str, object],
        entry: Sequence[str] = (),
        language: Language = Language.GERMAN,
    ) -> Path:
        """Liefert die Datei für `claude --settings`: die Hooks und `slim`, was die Sitzung nicht
        laden soll. `entry`: der Befehl, der den Einstieg der Sitzung ausgibt."""
        ...

    def language(self, mailbox: str) -> Language:
        """In dieser wurde sie begrüßt. Deutsch, wenn es sich nicht sagen lässt."""
        ...

    def all(self) -> Sequence[Mailbox]: ...

    def write(self, mailbox: str, text: str, at: datetime, quiet: bool = False) -> str:
        """Liefert die Kennung der Nachricht. Ab jetzt kann sie jederzeit zugestellt werden.
        `quiet`: siehe `Letter`."""
        ...

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        """`Mailbox.letters` nennt nur die letzten zugestellten. Hier zählt jede."""
        ...

    def withdraw(self, mailbox: str, letter: str) -> tuple[str, ...]:
        """Liefert die Anhänge, die jetzt in keiner Nachricht mehr stehen.

        Wirft `DeliveredError` oder `UnknownLetterError`, wenn es zu spät ist.
        """
        ...

    def inquiry(self, mailbox: str) -> Inquiry | None:
        """Die Rückfrage, die jetzt offen ist."""
        ...

    def answer(self, mailbox: str, inquiry: str, answers: Mapping[str, str]) -> None:
        """Die erste Antwort gilt. Für jede weitere kommt `AnsweredError`."""
        ...

    def clear(self, mailbox: str, wanted: Clearing, at: datetime) -> None:
        """Bittet das Startskript, den Kontext zu leeren. Was daraus wurde, steht danach in
        `Mailbox.cleared`."""
        ...

    def leave(self, mailbox: str, wanted: Clearing) -> None:
        """Bittet das Startskript, die Sitzung zu beenden. Was daraus wurde, steht danach in
        `Mailbox.left`."""
        ...

    def stay(self, mailbox: str) -> None:
        """Nimmt die Bitte zurück. Gibt es keine, geschieht nichts."""
        ...

    def unmark(self, mailbox: str, marking: str) -> None:
        """Bittet das Startskript, genau diese Markierung aufzuheben, siehe `Mailbox.marking`."""
        ...

    def hold(self, mailbox: str) -> None:
        """Gilt es schon, bleibt es dabei."""
        ...

    def release(self, mailbox: str) -> None: ...

    def remove(self, mailbox: str) -> None:
        """So weit es gerade geht. Was noch offen ist, kommt beim nächsten Mal dran."""
        ...
