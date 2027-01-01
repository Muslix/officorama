"""Sätze aus dem Katalog, so wie sie auf Deutsch dastehen."""

from officorama.shared.language import Language, Sentence, catalogues


def german(wanted: Sentence) -> str:
    return catalogues().say(wanted, Language.GERMAN)


def said(text: str | Sentence | None) -> str:
    """Manche Texte stehen im Katalog, andere sind schon fertig."""
    return german(text) if isinstance(text, Sentence) else text or ""
