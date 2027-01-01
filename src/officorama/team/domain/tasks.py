"""`AUFGABEN.md`: Fragen an den Nutzer und was das Team vorhat, tut und fertig hat."""

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import partial
from itertools import groupby

from officorama.team.domain.decisions import read_decisions
from officorama.team.domain.markdown import (
    Row,
    Title,
    chapters,
    content,
    folded,
    rows,
    says_nothing,
    sections,
    words,
)
from officorama.team.domain.numbers import DIGITS, NUMBER, count
from officorama.team.domain.team import MOST_ANSWERS, Plan, Question, Stage, Task

_ANSWERED = re.compile(
    r"(?:(?:schon|bereits|fragen|\d+) )*"  # kein Text: Muster.
    r"(?:beantwortet|erledigt|geklaert|entschieden)e?\b"
    r"|(?:(?:already|questions|\d+) )*(?:answered|done|resolved|decided)\b"
)
QUESTIONS = Title(
    "Fragen an den Nutzer",  # kein Text: Überschriften in der Datei, wie alle hier.
    "Fragen",  # kein Text: ebenso.
    ("Fragen an dich",),  # kein Text: ebenso.
    without=_ANSWERED,
    english=Title("Questions for the user", "Questions", ("Questions for you",)),
)
_RUNNING = Title(
    "In Arbeit",  # kein Text: ebenso.
    "In Arbeit",  # kein Text: ebenso.
    english=Title("In progress", "In progress"),
)
_STAGES = {
    Title(
        "Als Nächstes",  # kein Text: ebenso.
        "Als Nächstes",  # kein Text: ebenso.
        english=Title("Up next", "Up next", ("Next up", "Next")),
    ): Stage.NEXT,
    _RUNNING: Stage.RUNNING,
    Title(
        "Fertig seit dem letzten Rückblick",  # kein Text: ebenso.
        "Fertig",  # kein Text: ebenso.
        ("Fertig seit", "Fertige Aufgaben seit"),  # kein Text: ebenso.
        english=Title(
            "Done since the last review",
            "Done",
            ("Done since", "Finished since", "Finished tasks since"),
        ),
    ): Stage.DONE,
}
_DONE_COUNT = re.compile(
    # Die Zahl steht hinter dem Doppelpunkt, davor manchmal die Nummer oder das Datum der Runde.
    r"(?:fertige? aufgaben seit [^:]*rueckblick"  # kein Text: Muster.
    r"|(?:finished|done) tasks since [^:]*review)"
    rf"(?:[^:]*:\s*|\s*[(|=–—-]\s*){NUMBER}"
)
_COUNTING = frozenset(
    (
        *("fertige", "fertig", "aufgaben", "seit", "dem", "letzten", "rueckblick"),
        *("finished", "done", "tasks", "since", "the", "last", "review"),
    )
)
_CLOCK = re.compile(r"\b\d{1,2}:\d{2}\b")
_TIMES = rf"({DIGITS})"
CHAPTERS = (QUESTIONS, *_STAGES)

_REOPENED = re.compile(
    # „(wieder offen (2), seit gestern)“ oder ohne Klammer darum
    rf"\(\s*(?:wieder offen|reopened)\b\W{{0,3}}"  # kein Text: Muster.
    rf"(?:{_TIMES})?[^()]*\)?[^()]*\)"
    rf"|\bwieder offen\b(?:\s*\(?\s*{_TIMES}(?:\s*(?:x|mal))?\s*\)?)?"
    # Ein Wort allein kann auf Englisch zum Titel gehören.
    rf"|\breopened\s*\(\s*{_TIMES}(?:\s*(?:x|times))?\s*\)",
    re.I,
)
_ONLY_TIMES = re.compile(
    rf"\(?\s*(?:wieder offen|reopened)\b\W{{0,3}}"  # kein Text: Muster.
    rf"(?:{_TIMES}(?:\s*(?:x|mal|times)\b)?)?",
    re.I,
)
_REOPENED_ELSEWHERE = re.compile(
    r"[\s,;]*(?:wieder offen|reopened)\s*\(\s*(\d{1,3})\s*\)",  # kein Text: Muster.
    re.I,
)
"""In den anderen Spalten nur genau so: „Braucht: bis 12 wieder offen ist“ ist ein Satz."""

TITLE = ("Aufgabe", "Titel")  # kein Text: Spalten in der Datei, wie alle hier.
_OR = re.compile(r"\s+/\s+")
"""Zwischen zwei Antworten. Ohne Leerzeichen gehört der Strich zum Text: „und/oder“."""
_AND = re.compile(r"\s*(?:[,+&]\s*(?:and\b)?|(?:und|and)\b)\s*")


@dataclass(frozen=True, slots=True)
class TaskList:
    questions: tuple[Question, ...] = ()
    tasks: tuple[Task, ...] = ()
    plans: tuple[Plan, ...] = ()
    unread: tuple[str, ...] = ()
    """Abschnitte mit einer gefüllten Tabelle, aus der sich nichts lesen lässt."""
    decisions: tuple[str, ...] = ()
    """Was der Nutzer schon entschieden hat."""


def read_tasks(text: str, changed: datetime) -> TaskList:
    parts = chapters(sections(content(text)), CHAPTERS, tables=True)
    found = {title: tuple(rows(part)) for title, part in parts.items()}
    listed = [task for title, stage in _STAGES.items() for task in tasks_in(found[title], stage)]
    numbers = Numbers(listed)
    tasks, plans = _planned(listed, filter(_is_plan, found[_RUNNING]), numbers)

    def understood(title: Title, row: Row) -> bool:
        if title is _RUNNING and _is_plan(row):
            return bool(row.text("Wer") or numbers.leading(row.text("Läuft")))  # kein Text: ebenso.
        # Durchgestrichen oder ein Strich: Auch das haben wir verstanden.
        wanted = ("Frage",) if title is QUESTIONS else TITLE  # kein Text: ebenso.
        return bool(row.raw(*wanted))

    return TaskList(
        questions=tuple(
            _question(row, asked, changed)
            for row in found[QUESTIONS]
            if not says_nothing(asked := row.text("Frage"))  # kein Text: ebenso.
        ),
        tasks=tasks,
        plans=plans,
        unread=tuple(
            title.full for title in parts if _is_lost(found[title], partial(understood, title))
        ),
        decisions=read_decisions(text),
    )


CHOICE = ("Antworten", "Antwortmöglichkeiten")  # kein Text: So heißt die Spalte in der Datei.


def _question(row: Row, asked: str, changed: datetime) -> Question:
    answers = _answers(_said(row, *CHOICE))
    return Question(
        number=_number(row),
        text=asked,
        recommendation=_said(row, "Empfehlung"),  # kein Text: ebenso.
        found_in=row.text("Steht in"),  # kein Text: ebenso.
        since=changed,
        answers=answers[:MOST_ANSWERS],
        further=answers[MOST_ANSWERS:],
        source=row.source,
    )


def _answers(cell: str) -> tuple[str, ...]:
    """„Ja, löschen / Nein, behalten“. „Keine“ ist hier eine Antwort wie jede andere."""
    parts = (part.strip(" /") for part in _OR.split(cell))
    return tuple(dict.fromkeys(part for part in parts if words(part)))


def _is_lost(found: Iterable[Row], understood: Callable[[Row], bool]) -> bool:
    """Ob eine Tabelle dabei ist, in der etwas steht, aber nichts, was wir verstehen."""
    tables = (list(table) for _, table in groupby(filter(_is_filled, found), lambda r: r.header))
    return any(not any(map(understood, table)) for table in tables)


def _is_filled(row: Row) -> bool:
    """Ob außer der Nummer etwas darin steht."""
    number = row.raw("Nr", "Nummer")
    return not all(says_nothing(cell) for cell in row.cells if cell != number)


def tasks_in(found: Iterable[Row], stage: Stage) -> Iterator[Task]:
    for row in found:
        written = row.text(*TITLE)
        title = " ".join(without_reopened(written).split()).strip(" ,;:–—-")
        if says_nothing(title):
            continue
        marks = [next(filter(None, mark.groups()), 1) for mark in _REOPENED.finditer(written)]
        marks += _REOPENED_ELSEWHERE.findall(" ; ".join(row.cells))
        yield Task(
            number=_number(row),
            title=title,
            who=_REOPENED_ELSEWHERE.sub("", row.text("Wer")),  # kein Text: ebenso.
            done_when=row.text("Fertig, wenn"),  # kein Text: ebenso.
            needs=row.text("Braucht"),  # kein Text: ebenso.
            stage=stage,
            reopened=max(map(int, marks), default=0),
            source=row.source,
        )


class Numbers:
    """Findet die Aufgaben, mit deren Nummern ein Text beginnt."""

    def __init__(self, tasks: Sequence[Task]) -> None:
        # Umgekehrt: Steht eine Nummer mehrmals da, gilt die offene Aufgabe vor der fertigen.
        self._tasks = {_number_of(task): task for task in reversed(tasks) if task.number}
        known = "|".join(sorted(map(re.escape, self._tasks), key=len, reverse=True))
        self._leading = re.compile(
            # „12:30 Uhr“, „1.5 Stunden“ und „1-mal“ nennen keine Aufgabe.
            rf"(?:(?:aufgaben?|nummer|nr\.?|tasks?|number|no\.|#)\s*)*({known})(?!\w|[.:–-]\w)\.?"
        )

    def leading(self, text: str) -> list[Task]:
        """Eine oder mehrere, danach darf Text stehen: „2 (eigene Skripte)“, „1 und 3“."""
        found: list[Task] = []
        folded_text, position = text.casefold(), 0
        while self._tasks and (number := self._leading.match(folded_text, position)):
            found.append(self._tasks[number[1]])
            following = _AND.match(folded_text, number.end())
            if not following:
                break
            position = following.end()
        return found


def _said(row: Row, *names: str) -> str:
    return "" if says_nothing(text := row.text(*names)) else text


def _is_plan(row: Row) -> bool:
    """`Wer | Läuft | Danach`. Neben „Aufgabe“ sagt „Läuft seit“ nur, seit wann."""
    return row.has("Läuft") and not row.has(*TITLE)  # kein Text: ebenso.


def _planned(
    listed: Sequence[Task], found: Iterable[Row], numbers: Numbers
) -> tuple[tuple[Task, ...], tuple[Plan, ...]]:
    """Die Aufgaben, jede einmal: Was laut Verteilung läuft, steht unter „In Arbeit“.

    Was unter „Fertig“ steht, bleibt dort, auch wenn jemand es sich noch einmal ansieht.
    """
    running: dict[tuple[str, str], Task] = {}
    people: dict[tuple[str, str], list[str]] = {}
    plans: list[Plan] = []
    for row in found:
        who, then = row.text("Wer"), _said(row, "Danach")  # kein Text: ebenso.
        says = _said(row, "Läuft")  # kein Text: ebenso.
        named = numbers.leading(says)
        for task in named:
            if task.stage is not Stage.DONE:
                running[_key(task)] = task
                people.setdefault(_key(task), []).append(who)
        if who:
            number, title = (named[0].number, named[0].title) if named else ("", says)
            plans.append(Plan(who, number, title, then, row.source))
    moved: list[Task] = []
    for key, task in running.items():
        names = ", ".join(filter(None, dict.fromkeys(people[key])))
        moved.append(replace(task, stage=Stage.RUNNING, who=names or task.who))
    rest = [task for task in listed if task.stage is Stage.DONE or _key(task) not in running]
    order = list(Stage)
    tasks = sorted((*rest, *moved), key=lambda task: order.index(task.stage))
    return tuple(tasks), tuple(plans)


def _number(row: Row) -> str:
    return row.text("Nr", "Nummer").strip("#. ")


def without_reopened(title: str) -> str:
    return _REOPENED.sub(" ", title)


def said_when_reopened(title: str) -> Iterator[str]:
    """Was dabeisteht: der Grund oder der Tag. Im Titel der Aufgabe fehlt es."""
    for mark in _REOPENED.finditer(title):
        if words(_ONLY_TIMES.sub("", mark[0], count=1)):
            yield mark[0].strip().removeprefix("(").removesuffix(")").strip()


def only_counts(line: str) -> bool:
    """Ob eine Zeile die fertigen Aufgaben zählt und sonst nichts sagt."""
    others = (word for word in words(line) if not word.isdigit() and not re.fullmatch(NUMBER, word))
    return counted_in(line) is not None and _COUNTING.issuperset(others)


def counted_in(line: str) -> int | None:
    said = _DONE_COUNT.search(_CLOCK.sub("", folded(line)))
    return count(said[1]) if said else None


def _key(task: Task) -> tuple[str, str]:
    return _number_of(task), _title(task)


def _number_of(task: Task) -> str:
    return task.number.casefold()


def _title(task: Task) -> str:
    return task.title.casefold().rstrip(".")
