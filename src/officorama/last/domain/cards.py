"""Wie viel eigenen Speicher die Grafikkarten zusammen haben, und wie ihre Einheiten heißen.

Windows nennt dieselbe Karte manchmal zweimal, auch unter zwei Kennungen (am 30.12.2026 am PC
gemessen). Nur eine davon führen dann auch die Leistungsindikatoren.
"""

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass

OWN_MEMORY_FROM = 256 * 1024 * 1024
"""Darunter ist es nur das Stück, das sich eine Grafik im Prozessor vom Arbeitsspeicher nimmt, bei
Intel meist 128 MB. Stünde es als Kartenspeicher da, sähe es ständig voll aus."""
_LUID = re.compile(r"luid_0x([0-9a-f]+)_0x([0-9a-f]+)", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class Card:
    luid: int
    """Kennung, die Windows bei jedem Start neu vergibt."""
    name: str
    memory: int
    """Eigener Speicher in Bytes."""


def luid_of(instance: str) -> int | None:
    """`luid_0x00000000_0x00019240_phys_0`, so heißt eine Karte in den Leistungsindikatoren."""
    found = _LUID.search(instance)
    return int(found[1], 16) << 32 | int(found[2], 16) if found else None


def engine_of(instance: str) -> str:
    """`pid_24220_luid_…_phys_0_eng_5_engtype_3D` → alles ab `luid_`: diese Einheit dieser Karte.

    Nur nach der Art benannt, zählte ein Notebook mit zwei Karten deren 3D zusammen. Der
    Task-Manager zeigt jede für sich.
    """
    return instance[max(0, instance.find("luid_")) :]


def borrowing(cards: Iterable[Card]) -> frozenset[int]:
    """Kennungen der Karten ohne eigenen Speicher. Was darauf belegt ist, zählt so wenig wie ihre
    Größe, sonst wäre mehr belegt als da."""
    return frozenset(card.luid for card in cards if card.memory < OWN_MEMORY_FROM)


def total_memory(cards: Iterable[Card], counted: Collection[int]) -> int:
    """Zählt jede Karte einmal. `counted` sind die Kennungen aus den Leistungsindikatoren.

    Weggelassen wird nur, wer dort fehlt und genauso aussieht wie eine Karte, die dort steht.
    Eine andere Karte ohne Indikator zählt weiter, und ganz ohne Indikatoren zählt jede Kennung.
    Eine Karte, die nur den Arbeitsspeicher mitbenutzt, hat keinen eigenen.
    """
    cards = tuple(cards)
    without = borrowing(cards)
    known = {card.luid: card for card in cards if card.luid not in without}
    confirmed = {(card.name, card.memory) for card in known.values() if card.luid in counted}
    return sum(
        card.memory
        for card in known.values()
        if card.luid in counted or (card.name, card.memory) not in confirmed
    )
