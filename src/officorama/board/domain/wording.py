"""Bringt Texte in Form. Sie bleiben Text: Ob etwas wie HTML aussieht, ist hier egal."""

from collections.abc import Iterable

from officorama.board.domain.actors import Meant
from officorama.board.domain.card import Texts
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.shared.language import Sentence, sentence

LONGEST_TITLE = 140
LONGEST_NAME = 80
LONGEST_FILE = 260
LONGEST_ANSWER = 200
LONGEST_NOTE = 8_000
"""Kommentar, Grund, Antwort, Hintergrund und „Fertig, wenn …“."""
LONGEST_DESCRIPTION = 20_000
LONGEST_HANDOVER = 1_500
"""So passt sie immer ganz in den Einstieg (`application/briefing.py`)."""
MOST_FILES = 50
MOST_NEEDS = 50
MOST_SHOWN = 10
"""So viele Bilder, Filme und Klänge kann eine Sitzung an eine Frage oder Meldung hängen."""


def line(text: str, field: Sentence, limit: int) -> str:
    """Eine Zeile, nicht leer."""
    found = " ".join(_whole(text).split())
    if not found:
        raise RefusedError(Reason.MISSING, field=field)
    return _fitting(found, field, limit)


def block(text: str, field: Sentence, limit: int = LONGEST_NOTE) -> str:
    """Mehrere Zeilen, darf leer sein."""
    return _fitting("\n".join(_whole(text).splitlines()).strip(), field, limit)


def note(text: str, field: Sentence, limit: int = LONGEST_NOTE) -> str:
    """Mehrere Zeilen, nicht leer."""
    found = block(text, field, limit)
    if not found:
        raise RefusedError(Reason.MISSING, field=field)
    return found


def tidy(texts: Texts) -> Texts:
    return Texts(
        title=line(texts.title, sentence("cards.field_title"), LONGEST_TITLE),
        description=block(
            texts.description, sentence("cards.field_description"), LONGEST_DESCRIPTION
        ),
        done_when=block(texts.done_when, sentence("cards.field_done_when")),
        files=few(
            (line(file, sentence("cards.field_path"), LONGEST_FILE) for file in texts.files),
            sentence("cards.field_files"),
        ),
        needs=few(texts.needs, sentence("cards.field_needs"), MOST_NEEDS),
        benefit=block(texts.benefit, sentence("cards.field_benefit")),
        effort=texts.effort,
        first_step=block(texts.first_step, sentence("cards.field_first_step")),
        only_if=texts.only_if,
    )


def tidy_meant(meant: Meant | None) -> Meant | None:
    if meant is None:
        return None
    field = sentence("cards.field_meant_for")
    person = None if meant.person is None else line(meant.person, field, LONGEST_NAME)
    return Meant(line(meant.name, field, LONGEST_NAME), person)


def few[T](items: Iterable[T], field: Sentence, limit: int = MOST_FILES) -> tuple[T, ...]:
    """Jedes nur einmal, in der Reihenfolge, in der sie kamen."""
    found = tuple(dict.fromkeys(items))
    if len(found) > limit:
        raise RefusedError(Reason.TOO_MANY, field=field, limit=limit)
    return found


def text_length(text: str) -> int:
    """So zählt Claude Code: Ein Emoji sind zwei Zeichen."""
    return len(text.encode("utf-16-le")) // 2


def cut(text: str, limit: int) -> str:
    """Gekürzt wird sichtbar."""
    return text if len(text) <= limit else f"{text[: limit - 1].rstrip()}…"


def as_sentence(text: str) -> str:
    """Eine Zeile mit einem Punkt am Ende, damit noch etwas dahinter passt."""
    text = " ".join(text.split())
    return text if text.endswith((".", "!", "?", "…")) else f"{text}."


def _fitting(text: str, field: Sentence, limit: int) -> str:
    if len(text) > limit:
        raise RefusedError(Reason.TOO_LONG, field=field, limit=limit)
    return text


def _whole(text: str) -> str:
    """Ein halbes Emoji lässt sich nicht speichern, etwa wenn ein Text mitten darin endet."""
    return text.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
