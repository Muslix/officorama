"""Wer für jemanden arbeitet: Aufträge an Codex und Unteragenten von Claude (docs/spec.md, 3.12)."""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from officorama.buero.domain.readings import Limits, Person
from officorama.codex.domain.entries import Tokens
from officorama.shared.language import Sentence
from officorama.sitzungen.domain.helper import Does, Stage
from officorama.sitzungen.domain.tools import shorten

FINISHED_SHOWN = 5
"""So viele, die schon aufgehört haben, stehen im Stand, die letzten zuerst."""
_LONGEST_TITLE = 140
_SENTENCE_ENDS = re.compile(r"(?<=[.!?])\s")
_DECORATION = " \t#*->"


class HelperKind(StrEnum):
    CODEX = "codex"
    SUBAGENT = "unteragent"


@dataclass(frozen=True, slots=True)
class Helper:
    id: str
    kind: HelperKind
    office: str
    session: str | None
    """Die Sitzung, die ihn geschickt hat; `None`, wenn das niemand weiß."""
    name: str
    """„Codex“, bei einem Unteragenten seine Art. Leer, wenn sie nirgends steht."""
    title: str
    """Sein Auftrag in einem Satz."""
    task: str
    stage: Stage
    does: Does
    sentence: str | Sentence
    """Was er gerade tut, in Worten. Leer, wenn er nicht mehr arbeitet."""
    since: datetime
    ended: datetime | None
    tokens: int | None
    """Bei Codex alle des Auftrags, bei einem Unteragenten so, wie Claude Code sie zählt."""
    model: str
    """Leer, solange keiner bekannt ist."""
    effort: str | None
    folder: str
    result: str = ""


@dataclass(frozen=True, slots=True)
class CodexUse:
    jobs: int
    tokens: Tokens


@dataclass(frozen=True, slots=True)
class Helpers:
    helpers: tuple[Helper, ...] = ()
    codex: Mapping[str, CodexUse] = field(default_factory=dict[str, CodexUse])
    """Heute, je Büro."""
    limits: Limits | None = None
    """Vom Abo, mit dem Codex läuft."""


def in_one_sentence(task: str) -> str:
    """Der erste Satz des Auftrags, ohne die Zeichen, mit denen eine Überschrift beginnt."""
    lines = (line.strip(_DECORATION) for line in task[: _LONGEST_TITLE * 8].splitlines())
    first = next(filter(None, lines), "")
    return shorten(_SENTENCE_ENDS.split(first, maxsplit=1)[0], _LONGEST_TITLE)


def helpers_of(person: Person, helpers: Helpers) -> tuple[Helper, ...]:
    sessions = person.all_sessions
    return _in_brief(each for each in helpers.helpers if each.session in sessions)


def guests(office: str, sessions: Collection[str | None], helpers: Helpers) -> tuple[Helper, ...]:
    """Auch wer für eine Sitzung arbeitet oder heute arbeitete, die kein Büro kennt."""
    return _in_brief(
        each
        for each in helpers.helpers
        if each.office == office and (each.session is None or each.session not in sessions)
    )


def _in_brief(helpers: Iterable[Helper]) -> tuple[Helper, ...]:
    """Wer arbeitet, steht vorn, und wer schon am längsten arbeitet, zuerst."""
    found = sorted(helpers, key=lambda each: (each.since, each.id))
    working = [each for each in found if each.ended is None]
    ended = sorted(((each.ended, each.id, each) for each in found if each.ended), reverse=True)
    return (*working, *(each for *_, each in ended[:FINISHED_SHOWN]))
