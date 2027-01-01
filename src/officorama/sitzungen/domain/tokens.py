"""Was eine Antwort des Modells verbraucht, gewichtet nach der Preisliste (docs/spec.md, 3.7)."""

import re
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Tokens:
    input: int = 0
    cache_write_5m: int = 0
    cache_write_1h: int = 0
    cache_read: int = 0
    output: int = 0

    @property
    def cache_write(self) -> int:
        return self.cache_write_5m + self.cache_write_1h

    @property
    def prompt(self) -> int:
        return self.input + self.cache_write + self.cache_read

    @property
    def total(self) -> int:
        return self.prompt + self.output

    def __add__(self, other: Tokens) -> Tokens:
        return Tokens(
            self.input + other.input,
            self.cache_write_5m + other.cache_write_5m,
            self.cache_write_1h + other.cache_write_1h,
            self.cache_read + other.cache_read,
            self.output + other.output,
        )


type _Prices = tuple[float, float, float, float, float]

# Dollar je Million Tokens: Eingabe, Cache schreiben für 5 Minuten und für 1 Stunde, Cache lesen,
# Ausgabe. Stand 28.12.2026, https://platform.claude.com/docs/en/about-claude/pricing
_PRICES: dict[str, _Prices] = {
    "claude-fable-5-2": (8, 10, 16, 0.2, 40),
    "claude-fable-5-1": (10, 12.5, 20, 0.25, 50),
    "claude-fable-5": (10, 12.5, 20, 1, 50),
    "claude-opus-5-6": (4, 5, 8, 0.2, 20),
    "claude-opus-5-5": (4, 5, 8, 0.2, 20),
    "claude-opus-5": (5, 6.25, 10, 0.5, 25),
    "claude-sonnet-5-6": (2, 2.5, 4, 0.1, 10),
    "claude-sonnet-5-5": (2, 2.5, 4, 0.1, 10),
    "claude-sonnet-5": (2, 2.5, 4, 0.2, 10),
    "claude-haiku-5-5": (0.1, 0.125, 0.2, 0.01, 0.5),
    "claude-haiku-4-5": (1, 1.25, 2, 0.1, 5),
}
_LONG_PROMPT = 100_000
_WITH_LONG_PROMPT: dict[str, _Prices] = {"claude-haiku-5-5": (0.5, 0.625, 1, 0.05, 2.5)}
"""Über 100.000 Tokens im Prompt kostet hier die ganze Anfrage mehr."""
NAMELESS = "ohne Namen"  # kein Text: Wird erst zum Satz, wo es jemand liest.
"""Steht für ein Modell, zu dem ein Protokoll keinen Namen nennt."""
_STANDARD = _PRICES["claude-opus-5-6"]
_SUFFIX = re.compile(r"(?:-\d{8})?(?:\[\w+\])?$")
"""Datum und Größe des Kontexts gehören nicht zum Namen: `claude-haiku-4-5-20251001`."""


def price_list() -> str:
    """Ändert sich, sobald sich eine Zahl der Preisliste ändert: Wer gewichtete Summen ablegt, merkt
    daran, dass sie veraltet sind."""
    return repr((_PRICES, _WITH_LONG_PROMPT, _LONG_PROMPT))


def is_known(model: str) -> bool:
    return _name(model) in _PRICES


def weighted(model: str, tokens: Tokens) -> float:
    """Eine Zahl zum Vergleichen: 1 ist ein Token Eingabe von Opus 5.6.

    Ein unbekanntes Modell zählt wie Opus 5.6.
    """
    name = _name(model)
    prices = _PRICES.get(name, _STANDARD)
    if tokens.prompt > _LONG_PROMPT:
        prices = _WITH_LONG_PROMPT.get(name, prices)
    amounts = (
        tokens.input,
        tokens.cache_write_5m,
        tokens.cache_write_1h,
        tokens.cache_read,
        tokens.output,
    )
    costs = sum(price * amount for price, amount in zip(prices, amounts, strict=True))
    return costs / _STANDARD[0]


def _name(model: str) -> str:
    return _SUFFIX.sub("", model)
