"""Was eine Sitzung einem Werkzeug mitgibt. Falsches wird abgelehnt und nie still übergangen."""

from collections.abc import Callable, Collection, Mapping
from datetime import datetime
from enum import StrEnum
from typing import cast

from officorama.board.domain.card import OnlyIf
from officorama.shared.language import Sentence, sentence


class UnfitError(Exception):
    def __init__(self, why: Sentence) -> None:
        super().__init__(why.key)
        self.why = why


class Given:
    def __init__(self, values: Mapping[str, object], known: Collection[str]) -> None:
        for name in values:
            if name not in known:
                raise UnfitError(sentence("desk.field_unknown", name=name))
        self._values = {name: value for name, value in values.items() if value is not None}

    def has(self, *names: str) -> bool:
        return any(name in self._values for name in names)

    def number(self, name: str) -> int:
        return self._read(name, _number)

    def number_or_none(self, name: str) -> int | None:
        return self.number(name) if self.has(name) else None

    def numbers(self, name: str) -> tuple[int, ...]:
        return self._read(name, _each(_number)) if self.has(name) else ()

    def needs(self, name: str) -> tuple[tuple[int, ...], tuple[OnlyIf, ...]]:
        """Nummern, und als „12: Ja“ Fragen, die nur mit dieser Antwort freigeben. Zwei Antworten
        sind zwei Einträge."""
        found = self._read(name, _each(_need)) if self.has(name) else ()
        only = tuple(OnlyIf(number, (answer,)) for number, answer in found if answer)
        return tuple(number for number, _ in found), only

    def amount(self, name: str) -> float:
        return self._read(name, _amount)

    def pairs(self, name: str) -> tuple[tuple[str, float], ...]:
        """Eine Liste aus `{"fall": …, "wert": …}`."""
        return self._read(name, _each(_pair)) if self.has(name) else ()

    def items(self, name: str, known: Collection[str]) -> tuple[Given, ...]:
        """Eine Liste aus Einträgen mit eigenen Angaben."""
        return tuple(Given(each, known) for each in self._read(name, _each(_mapping)))

    def moment_or_none(self, name: str) -> datetime | None:
        """Ohne Zeitzone gilt die dieses PCs."""
        if not self.has(name):
            return None
        return self._read(name, lambda value: datetime.fromisoformat(_text(value)).astimezone())

    def text(self, name: str, otherwise: str | None = None) -> str:
        """Ohne `otherwise` muss sie da sein."""
        if otherwise is not None and not self.has(name):
            return otherwise
        return self._read(name, _text)

    def texts(self, name: str) -> tuple[str, ...]:
        return self._read(name, _each(_text)) if self.has(name) else ()

    def flag(self, name: str, otherwise: bool | None = None) -> bool:
        if otherwise is not None and not self.has(name):
            return otherwise
        return self._read(name, _flag)

    def one_of[T: StrEnum](self, kind: type[T], name: str) -> T | None:
        return self._read(name, lambda value: kind(_text(value))) if self.has(name) else None

    def _read[T](self, name: str, read: Callable[[object], T]) -> T:
        if name not in self._values:
            raise UnfitError(sentence("desk.field_missing", name=name))
        try:
            return read(self._values[name])
        except ValueError:
            raise UnfitError(sentence("desk.field_wrong", name=name)) from None


def _each[T](read: Callable[[object], T]) -> Callable[[object], tuple[T, ...]]:
    def all_of(value: object) -> tuple[T, ...]:
        if not isinstance(value, list):
            raise ValueError
        return tuple(map(read, cast("list[object]", value)))

    return all_of


def _number(value: object) -> int:
    """Auch „12“ als Text: So schreiben es Modelle manchmal."""
    if isinstance(value, str) and value.isdecimal():
        return int(value)
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError


def _need(value: object) -> tuple[int, str]:
    if not isinstance(value, str) or ":" not in value:
        return _number(value), ""
    number, _, answer = value.partition(":")
    if not answer.strip():
        raise ValueError
    return _number(number.strip()), answer.strip()


def _amount(value: object) -> float:
    """Auch „4,5“ als Text."""
    if isinstance(value, str):
        return float(value.replace(",", "."))
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    raise ValueError


def _mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, dict):
        raise ValueError
    return cast("Mapping[str, object]", value)


def _pair(value: object) -> tuple[str, float]:
    pair = _mapping(value)
    if set(pair) != {"fall", "wert"}:
        raise ValueError
    return _text(pair["fall"]), _amount(pair["wert"])


def _text(value: object) -> str:
    if isinstance(value, str):
        return value
    raise ValueError


def _flag(value: object) -> bool:
    if isinstance(value, bool):
        return value
    raise ValueError
