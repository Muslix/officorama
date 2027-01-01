"""Eine Rückfrage der Sitzung an den Nutzer, und was er im Büro darauf antwortet."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime


class AnsweredError(Exception):
    """Auf diese Rückfrage wartet niemand mehr: Sie ist beantwortet oder abgebrochen."""


class UnfitReplyError(Exception):
    """Eine Frage blieb offen, oder die Antwort passt nicht zu ihr."""


@dataclass(frozen=True, slots=True)
class Option:
    label: str
    description: str = ""


@dataclass(frozen=True, slots=True)
class Question:
    text: str
    options: tuple[Option, ...] = ()
    multiple: bool = False
    """Der Nutzer darf mehrere Antworten wählen."""


@dataclass(frozen=True, slots=True)
class Inquiry:
    """Ein Aufruf von `AskUserQuestion`, oft mit mehreren Fragen auf einmal."""

    id: str
    questions: tuple[Question, ...]
    at: datetime


@dataclass(frozen=True, slots=True)
class Reply:
    """Die Antwort auf eine Frage."""

    chosen: tuple[int, ...] = ()
    """Die wievielten Antworten, ab 0."""
    text: str = ""
    """Ein eigener Text, statt der vorgeschlagenen oder zusätzlich, wenn mehrere erlaubt sind."""


def answers(questions: Sequence[Question], replies: Sequence[Reply]) -> Mapping[str, str]:
    """Je Frage die Antwort, wie Claude Code sie erwartet. Mehrere stehen mit Komma in einer Zeile.

    Wirft `UnfitReplyError`: Eine halbe Antwort nähme dem Nutzer die übrigen Fragen weg.
    """
    if len(questions) != len(replies):
        raise UnfitReplyError
    return {
        question.text: _answer(question, reply)
        for question, reply in zip(questions, replies, strict=True)
    }


def _answer(question: Question, reply: Reply) -> str:
    chosen = sorted(set(reply.chosen))
    if any(number not in range(len(question.options)) for number in chosen):
        raise UnfitReplyError
    given = [*(question.options[number].label for number in chosen), *filter(None, [reply.text])]
    if not given or (len(given) > 1 and not question.multiple):
        raise UnfitReplyError
    return ", ".join(given)
