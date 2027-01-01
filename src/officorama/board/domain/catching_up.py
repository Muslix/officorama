"""Der erste Schritt vor der nächsten Karte, wenn der eigene Branch dem Hauptbranch weit hinterher
ist (docs/adr/0066). Die Karte und der Einstieg sagen dasselbe."""

from collections.abc import Sequence
from dataclasses import dataclass

from officorama.shared.language import Sentence, sentence

NAMED = 5
"""So viele Dateien nennt der Satz höchstens."""


@dataclass(frozen=True, slots=True)
class CatchUp:
    branch: str
    main: str
    """Was hereinzuholen ist: `main` oder `origin/main`."""
    behind: int
    files: tuple[str, ...] = ()
    """Wo beide zusammenstoßen."""


def first_step(step: CatchUp) -> Sentence:
    return sentence("catchup.first", state=state_of(step), main=step.main)


def state_of(step: CatchUp) -> Sentence:
    """„Dein Branch … liegt 34 Commits hinter …“, und wo er zusammenstößt."""
    behind = sentence("catchup.behind", branch=step.branch, main=step.main, count=step.behind)
    if not step.files:
        return behind
    return sentence("catchup.collides", behind=behind, files=named_files(step.files))


def named_files(files: Sequence[str]) -> str | Sentence:
    names, more = ", ".join(files[:NAMED]), len(files) - NAMED
    return sentence("catchup.more_files", files=names, count=more) if more > 0 else names
