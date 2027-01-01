"""Was eine Einstellung ist: Art, Grenzen, Voreinstellung und ein Satz dazu (ADR 0046).

Angemeldet wird jede in `known_settings.py`. Prüfung, Speichern und Anzeige entstehen daraus.
"""

from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass
from enum import StrEnum
from typing import cast

from officorama.buero.domain.readings import Office, Offices
from officorama.shared.language import Sentence, SpokenError, sentence
from officorama.shared.office import office_id

type Plain = str | bool | int | tuple[str, ...]
"""So steht ein Wert in der Datei und in der Schnittstelle, die Liste dort als Liste."""


class UnfitValueError(SpokenError):
    """Dieser Wert geht nicht. Der Satz steht so in der Oberfläche."""


class UnknownSettingError(Exception):
    """So heißt keine Einstellung, oder hier gibt es sie nicht."""


class Area(StrEnum):
    GENERAL = "allgemein"
    OFFICE = "buero"
    DATA = "daten"
    ABOUT = "ueber"


@dataclass(frozen=True, slots=True)
class Switch:
    def check(self, value: object) -> Plain:
        if not isinstance(value, bool):
            raise UnfitValueError(sentence("setting.unfit"))
        return value


@dataclass(frozen=True, slots=True)
class Option:
    value: str
    name: str | Sentence


@dataclass(frozen=True, slots=True)
class Choice:
    options: tuple[Option, ...]
    also: Callable[[str], bool] = lambda _: False
    """Was außer den Möglichkeiten noch geht."""

    def check(self, value: object) -> Plain:
        if isinstance(value, str) and (
            any(value == option.value for option in self.options) or self.also(value)
        ):
            return value
        raise UnfitValueError(sentence("setting.no_option"))


@dataclass(frozen=True, slots=True)
class Number:
    least: int
    most: int
    unit: Sentence

    def check(self, value: object) -> Plain:
        # `True` ist in Python auch eine Zahl.
        if (
            not isinstance(value, int)
            or isinstance(value, bool)
            or not self.least <= value <= self.most
        ):
            raise UnfitValueError(
                sentence("setting.out_of_bounds", least=self.least, most=self.most)
            )
        return value


@dataclass(frozen=True, slots=True)
class Line:
    longest: int

    def check(self, value: object) -> Plain:
        if not isinstance(value, str):
            raise UnfitValueError(sentence("setting.unfit"))
        text = value.strip()
        if len(text) > self.longest or not text.isprintable():
            raise UnfitValueError(sentence("setting.too_long", longest=self.longest))
        return text


@dataclass(frozen=True, slots=True)
class Lines:
    most: int
    longest: int
    understood: Callable[[tuple[str, ...]], tuple[str, ...]] = lambda rows: rows
    """Macht aus den Zeilen, wie sie gelten. Wirft `SpokenError`, wenn eine nicht geht."""

    def check(self, value: object) -> Plain:
        if not isinstance(value, (list, tuple)):
            raise UnfitValueError(sentence("setting.unfit"))
        line = Line(self.longest)
        rows = tuple(str(line.check(each)) for each in cast("Iterable[object]", value))
        kept = tuple(dict.fromkeys(row for row in rows if row))
        if len(kept) > self.most:
            raise UnfitValueError(sentence("setting.too_many", most=self.most))
        try:
            return self.understood(kept)
        except SpokenError as error:
            raise UnfitValueError(error.why) from error


@dataclass(frozen=True, slots=True)
class Folder:
    """Ob es ihn gibt, weiß erst der PC."""

    def check(self, value: object) -> Plain:
        # „Als Pfad kopieren“ im Explorer setzt Anführungszeichen darum.
        text = value.strip().strip('"').strip() if isinstance(value, str) else ""
        if not text:
            raise UnfitValueError(sentence("setting.unfit"))
        return text


@dataclass(frozen=True, slots=True)
class Elsewhere:
    """Zu groß für eine Zeile: Dafür gibt es eine eigene Ansicht."""

    view: str
    adds: Sentence | None = None
    """Was sich dort gleich anlegen lässt: Dafür steht neben „Öffnen“ ein zweiter Knopf."""

    def check(self, value: object) -> Plain:
        raise UnfitValueError(sentence("setting.unfit"))


type Kind = Switch | Choice | Number | Line | Lines | Folder | Elsewhere


@dataclass(frozen=True, slots=True)
class Setting:
    key: str
    """So heißt sie in `einstellungen.json` und in der Schnittstelle."""
    area: Area
    kind: Kind
    name: Sentence
    explains: Sentence
    """Ein Satz, was sie bewirkt."""
    default: Plain | None = None
    """Gilt, solange der Nutzer nichts wählt. `None`: Das entscheidet sich erst am PC."""

    def fits(self, raw: object) -> Plain | None:
        """Was in der Datei steht; `None`, wenn es fehlt oder nicht zu verstehen ist."""
        try:
            return self.kind.check(raw)
        except UnfitValueError:
            return None


@dataclass(frozen=True, slots=True)
class OfficeSetting:
    """Eine Einstellung je Büro. Sie steht bei ihm, nicht unter ihrem eigenen Namen in der Datei."""

    setting: Setting
    read: Callable[[Office], Plain | None]
    write: Callable[[Office, Plain], Office]
    default: Callable[[Office], Plain | None]
    """`None`: Es gibt keine, zu der es zurückginge."""
    note: Callable[[Office], Sentence | None] = lambda _: None
    """Was der Nutzer dazu gerade wissen muss."""

    @property
    def key(self) -> str:
        return self.setting.key


@dataclass(frozen=True, slots=True)
class Held:
    """Eine Einstellung mit dem, was gerade gilt."""

    setting: Setting
    value: Plain | None
    default: Plain | None
    note: str | Sentence | None = None

    @property
    def differs(self) -> bool:
        """Der Nutzer will etwas anderes als voreingestellt und kann zurück."""
        return self.resettable and self.value != self.default

    @property
    def resettable(self) -> bool:
        return self.default is not None or isinstance(self.setting.kind, Folder)


@dataclass(frozen=True, slots=True)
class LeftOut:
    """Was aus einer eingelesenen Datei nicht gilt."""

    what: str | Sentence
    why: str | Sentence


@dataclass(frozen=True, slots=True)
class Brought:
    """Was eine eingelesene Datei über ein Büro sagt."""

    folder: str
    name: str
    onto: Callable[[Office, bool], tuple[Office, tuple[LeftOut, ...]]]
    """Das Büro damit. `True`, wenn es eben erst eröffnet wurde: Nur dann bekommt es auch Rollen."""


def taken_over(
    offices: Offices, brought: Iterable[Brought], fresh: Container[str] = ()
) -> tuple[Offices, tuple[LeftOut, ...]]:
    """Für Büros, die es hier gibt; andere kommen nicht dazu. In `fresh` stehen die neuen."""
    news: dict[str, Brought] = {}
    for each in brought:
        news.setdefault(office_id(each.folder), each)
    changed: list[Office] = []
    left: list[LeftOut] = []
    for office in offices:
        identifier = office_id(office.folder)
        if identifier in news:
            now, refused = news[identifier].onto(office, identifier in fresh)
            changed.append(now)
            left += refused
        else:
            changed.append(office)
    return tuple(changed), tuple(left)
