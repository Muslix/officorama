"""Karten und Fragen eines Büros.

Die deutschen Werte der Aufzählungen stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Collection, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.delivery import Delivery
from officorama.board.domain.evidence import Evidence
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.insight import Insight


class Column(StrEnum):
    IDEAS = "ideen"
    NEXT = "als_naechstes"
    RUNNING = "in_arbeit"
    CHECKING = "pruefen"
    DONE = "fertig"


class Priority(StrEnum):
    """Das Dringendste zuerst."""

    URGENT = "dringend"
    HIGH = "hoch"
    NORMAL = "normal"
    LOW = "niedrig"


class Effort(StrEnum):
    SMALL = "klein"
    MEDIUM = "mittel"
    LARGE = "gross"


class Verdict(StrEnum):
    """Was zu einer Karte unter „Ideen“ schon gesagt ist (ADR 0051 und 0064)."""

    LATER = "spaeter"
    NO = "nein"
    """Sie ist auch ausgeblendet. Ihr Titel bleibt, damit niemand sie noch einmal vorschlägt."""
    SHELVED = "zurueckgestellt"
    """Als Einziges nicht vom Nutzer: Die Leitung hat eine Aufgabe zurückgestellt und darf sie
    wieder einplanen."""


@dataclass(frozen=True, slots=True)
class OnlyIf:
    """Eine Frage unter „Braucht“, die nur mit diesen ihrer Antworten freigibt (ADR 0087)."""

    number: int
    answers: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Texts:
    """Was Menschen und Sitzungen schreiben. Es gilt eine Fassung für alles zusammen."""

    title: str
    description: str = ""
    done_when: str = ""
    files: tuple[str, ...] = ()
    """Welche Dateien die Arbeit berührt, so wie es jemand schrieb. Aus dem Büro öffnen
    lassen sich davon nur Bilder, Filme und Klänge des Projekts (ADR 0067)."""
    needs: tuple[int, ...] = ()
    """Nummern von Karten oder Fragen, die vorher fertig oder beantwortet sein müssen."""
    benefit: str = ""
    """Was der Nutzer davon hat. Dies und die beiden nächsten helfen ihm, über eine Idee zu
    entscheiden; fehlen darf jedes."""
    effort: Effort | None = None
    first_step: str = ""
    only_if: tuple[OnlyIf, ...] = ()
    """Zu welchen Fragen aus `needs` nur bestimmte Antworten freigeben. Zu allen anderen gilt
    jede."""

    def needing(self, needs: tuple[int, ...]) -> Texts:
        """Mit anderen Voraussetzungen. Was wegfällt, nimmt seine Bedingung mit."""
        only_if = tuple(each for each in self.only_if if each.number in needs)
        return replace(self, needs=needs, only_if=only_if)


@dataclass(frozen=True, slots=True)
class Card:
    number: int
    texts: Texts
    version: int = 1
    column: Column = Column.IDEAS
    place: int = 0
    """Ihr Platz in der Spalte, oben ist 0."""
    priority: Priority = Priority.NORMAL
    meant_for: Meant | None = None
    """`None`, solange niemand sie verteilt hat."""
    holder: Actor | None = None
    """Wer daran arbeitet. Genau die Karten unter „In Arbeit“ haben jemanden."""
    builders: tuple[Actor, ...] = ()
    """Alle, die sie je in Arbeit hatten."""
    reopened: int = 0
    hidden: bool = False
    known_as: str = ""
    """Wie sie in `AUFGABEN.md` hieß, wenn das Board ihr eine andere Nummer geben musste: „5a“."""
    verdict: Verdict | None = None
    """Nur unter „Ideen“. `None`: Es ist eine neue Idee, der Nutzer hat noch nicht entschieden."""
    handed_in: HandedIn | None = None
    """Was zuletzt zum Prüfen abgegeben wurde. `None`, wenn dazu kein Commit entstand, bei Karten
    von früher und bei denen, die jemand von Hand unter „Prüfen“ legte."""
    evidence: Evidence | None = None
    """Der Nachweis vom letzten Abgeben. `None` bei Karten von früher und bei denen, die jemand von
    Hand unter „Prüfen“ legte."""
    commission: int | None = None
    """Aus welchem Auftrag des Nutzers sie entstand (`commission.py`)."""

    @property
    def is_new_idea(self) -> bool:
        return self.column is Column.IDEAS and self.verdict is None and not self.hidden


@dataclass(frozen=True, slots=True)
class Question:
    """An den Nutzer. Eine freie Antwort geht immer, auch wenn sie nicht unter `answers` steht."""

    number: int
    text: str
    background: str
    answers: tuple[str, ...]
    recommendation: str
    """Eine von `answers`."""
    asked_by: Actor
    asked_at: datetime
    card: int | None = None
    answer: str | None = None
    answered_at: datetime | None = None
    version: int = 1
    """Zählt mit jeder Antwort hoch."""
    hidden: bool = False
    known_as: str = ""
    """Wie bei der Karte: „F1“."""
    files: tuple[str, ...] = ()
    """Bilder, Filme und Klänge, die der Nutzer dazu ansehen soll, vom Projekt aus geschrieben."""
    meant_for: str = ""
    """Welche Rolle die Antwort braucht, wenn wer fragt es ausdrücklich sagt."""
    delivery: Delivery | None = None
    """Bei wem die Antwort ist. `None`, solange es keine gibt, und bei allen von früher."""


type Item = Card | Question | Insight


@dataclass(frozen=True, slots=True)
class Contents:
    """Alles, was an einem Board hängt, auch Ausgeblendetes. Karten, Fragen und Wissen teilen sich
    die Nummern, damit „wartet auf 12“ eindeutig ist."""

    cards: Mapping[int, Card] = field(default_factory=dict[int, Card])
    questions: Mapping[int, Question] = field(default_factory=dict[int, Question])
    insights: Mapping[int, Insight] = field(default_factory=dict[int, Insight])

    @property
    def items(self) -> Mapping[int, Item]:
        return {**self.cards, **self.questions, **self.insights}

    @property
    def is_blank(self) -> bool:
        """Ob keine Karte und keine Frage zu sehen ist. Übergaben, Wissen und Ausgeblendetes füllen
        das Board nicht: Die Aufgaben können dann noch in `AUFGABEN.md` stehen."""
        return all(each.hidden for each in (*self.cards.values(), *self.questions.values()))

    @property
    def next_number(self) -> int:
        """Nie eine, die es schon gab: Nichts wird gelöscht."""
        return max(self.items, default=0) + 1

    def split(self, numbers: Collection[int]) -> tuple[Contents, Contents]:
        """Die Karten und Fragen mit diesen Nummern, und alle anderen. Wissen fehlt in beiden."""

        def only(wanted: bool) -> Contents:
            return Contents(
                {at: card for at, card in self.cards.items() if (at in numbers) is wanted},
                {at: each for at, each in self.questions.items() if (at in numbers) is wanted},
            )

        return only(True), only(False)

    def hiding(self, numbers: Collection[int]) -> Contents:
        """Mit diesen Karten und Fragen ausgeblendet."""
        if not numbers:
            return self
        return replace(
            self,
            cards={
                at: replace(card, hidden=card.hidden or at in numbers)
                for at, card in self.cards.items()
            },
            questions={
                at: replace(each, hidden=each.hidden or at in numbers)
                for at, each in self.questions.items()
            },
        )


def called(item: Card | Question) -> str:
    """Ihre Nummer, wie Menschen und Sitzungen sie lesen: „23“ oder „23 (5a)“."""
    return f"{item.number} ({item.known_as})" if item.known_as else str(item.number)
