"""In welcher Sprache die Oberfläche spricht, auch nach einem Neustart."""

from typing import Protocol

from officorama.shared.language import Language


class LanguageMemory(Protocol):
    def language(self) -> Language:
        """Was der Nutzer gewählt hat, sonst die Sprache des Systems."""
        ...

    def at_first(self) -> Language:
        """Was gilt, solange der Nutzer nichts wählt."""
        ...

    def remember(self, language: Language) -> None:
        """Wirft `OSError` oder `SourceError`, wenn es nicht geht."""
        ...
