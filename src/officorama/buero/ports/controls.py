"""Der Nutzer schreibt einer Sitzung oder hält sie an."""

from collections.abc import Sequence
from datetime import datetime
from typing import Protocol

from officorama.steuerung.domain.inquiry import Reply
from officorama.steuerung.domain.post import Post


class Controls(Protocol):
    """`mailbox` ist die Kennung aus `Person.mailbox`.

    Gibt es ihn nicht mehr, kommt `NotSteerableError`. Geht es gerade nicht, kommt `OSError`, und es
    ist nichts geschehen.
    """

    def everyone(self) -> tuple[str, ...]:
        """Alle steuerbaren Sitzungen, auch solche, deren Büro gerade geschlossen ist."""
        ...

    def post(self) -> Post | None:
        """Was zuletzt in jedem Briefkasten lag, den es noch gibt; `None`, solange das niemand
        weiß."""
        ...

    def enclose(self, file: str, data: bytes) -> str:
        """Legt eine Datei für die nächste Nachricht ab. Liefert ihre Kennung für `write`."""
        ...

    def write(self, mailbox: str, text: str, enclosures: Sequence[str] = ()) -> str:
        """Liefert die Kennung der Nachricht.

        Wirft `UnknownEnclosureError`, wenn einer der Anhänge fehlt. Dann geht nichts hinaus.
        """
        ...

    def hint(self, mailbox: str, text: str) -> str:
        """Ein Hinweis von anderen. Er weckt niemanden, und die Sitzung sieht, dass er nicht vom
        Nutzer ist. Liefert seine Kennung."""
        ...

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        """Auch von Sitzungen, die eben erst gegangen sind."""
        ...

    def withdraw(self, mailbox: str, letter: str) -> None:
        """Ihre Anhänge gehen mit, wenn sie sonst niemand bekam.

        Wirft `DeliveredError` oder `UnknownLetterError`, wenn es zu spät ist.
        """
        ...

    def answer(self, mailbox: str, inquiry: str, replies: Sequence[Reply]) -> None:
        """Zu jeder Frage eine Antwort, in derselben Reihenfolge.

        Wirft `AnsweredError`, wenn die Rückfrage nicht mehr offen ist, und `UnfitReplyError`.
        """
        ...

    def clear(
        self, mailbox: str, session: str, looked: datetime, afterwards: str | None = None
    ) -> str:
        """Bittet darum, den Kontext dieses Gesprächs zu leeren, und liefert die Kennung der Bitte.
        Was daraus wurde, steht danach in `Person.cleared`. `looked`: Was die Sitzung seitdem tat,
        weiß das Büro nicht, dann geschieht nichts. `afterwards` weckt sie im neuen Gespräch."""
        ...

    def leave(self, mailbox: str, session: str, looked: datetime) -> str:
        """Bittet darum, dieses Gespräch zu beenden, und liefert die Kennung der Bitte. Was daraus
        wurde, steht danach in `Person.left`, und klappt es, ist sie weg. `looked`: wie bei
        `clear`."""
        ...

    def stay(self, mailbox: str) -> None:
        """Nimmt die Bitte zurück. Gibt es keine, geschieht nichts."""
        ...

    def unmark(self, mailbox: str, marking: str) -> None:
        """Bittet darum, genau diese Markierung im Terminal aufzuheben. Gibt es sie nicht mehr,
        geschieht nichts."""
        ...

    def hold(self, mailbox: str) -> None: ...

    def release(self, mailbox: str) -> None: ...
