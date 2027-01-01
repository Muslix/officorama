"""Sicherungen der Boards: wann eine fällig ist, wie lange sie bleibt und was sich ändert, wenn man
eine zurückholt (docs/adr/0034-sicherung.md)."""

from collections import Counter
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import Enum, StrEnum, auto

from officorama.board.domain.card import Card, Column, Contents, Item, Question
from officorama.board.domain.commission import Commission
from officorama.board.domain.guidelines import Guideline
from officorama.board.domain.handing_in import at_same_tip
from officorama.board.domain.history import Entry
from officorama.board.domain.insight import Insight
from officorama.board.domain.measuring import Figures
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.observations import Observation
from officorama.board.domain.recurring import Recurring
from officorama.board.domain.reforms import Reform
from officorama.board.domain.roster import Roster

KEPT = timedelta(days=30)
"""So lange bleibt eine, solange der Nutzer nichts anderes einstellt."""
LATE = timedelta(days=3)
"""Ist die letzte gute älter, muss der Nutzer es wissen."""
_STAMP = "%Y-%m-%d-%H%M%S"


class Occasion(StrEnum):
    """Die Werte stehen im Namen der Datei und in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    DAILY = "taeglich"
    LAYOUT = "aufbau"
    """Bevor ein neues Officorama den Aufbau der Datenbank ändert."""
    RESTORE = "wiederherstellen"
    """Bevor der Nutzer einen alten Stand zurückholt."""
    MOVE = "umstellen"
    """Bevor ein Büro seine `AUFGABEN.md` aufs Board holt."""


@dataclass(frozen=True, slots=True)
class Backup:
    at: datetime
    """In der Zeit dieses PCs, auf die Sekunde: Mehr steht nicht im Namen."""
    occasion: Occasion
    aside: bool = False
    """Liegt im eigenen Ordner des Programms, obwohl der Nutzer einen anderen gewählt hat."""

    @classmethod
    def of(cls, at: datetime, occasion: Occasion, *, aside: bool = False) -> Backup:
        return cls(at.astimezone().replace(microsecond=0), occasion, aside)

    @classmethod
    def named(cls, name: str, *, aside: bool = False) -> Backup | None:
        """`None`, wenn es keiner unserer Namen ist: So eine Datei fasst niemand an."""
        stamp, _, occasion = name.rpartition("-")
        try:
            found = cls(datetime.strptime(stamp, _STAMP).astimezone(), Occasion(occasion), aside)
        except ValueError:
            return None
        return found if found.name == name else None

    @property
    def name(self) -> str:
        return f"{self.at.strftime(_STAMP)}-{self.occasion}"


def due(kept: Iterable[Backup], now: datetime) -> bool:
    """Ob die von heute noch fehlt."""
    today = now.astimezone().date()
    return all(
        backup.occasion is not Occasion.DAILY or backup.at.date() != today for backup in kept
    )


def expired(kept: Iterable[Backup], now: datetime, stays: timedelta = KEPT) -> tuple[Backup, ...]:
    """Die neueste bleibt immer, egal wie alt sie ist."""
    return tuple(backup for backup in newest_first(kept)[1:] if now - backup.at > stays)


def newest_first(kept: Iterable[Backup]) -> list[Backup]:
    """Aus derselben Sekunde liegt die vor dem Wiederherstellen vorn: Sie kam später."""
    return sorted(kept, key=lambda backup: (backup.at, backup.occasion), reverse=True)


class Health(Enum):
    MISSING = auto()
    """Es gibt keine `board.db`: Noch nie hing etwas an einem Board, oder sie ist verloren."""
    SOUND = auto()
    DAMAGED = auto()


class Fate(StrEnum):
    """Was mit einer Karte, einer Frage oder einem Eintrag geschieht. Die Werte stehen in der
    Schnittstelle."""

    CHANGES = "aendert_sich"
    RETURNS = "kommt_zurueck"
    """Sie ist jetzt ausgeblendet und war es damals nicht."""
    HIDES = "wird_ausgeblendet"
    """Es gab sie damals noch nicht, oder sie war ausgeblendet."""
    MOVES = "anderer_platz"
    """Zu sehen ist davon höchstens, dass sie an einem anderen Platz liegt."""


class Aspect(StrEnum):
    TEXTS = "texte"
    COLUMN = "spalte"
    VERDICT = "entscheidung"
    """Was der Nutzer zu einer Idee gesagt hat."""
    PRIORITY = "prioritaet"
    MEANT_FOR = "fuer"
    WORK = "arbeit"
    """Wer sie hat und wer an ihr gebaut hat."""
    ANSWER = "antwort"
    VALIDITY = "gueltigkeit"
    """Ob ein Eintrag im Wissen noch gilt."""


@dataclass(frozen=True, slots=True)
class Change:
    """`now` ist, was am Board steht, `then`, was dort stehen wird."""

    now: Item | None
    """`None`, wenn es sie gerade gar nicht gibt."""
    then: Item
    fate: Fate
    aspects: tuple[Aspect, ...] = ()

    @property
    def columns(self) -> tuple[Column, Column] | None:
        """Von wo nach wo, wenn sie die Spalte wechselt."""
        if Aspect.COLUMN not in self.aspects:
            return None
        assert isinstance(self.now, Card)  # noqa: S101 (nur Karten haben eine)
        assert isinstance(self.then, Card)  # noqa: S101
        return self.now.column, self.then.column


@dataclass(frozen=True, slots=True)
class Return:
    """Was es heißt, zu einem alten Stand zurückzugehen."""

    changes: tuple[Change, ...] = ()
    left_out: tuple[int, ...] = ()
    """Diese Nummern sind inzwischen etwas anderes, etwa eine Frage statt einer Karte.
    Sie bleiben, wie sie sind. Das gibt es nur, wenn `board.db` einmal verloren war."""
    history: tuple[Entry, ...] = ()
    """Kommentare und Verlauf, die am Board fehlen und dazukommen. Auch das nur nach einem
    Verlust: Sonst wächst der Verlauf immer nur."""
    reforms: tuple[Reform, ...] = ()
    """Änderungen am Ablauf, die am Board fehlen. Auch das nur nach einem Verlust, wie `figures`."""
    observations: tuple[Observation, ...] = ()
    """Beiträge, die am Board fehlen, ebenso, und offene, aus denen eine von `reforms` wurde."""
    meetings: tuple[Meeting, ...] = ()
    commissions: tuple[Commission, ...] = ()
    """Aufträge, die am Board fehlen. Was dort steht, bleibt, auch, welche Karten dazugehören."""
    guidelines: tuple[Guideline, ...] = ()
    """Arbeitsregeln, die am Board fehlen. Was dort steht, bleibt, wie der Nutzer es zuletzt
    wollte."""
    recurring: tuple[Recurring, ...] = ()
    """Wiederkehrende Karten, die am Board fehlen und die der Nutzer nicht selbst entfernte."""
    relinked: tuple[Recurring, ...] = ()
    """Die von heute, deren letzte Karte danach eine andere ist."""
    figures: Mapping[int, Figures] = field(default_factory=dict[int, Figures])
    """Was das Büro einmal an fertigen Karten gemessen hat und nirgends sonst mehr steht."""
    roster: Roster | None = None
    """Die Rollen mit denen, die heute fehlen. Umbenannt wird keine zurück: An ihrem Namen von heute
    hängen Plätze, Sitzungen und Modelle. `None`: Es bleibt, wie es ist."""
    to_file: bool = False
    """Damals galt noch `AUFGABEN.md`: Danach hängt am Board nur `in_sight`, und sie lässt sich neu
    übernehmen."""
    in_sight: frozenset[int] = frozenset()
    """Die Karten und Fragen, die danach am Board zu sehen sind."""

    @property
    def added(self) -> int:
        """Was nach einem Verlust dazukommt, ohne Karte, Frage oder Wissen zu sein."""
        rest = self.commissions, self.guidelines, self.recurring
        found = self.history, self.reforms, self.observations, self.meetings, *rest
        return sum(map(len, found))


def missing(saved: Iterable[Entry], now: Iterable[Entry]) -> tuple[Entry, ...]:
    """Was in der Sicherung steht und jetzt nicht. Zweimal dasselbe sind zwei."""
    there = Counter(map(_same, now))
    found = list[Entry]()
    for entry in saved:
        if there[_same(entry)]:
            there[_same(entry)] -= 1
        else:
            found.append(entry)
    return tuple(found)


def _same(entry: Entry) -> object:
    before = tuple(sorted(entry.before.items()))
    # Ohne seine Rolle: Die heißt an Übergaben inzwischen vielleicht anders.
    who = entry.who.id, entry.who.name
    return entry.number, entry.at, who, entry.what, entry.text, before


def back_to(saved: Contents, now: Contents, exchanged: Collection[int] = ()) -> Return:
    """Nichts geht dabei verloren: Was es damals noch nicht gab, wird ausgeblendet. Seine Nummer
    darf niemand noch einmal bekommen. `exchanged`: Unter diesen Nummern hängt heute etwas
    anderes als damals."""
    before, today = saved.items, now.items
    swapped = {
        number
        for number in before.keys() & today.keys()
        if type(before[number]) is not type(today[number])
    }
    then: dict[int, Item] = {number: replace(item, hidden=True) for number, item in today.items()}
    then |= before
    found = [
        change
        for number in sorted(then.keys() - swapped)
        if (change := _change(today.get(number), then[number], number in exchanged))
    ]
    return Return(tuple(found), tuple(sorted(swapped)))


def _change(now: Item | None, then: Item, is_other: bool) -> Change | None:
    if now is None:
        if isinstance(then, Question):
            # Ob sie ankam, nachdem die Sicherung entstand, weiß niemand mehr.
            then = replace(then, delivery=None)
        return Change(None, then, Fate.RETURNS)
    then = _adjusted(now, then, is_other)
    if then == now:
        return None
    aspects = tuple(_aspects(now, then))
    if now.hidden != then.hidden:
        return Change(now, then, Fate.HIDES if then.hidden else Fate.RETURNS, aspects)
    seen = bool(aspects) and not now.hidden
    return Change(now, then, Fate.CHANGES if seen else Fate.MOVES, aspects)


def _adjusted(now: Item, then: Item, is_other: bool) -> Item:
    """Was nicht mit zurückgeht: die Fassung, und wann jemand einen Eintrag zuletzt las."""
    if isinstance(then, Insight):
        return replace(then, read=now.read) if isinstance(now, Insight) else then
    if isinstance(now, Insight) or replace(then, version=now.version) == now:
        return now
    if isinstance(now, Question) and isinstance(then, Question):
        # Eine Antwort von damals kam schon damals an.
        then = replace(then, delivery=now.delivery if now.answer == then.answer else None)
        if replace(then, version=now.version) == now:
            return now
    if isinstance(now, Card) and isinstance(then, Card):
        handed_in = at_same_tip(then.handed_in, now.handed_in)
        # Lösen kann sie niemand. Gehört sie heute zu keinem, fing das Board neu an, und es gilt
        # der von damals.
        commission = then.commission if is_other else now.commission or then.commission
        then = replace(then, handed_in=handed_in, commission=commission)
    aspects = tuple(_aspects(now, then))
    # Wer auf der Fassung von eben schreibt, soll merken, dass jetzt etwas anderes dasteht.
    newer = Aspect.TEXTS in aspects or Aspect.ANSWER in aspects
    return replace(then, version=max(now.version, then.version) + 1 if newer else now.version)


def _aspects(now: Item, then: Item) -> Iterator[Aspect]:
    if isinstance(now, Insight) and isinstance(then, Insight):
        if _said(now) != _said(then):
            yield Aspect.TEXTS
        if _validity(now) != _validity(then):
            yield Aspect.VALIDITY
    if isinstance(now, Question) and isinstance(then, Question):
        asked = (now.text, now.background, now.answers, now.recommendation, now.card)
        if asked != (then.text, then.background, then.answers, then.recommendation, then.card):
            yield Aspect.TEXTS
        if now.answer != then.answer:
            yield Aspect.ANSWER
    if isinstance(now, Card) and isinstance(then, Card):
        yield from _card_aspects(now, then)


def _card_aspects(now: Card, then: Card) -> Iterator[Aspect]:
    for aspect, one, other in (
        (Aspect.TEXTS, now.texts, then.texts),
        (Aspect.COLUMN, now.column, then.column),
        (Aspect.PRIORITY, now.priority, then.priority),
        (Aspect.MEANT_FOR, now.meant_for, then.meant_for),
        (Aspect.WORK, _work(now), _work(then)),
    ):
        if one != other:
            yield aspect
    # Wechselt sie die Spalte, sagt das schon, was aus der Entscheidung wurde.
    if now.column is then.column and now.verdict is not then.verdict:
        yield Aspect.VERDICT


def _said(insight: Insight) -> object:
    texts = (insight.title, insight.text, insight.reason, insight.proof)
    return insight.kind, texts, insight.roles


def _validity(insight: Insight) -> object:
    return insight.outdated, insight.replaced_by, insight.proposed


def _work(card: Card) -> object:
    return card.holder, card.builders, card.reopened
