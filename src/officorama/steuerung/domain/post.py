"""Der Briefkasten einer Sitzung: was sie bekommt und was ihre Hooks melden."""

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import Enum, StrEnum, auto

from officorama.shared.language import Language, sentence, speaking
from officorama.steuerung.domain.clearing import Cleared
from officorama.steuerung.domain.inquiry import Inquiry

LONGEST_TEXT = 8000
"""So lang darf eine Nachricht sein. Ab 10.000 Zeichen reicht Claude Code nur den Anfang weiter."""

BEGINS_WITHIN = timedelta(minutes=2)
"""So lange nach dem Abholen darf eine freie Sitzung brauchen, bis sie einen Zug beginnt."""

_GREETING = re.compile(r"\[Büro [0-9a-f]{16}\] ?")  # kein Text: So kennzeichnet es der Hook.
"""Beginn einer Nachricht aus dem Büro mit dem Kennwort dieser Sitzung (ADR 0003)."""


class NotSteerableError(Exception):
    """Diese Sitzung hat keinen Briefkasten (mehr)."""


class UnknownLetterError(Exception):
    """Diese Nachricht gibt es nicht, oder sie ist schon zurückgezogen."""


class DeliveredError(Exception):
    """Die Nachricht ist schon angekommen."""


class Asks(StrEnum):
    """Worauf die Sitzung im Terminal wartet."""

    APPROVAL = "freigabe"
    ANSWER = "antwort"


@dataclass(frozen=True, slots=True)
class Letter:
    id: str
    text: str
    written: datetime
    delivered: datetime | None = None
    """`None`, solange sie wartet. So lange lässt sie sich zurückziehen."""
    enclosures: int = 0
    """Wie viel daran hängt. Die Pfade stehen nicht im Text."""
    quiet: bool = False
    """Ein Hinweis von anderen, nicht vom Nutzer. Er weckt niemanden: Er kommt mit, sobald die
    Sitzung ohnehin arbeitet."""


type Post = Mapping[str, Sequence[Letter]]
"""Je Briefkasten, was darin liegt."""


class Fate(Enum):
    """Was aus einer Nachricht wurde."""

    WAITING = auto()
    ARRIVED = auto()
    UNSEEN = auto()
    """Ihr Briefkasten zeigt sie nicht: Sie ist eben erst geschrieben oder längst zugestellt, denn
    dort liegen alle, die warten, aber nur die letzten zugestellten."""
    LOST = auto()
    """Ihren Briefkasten gibt es nicht mehr."""


def fate_of(post: Post, mailbox: str, letter: str) -> Fate:
    """Das sagt der Briefkasten, nicht die Liste der Personen: Auch wer gerade nicht zu sehen ist,
    bekommt sie noch, solange es ihn gibt."""
    letters = post.get(mailbox)
    if letters is None:
        return Fate.LOST
    found = next((each for each in letters if each.id == letter), None)
    if found is None:
        return Fate.UNSEEN
    return Fate.ARRIVED if found.delivered else Fate.WAITING


@dataclass(frozen=True, slots=True)
class Marking:
    """Etwas ist im Terminal markiert. So lange hält Windows die Sitzung darin an."""

    id: str
    since: datetime


@dataclass(frozen=True, slots=True)
class Mailbox:
    id: str
    """Bleibt über `/clear` gleich, anders als die Kennung der Sitzung."""
    changed: datetime
    session: str | None = None
    """Unter dieser Kennung hat sich die Sitzung zuletzt gemeldet; `None`, wenn noch nie."""
    reported: datetime | None = None
    """Wann sie diese Kennung bekam."""
    hold: datetime | None = None
    """Seit wann sie anhalten soll."""
    halted: datetime | None = None
    """Seit wann sie wirklich vor einem Schritt wartet."""
    free: bool = False
    """Kein Zug läuft. Ein Befehl im Hintergrund oder ein Helfer kann trotzdem noch arbeiten."""
    freed: datetime | None = None
    """Seit wann `free` gilt. Was danach zugestellt wurde, hat noch keinen Zug ausgelöst."""
    marking: Marking | None = None
    asks: Asks | None = None
    asked: datetime | None = None
    inquiry: Inquiry | None = None
    """Diese Rückfrage lässt sich gerade auch im Büro beantworten."""
    broken: datetime | None = None
    """Seit wann sie steht, weil ihr letzter Zug an einem Fehler der API abriss."""
    error: str = ""
    """Welcher das war, in den Worten von Claude Code, etwa `rate_limit`."""
    cleared: Cleared | None = None
    """Was aus der letzten Bitte wurde, den Kontext zu leeren."""
    left: Cleared | None = None
    """Was aus der letzten Bitte wurde, die Sitzung zu beenden."""
    letters: tuple[Letter, ...] = ()
    """In der Reihenfolge des Schreibens: die letzten zugestellten und alle, die noch warten."""


def untouched(mailbox: Mailbox, turn: datetime | None) -> tuple[Letter, ...]:
    """Was die Sitzung abgeholt hat, ohne danach einen Zug zu beginnen. `turn`: ihr letztes Zugende
    laut Protokoll, falls ihre Hooks es nicht meldeten.

    Das steht alles auf der Platte, also gilt es auch nach einem Neustart des Büros.
    """
    if not mailbox.free or mailbox.freed is None:
        return ()
    last = max(mailbox.freed, turn or mailbox.freed)
    return tuple(
        each
        for each in mailbox.letters
        if each.delivered and each.delivered > last and not each.quiet
    )


def lies_too_long(letter: Letter, now: datetime) -> bool:
    return letter.delivered is not None and now - letter.delivered >= BEGINS_WITHIN


def text_length(text: str) -> int:
    """So zählt Claude Code: Ein Emoji sind zwei Zeichen."""
    return len(text.encode("utf-16-le")) // 2


def letters_in(heard: str) -> tuple[str, ...]:
    """Was der Nutzer aus dem Büro schrieb, so wie die Sitzung es über einen Hook gehört hat."""
    if heard.startswith(tuple(map(_introduces, Language))):
        return ()  # Sie nennt das Kennzeichen, ist aber keine Nachricht.
    _, *letters = _GREETING.split(heard)
    # Weckt es sie, steht dahinter noch etwas von Claude Code.
    return tuple(letter.strip().removesuffix("</system-reminder>").strip() for letter in letters)


def without_password(text: str) -> str:
    """Nennt eine Sitzung es doch einmal, liest es hier trotzdem niemand."""
    return _GREETING.sub("[Büro] ", text)  # kein Text: das Kennzeichen ohne Kennwort.


def _introduces(language: Language) -> str:
    return speaking(language)(sentence("to_session.introduces"))


def introduced_in(text: str) -> Language:
    """In welcher Sprache `introduction` das geschrieben hat."""
    greeted = (language for language in Language if text.startswith(_introduces(language)))
    return next(greeted, Language.GERMAN)


def introduction(password: str, language: Language = Language.GERMAN) -> str:
    """Geht der Sitzung beim Start mit (`--append-system-prompt`). Ein Gespräch, das weitergeht,
    bekommt sie vom Hook: Das Kennwort ist je Start neu.

    Eine Zeile ohne Anführungszeichen, `&` und `%`: `claude.cmd` läse sie anders. Das Kennzeichen
    `[Büro …]` bleibt in jeder Sprache gleich, denn daran erkennt das Büro die Nachricht wieder.
    """
    opening = _introduces(language)
    return speaking(language)(
        sentence("to_session.introduction", opening=opening, password=password)
    )
