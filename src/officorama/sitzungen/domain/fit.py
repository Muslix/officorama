"""Passen Claude Code und dieses Programm noch zusammen? (ADR 0045)

Was Claude Code auf die Platte schreibt, ist nicht zugesichert. Ist es neuer als die zuletzt
geprüfte Version, sehen wir an den echten Dateien nach, ob noch alles dasteht, was wir lesen.
"""

import re
from collections.abc import Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.session import Session

TESTED = "2.1.358"
"""Mit dieser Version hat zuletzt jemand alles geprüft (docs/spec.md, 3)."""
ENOUGH_ROWS = 200
"""Ist in so vielen Zeilen keine, die wir kennen, heißen sie jetzt anders."""
_BETWEEN_LOOKS = timedelta(seconds=30)
"""So viel kann eine Sitzung nach dem letzten Blick noch gebucht haben, bevor sie endete."""
_VERSION = re.compile(r"(\d{1,6})\.(\d{1,6})\.(\d{1,6})(?:[-+][\w.+-]{1,40})?")


class Part(StrEnum):
    STATES = "zustaende"
    ROWS = "protokolle"
    TOKENS = "tokens"
    HOOKS = "hooks"


@dataclass(frozen=True, slots=True)
class Finding:
    """Ein Teil, der nicht mehr stimmt."""

    part: Part
    what: Sentence
    sessions: frozenset[str] = frozenset()
    """Bei diesen. Leer, wenn wir nicht einmal sagen können, bei wem."""


@dataclass(frozen=True, slots=True)
class Sample:
    """Was am Ende eines Protokolls steht, gezählt und nicht gelesen."""

    rows: int = 0
    talk: int = 0
    """Zeilen, die nach Mensch oder Claude aussehen."""
    understood: int = 0
    """So viele davon verstehen wir."""
    answers: int = 0
    """Antworten, die wirklich vom Modell kommen."""
    missing_tokens: tuple[str, ...] = ()
    """Diese Zahlen fehlen in der jüngsten Antwort."""
    ended: datetime | None = None
    """Seit wann ihr Zug ganz normal zu Ende ist; `None`, solange einer läuft."""


@dataclass(frozen=True, slots=True)
class Doubt:
    """Bei einer Sitzung fehlten Tokens. Was sie bis dahin verbrauchte, ist zu klein gebucht."""

    office: str
    last: datetime
    """Da war es zuletzt so."""

    def spoils(self, since: datetime) -> bool:
        """Ob eine Summe ab `since` deshalb zu klein ist."""
        return self.last + _BETWEEN_LOOKS >= since


@dataclass(frozen=True, slots=True)
class Fit:
    version: str | None = None
    """Die neueste, die gerade läuft; `None`, wenn keine Sitzung läuft oder sie es nicht sagt."""
    newer: bool = False
    """Neuer als die geprüfte."""
    findings: tuple[Finding, ...] = ()
    looked: bool = True
    """`False`, wenn die neuere nur in fremden Projekten läuft: Die gehen uns nichts an."""
    doubts: Mapping[str, Doubt] | None = field(default_factory=dict[str, Doubt])
    """Je Sitzung, auch wenn sie nicht mehr läuft. `None`, solange es niemand nachgesehen hat."""

    @property
    def parts(self) -> tuple[Part, ...]:
        found = {finding.part for finding in self.findings}
        return tuple(part for part in Part if part in found)

    def affected(self, *parts: Part) -> frozenset[str]:
        """Die Sitzungen, bei denen einer dieser Teile nicht stimmt."""
        return frozenset[str]().union(
            *(finding.sessions for finding in self.findings if finding.part in parts)
        )


def too_small(
    doubts: Mapping[str, Doubt], office: str, booked: Collection[str], since: datetime
) -> bool:
    """Ob in der Summe eines Büros ab `since` Tokens fehlen, auch von Sitzungen, die längst zu Ende
    sind. `booked`: wer in ihr vorkommt. Zieht eine Sitzung in ein anderes Büro um, gehen ihre
    Buchungen mit."""
    return any(
        doubt.spoils(since) and (doubt.office == office or session in booked)
        for session, doubt in doubts.items()
    )


def is_newer(version: str | None) -> bool:
    """Eine Version, die wir nicht lesen können, kann erst recht eine neue sein."""
    numbers = _numbers(version)
    return numbers is None or numbers > (_numbers(TESTED) or ())


def newest(sessions: Collection[Session]) -> str | None:
    """Nur was wie eine Version aussieht, darf in den Bericht."""
    return max(
        (each.version for each in sessions if _numbers(each.version)),
        key=lambda version: _numbers(version) or (),
        default=None,
    )


def _numbers(version: str | None) -> tuple[int, ...] | None:
    found = _VERSION.fullmatch(version or "")
    return tuple(int(number) for number in found.groups()) if found else None


def judge(sessions: Sequence[Session], samples: Mapping[str, Sample]) -> Iterator[Finding]:
    """`sessions` sind nur die zu prüfenden. Wer noch kein Protokoll hat, fehlt in `samples`."""
    for session in sessions:
        her = frozenset({session.id})
        for gap in session.gaps:
            yield Finding(Part.STATES, sentence("fit.field_missing", field=gap), her)
        if strange := session.strange_status:
            yield Finding(Part.STATES, sentence("fit.status_unknown", status=strange), her)
        if sample := samples.get(session.id):
            yield from _in_transcript(sample, her)
    # Kurz nach dem Start fehlt der Zustand auch sonst. Erst wenn ihn niemand mehr hat, ist er weg.
    if any(s.status for s in sessions):
        return
    if any(sample.answers for sample in samples.values()):
        everyone = frozenset(each.id for each in sessions)
        yield Finding(Part.STATES, sentence("fit.field_missing", field="status"), everyone)


def _in_transcript(sample: Sample, her: frozenset[str]) -> Iterator[Finding]:
    renamed = sample.talk == 0 and sample.rows >= ENOUGH_ROWS
    if renamed or 2 * sample.understood < sample.talk:
        yield Finding(Part.ROWS, sentence("fit.rows_unknown"), her)
    elif sample.missing_tokens:
        fields = ", ".join(sample.missing_tokens)
        yield Finding(Part.TOKENS, sentence("fit.tokens_missing", fields=fields), her)
