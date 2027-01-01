"""Woher der Stand kommt. Jede Quelle steht für sich: Fällt eine aus, laufen die anderen weiter."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Protocol

from officorama.board.application.board import Board
from officorama.board.application.delivering import Delivering
from officorama.buero.domain.events import Event
from officorama.buero.domain.helpers import Helpers
from officorama.buero.domain.readings import (
    Alerts,
    Boards,
    Checkouts,
    Limits,
    Offices,
    People,
    Safety,
    Teams,
    Usage,
)
from officorama.buero.domain.spending import Spending
from officorama.buero.ports.alerts import Acknowledgements
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.branches import GitBook
from officorama.buero.ports.bringing import RuleSource
from officorama.buero.ports.controls import Controls
from officorama.buero.ports.day_ends import DayEndMemory
from officorama.buero.ports.daybook import Daybook
from officorama.buero.ports.desks import DeskBook
from officorama.buero.ports.first_start import Demonstration, FirstStart
from officorama.buero.ports.founding import Founder
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.grounds import Grounds
from officorama.buero.ports.language import LanguageMemory
from officorama.buero.ports.merging import Merger
from officorama.buero.ports.moving import Sheets
from officorama.buero.ports.patrol import PatrolMemory
from officorama.buero.ports.places import Floor
from officorama.buero.ports.reliefs import Reliefs
from officorama.buero.ports.roles import Roles
from officorama.buero.ports.safety import Guard
from officorama.buero.ports.settings import Autostart, SettingsMemory
from officorama.buero.ports.slimming import Slimmer
from officorama.buero.ports.starts import Starts
from officorama.buero.ports.steps import FolderNotes, StepNotes, WorkNotes
from officorama.buero.ports.talks import Talks
from officorama.buero.ports.terminals import TerminalRoom
from officorama.diagnose.application.diagnostics import Diagnostics
from officorama.fassung.application.updating import Updating
from officorama.mediathek.application.appraising import Appraisals
from officorama.mediathek.application.browsing import Browsing
from officorama.shared.language import Sentence, SpokenError
from officorama.sitzungen.domain.fit import Fit


class SourceError(SpokenError):
    """Gerade nichts lesbar. Der Satzteil steht so in der Oberfläche."""

    def __init__(self, hint: str | Sentence) -> None:
        super().__init__(hint)
        self.hint = hint


@dataclass(frozen=True, slots=True)
class Reading[T]:
    value: T
    events: tuple[Event, ...] = ()
    """Was seit dem letzten Lesen geschehen ist, jedes Ereignis genau einmal."""
    hint: str | Sentence | None = None
    """Was fehlt, obwohl der Rest lesbar war, zum Beispiel eine einzelne Datei."""


class Source[T](Protocol):
    @property
    def name(self) -> str: ...

    @property
    def interval(self) -> float:
        """Sekunden bis zur nächsten Lesung, nach jeder neu gefragt."""
        ...

    def read(self) -> Reading[T]:
        """Läuft in einem eigenen Thread und nie zweimal zugleich, darf also kurz warten.

        Ein Thread lässt sich nicht abbrechen, und das Beenden wartet auf ihn. Wer Dateien oder
        andere Programme fragt, setzt deshalb jedem Zugriff selbst eine Grenze von höchstens
        10 Sekunden und wirft danach `SourceError`, statt es gleich noch einmal zu versuchen.
        """
        ...


@dataclass(frozen=True, slots=True)
class Sources:
    offices: Source[Offices]
    people: Source[People]
    usage: Source[Usage]
    teams: Source[Teams]
    boards: Source[Boards]
    spending: Source[Spending]
    limits: Source[Limits | None]
    alerts: Source[Alerts]
    checkouts: Source[Checkouts]
    safety: Source[Safety]
    fit: Source[Fit]
    """Ob wir noch verstehen, was Claude Code schreibt."""
    helpers: Source[Helpers]
    roles: Roles | None = None
    """Nimmt entgegen, welche Rolle der Nutzer jemandem gibt; `None`, solange es keine Personen
    gibt."""
    floor: Floor | None = None
    """Weiß, welche Rolle wo sitzt; `None`, solange es keine Personen gibt."""
    reliefs: Reliefs | None = None
    """Merkt sich, wer übergibt und wer abgelöst ist; `None`, solange es keine Personen gibt."""
    fresh_notes: FreshNotes | None = None
    """Merkt sich, wer nach einer Karte frisch weitermachte; `None`, solange es keine Personen
    gibt."""
    controls: Controls | None = None
    """Schreibt Sitzungen und hält sie an; `None`, wo sich nichts steuern lässt."""
    attachments: Attachments | None = None
    """Hängt Ordner an; `None`, solange es keine Büros gibt."""
    daybook: Daybook | None = None
    """Zum Zurückblättern; `None`, wo niemand mitschreibt."""
    founder: Founder | None = None
    """Richtet Teams ein; `None`, solange es keine Büros gibt."""
    starts: Starts | None = None
    """Startet Sitzungen und holt ihr Fenster nach vorn; `None`, wo das nicht geht."""
    slimmer: Slimmer | None = None
    """Was Sitzungen laden und davon brauchen; `None`, solange es keine Büros gibt."""
    terminals: TerminalRoom | None = None
    """Zeigt und versteckt die Fenster dieser Sitzungen; `None`, wo das nicht geht."""
    language: LanguageMemory | None = None
    """Merkt sich die Sprache der Oberfläche; `None`: Sie spricht Deutsch."""
    settings: SettingsMemory | None = None
    """Was der Nutzer eingestellt hat; `None`, solange es keine Büros gibt."""
    first_start: FirstStart | None = None
    """Ob hier schon einmal ein Büro offen war und was dafür noch fehlt; `None`, solange es keine
    Büros gibt."""
    demonstration: Demonstration | None = None
    """Zeigt die Vorführung daneben; `None`, wo es keine gibt."""
    autostart: Autostart | None = None
    """Öffnet das Büro mit Windows; `None`, wo das nicht geht."""
    acknowledgements: Acknowledgements | None = None
    """Nimmt „Verstanden“ entgegen; `None`, solange es keine Warnungen gibt."""
    patrol: PatrolMemory | None = None
    """Wen das Büro von selbst anstupste; `None`: Das tut es hier nicht."""
    grounds: Grounds | None = None
    """Gibt einer Sitzung einen eigenen Ordner; `None`, wo das nicht geht."""
    merger: Merger | None = None
    """Führt Branches zusammen; `None`, wo das nicht geht."""
    day_ends: DayEndMemory | None = None
    """Tagesabschlüsse zum Nachlesen; `None`, solange es keine Büros gibt."""
    board: Board | None = None
    """Karten und Fragen lesen und ändern; `None`, wo es keine Datei dafür gibt."""
    delivering: Delivering | None = None
    """Stellt Karten zu; `None`, wo es kein Board gibt."""
    guard: Guard | None = None
    """Sicherungen des Boards und seine lesbare Kopie; `None`, wo es kein Board gibt."""
    git: GitBook | None = None
    """Branches und Verlauf zum Ansehen; `None`, wo es kein Git gibt."""
    steps: StepNotes | None = None
    """Sagt dem Einstieg, wer erst den Hauptbranch einholen soll; `None`: Er weiß es nicht."""
    work: WorkNotes | None = None
    """Sagt dem Werkzeug `nehmen`, wer gerade welche Dateien ändert; `None`: Es weiß nur, was am
    Board steht."""
    folders: FolderNotes | None = None
    """Sagt den Werkzeugen der Sitzungen, wo ihre Person gerade baut; `None`: Sie wissen nur, wo
    sie begann."""
    desks: DeskBook | None = None
    """Pull Requests und Prüfungen von GitHub und Forgejo; `None`, wo niemand danach fragen kann."""
    rule_files: RuleSource | None = None
    """Liest die alten Dateien mit Arbeitsregeln, um sie aufs Board zu holen."""
    sheets: Sheets | None = None
    """Liest `AUFGABEN.md` zum Umstellen; `None`, solange es keine Büros gibt."""
    media: Browsing | None = None
    """Bilder, Klänge und Filme der Projekte; `None`, wo niemand nachsehen kann."""
    appraisals: Appraisals | None = None
    """Was der Nutzer daran gesehen und beurteilt hat; `None`, wo es keine Mediathek gibt."""
    talks: Talks | None = None
    """Gespräche nachlesen; `None`, solange es keine Personen gibt."""
    version: Callable[[], str] = lambda: ""
    """Welche Fassung läuft; leer, wenn es niemand weiß."""
    diagnostics: Diagnostics | None = None
    """Fehler, eigener Verbrauch und letzter Absturz; `None`, wo es keine Ansicht dafür gibt."""
    updating: Updating | None = None
    """Sieht nach neuen Fassungen und schaltet um; `None`, wo das nicht geht."""
    earlier: tuple[tuple[datetime, Usage], ...] = ()
    """Last von vor dem Öffnen, die älteste zuerst. Die gibt es nur in der Vorführung."""
