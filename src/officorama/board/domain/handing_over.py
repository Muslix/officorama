"""Übergaben: was die nächste Sitzung wissen muss, um weiterzumachen (docs/adr/0040-einstieg.md).

Sie stehen im Verlauf der Karte, die neueste gilt. Wer keine Karte hat oder es ausdrücklich sagt,
übergibt für seine Rolle.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.actors import Actor, same_role
from officorama.board.domain.card import Card, Contents
from officorama.board.domain.history import OFFICE, Entry
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rules import card_of, held_by, last_builder_only

NO_CARD = OFFICE
"""Unter dieser Nummer stehen die Übergaben ohne Karte. Karten und Fragen zählen ab 1. Mit ihr meint
auch, wer eine Karte hat, ausdrücklich seine Rolle."""


@dataclass(frozen=True, slots=True)
class Handed:
    """Jemand hat übergeben."""

    by: Actor
    at: datetime


@dataclass(frozen=True, slots=True)
class Held:
    """Eine Karte in Arbeit."""

    number: int
    by: Actor
    handed: datetime | None
    """Wann der, der sie hat, zuletzt an ihr übergab; `None`, wenn noch nie."""


@dataclass(frozen=True, slots=True)
class Left:
    """Was eine Rolle hinterließ und eine neue Sitzung von ihr übernimmt."""

    at: datetime | None
    """Von wann die Übergabe ist, mit der sie weitermacht; `None`, wenn niemand eine schrieb: Dann
    wartet sie auf den Nutzer, die Karten gehen trotzdem mit."""
    by: tuple[Actor, ...]
    """Wessen Karten mitgehen. Wer noch da ist, fehlt hier und behält seine."""
    cards: tuple[int, ...] = ()
    """Welche davon in Arbeit sind."""


def number_for(contents: Contents, number: int | None, actor: Actor) -> int:
    """Woran die Übergabe kommt. Ohne `number` an die eigene Karte, mit `NO_CARD` an die Rolle."""
    if number == NO_CARD:
        return NO_CARD
    if number is not None:
        last_builder_only(card_of(contents, number), actor)
        return number
    mine = held_by(contents, actor.id)
    if len(mine) > 1:
        numbers = ", ".join(str(card.number) for card in mine)
        raise RefusedError(Reason.WHICH_CARD, numbers=numbers)
    return mine[0].number if mine else NO_CARD


def latest_at(number: int, handovers: Iterable[Entry]) -> Entry | None:
    """Die an dieser Karte gilt, egal von wem."""
    return max((each for each in handovers if each.number == number), key=_time, default=None)


def latest_of_role(actor: Actor, handovers: Iterable[Entry]) -> Entry | None:
    """Die ohne Karte, von ihm oder einer früheren Sitzung mit seiner Rolle."""
    mine = (
        each
        for each in handovers
        if each.number == NO_CARD and (each.who.id == actor.id or same_role(each.who, actor))
    )
    return max(mine, key=_time, default=None)


def left_by(
    role: str,
    contents: Contents,
    handovers: Sequence[Entry],
    begun: Mapping[tuple[int, str], datetime],
    here: Collection[str],
) -> Left | None:
    """Alle Karten in Arbeit bei jemandem mit dieser Rolle, der nicht mehr da ist, sonst die letzte
    Übergabe der Rolle ohne Karte. `begun` ist je Karte und Person, wann sie sie zuletzt bekam.
    `here` sind die Kennungen derer, die da sind: An deren Karten macht niemand weiter.

    Bei einer Karte zählt, wer sie hat, nicht wer schrieb: Scheiterte ein Start erst spät, hat sie
    schon der, der nie kam. Geht eine mit, zählt nur, was an den Karten steht, denn das zeigt der
    Einstieg. Die ohne Karte ist überholt, sobald jemand mit dieser Rolle danach eine Karte
    bekam und an ihr übergab: Ist die fertig, begänne die nächste Sitzung sonst mit alter Arbeit.
    Hatte er die Karte schon, als er für die Rolle schrieb, gilt die der Rolle weiter, auch wenn er
    an der Karte danach noch etwas berichtigt."""
    like = Actor("", "", role)
    mine = [each for each in orphaned(held(contents, ()), here) if same_role(each.by, like)]
    if mine:
        written = [entry.at for each in mine if (entry := latest_at(each.number, handovers))]
        holders = {each.by.id: each.by for each in mine}
        numbers = tuple(sorted(each.number for each in mine))
        return Left(max(written, default=None), tuple(holders.values()), numbers)
    entry = latest_of_role(like, handovers)
    if entry is None:
        return None
    since = entry.at

    def is_newer_work(each: Entry) -> bool:
        # Hatte er sie nie, wie der Nutzer oder nach einer alten Sicherung, zählt die Übergabe.
        got = begun.get((each.number, each.who.id), each.at)
        return each.number != NO_CARD and min(got, each.at) > since

    if any(is_newer_work(each) and same_role(each.who, like) for each in handovers):
        return None
    return Left(since, () if entry.who.id in here else (entry.who,))


def handed(handovers: Iterable[Entry]) -> tuple[Handed, ...]:
    """Je Person ihre letzte, egal an welcher Karte."""
    latest: dict[str, Entry] = {}
    for each in sorted(handovers, key=_time):
        latest[each.who.id] = each
    return tuple(Handed(each.who, each.at) for each in latest.values())


def held(contents: Contents, handovers: Sequence[Entry]) -> tuple[Held, ...]:
    written = {(each.number, each.who.id): each.at for each in sorted(handovers, key=_time)}
    return tuple(
        Held(card.number, card.holder, written.get((card.number, card.holder.id)))
        for card in contents.cards.values()
        if card.holder and not card.hidden
    )


def orphaned(cards: Iterable[Held], here: Collection[str]) -> tuple[Held, ...]:
    """Karten in Arbeit bei einer Sitzung, die nicht mehr da ist. `here` wie bei `left_by`. Was der
    Nutzer selbst hat, ist es nie."""
    return tuple(each for each in cards if each.by.role and each.by.id not in here)


def at_same_files(card: Card, contents: Contents) -> tuple[tuple[Card, tuple[str, ...]], ...]:
    """Karten in Arbeit bei anderen, die dieselben Dateien nennen, je mit diesen Dateien.

    Es zählt die Kennung: Wer inzwischen anders heißt, ist trotzdem niemand anderes."""
    me = card.holder.id if card.holder else None
    mine = card.texts.files
    found: list[tuple[Card, tuple[str, ...]]] = []
    for other in contents.cards.values():
        if other.holder is None or other.hidden or other.holder.id == me:
            continue
        if both := shared_files(other.texts.files, mine):
            found.append((other, both))
    return tuple(found)


def shared_files(files: Iterable[str], others: Sequence[str]) -> tuple[str, ...]:
    """Welche von `files` auch bei den anderen stehen, auch als Ordner darüber oder darin."""
    return tuple(
        file for file in files if any(_overlap(_plain(file), _plain(other)) for other in others)
    )


def _plain(file: str) -> str:
    """Windows unterscheidet weder Groß und Klein noch die beiden Schrägstriche."""
    return file.replace("\\", "/").casefold().strip("/ ")


def _overlap(one: str, other: str) -> bool:
    """Auch ein Ordner und eine Datei darin."""
    return one == other or one.startswith(f"{other}/") or other.startswith(f"{one}/")


def _time(entry: Entry) -> datetime:
    return entry.at
