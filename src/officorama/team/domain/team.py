"""Was ein Büro über sein Team weiß, und was in den Dateien von früher noch steht, das sich aufs
Board holen lässt.

Die deutschen Werte der Aufzählungen stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5).
Was in der Datei fehlt, ist leerer Text.
"""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from officorama.shared.language import Language
from officorama.team.domain.old_handovers import OldHandover


class Stage(StrEnum):
    NEXT = "als_naechstes"
    RUNNING = "in_arbeit"
    DONE = "fertig"


@dataclass(frozen=True, slots=True)
class Task:
    number: str
    title: str
    who: str
    done_when: str
    needs: str
    stage: Stage
    reopened: int = 0
    source: str = field(default="", compare=False)
    """Ihre Zeile in der Datei."""


@dataclass(frozen=True, slots=True)
class Plan:
    """Wem die Leitung was zugeteilt hat: eine Zeile `Wer | Läuft | Danach` unter „In Arbeit“."""

    who: str
    number: str
    """Die der Aufgabe, die läuft; leer, wenn die Zeile keine nennt, die das Büro kennt."""
    title: str
    """Der Titel dieser Aufgabe, sonst was unter „Läuft“ steht: „Pause, weil …“."""
    then: str
    source: str = field(default="", compare=False)


MOST_ANSWERS = 4
"""So viele Antworten bietet das Büro zu einer Frage an."""


@dataclass(frozen=True, slots=True)
class Question:
    number: str
    text: str
    recommendation: str
    found_in: str
    since: datetime
    """Seit wann sie spätestens in der Datei steht; ein Datum hat sie dort nicht."""
    answers: tuple[str, ...] = ()
    """Zur Auswahl, so wie sie dastehen, höchstens `MOST_ANSWERS`. Leer, wenn dort keine stehen."""
    further: tuple[str, ...] = ()
    """Weitere aus derselben Zelle, für die kein Platz mehr ist."""
    source: str = field(default="", compare=False)
    """Ihre Zeile in der Datei."""


@dataclass(frozen=True, slots=True)
class Note:
    """Ein Zettel am schwarzen Brett. Das Datum bleibt Text, so wie es dasteht."""

    date: str
    author: str
    technique: str
    evidence: str
    audience: str


class SpeechKind(StrEnum):
    VERDICT = "urteil"
    REVIEW = "rueckblick"
    SUMMARY = "zusammenfassung"
    CHANGE = "aenderung"


@dataclass(frozen=True, slots=True)
class Speech:
    role: str
    kind: SpeechKind
    text: str | None
    """`None` heißt „nichts Neues“."""


@dataclass(frozen=True, slots=True)
class Review:
    number: int
    date: str
    change: str
    speeches: tuple[Speech, ...]
    """In der Reihenfolge des Meetings: Prüfer, Rollen, Leitung."""
    held: datetime
    """Wann er war, so genau, wie es sich sagen lässt."""
    proposal: str = ""
    """Diese Änderung schlug er vor, und noch hat niemand entschieden."""
    conflicts: str = ""
    """Wo sich Beiträge widersprachen."""


@dataclass(frozen=True, slots=True)
class Check:
    """Eine Zeile aus `PRUEFUNG.md`, so wie sie dasteht."""

    round: int | None
    """In diesem Rückblick wurde die Änderung beschlossen."""
    change: str
    measure: str
    before: str
    after: str
    verdict: str
    """Leer, solange es noch keines gibt."""


@dataclass(frozen=True, slots=True)
class Role:
    name: str
    folder: str
    """Der unterhalb von `docs`, der heißt wie sie. Was jemand darin ändert, ist ihre Arbeit."""


@dataclass(frozen=True, slots=True)
class Job:
    """Eine Zeile der Tabelle der Rollen.

    `role` ist Text aus einer Datei, die auch Sitzungen schreiben: Erst `accepted` in `founding.py`
    macht daraus eine Rolle.
    """

    role: str
    does: str
    """Wofür sie da ist; leer, wenn es dort nicht steht."""


@dataclass(frozen=True, slots=True)
class Leftover:
    """Was in `AUFGABEN.md` und `BRETT.md` steht. Es gilt nicht: Das Büro liest es nur, um es aufs
    Board zu holen."""

    sheet: str = field(default="", repr=False)
    """`AUFGABEN.md`, wie sie dasteht."""
    decisions: tuple[str, ...] = ()
    """Was der Nutzer laut `AUFGABEN.md` schon entschieden hat."""
    notes: tuple[Note, ...] = ()


@dataclass(frozen=True, slots=True)
class RoleTable:
    """In `ABLAUF.md` steht noch eine Tabelle der Rollen, obwohl sie nicht mehr zählt."""

    since: datetime | None
    """Wann das Büro zuletzt eine übernahm; `None`: noch nie."""
    adopted: tuple[str, ...] = ()
    """Diese Rollen hatte das Büro danach."""
    left_out: tuple[str, ...] = ()
    """So darf hier keine Rolle heißen, darum kamen sie nicht mit."""
    news: tuple[Job, ...] = ()
    """Was darin inzwischen anders steht als zuletzt übernommen und im Büro nicht gilt."""


@dataclass(frozen=True, slots=True)
class RuleFile:
    name: str
    """Unterhalb von `docs`, mit `/`."""
    text: str = field(repr=False)

    @property
    def path(self) -> str:
        return f"docs/{self.name}"


@dataclass(frozen=True, slots=True)
class OldRules:
    """Die Arbeitsregeln in den Dateien. Sie gelten, bis der Nutzer sie aufs Board holt."""

    files: tuple[RuleFile, ...] = ()
    """Die daliegen, auch noch danach."""
    taken: datetime | None = None
    """Wann er sie zuletzt holte; `None`: noch nie. Danach zählt keine der Dateien mehr."""
    waiting: tuple[str, ...] = ()
    """Je Absatz, den er noch nicht sah, in welcher Datei er steht."""
    reading: int = 1
    """Wie das Büro die Dateien zerlegte, als er sie holte (`rule_files.READING`)."""


@dataclass(frozen=True, slots=True)
class Round:
    """Eine Runde aus `RUECKBLICK.md`, wie sie dort steht."""

    number: int
    held: datetime
    """Wann sie war, so genau, wie es sich sagen lässt."""
    good: str = ""
    bad: str = ""
    change: str = ""
    language: Language = Language.GERMAN
    """Die ihrer Überschrift."""


@dataclass(frozen=True, slots=True)
class Former:
    """Meetings und Änderungen aus der Zeit vor dem Board."""

    rounds: tuple[Round, ...] = ()
    """Nach ihrer Nummer."""
    checks: tuple[Check, ...] = ()


@dataclass(frozen=True, slots=True)
class Team:
    review: Review | None = None
    done_since_review: int = 0
    """Zählt das Board, nicht die Datei."""
    roles: tuple[Role, ...] = ()
    """Die des Büros; hat es noch keine übernommen, die aus der Tabelle in `ABLAUF.md`."""
    jobs: tuple[Job, ...] = ()
    """Was in dieser Tabelle steht, mit den Aufgaben. Hat das Büro sie übernommen, zählt sie nicht
    mehr."""
    unclear: bool = False
    """Ob sich diese Tabelle gerade nicht lesen lässt. Dann steht hier, was zuletzt darin stand."""
    due: int | None = None
    """Nach so vielen Aufgaben war dort ein Rückblick fällig; `None`, wenn es dort nicht steht."""
    table: RoleTable | None = None
    former: Former = Former()
    old_handovers: tuple[OldHandover, ...] = ()
    leftover: Leftover = Leftover()
    rules: OldRules = OldRules()
