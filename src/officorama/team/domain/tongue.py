"""In welcher Sprache ein Projekt geschrieben ist, an `CLAUDE.md` und README erkannt (ADR 0061)."""

from collections.abc import Iterable

from officorama.shared.language import Language
from officorama.team.domain.markdown import content, words

_COMMON = {
    Language.GERMAN: frozenset(
        words(
            "der die das den dem ein eine einen und oder nicht ist sind wird "  # kein Text: Wörter.
            "mit auf für von im zu zum zur auch nur wenn aus bei nach"  # kein Text: ebenso.
        )
    ),
    Language.ENGLISH: frozenset(
        words(
            "the a an and or not is are be with on for of to it this that you your when from by as "
            "only"
        )
    ),
}
_ENOUGH = 5
"""Weniger dieser Wörter sagen nichts."""


def tongue_of(texts: Iterable[str]) -> Language | None:
    """Der erste Text, der es erkennen lässt, entscheidet. Beispiele in Codeblöcken zählen nicht."""
    return next((found for text in texts if (found := _of(text))), None)


def _of(text: str) -> Language | None:
    said = words("\n".join(content(text)))
    count = {language: sum(word in common for word in said) for language, common in _COMMON.items()}
    more, less = sorted(count, key=count.__getitem__, reverse=True)
    clear = count[more] >= _ENOUGH and count[more] >= 2 * count[less]
    return more if clear else None
