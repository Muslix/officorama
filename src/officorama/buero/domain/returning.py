"""Was nach dem Übernehmen in `AUFGABEN.md` bleibt, und wie ein Board dort aussähe, um eine Zeile
ihrer Karte zuzuordnen (docs/adr/0073-jedes-buero-am-board.md).

Was bleibt, liest eine Sitzung und schreibt es ins Projekt, nie das Büro. Darum steht es in der
Sprache des Büros, nicht in der der Oberfläche.
"""

import re
from collections import Counter
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime

from officorama.board.domain.card import Card, Column, Contents, Question
from officorama.shared.language import Language
from officorama.team.domain.inventory import TEXTS, Passage, Stock, is_known, take_stock
from officorama.team.domain.markdown import HEADING, MARKER, cell, plain
from officorama.team.domain.tasks import only_counts
from officorama.team.domain.team import Review


@dataclass(frozen=True, slots=True)
class _Wording:
    title: str
    reference: str
    """Den Satz schreibt die Leitung in die Datei."""
    stamp: str
    questions: str
    question_columns: tuple[str, ...]
    sheets: tuple[str, str, str, str]
    task_columns: tuple[str, ...]
    reopened: str
    answers: str
    answer: str
    about: str


_WORDING = {
    Language.GERMAN: _Wording(
        "Aufgaben",  # kein Text: je Sprache.
        "Aufgaben und Fragen dieses Projekts stehen am Board "  # kein Text: je Sprache.
        "in Officorama, nicht hier.",  # kein Text: ebenso.
        "Vom Board ausgegeben, Stand",  # kein Text: je Sprache.
        "Fragen an den Nutzer",  # kein Text: je Sprache.
        (
            "Nr.",
            "Frage",  # kein Text: je Sprache.
            "Antworten",  # kein Text: je Sprache.
            "Empfehlung",  # kein Text: je Sprache.
            "Steht in",  # kein Text: je Sprache.
        ),  # kein Text: je Sprache.
        (
            "Als Nächstes",  # kein Text: je Sprache.
            "In Arbeit",  # kein Text: je Sprache.
            "Fertig seit dem letzten Rückblick",  # kein Text: je Sprache.
            "Ideen des Nutzers",  # kein Text: je Sprache.
        ),
        (
            "Nr.",
            "Aufgabe",  # kein Text: je Sprache.
            "Wer",  # kein Text: je Sprache.
            "Fertig, wenn …",  # kein Text: je Sprache.
            "Braucht",  # kein Text: je Sprache.
        ),  # kein Text: je Sprache.
        "wieder offen",  # kein Text: je Sprache.
        "Antworten des Nutzers",  # kein Text: je Sprache.
        "Antwort:",  # kein Text: je Sprache.
        "Zu",  # kein Text: je Sprache.
    ),  # kein Text: Steht in der Datei.
    Language.ENGLISH: _Wording(
        "Tasks",
        "The tasks and questions of this project are on the board in Officorama, not here.",
        "Exported from the board, state",
        "Questions for the user",
        ("No.", "Question", "Answers", "Recommendation", "Found in"),
        ("Up next", "In progress", "Done since the last review", "Ideas of the user"),
        ("No.", "Task", "Who", "Done when …", "Needs"),
        "reopened",
        "Answers of the user",
        "Answer:",
        "On",
    ),
}
REFERENCE = _WORDING[Language.GERMAN].reference
_BEFORE = """\
Aufgaben und Fragen dieses Projekts stehen am Board im Teambüro, nicht hier.
The tasks and questions of this project are on the board in Teambüro, not here.
"""  # kein Text: So steht der Satz von vor der Umbenennung schon in Projekten (ADR 0085).
_REFERENCES = {*(each.reference for each in _WORDING.values()), *_BEFORE.splitlines()}
_TITLES = {each.title for each in _WORDING.values()}
_ANSWERS = {each.answers for each in _WORDING.values()}
_STAMP = re.compile(rf"<!-- (?:{'|'.join(each.stamp for each in _WORDING.values())}) (\d+) -->")
_NO_TIME = datetime.min.replace(tzinfo=UTC)
_SHEETS = ((Column.NEXT,), (Column.RUNNING, Column.CHECKING), (Column.DONE,), (Column.IDEAS,))
"""Was in welchem Abschnitt steht, in der Reihenfolge von `_Wording.sheets`."""


def labels(contents: Contents) -> Mapping[int, str]:
    """Wie jede Karte und Frage in der Datei heißt: wie früher, wenn das eindeutig ist."""
    items: Mapping[int, Card | Question] = {**contents.cards, **contents.questions}
    called = Counter(item.known_as.casefold() for item in items.values())
    own = {str(number) for number in items}
    return {
        number: item.known_as
        if item.known_as and called[item.known_as.casefold()] == 1 and item.known_as not in own
        else str(number)
        for number, item in items.items()
    }


def as_task_file(contents: Contents, change: int = 0, language: Language = Language.GERMAN) -> str:
    """So gab eine ältere Version das Board aus (docs/spec.md, Abschnitt 3.3). `change` war der
    Stand des Boards."""
    names, wording = labels(contents), _WORDING[language]
    questions = [each for each in contents.questions.values() if not each.hidden]
    cards = sorted(
        (card for card in contents.cards.values() if not card.hidden), key=lambda card: card.place
    )
    parts = [
        f"# {wording.title}",
        f"<!-- {wording.stamp} {change} -->",
        f"## {wording.questions}",
        _table(
            wording.question_columns,
            (
                (names[each.number], each.text, " / ".join(each.answers), each.recommendation, "")
                for each in questions
                if each.answer is None
            ),
        ),
    ]
    for title, columns in zip(wording.sheets, _SHEETS, strict=True):
        rows = (
            (
                names[card.number],
                card.texts.title + _reopened(card, wording),
                _who(card),
                card.texts.done_when,
                # Was inzwischen ein Eintrag im Wissen ist, steht nicht in der Datei.
                ", ".join(names[need] for need in card.texts.needs if need in names),
            )
            for column in columns
            for card in cards
            if card.column is column
        )
        parts += [f"## {title}", _table(wording.task_columns, rows)]
    parts += answers_of(contents, language)
    parts += _texts(names, cards, questions, language)
    return "\n\n".join(parts) + "\n"


def answers_of(contents: Contents, language: Language = Language.GERMAN) -> list[str]:
    names, wording = labels(contents), _WORDING[language]
    said = [
        f"- {names[each.number]}: {_line(each.text)} {wording.answer} {_line(each.answer)}"
        for each in contents.questions.values()
        if each.answer is not None and not each.hidden
    ]
    return [f"## {wording.answers}", "\n".join(said)] if said else []


def as_reference(rest: Iterable[Passage], language: Language = Language.GERMAN) -> str:
    """So soll `AUFGABEN.md` nach dem Übernehmen aussehen."""
    wording = _WORDING[language]
    said = [f"# {wording.title}", wording.reference, *_under_headings(rest)]
    return "\n\n".join(said) + "\n"


def stamp_of(text: str) -> int | None:
    """Auf welchem Stand des Boards diese Datei beruht, wenn das Büro sie ausgegeben hat."""
    found = _STAMP.search(text)
    return int(found[1]) if found else None


def staying(passages: Iterable[Passage], contents: Contents) -> tuple[Passage, ...]:
    """Ohne das, was nur für die Datei selbst galt oder am Board steht: die Zählzeile, `REFERENCE`
    und die Antworten, die das Büro ausgegeben hat. Ein Verweis in anderen Worten bleibt: Er sieht
    aus wie eine Regel, und doppelt schadet er nicht."""
    given = {
        line
        for language in Language
        for part in answers_of(contents, language)
        for line in part.split("\n")
    }
    passages = tuple(passages)
    kept = tuple(
        passage
        for passage in passages
        if passage.text not in given
        and passage.text not in _REFERENCES
        and not is_count(passage.text)
        and not _STAMP.fullmatch(passage.text)
    )
    return with_headings(passages, kept)


def without_unread(passages: Iterable[Passage], contents: Contents) -> tuple[Passage, ...]:
    """Ohne die Karten am Board, die sich nicht als Aufgabe zurücklesen lassen: Ein Titel wie „—“
    oder „Nichts Neues“ heißt in einer Tabelle, dass dort nichts steht."""
    return _without(passages, (rest for each in _issued(contents) for rest in each.rest))


def _issued(contents: Contents) -> Iterator[Stock]:
    """In jeder Sprache: Zwischen Ausgabe und Lesen kann der Nutzer sie umgestellt haben."""
    return (read_back(contents, language) for language in Language)


def read_back(contents: Contents, language: Language = Language.GERMAN) -> Stock:
    """So läse das Büro die eigene Ausgabe, wenn niemand etwas daran geändert hätte."""
    return take_stock(as_task_file(contents, language=language), _NO_TIME)


def _without(passages: Iterable[Passage], ours: Iterable[Passage]) -> tuple[Passage, ...]:
    known = {(_path(each), each.text) for each in ours}
    return tuple(each for each in passages if (_path(each), each.text) not in known)


def with_headings(before: Iterable[Passage], kept: tuple[Passage, ...]) -> tuple[Passage, ...]:
    """Dazu jede Überschrift, unter der nichts mehr steht: Auch sie kann etwas sagen. Steht noch
    etwas unter ihr, kommt sie mit dem und nicht noch einmal allein."""
    named = {title for each in kept if not HEADING.fullmatch(each.text) for title in _path(each)}
    once: list[Passage] = []
    for each in kept:
        if HEADING.fullmatch(each.text):
            title = _path(each)[-1]
            if title in named:
                continue
            named.add(title)
        once.append(each)
    kept = tuple(once)
    known = {title for passage in kept for title in _path(passage)} | _ANSWERS
    lost = dict.fromkeys(title for passage in before for title in _path(passage))
    return kept + tuple(
        Passage(f"## {title}") for title in lost if title not in known and not is_known(title)
    )


def is_count(text: str) -> bool:
    return "\n" not in text and only_counts(text)


def _reopened(card: Card, wording: _Wording) -> str:
    return f", {wording.reopened} ({card.reopened})" if card.reopened else ""


def _who(card: Card) -> str:
    if card.meant_for:
        return card.meant_for.name
    person = card.holder or (card.builders[-1] if card.builders else None)
    return (person.role or person.name) if person else ""


def _table(header: tuple[str, ...], rows: Iterable[tuple[str, ...]]) -> str:
    lines = [f"| {' | '.join(header)} |", f"| {' | '.join('---' for _ in header)} |"]
    lines += (f"| {' | '.join(cell(_line(each)) for each in row)} |" for row in rows)
    return "\n".join(lines)


def _line(text: str) -> str:
    return " ".join(text.split())


def _texts(
    names: Mapping[int, str],
    cards: Iterable[Card],
    questions: Iterable[Question],
    language: Language,
) -> Iterator[str]:
    """Als Zitat: So bringt keine Überschrift und kein Kommentar darin die Datei durcheinander."""
    texts = [
        *((each.number, each.text, each.background) for each in questions if each.answer is None),
        *((card.number, card.texts.title, card.texts.description) for card in cards),
    ]
    if any(text for _, _, text in texts):
        yield f"## {TEXTS[language]}"
    for number, title, text in texts:
        if text:
            yield f"### {_WORDING[language].about} {names[number]}: {_line(title)}"
            quoted = (f"> {line}".rstrip() for line in text.replace("<!--", "<\\!--").split("\n"))
            yield "\n".join(quoted)


def _path(passage: Passage) -> tuple[str, ...]:
    under = passage.under[1:] if passage.under and passage.under[0] in _TITLES else passage.under
    heading = HEADING.fullmatch(passage.text)
    return (*under, plain(heading[2] or "")) if heading else under


def _under_headings(passages: Iterable[Passage]) -> Iterator[str]:
    """Jede Überschrift einmal, darunter erst ihr eigener Text und dann, was tiefer steht. Käme er
    erst danach, gehörte er beim nächsten Lesen zur tieferen Überschrift."""
    texts: dict[tuple[str, ...], str] = {}
    for passage in passages:
        path = _path(passage)
        for depth in range(len(path) + 1):
            texts.setdefault(path[:depth], "")
        if not HEADING.fullmatch(passage.text):
            marker = MARKER.match(passage.text)
            # Nur ein Listenpunkt beginnt auch ohne Leerzeile davor etwas Neues.
            close = not passage.loose and marker and marker[1]
            texts[path] = f"{texts[path]}{'\n' if close else '\n\n'}{passage.text}".strip("\n")
    came = {path: at for at, path in enumerate(texts)}
    for path in sorted(texts, key=lambda path: [came[path[: at + 1]] for at in range(len(path))]):
        if path:
            yield f"{'#' * min(len(path) + 1, 6)} {path[-1]}"
        if texts[path]:
            yield texts[path]


def done_since(finished: Iterable[datetime], review: Review | None) -> int:
    """So viele Karten wurden seit dem letzten Rückblick fertig."""
    return sum(review is None or at > review.held for at in finished)
