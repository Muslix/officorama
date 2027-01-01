"""Anzahlen, als Ziffer oder ausgeschrieben, so wie `markdown.folded` sie liefert."""

_WORDS = ("eins", "zwei", "drei", "vier", "fuenf", "sechs", "sieben", "acht", "neun", "zehn")
_ENGLISH = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")

DIGITS = r"(?<![\d.])\d{1,3}(?!\d|\.\d)"
"""„28.12.2026“ ist keine Nummer 28."""
NUMBER = rf"({DIGITS}|\b(?:{'|'.join((*_WORDS, *_ENGLISH))})\b)"


def count(number: str) -> int:
    """`number` ist, was `NUMBER` gefunden hat."""
    for language in (_WORDS, _ENGLISH):
        if number in language:
            return language.index(number) + 1
    return int(number)
