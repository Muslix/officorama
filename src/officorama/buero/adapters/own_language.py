"""Die Sprache am echten PC: aus den Einstellungen, beim ersten Start von Windows."""

from collections.abc import Callable

from officorama.buero.adapters.own_files import Settings
from officorama.buero.ports.language import LanguageMemory
from officorama.shared.language import Language, Sentence, catalogues, language_of


class OwnLanguage(LanguageMemory):
    def __init__(self, settings: Settings, system: Callable[[], str]) -> None:
        self._settings = settings
        self._system = system
        """Nennt die Anzeigesprache, etwa `de_DE`; leer, wenn sie unbekannt ist."""
        self._spoken: Language | None = None

    def language(self) -> Language:
        self._spoken = self._settings.language() or self.at_first()
        return self._spoken

    def at_first(self) -> Language:
        return language_of(self._system())

    def say(self, wanted: Sentence) -> str:
        """Für alles, was nicht über die Seite geht. Liest dafür nicht jedes Mal nach."""
        return catalogues().say(wanted, self._spoken or self.language())

    def remember(self, language: Language) -> None:
        self._spoken = language
        self._settings.keep_language(language)
