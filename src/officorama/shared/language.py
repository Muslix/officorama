"""Texte in zwei Sprachen (ADR 0024).

Wer etwas zu sagen hat, nennt einen Satz mit seinen Werten. In welcher Sprache er dasteht,
entscheidet sich erst dort, wo er das Programm verlässt.
"""

import json
import logging
import re
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cache, reduce
from pathlib import Path

logger = logging.getLogger(__name__)

TEXTS = Path(__file__).parent / "texts"
UNKNOWN = "–"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")


type Value = str | int | Sentence
type Catalogue = Mapping[str, str | Mapping[str, str]]
"""Je Schlüssel ein Text oder, mit Mehrzahl, einer für `one` und einer für `other`."""


class Language(StrEnum):
    GERMAN = "de"
    ENGLISH = "en"


_THOUSANDS = {Language.GERMAN: ".", Language.ENGLISH: ","}


@dataclass(frozen=True, slots=True)
class Sentence:
    """Ein Schlüssel im Katalog mit dem, was in seine Platzhalter kommt."""

    key: str
    values: tuple[tuple[str, Value], ...] = ()


def sentence(key: str, **values: Value) -> Sentence:
    """`count` entscheidet über Einzahl und Mehrzahl."""
    return Sentence(key, tuple(values.items()))


type Say = Callable[[Sentence], str]
"""Macht aus einem Satz des Katalogs Text in der Sprache der Oberfläche."""


def in_words(text: str | Sentence, say: Say) -> str:
    return text if isinstance(text, str) else say(text)


def together(parts: Iterable[str | Sentence], key: str = "source.both") -> str | Sentence | None:
    """Mehreres hintereinander; `None`, wenn es nichts ist. `key` sagt, was dazwischen steht."""
    each = iter(parts)
    first = next(each, None)
    if first is None:
        return None
    return reduce(lambda before, part: sentence(key, one=before, other=part), each, first)


class SpokenError(Exception):
    """Ein Fehler, dessen Satzteil in der Oberfläche steht. Als Text ist er Deutsch, für das
    Protokoll des Programms."""

    def __init__(self, why: str | Sentence) -> None:
        super().__init__(why)
        self.why = why

    def __str__(self) -> str:
        return in_words(self.why, lambda wanted: catalogues().say(wanted, Language.GERMAN))


def language_of(tag: str) -> Language:
    """Zu einer Kennung wie `de_AT` oder `en-GB`. Was nicht Deutsch ist, liest Englisch."""
    german = re.split(r"[-_]", tag.lower())[0] == Language.GERMAN
    return Language.GERMAN if german else Language.ENGLISH


class Catalogues:
    def __init__(self, catalogues: Mapping[Language, Catalogue]) -> None:
        self._catalogues = catalogues

    def say(self, wanted: Sentence, language: Language) -> str:
        """Fehlt die Übersetzung oder passt sie nicht zu den Werten, steht der deutsche Text da."""
        values = {name: self._written(value, language) for name, value in wanted.values}
        for spoken in dict.fromkeys((language, Language.GERMAN)):
            template = self._template(wanted, spoken)
            if template is None:
                continue
            missing = set(_PLACEHOLDER.findall(template)) - values.keys()
            if not missing or spoken is Language.GERMAN:
                return _PLACEHOLDER.sub(lambda found: values.get(found[1], UNKNOWN), template)
        logger.error("Im Katalog fehlt %s", wanted.key)
        return ""

    def _template(self, wanted: Sentence, language: Language) -> str | None:
        entry = self._catalogues[language].get(wanted.key)
        if entry is None or isinstance(entry, str):
            return entry
        return entry.get("one" if dict(wanted.values).get("count") == 1 else "other")

    def _written(self, value: Value, language: Language) -> str:
        if isinstance(value, Sentence):
            return self.say(value, language)
        return value if isinstance(value, str) else f"{value:,}".replace(",", _THOUSANDS[language])


def speaking(language: Language) -> Say:
    """Für alles, was nicht der Oberfläche folgt: In einem Büro gilt die Sprache des Büros."""
    return lambda wanted: catalogues().say(wanted, language)


@cache
def catalogues() -> Catalogues:
    """Die Texte des Servers. Die der Seite liegen bei ihr."""
    return Catalogues(
        {
            language: json.loads((TEXTS / f"{language}.json").read_text(encoding="utf-8"))
            for language in Language
        }
    )
