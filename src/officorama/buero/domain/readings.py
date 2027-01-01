"""Was die Quellen liefern: Büros, Personen, Last, Team, Board, Verbrauch, Limit, Warnungen, Git.

Die deutschen Werte der Aufzählungen stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from officorama.board.domain.handing_over import Handed
from officorama.board.domain.tally import Tally
from officorama.buero.domain.catching import OfficeCatching
from officorama.buero.domain.connection import OfficeConnection
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.events import USER, Message
from officorama.buero.domain.freshness import OfficeFreshness
from officorama.buero.domain.merging import OfficeMerging
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.rhythm import MEETING_AFTER, Rhythm
from officorama.buero.domain.signals import Signals
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.domain.squads import Squads
from officorama.buero.domain.templates import Templates
from officorama.git.domain.repository import Repository
from officorama.last.domain.godot import Queue
from officorama.mediathek.domain.order import Order
from officorama.shared.language import Language, Sentence
from officorama.sitzungen.domain.journal import Context, UsedModel
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.domain.clearing import Cleared
from officorama.steuerung.domain.inquiry import Inquiry
from officorama.steuerung.domain.post import Letter
from officorama.team.domain.team import Team


class Condition(StrEnum):
    WORKING = "arbeitet"
    WAITING_FOR_USER = "wartet_auf_dich"
    ON_HOLD = "hold"
    FREE = "frei"
    AWAY = "weg"
    """Hat einen Tisch, die Sitzung läuft aber gerade nicht."""
    UNKNOWN = "unbekannt"
    """Claude Code ist neuer als geprüft und schreibt etwas, das wir nicht verstehen."""


class Pause(StrEnum):
    """„Hold“ gilt."""

    STOPPING = "haelt_an"
    """Es läuft noch etwas zu Ende."""
    STOPPED = "angehalten"


class Activity(StrEnum):
    READING = "liest"
    WRITING = "schreibt"
    TESTING = "testet"
    RENDERING = "rendert"
    THINKING = "denkt"
    COMPACTING = "fasst_zusammen"
    NOTHING = "nichts"


class Desk(StrEnum):
    """Die neun Plätze. Wem welcher gehört, steht in `places.py`."""

    LEAD = "leitung"
    GAME = "spiel"
    ART = "grafik"
    INDUSTRY = "industrie"
    PERFORMANCE = "performance"
    TESTER = "tester"
    FREE_1 = "frei_1"
    FREE_2 = "frei_2"
    FREE_3 = "frei_3"


class WallColour(StrEnum):
    """Daran erkennt man sofort, in welchem Büro man ist."""

    SAGE = "salbei"
    SKY = "himmel"
    HEATHER = "heide"
    CLAY = "ton"
    SAND = "sand"
    SLATE = "schiefer"


@dataclass(frozen=True, slots=True)
class Office:
    """Ein Büro ist ein angehängter Projektordner."""

    id: str
    name: str
    folder: str
    found: bool = True
    """`False`, wenn der Ordner gerade fehlt, etwa weil ein Laufwerk nicht da ist."""
    wall: WallColour = WallColour.SAGE
    shared_files: tuple[str, ...] | None = None
    """Diese Dateien ändern alle ständig, sie sind keine Warnung wert; `None` heißt: die üblichen
    (`overlaps.SHARED_FILES`)."""
    models: OfficeModels = field(default_factory=OfficeModels)
    outfits: Mapping[str, Outfit] = field(default_factory=dict[str, Outfit])
    """Was der Nutzer eigenen Rollen auf den Tisch stellt."""
    roles: OfficeRoles = field(default_factory=OfficeRoles)
    squads: Squads = ()
    """Feste Teams, das Standardteam zuerst."""
    proposed: tuple[str, ...] = ()
    """Diese Rollen schlägt „Team einrichten“ hier vor; leer, solange das Büro nicht nachgesehen
    hat. Sie gelten, bis es eigene hat, und stehen in keiner Datei."""
    templates: Templates = ()
    """Eigene Vorlagen für den ersten Auftrag."""
    slim: OfficeSlim = field(default_factory=OfficeSlim)
    copy: bool = False
    """Der Nutzer will eine lesbare Kopie des Boards in seinem Projekt."""
    media: Order = field(default_factory=Order)
    """Wie der Nutzer seine Mediathek geordnet hat."""
    media_news: bool = True
    """Ob „Für dich“ sagt, was in der Mediathek neu ist."""
    carries_on: bool = True
    """Ob wer ohne eigenen Auftrag startet mit der letzten Übergabe seiner Rolle weitermacht."""
    dispatch: OfficeDispatch = field(default_factory=OfficeDispatch)
    """Ob wer frei ist die nächste Karte von selbst bekommt, und in welchen Grenzen."""
    nudges: bool = False
    """Ob es anstupst, wer hängt, und wer nur noch aufeinander wartet (ADR 0090)."""

    freshness: OfficeFreshness = field(default_factory=OfficeFreshness)
    evening: Evening | None = None
    """Der Feierabend, der gerade läuft."""
    meetings: Rhythm = Rhythm.EVENING
    """Wann das Büro zum Feierabend ein Meeting vorschlägt."""
    meeting_after: int | None = None
    """Nach so vielen fertigen Aufgaben. `None`, solange es niemand sagt: Dann gilt `MEETING_AFTER`,
    und stand in `ABLAUF.md` eine andere Zahl, kommt sie noch hierher."""
    lead_decides: bool = False
    """Der Nutzer überlässt der Leitung, was nach einem Meeting gelten soll."""
    connection: OfficeConnection = field(default_factory=OfficeConnection)
    """Ob es GitHub oder Forgejo fragen darf."""
    merging: OfficeMerging = field(default_factory=OfficeMerging)
    """Womit es prüft, bevor es einen Branch zusammenführt."""
    catching: OfficeCatching = field(default_factory=OfficeCatching)
    """Was es sagt, wenn der Hauptbranch weiter ist."""
    language: Language = Language.GERMAN
    """In ihr schreibt das Büro an die Sitzungen, unabhängig von der Oberfläche (ADR 0061)."""

    @property
    def due(self) -> int:
        """Nach so vielen fertigen Aufgaben ist ein Meeting fällig."""
        return self.meeting_after or MEETING_AFTER


type Offices = tuple[Office, ...]


MESSAGES_KEPT = 8
"""So viele zeigt die Karte einer Person. Ältere stehen im Verlauf."""


@dataclass(frozen=True, slots=True)
class Relief:
    """Der Nutzer will, dass eine frische Sitzung mit ihrer Rolle weitermacht (Spec 8)."""

    asked: datetime
    letter: str
    """Kennung der Nachricht, mit der er sie um die Übergabe bat."""
    role: str
    relieved: datetime | None = None
    """Seit wann sie die Rolle abgegeben hat; `None`, solange sie noch übergibt."""

    def called(self, names: Mapping[str, str]) -> Relief:
        """Der Nutzer kann die Rolle umbenennen, solange sie übergibt und auch danach."""
        return replace(self, role=names.get(self.role, self.role))


@dataclass(frozen=True, slots=True)
class Fresh:
    """Mit ihrer Karte ist sie fertig, und das Büro hat sie weitermachen lassen (Spec 8)."""

    at: datetime
    card: int | None = None
    """Nach dieser Karte; `None` bei der Leitung."""
    submitted: datetime | None = None
    """Wann sie die abgab: Dieselbe Karte kann ein zweites Mal fertig werden."""
    session: str | None = None
    """Das Gespräch, dessen Kontext das Büro leeren wollte. `None`: Sie machte im selben weiter."""
    order: str = ""
    """Kennung der Bitte darum."""
    tokens: int | None = None
    """So voll war ihr Kontext."""
    next: int | None = None
    """Die Karte, zu der sie geweckt wurde."""


@dataclass(frozen=True, slots=True)
class Person:
    id: str
    """Eindeutig über alle Büros."""
    office: str
    name: str
    role: str | None
    desk: Desk | None
    """`None`, wenn alle Tische besetzt sind."""
    condition: Condition
    activity: Activity
    sentence: str | Sentence
    since: datetime
    """Seit wann Zustand und Tätigkeit so sind."""
    title: str
    """Titel der Sitzung: ihre Aufgabe, solange im Team keine eingetragen ist."""
    compactions: int = 0
    context: Context | None = None
    model: UsedModel | None = None
    """Was laut Protokoll wirklich läuft; `None` vor der ersten Antwort dieses Prozesses."""
    steerable: bool = False
    """Ob das Büro dieser Sitzung schreiben und sie auf „Hold“ stellen kann."""
    mute: bool = False
    """Die Hooks ihrer neueren Version von Claude Code melden sich nicht."""
    mailbox: str | None = None
    """Kennung ihres Briefkastens, wenn sie einen hat."""
    terminal: Terminal | None = None
    """Ihr Fenster, wenn das Büro sie im Hintergrund gestartet hat. Hat es ein `trouble`, ist sie
    noch keine Sitzung oder keine mehr, und nur dieses Fenster zeigt, warum."""
    pause: Pause | None = None
    """`None`, solange kein „Hold“ gilt."""
    letters: tuple[Letter, ...] = ()
    """Was der Nutzer ihr aus dem Büro schrieb, das neueste zuletzt."""
    untouched: tuple[str, ...] = ()
    """Welche davon sie abgeholt hat, ohne danach einen Zug zu beginnen."""
    stuck: tuple[str, ...] = ()
    """Welche davon schon so lange liegen, dass sie wohl still steht."""
    needs_approval: bool = False
    """Beim Warten: eine Freigabe statt einer Antwort."""
    inquiry: Inquiry | None = None
    """Die Rückfrage, auf die sie wartet, wenn das Büro sie beantworten kann."""
    sessions: tuple[str, ...] = ()
    """Kennungen aller ihrer Sitzungen, die jetzige zuletzt: Nach `/clear` kommt eine dazu. Last und
    Verbrauch stehen unter diesen. Leer, wenn sie genau eine hat und die wie die Person heißt."""
    folder: str = ""
    """Dort arbeitet ihre Sitzung, oft in einem Worktree. Bei `weg` der letzte."""
    messages: tuple[Message, ...] = ()
    """Die letzten, die sie geschrieben oder bekommen hat, die neueste zuletzt."""
    relief: Relief | None = None
    fresh: Fresh | None = None
    cleared: Cleared | None = None
    """Was laut Startskript aus der letzten Bitte wurde, ihren Kontext zu leeren."""
    left: Cleared | None = None
    """Was laut Startskript aus der letzten Bitte wurde, ihre Sitzung zu beenden."""
    answered: datetime | None = None
    """Wann sie zuletzt einen Zug mit einem Text an den Nutzer beendete; `None`, wenn er ihr danach
    schon wieder schrieb."""
    tidied: datetime | None = None
    """Wann sie zuletzt Dateien löschte oder Branches wegräumte."""
    signals: Signals | None = field(default=None, compare=False)
    """Für die Warnungen. Das ändert sich mit jedem Blick und ist allein nichts Neues."""

    @property
    def all_sessions(self) -> tuple[str, ...]:
        return self.sessions or (self.id,)

    @property
    def relieved(self) -> bool:
        return self.relief is not None and self.relief.relieved is not None

    @property
    def own_role(self) -> str | None:
        """Auch eine abgegebene: Setzt der Nutzer sie fort, hat sie sie wieder."""
        return self.role or (self.relief.role if self.relief else None)

    def after(self, events: Iterable[object]) -> Person:
        """Dieselbe Person, nachdem das geschehen ist: Ihre Nachrichten merkt sie sich.

        Wer ihr schreibt, hat ihre letzte Antwort gelesen.
        """
        new = [
            event
            for event in events
            if isinstance(event, Message) and self.id in (event.sender, event.recipient)
        ]
        if not new:
            return self
        return replace(
            self,
            messages=(*self.messages, *new)[-MESSAGES_KEPT:],
            answered=unless_read(self.answered, new),
        )


def unless_read(answered: datetime | None, messages: Iterable[Message]) -> datetime | None:
    """`None`, wenn der Nutzer seit dieser Antwort schon wieder schrieb."""
    if answered and any(each.sender == USER and each.at >= answered for each in messages):
        return None
    return answered


type People = tuple[Person, ...]


@dataclass(frozen=True, slots=True)
class Program:
    name: str
    count: int
    cpu: float
    ram_mb: int
    gpu: float
    vram_mb: int = 0


@dataclass(frozen=True, slots=True)
class Load:
    cpu: float
    ram_mb: int
    gpu: float
    vram_mb: int
    programs: tuple[Program, ...] = ()


@dataclass(frozen=True, slots=True)
class NamedLoad:
    name: str
    load: Load
    session: str | None = None
    """Kennung der Sitzung; `None` für alles, was keiner Sitzung gehört."""


@dataclass(frozen=True, slots=True)
class Machine:
    cpu: float
    ram_mb: int
    ram_total_mb: int
    gpu: float
    vram_mb: int
    vram_total_mb: int


@dataclass(frozen=True, slots=True)
class GodotPlaces:
    seats: tuple[str | None, ...]
    """Für jeden Platz die Kennung der Sitzung, die ihn belegt."""
    queue: Queue | None = None
    """Worauf jemand wartet; `None`, wenn niemand ansteht."""


@dataclass(frozen=True, slots=True)
class Usage:
    machine: Machine | None = None
    """`None`, solange nichts gemessen ist: „unbekannt“ ist nicht 0 %."""
    rows: tuple[NamedLoad, ...] = ()
    godot: Mapping[str, GodotPlaces] = field(default_factory=dict[str, GodotPlaces])
    """Je Büro mit Godot-Plätzen."""
    blender: frozenset[str] = frozenset()
    """Büros, die Blender benutzen, auch wenn es gerade nicht läuft."""


type Teams = Mapping[str, Team]
"""Je Büro, dessen Ordner da ist: was es aus den Dateien von früher weiß. Ob es ein Team hat, sagt
sein Stand (`founded`)."""


type Places = Mapping[str, Mapping[str, Desk]]
"""Je Büro der Platz jeder Rolle, die dort einen hat."""


type Boards = Mapping[str, Tally]
"""Je Büro, an dessen Board schon einmal etwas geschah. Fehlt eines, ist sein Board noch leer."""


type HandedOver = Mapping[str, Sequence[Handed]]
"""Je Büro, wer wann übergeben hat."""


def handed_in(tallies: Boards) -> HandedOver:
    return {office: tally.handed for office, tally in tallies.items()}


@dataclass(frozen=True, slots=True)
class Safety:
    """Wie es um die Sicherungen des Boards steht. Sie gelten für alle Büros zusammen."""

    last: datetime | None = None
    """Die letzte gute; `None`, wenn es noch keine gibt."""
    problem: Sentence | None = None
    """Warum die von heute fehlt, als Satzteil."""
    since: datetime | None = None
    """Seit wann es ein `problem` gibt."""
    copied: frozenset[str] = frozenset()
    """Büros, in deren Projekt gerade die Kopie des Büros liegt und nichts anderes."""


@dataclass(frozen=True, slots=True)
class Checkout:
    """Das Git eines Büros."""

    repository: Repository
    makers: Mapping[str, tuple[str, ...]] = field(default_factory=dict[str, tuple[str, ...]])
    """Je Commit aus einem Worktree, wer dort saß, als wir ihn zum ersten Mal sahen."""


type Checkouts = Mapping[str, Checkout | None]
"""Je Büro. `None` heißt: ein Ordner ohne Git. Fehlt ein Büro, wissen wir es noch nicht."""


@dataclass(frozen=True, slots=True)
class Limit:
    percent: float
    resets_at: datetime
    per_hour: float | None = None
    """Tempo in Prozentpunkten; `None`, solange sich nichts vorhersagen lässt."""
    used_up_at: datetime | None = None
    """`None`, wenn es bei diesem Tempo reicht oder das Tempo unbekannt ist."""


@dataclass(frozen=True, slots=True)
class Limits:
    """Gilt für das ganze Konto, auch für Arbeit außerhalb dieses PCs."""

    week: Limit | None
    five_hours: Limit | None
    measured: datetime

    def at(self, moment: datetime) -> Limits:
        """Nach dem Zurücksetzen ist der Stand unbekannt, nicht der alte."""
        week, five_hours = (
            limit if limit and limit.resets_at > moment else None
            for limit in (self.week, self.five_hours)
        )
        return replace(self, week=week, five_hours=five_hours)


class Addressee(StrEnum):
    """Wem der Nutzer zu einer Warnung etwas schreiben kann."""

    PERSON = "person"
    """Der Person, um die es geht."""
    LEAD = "leitung"
    """Der Leitung des Büros."""


@dataclass(frozen=True, slots=True)
class Alert:
    id: str
    """Nennt die Ursache und bleibt gleich, solange es dieselbe ist: Daran hängt „Verstanden“."""
    office: str | None
    """`None`, wenn es den ganzen PC betrifft, zum Beispiel beim Limit."""
    person: str | None
    text: str | Sentence
    since: datetime
    suggestion: str | Sentence | None = None
    """Vorschlag für eine Nachricht; `None`, wo eine Nachricht nichts ändert."""
    addressee: Addressee = Addressee.PERSON
    parts: tuple[Alert, ...] = ()
    """Steht diese für mehrere, sind es diese. „Verstanden“ gilt dann für jede davon."""
    can_nudge: bool = False
    """Den Vorschlag darf das Büro der Person auch von selbst schicken (ADR 0090)."""


type Alerts = tuple[Alert, ...]


@dataclass(frozen=True, slots=True)
class Obstacle:
    """Warum der PC noch nicht aus kann, als ganzer Satz."""

    office: str | None
    person: str | None
    reason: Sentence


@dataclass(frozen=True, slots=True)
class Closing:
    obstacles: tuple[Obstacle, ...] = ()

    @property
    def ready(self) -> bool:
        return not self.obstacles
