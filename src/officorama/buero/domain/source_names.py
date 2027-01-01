"""Wie die Quellen heißen, in der Sprache der Oberfläche."""

from officorama.shared.language import Sentence, sentence

_NAMES = {
    "Büros": sentence("source.offices"),  # kein Text: So heißt die Quelle.
    "Personen": sentence("source.people"),  # kein Text: So heißt die Quelle.
    "Last": sentence("source.load"),
    "Team": sentence("source.team"),
    "Board": sentence("source.board"),
    "Verbrauch": sentence("source.spending"),  # kein Text: So heißt die Quelle.
    "Limit": sentence("source.limits"),
    "Warnungen": sentence("source.warnings"),  # kein Text: So heißt die Quelle.
    "Git": sentence("source.checkouts"),
    "Sicherung": sentence("source.safety"),  # kein Text: So heißt die Quelle.
    "Helfer": sentence("source.helpers"),
    "Verlauf": sentence("source.history"),  # kein Text: So heißt die Quelle.
}


def source_name(name: str) -> str | Sentence:
    """`Claude Code` heißt überall so."""
    return _NAMES.get(name, name)
