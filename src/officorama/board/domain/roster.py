"""Die Rollen eines Büros, wie sie in seiner Datenbank stehen (docs/adr/0074-rollen-am-board.md)."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace

from officorama.board.domain.actors import Actor, Meant, for_someone
from officorama.board.domain.card import Card, Contents, Question
from officorama.board.domain.insight import Insight
from officorama.board.domain.observations import Observation, for_renamed


@dataclass(frozen=True, slots=True)
class BoardRole:
    name: str
    does: str = ""
    """Ein Satz, was sie macht; leer, wenn es nirgends stand."""
    earlier: tuple[str, ...] = ()
    """So hieß sie früher. Wer sie noch unter einem dieser Namen hat, hat sie weiter."""


type Roster = tuple[BoardRole, ...]
"""In der Reihenfolge, in der sie zur Auswahl stehen. Leer, solange das Büro noch keine übernommen
hat: Danach geht nie mehr eine, sie lassen sich nur ausblenden."""


def called(roster: Iterable[BoardRole], name: str) -> str:
    """Wie die Rolle heute heißt. Ein Name von heute geht vor, und ein fremder bleibt."""
    key, roles = name.casefold(), tuple(roster)
    now = (each.name for each in roles if each.name.casefold() == key)
    earlier = (each.name for each in roles if key in map(str.casefold, each.earlier))
    return next(now, None) or next(earlier, name)


def all_called(roster: Roster, names: Iterable[str]) -> tuple[str, ...]:
    """Wie diese Rollen heute heißen, jede nur einmal."""
    return tuple(dict.fromkeys(called(roster, name.strip()) for name in names))


def does_of(roster: Iterable[BoardRole], role: str | None) -> str:
    """Was sie macht; leer, wenn es niemand weiß."""
    key = (role or "").casefold()
    return next((each.does for each in roster if each.name.casefold() == key), "")


def renames(roster: Iterable[BoardRole]) -> Mapping[str, str]:
    """Je früherem Namen der von heute."""
    roles = tuple(roster)
    return {
        old: now for each in roles for old in each.earlier if (now := called(roles, old)) != old
    }


def with_missing(now: Roster, saved: Roster) -> Roster:
    """`now` mit den Rollen aus einer Sicherung, die es heute unter keinem Namen mehr gibt."""
    known = {name.casefold() for each in now for name in (each.name, *each.earlier)}
    return (*now, *(each for each in saved if called(now, each.name).casefold() not in known))


def changes_between(before: Roster, after: Roster) -> Sequence[tuple[BoardRole | None, BoardRole]]:
    """Was sich je Rolle geändert hat; `None`: Sie kam dazu."""
    old = {each.name.casefold(): each for each in before}
    pairs = [(_same(each, old), each) for each in after]
    return [
        (was, each)
        for was, each in pairs
        if was is None or (was.name, was.does) != (each.name, each.does)
    ]


def _same(role: BoardRole, old: Mapping[str, BoardRole]) -> BoardRole | None:
    names = (role.name, *reversed(role.earlier))
    return next((old[name.casefold()] for name in names if name.casefold() in old), None)


def renamed_in(contents: Contents, now: Callable[[str], str]) -> Contents:
    """Alles am Board, was eine Rolle nennt, mit ihrem Namen von heute. Was keine umbenannte nennt,
    bleibt dasselbe Objekt. Heißt sie jetzt wie der Prüfer, verteilt die Leitung ihre Karten."""

    def actor(each: Actor) -> Actor:
        return replace(each, role=now(each.role)) if each.role else each

    def card(each: Card) -> Card:
        meant = each.meant_for
        return replace(
            each,
            meant_for=for_someone(
                Meant(now(meant.name)) if meant and meant.person is None else meant
            ),
            holder=each.holder and actor(each.holder),
            builders=tuple(map(actor, each.builders)),
        )

    def question(each: Question) -> Question:
        return replace(
            each,
            asked_by=actor(each.asked_by),
            meant_for=now(each.meant_for) if each.meant_for else "",
        )

    def insight(each: Insight) -> Insight:
        return replace(each, by=actor(each.by), roles=tuple(map(now, each.roles)))

    return Contents(
        {at: _kept(each, card(each)) for at, each in contents.cards.items()},
        {at: _kept(each, question(each)) for at, each in contents.questions.items()},
        {at: _kept(each, insight(each)) for at, each in contents.insights.items()},
    )


def renamed_observation(observation: Observation, names: Mapping[str, str]) -> Observation:
    new = observation
    for old, name in names.items():
        new = for_renamed(new, old, name)
    return _kept(observation, new)


def _kept[T](old: T, new: T) -> T:
    return old if new == old else new
