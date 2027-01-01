"""Welche Karte als nächste zu jemandem hinausgeht (docs/adr/0050-aufgaben-zustellen.md). Ohne Uhr
und Datenbank: Alles steht an den Karten und in ihrem Verlauf, darum gilt es auch nach einem
Neustart."""

from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Priority
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import Entry, What
from officorama.board.domain.rules import waits_for
from officorama.shared.roles import is_examiner

MOVES = (
    What.PLANNED,
    What.SHELVED,
    What.TAKEN,
    What.GIVEN_BACK,
    What.SUBMITTED,
    What.APPROVED,
    What.REOPENED,
    What.BOUNCED,
    What.CHECK_AGAIN,
    What.ARRIVED,
)
"""Sie liegt danach in einer anderen Spalte, oder sie kam beim Umstellen neu herein."""
MATTERS = (
    *MOVES,
    What.ASSIGNED,
    What.DELIVERED,
    What.LEFT,
    What.WITHDRAWN,
    What.TO_LEAD,
    What.SPARED,
    What.HELD_BACK,
    What.LET_GO,
)
"""Aus diesen Einträgen folgt, was unterwegs ist und was zu oft liegen blieb."""
TOO_OFT = 2
"""So oft darf eine Karte liegen bleiben oder zurückkommen, dann geht sie an die Leitung."""
_URGENCY = {priority: rank for rank, priority in enumerate(Priority)}
_VERDICTS = (What.APPROVED, What.REOPENED)
_TO_SOMEONE_ELSE = (What.SUBMITTED, What.REOPENED, What.BOUNCED, What.CHECK_AGAIN)
_ABOUT_ONE = (What.DELIVERED, What.LEFT, What.WITHDRAWN, What.SPARED)
"""`who` ist hier, wer die Karte bekam."""


@dataclass(frozen=True, slots=True)
class Ready:
    """Eine Karte, die jetzt jemand bekommen könnte."""

    number: int
    title: str
    checking: bool
    """Sie wartet auf ein Urteil. Sonst ist sie zu bauen."""
    meant_for: Meant | None
    builders: frozenset[str]
    """Kennungen aller, die an ihr gebaut haben. Sie prüfen sie nicht."""
    with_lead: bool = False
    """Sie ist bei der Leitung."""
    troubled: bool = False
    """Sie blieb zu oft liegen oder kam zu oft zurück."""
    tester_built: bool = False
    """Ein Tester hat daran gebaut."""
    bounced: str = ""
    """Ihr Branch ließ sich nicht zusammenführen: woran es liegt und was zu tun ist. Leer, sobald
    sie jemand nimmt oder neu verteilt."""
    handed_in: HandedIn | None = None
    """Welchen Stand es zu prüfen gibt."""
    files: tuple[str, ...] = ()
    """Was sie ändern wird, so wie es jemand schrieb. Leer: unbekannt."""
    held_back: datetime | None = None
    """Seit wann sie nur deshalb nicht hinausgeht, weil jemand dieselben Dateien ändert."""
    waived: bool = False
    """Deswegen kam sie zur Leitung. Was die danach entscheidet, gilt: Sie wartet darauf nicht
    noch einmal."""


@dataclass(frozen=True, slots=True)
class Out:
    """Zugestellt, und noch hat niemand etwas mit ihr getan."""

    number: int
    to: Actor
    since: datetime
    checking: bool = False
    tester_built: bool = False


@dataclass(frozen=True, slots=True)
class Overtaken:
    """Zum Prüfen zugestellt, aber jemand anderes hat geurteilt. `out.to` weiß es noch nicht."""

    out: Out
    by: Actor
    at: datetime
    """Wann das Urteil fiel."""


@dataclass(frozen=True, slots=True)
class Stake:
    """Eine Karte, an deren Dateien gerade gearbeitet wird oder deren Branch noch nicht im
    Hauptbranch ist."""

    number: int
    files: tuple[str, ...] = ()
    worker: str | None = None
    """Kennung dessen, der sie hat, zuletzt hatte oder gleich bekommt."""
    branch: str = ""
    """Auf dem ihr abgegebener Stand liegt."""
    at_work: bool = False
    """In Arbeit, beim Prüfen oder gerade zugestellt: Dann zählt auch, was an ihr steht."""
    running: bool = False
    """In Arbeit: Ihr Branch ist der, auf dem gerade `worker` ist."""
    behind: frozenset[int] = frozenset()
    """Worauf sie wartet, auch über andere hinweg."""


@dataclass(frozen=True, slots=True)
class Dispatch:
    ready: tuple[Ready, ...] = ()
    """Die nächste zuerst."""
    out: tuple[Out, ...] = ()
    overtaken: tuple[Overtaken, ...] = ()
    stakes: tuple[Stake, ...] = ()


NOTHING = Dispatch()


def dispatch_of(contents: Contents, entries: Iterable[Entry]) -> Dispatch:
    """`entries` sind die aus `MATTERS`, in beliebiger Reihenfolge."""
    trails = defaultdict[int, _Trail](_Trail)
    for entry in sorted(entries, key=lambda entry: entry.at):
        trails[entry.number].follow(entry)
    ready: list[tuple[tuple[int, bool, int], Ready]] = []
    out: list[Out] = []
    overtaken = [each for number in contents.cards for each in trails[number].overtaken.values()]
    for card in contents.cards.values():
        trail = trails[card.number]
        if card.hidden or card.column not in (Column.NEXT, Column.CHECKING):
            continue
        if trail.out and _still_theirs(card, trail.out.who):
            checking = card.column is Column.CHECKING
            who, since = trail.out.who, trail.out.at
            out.append(Out(card.number, who, since, checking, _tester_built(card)))
        elif card.column is Column.CHECKING or (card.meant_for and not waits_for(card, contents)):
            urgent = (_URGENCY[card.priority], card.column is Column.NEXT, card.place)
            ready.append((urgent, _ready(card, trail)))
    return Dispatch(
        tuple(each for _, each in sorted(ready, key=lambda row: row[0])),
        tuple(sorted(out, key=lambda each: each.since)),
        tuple(overtaken),
        tuple(_stakes(contents, {each.number: each.to.id for each in out})),
    )


def _stakes(contents: Contents, out: Mapping[int, str]) -> Iterator[Stake]:
    """`out`: Karten, die gerade unterwegs sind, und zu wem."""
    for card in contents.cards.values():
        handed = card.handed_in
        branch = handed.tip.branch if handed and handed.tip and not handed.reached.is_final else ""
        at_work = card.column in (Column.RUNNING, Column.CHECKING) or card.number in out
        if card.hidden or not (at_work or branch):
            continue
        builder = card.builders[-1].id if card.builders else None
        # Wer sie nur prüft, ändert ihre Dateien nicht.
        given = out.get(card.number) if card.column is Column.NEXT else None
        yield Stake(
            card.number,
            card.texts.files if at_work else (),
            card.holder.id if card.holder else given or builder,
            branch,
            at_work=at_work,
            running=card.column is Column.RUNNING,
            behind=_behind(card, contents) if card.column is Column.NEXT else frozenset(),
        )


def _behind(card: Card, contents: Contents) -> frozenset[int]:
    found: set[int] = set()
    left = [card]
    while left:
        for number in waits_for(left.pop(), contents):
            if number not in found:
                found.add(number)
                left += [contents.cards[number]] if number in contents.cards else []
    return frozenset(found)


def to_build(card: Card) -> Ready:
    """Wie eine, die gerade zu bekommen ist, auch wenn sie schon jemand nahm."""
    return replace(_ready(card, _Trail()), checking=False)


def fits(card: Ready, actor: Actor, crew: Collection[Actor], spared: Collection[str] = ()) -> bool:
    """Ob `actor` sie zugestellt bekommen kann. Der Prüfer bekommt nie eine: Er misst nur zum
    Rückblick und soll vorher an nichts mitgearbeitet haben (ADR 0064)."""
    if is_examiner(actor.role):
        return False
    if not card.checking:
        return card.meant_for is not None and _can_build(card, card.meant_for, actor, crew)
    able = checkers(card.builders, crew, spared, with_lead=card.with_lead)
    return any(each.id == actor.id for each in able)


def _can_build(card: Ready, meant_for: Meant, actor: Actor, crew: Collection[Actor]) -> bool:
    """Kommt sie vom Zusammenführen zurück, geht vor, wer sie gebaut hat: Er kennt den Branch. Ist
    er nicht mehr da, kann es jeder mit seiner Rolle."""
    if not meant_for.means(actor):
        return False
    if not card.bounced or meant_for.leads or actor.id in card.builders:
        return True
    return not any(each.id in card.builders and meant_for.means(each) for each in crew)


def checkers(
    builders: Collection[str],
    crew: Collection[Actor],
    spared: Collection[str] = (),
    *,
    with_lead: bool = False,
) -> tuple[Actor, ...]:
    """Wer eine Karte prüfen kann, an der `builders` gebaut haben. `crew` sind alle, die gerade im
    Büro sind: Der Tester geht vor, ohne ihn ist es jemand anderes, die Leitung nur, wenn es sonst
    niemand kann. `spared` sind Rollen, die der Nutzer davon ausnimmt; für den Tester und für das,
    was schon bei der Leitung ist (`with_lead`), gilt das nicht."""
    able = [each for each in crew if each.id not in builders and not is_examiner(each.role)]
    if with_lead:
        return tuple(each for each in able if each.leads)
    if testers := [each for each in able if each.tests]:
        return tuple(testers)
    without = {role.casefold() for role in spared}
    able = [each for each in able if (each.role or "").casefold() not in without]
    return tuple([each for each in able if not each.leads] or able)


class _Trail:
    """Was mit einer Karte seit ihrem letzten Schritt geschah."""

    def __init__(self) -> None:
        self.out: Entry | None = None
        self.left = 0
        self.returned = 0
        self.with_lead = False
        self.bounced = ""
        self.held_back: datetime | None = None
        self.waived = False
        self.overtaken: dict[str, Overtaken] = {}
        """Je Person, der die Karte zum Prüfen zugestellt war, als jemand anderes urteilte."""

    def follow(self, entry: Entry) -> None:
        if entry.what in (What.HELD_BACK, What.LET_GO):
            self.held_back = entry.at if entry.what is What.HELD_BACK else None
            return
        if entry.what in _ABOUT_ONE:
            self.overtaken.pop(entry.who.id, None)
            closes = entry.what is not What.DELIVERED
            if closes and self.out and self.out.who.id != entry.who.id:
                return  # Es betrifft eine frühere Zustellung, nicht die von jetzt.
        out, self.out = self.out, None
        self.held_back = None
        match entry.what:
            case What.DELIVERED:
                self.out = entry
            case What.LEFT:
                self.left += 1
            case What.WITHDRAWN | What.SPARED:
                pass
            case What.ASSIGNED | What.TO_LEAD:
                self.left = self.returned = 0
                self.with_lead = entry.what is What.TO_LEAD
                self.waived |= self.with_lead and bool(entry.text)
                self.bounced = self.bounced if self.with_lead else ""
            case _:
                if out and entry.what in _VERDICTS and entry.who.id != out.who.id:
                    late = Overtaken(Out(entry.number, out.who, out.at), entry.who, entry.at)
                    self.overtaken[out.who.id] = late
                self.left = 0
                self.waived = False
                # Holt der Nutzer sie zurück, hat er etwas anderes mit ihr vor.
                gave_back = entry.what is What.GIVEN_BACK and not entry.who.is_user
                if entry.what is What.BOUNCED:
                    # Was vor dem „gut“ war, ist erledigt. Wer sie jetzt bekommt, steht schon fest.
                    self.returned = 0
                self.returned += entry.what is What.REOPENED or gave_back
                self.with_lead &= entry.what not in _TO_SOMEONE_ELSE
                self.bounced = entry.text if entry.what is What.BOUNCED else ""


def _still_theirs(card: Card, actor: Actor) -> bool:
    """Was die Leitung inzwischen anders verteilt hat, ist wieder frei."""
    return card.column is Column.CHECKING or bool(card.meant_for and card.meant_for.means(actor))


def _tester_built(card: Card) -> bool:
    return any(each.tests for each in card.builders)


def _ready(card: Card, trail: _Trail) -> Ready:
    checking = card.column is Column.CHECKING
    return Ready(
        number=card.number,
        title=card.texts.title,
        checking=checking,
        meant_for=card.meant_for,
        builders=frozenset(each.id for each in card.builders),
        tester_built=_tester_built(card),
        bounced=trail.bounced,
        handed_in=card.handed_in if checking else None,
        files=card.texts.files,
        held_back=trail.held_back,
        waived=trail.waived,
        with_lead=trail.with_lead if checking else bool(card.meant_for and card.meant_for.leads),
        # Wer sie prüft, kann nichts dafür, dass sie schon zurückkam.
        troubled=trail.left >= TOO_OFT or (not checking and trail.returned >= TOO_OFT),
    )
