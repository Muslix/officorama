"""Wo die Boards liegen. Alles SQL steht dahinter, die Regeln davor (docs/adr/0026-board.md)."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from contextlib import AbstractContextManager
from typing import Protocol

from officorama.board.domain.card import Card, Contents, Question
from officorama.board.domain.commission import Commission
from officorama.board.domain.guidelines import Guideline, Heard, Pace
from officorama.board.domain.history import Entry, What
from officorama.board.domain.insight import Insight
from officorama.board.domain.measuring import Figures
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.observations import Observation
from officorama.board.domain.recurring import Recurring
from officorama.board.domain.reforms import Reform
from officorama.board.domain.roster import Roster


class Sheet(Protocol):
    """Das Board eines Büros, solange es offen ist."""

    def contents(self) -> Contents:
        """Was `laid_aside` nennt, ist darin ausgeblendet."""
        ...

    def laid_aside(self) -> Collection[int]:
        """Karten und Fragen eines Büros, in dem zuletzt wieder `AUFGABEN.md` galt, an denen seitdem
        niemand etwas tat: Ihr Stand ist der von damals. Sie kommen mit dem Übernehmen zurück
        (docs/adr/0073-jedes-buero-am-board.md)."""
        ...

    def as_left(self) -> Contents:
        """Wie `contents`, aber `laid_aside` so, wie es damals dalag."""
        ...

    def save_cards(self, cards: Iterable[Card]) -> None:
        """Neue und geänderte."""
        ...

    def save_question(self, question: Question) -> None: ...

    def save_insights(self, insights: Iterable[Insight]) -> None: ...

    def add(self, entry: Entry) -> None: ...

    def latest(self, what: What) -> Sequence[Entry]:
        """Je Karte und Person der letzte Eintrag dieser Art. Übergaben ohne Karte haben die
        Nummer 0."""
        ...

    def every(self, whats: Collection[What]) -> Sequence[Entry]:
        """Alle Einträge dieser Arten, ohne bestimmte Reihenfolge."""
        ...

    def last_change(self, besides: Collection[What]) -> int:
        """Die Zahl aus `changes`, so wie sie ohne die Einträge dieser Arten wäre."""
        ...

    def entries(self, number: int) -> Sequence[Entry]:
        """Das Älteste zuerst, nach ihrer Zeit: Aus einer Sicherung kommen alte auch später dazu."""
        ...

    def reforms(self) -> Sequence[Reform]:
        """Die Änderungen am Ablauf, die älteste zuerst."""
        ...

    def save_reform(self, reform: Reform) -> None: ...

    def observations(self) -> Sequence[Observation]:
        """Die Beiträge, der älteste zuerst, auch erledigte."""
        ...

    def save_observations(self, observations: Iterable[Observation]) -> None: ...

    def commissions(self) -> Sequence[Commission]:
        """Die Aufträge des Nutzers, der älteste zuerst, auch abgelegte."""
        ...

    def save_commissions(self, commissions: Iterable[Commission]) -> None: ...

    def meetings(self) -> Sequence[Meeting]:
        """Das älteste zuerst."""
        ...

    def save_meeting(self, meeting: Meeting) -> None: ...

    def guidelines(self) -> Sequence[Guideline]:
        """Die eigenen Arbeitsregeln nach ihrer Nummer, auch abgeschaffte."""
        ...

    def save_guidelines(self, guidelines: Iterable[Guideline]) -> None: ...

    def heard(self) -> Mapping[str, Heard]:
        """Je Person, was sie von den Arbeitsregeln schon weiß."""
        ...

    def save_heard(self, person: str, heard: Heard) -> None: ...

    def forget_heard(self) -> None:
        """Niemand weiß mehr etwas: So hört jeder alles noch einmal."""
        ...

    def pace(self) -> Pace | None:
        """Was der Nutzer für „Nächste Aufgabe von selbst“ einstellte; `None`: noch unbekannt."""
        ...

    def save_pace(self, pace: Pace) -> None: ...

    def lead_decides(self) -> bool:
        """Ob der Nutzer der Leitung die Entscheidung über Änderungen aus Meetings überlässt."""
        ...

    def save_lead_decides(self, decides: bool) -> None: ...

    def recurring(self) -> Sequence[Recurring]:
        """Die wiederkehrenden Karten nach ihrer Nummer, auch angehaltene."""
        ...

    def save_recurring(self, recurring: Iterable[Recurring]) -> None: ...

    def remove_recurring(self, number: int) -> None: ...

    def figures(self) -> Mapping[int, Figures]:
        """Je Karte, was das Büro an ihr gemessen hat."""
        ...

    def save_figures(self, number: int, figures: Figures) -> None: ...

    def roster(self) -> Roster:
        """Die Rollen des Büros in ihrer Reihenfolge. Leer, solange keine hier stehen."""
        ...

    def save_roster(self, roster: Roster) -> None:
        """Die ganze Liste."""
        ...

    def rename_in_handovers(self, names: Mapping[str, str]) -> None:
        """Je früherem Namen einer Rolle, klein geschrieben, der von heute. An der Rolle dessen, der
        übergab, findet die nächste Sitzung seine Übergabe."""
        ...


class Reader(Protocol):
    """Alle hier werfen `BoardError`, wenn es nicht geht."""

    def reading(self, office: str) -> AbstractContextManager[Sheet]:
        """Alles darin ist von demselben Augenblick. Schreiben ist hier nicht erlaubt."""
        ...

    def changes(self) -> Mapping[str, int]:
        """Je Büro, an dessen Board schon einmal etwas geschah, eine Zahl, die mit jeder Änderung
        steigt."""
        ...


class Store(Reader, Protocol):
    def changing(self, office: str) -> AbstractContextManager[Sheet]:
        """Bis zum Ende schreibt niemand sonst, auch kein anderer Prozess: Was man darin liest, gilt
        noch, wenn man schreibt. Endet es mit einer Ausnahme, ist nichts geschehen."""
        ...
