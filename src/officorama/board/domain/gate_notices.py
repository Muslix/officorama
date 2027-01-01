"""Wem das Büro sagen muss, dass seine Karte nicht mehr oder wieder freigegeben ist
(docs/adr/0087-nur-diese-antwort.md)."""

from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass

from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Column, Contents
from officorama.board.domain.gates import Gate, gate_of, refused_at
from officorama.board.domain.history import Entry, What
from officorama.board.domain.rules import waits_for


@dataclass(frozen=True, slots=True)
class Refusal:
    """Eine Frage, deren Antwort die Karte nicht freigibt."""

    question: int
    asks: str
    answer: str
    chosen: bool
    only: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class Notice:
    """Was jemand über die Karte wissen muss, an der er gerade arbeitet."""

    number: int
    title: str
    to: Actor
    refusal: Refusal | None
    """`None`: Er weiß, dass sie nicht freigegeben war, und jetzt ist sie es wieder."""


TELLS = (What.TAKEN, What.REVOKED, What.GRANTED)
"""Aus diesen Einträgen folgt, was jemand schon weiß."""


def notices_in(contents: Contents, entries: Iterable[Entry]) -> Iterator[Notice]:
    """`entries` sind die aus `TELLS`. Wer eine Karte nahm, durfte es: Erfahren muss er nur, was
    seitdem anders ist. Wegnehmen tut sie ihm niemand.

    Angehalten hat er die ganze Karte, nicht eine Frage. Darum heißt es erst dann „wieder
    freigegeben“, wenn sie auf nichts mehr wartet, und auch dann, wenn die Bedingung wegfiel.
    """
    known = _known(entries)
    for card in contents.cards.values():
        if card.hidden or card.column is not Column.RUNNING:
            continue
        if card.holder is None or card.holder.is_user:
            continue
        against = known.get((card.number, card.holder.id), ())
        if against and not waits_for(card, contents):
            yield Notice(card.number, card.texts.title, card.holder, None)
        for refusal in _refusals(card, contents):
            if refusal.question not in against:
                yield Notice(card.number, card.texts.title, card.holder, refusal)


def _refusals(card: Card, contents: Contents) -> Iterator[Refusal]:
    for only in card.texts.only_if:
        if only.number in refused_at(card, contents):
            question = contents.questions[only.number]
            chosen = gate_of(only, contents) is Gate.REFUSED
            yield Refusal(only.number, question.text, question.answer or "", chosen, only.answers)


def _known(entries: Iterable[Entry]) -> Mapping[tuple[int, str], Collection[int]]:
    """Je Karte und Person die Fragen, von denen er weiß, dass sie dagegen sprechen."""
    known: dict[tuple[int, str], set[int]] = {}
    # Aus einer Sicherung kommen alte Einträge hinter den neuen zurück.
    for entry in sorted(entries, key=lambda entry: entry.at):
        if entry.what is What.TAKEN:
            known = {key: said for key, said in known.items() if key[0] != entry.number}
        elif entry.what is What.GRANTED:
            known.pop((entry.number, entry.who.id), None)
        else:
            known.setdefault((entry.number, entry.who.id), set()).add(int(entry.text))
    return known
