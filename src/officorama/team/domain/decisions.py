"""Was der Nutzer laut `AUFGABEN.md` schon entschieden hat: „F2: Ja, die Möwen bleiben“."""

from collections.abc import Iterator

from officorama.team.domain.markdown import (
    Title,
    content,
    paragraphs,
    prose,
    rows,
    says_nothing,
    sections,
)

_ALSO = (
    "Entscheidungen",
    "Getroffene Entscheidungen",
    "Entschiedene Fragen",  # kein Text: Steht so in den Dateien.
    "Schon entschieden",  # kein Text: Steht so in den Dateien.
    "Beantwortet",
    "Beantwortete Fragen",  # kein Text: Steht so in den Dateien.
    "Schon beantwortet",  # kein Text: Steht so in den Dateien.
)
_ANSWER = (
    "Antwort",  # kein Text: Steht so in den Dateien.
    "Entscheidung",
    "Entschieden",
    "Ergebnis",
)
_ENGLISH = (
    "Decisions",
    "Decisions made",
    "Already decided",
    "Answered",
    "Answered questions",
    "Already answered",
)
_DECIDED = Title("Entschieden", "Entschieden", _ALSO, english=Title("Decided", "Decided", _ENGLISH))


def read_decisions(text: str) -> tuple[str, ...]:
    """Je Entscheidung ein Text, in der Reihenfolge der Datei, jeder nur einmal."""
    return tuple(dict.fromkeys(each for each in _found(text) if not says_nothing(each)))


def _found(text: str) -> Iterator[str]:
    under: int | None = None
    """Wie tief die Überschrift „Entschieden“ steht, unter der wir gerade sind."""
    for part in sections(content(text)):
        if under is not None and part.level > under:
            yield f"{part.title}: {prose(part.lines)}".strip(": ")
            continue
        under = part.level if _DECIDED.heads(part.title) else None
        if under is None:
            # Auch ein einzelner Satz woanders: „Entschieden: F2, ja“.
            for each in paragraphs(part.lines):
                name, _, rest = each.partition(":")
                if _DECIDED.labels(name):
                    yield rest.strip()
            continue
        yield from paragraphs(part.lines)
        for row in rows(part.lines):
            asked = row.text("Frage", "Thema")  # kein Text: Steht so in den Dateien.
            answer = row.text(*_ANSWER)
            # „Dürfen Schiffe hupen? nur mittags“
            yield (" " if asked.endswith("?") else ": ").join(filter(None, (asked, answer)))
