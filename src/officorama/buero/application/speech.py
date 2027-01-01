"""Die Sprache der Oberfläche: eine für alles, was dieses Programm sagt (ADR 0024)."""

import asyncio
from collections.abc import Callable
from threading import Lock

from officorama.buero.ports.language import LanguageMemory
from officorama.shared.language import Language, Sentence, catalogues


class Speech:
    def __init__(self, memory: LanguageMemory | None, changed: Callable[[], None]) -> None:
        self._memory = memory
        self._changed = changed
        """Damit der Stand gleich in der neuen Sprache kommt."""
        self._language = memory.language() if memory else Language.GERMAN
        self._keeping = Lock()

    @property
    def language(self) -> Language:
        return self._language

    def say(self, wanted: Sentence) -> str:
        return catalogues().say(wanted, self._language)

    def at_first(self) -> Language:
        return self._memory.at_first() if self._memory else Language.GERMAN

    async def look_again(self) -> None:
        """Die Wahl kam auf einem anderen Weg ins Gedächtnis."""
        if self._memory:
            self._language = await asyncio.to_thread(self._memory.language)
            self._changed()

    async def choose(self, language: Language) -> None:
        """Gilt sofort, auch wenn es sich nicht merken lässt."""
        self._language = language
        self._changed()
        if self._memory:
            await asyncio.to_thread(self._keep, self._memory)

    def _keep(self, memory: LanguageMemory) -> None:
        # Bei zwei schnellen Klicks merkt sich jeder die neueste Wahl, nie eine überholte.
        with self._keeping:
            memory.remember(self._language)
