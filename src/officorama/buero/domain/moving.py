"""Von `AUFGABEN.md` aufs Board: was aus jeder Zeile und jedem Absatz wird
(docs/adr/0073-jedes-buero-am-board.md).

Vorschau und Übernehmen rechnen mit derselben Funktion. Was sie nur vermutet, steht als Zweifel an
der Karte, und der Nutzer kann es ändern.
"""

import hashlib
import re
from collections import Counter
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from enum import StrEnum
from itertools import chain, count, filterfalse

from officorama.board.application.board import Arrival, Before
from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Question, Texts, Verdict
from officorama.board.domain.rules import circle
from officorama.board.domain.wording import (
    LONGEST_ANSWER,
    LONGEST_DESCRIPTION,
    LONGEST_NAME,
    LONGEST_NOTE,
    LONGEST_TITLE,
    MOST_NEEDS,
)
from officorama.buero.domain.readings import Condition, Person
from officorama.buero.domain.receiving import only_examiner
from officorama.buero.domain.responsible import is_meant, lead_of
from officorama.buero.domain.returning import (
    is_count,
    labels,
    read_back,
    staying,
    with_headings,
    without_unread,
)
from officorama.shared.language import Language, Sentence, sentence
from officorama.shared.roles import LEAD
from officorama.team.domain.inventory import Asked, Listed, Passage, Stock, joined
from officorama.team.domain.markdown import says_nothing, words
from officorama.team.domain.team import MOST_ANSWERS, Stage, Task

_PLAIN = re.compile(r"[1-9][0-9]{0,3}")
"""Eine höhere Nummer aus der Datei behält das Board nicht: Alle neuen kämen erst danach."""
_SPOKEN_OF = re.compile(r"(?<![\d.,:])[1-9]\d{0,3}(?!\d|\s*%|[.,:]\d)")
_COLUMNS = {Stage.NEXT: Column.NEXT, Stage.RUNNING: Column.RUNNING, Stage.DONE: Column.DONE}
_LISTED = re.compile(r"\s*[,;/+&()]\s*(?:and\s+)?|\s+(?:und|and)\s+")
_NEEDS = re.compile(r"\s*[,;+&/]\s*(?:and\s+)?|\s+(?:und|and)\s+", re.IGNORECASE)
_BEFORE_NUMBER = re.compile(
    r"^(?:(?:antwort(?:en)?|auf|aufgaben?|fragen?|karten?|nummer|nr\.?|#"
    # Dahinter kein Buchstabe: Aus „Ton-1“ wird nicht „n-1“.
    r"|(?:answers?|to|tasks?|questions?|cards?|numbers?|no\.?)(?![^\W\d]))\s*)+",
    re.IGNORECASE,
)


class Aspect(StrEnum):
    """Woran wir zweifeln. Die Werte stehen in der Schnittstelle (docs/spec.md, Abschnitt 5)."""

    NUMBER = "nummer"
    TITLE = "titel"
    COLUMN = "spalte"
    ROLE = "rolle"
    NEEDS = "braucht"
    TEXT = "text"
    ANSWERS = "antworten"
    ROW = "zeile"


type Doubt = tuple[Aspect, Sentence]
type _Rule = Callable[[Listed | Asked, Listed | Asked], bool]


@dataclass(frozen=True, slots=True)
class Wish:
    """Was der Nutzer an einer Karte anders will. `None`: wie vorgeschlagen."""

    column: Column | None = None
    role: str | None = None
    needs: str | None = None


STAYS = "datei"
IDEA = "idee"


@dataclass(frozen=True, slots=True)
class Wishes:
    cards: Mapping[str, Wish] = field(default_factory=dict[str, Wish])
    """Je Kennung aus der Vorschau."""
    passages: Mapping[str, str] = field(default_factory=dict[str, str])
    """Je Absatz, wohin er soll: `STAYS`, `IDEA` oder die Kennung einer Karte oder Frage."""


@dataclass(frozen=True, slots=True)
class Moved[T: Card | Question]:
    key: str
    item: T
    needs: str = ""
    """Was unter „Braucht“ steht oder der Nutzer dort schrieb."""
    doubts: tuple[Doubt, ...] = ()
    passages: tuple[Passage, ...] = ()
    is_new: bool = True


@dataclass(frozen=True, slots=True)
class Move:
    """Was beim Übernehmen geschieht."""

    cards: tuple[Moved[Card], ...] = ()
    questions: tuple[Moved[Question], ...] = ()
    stays: tuple[Passage, ...] = ()
    """Bleibt in der Datei."""
    counted: str = ""
    """Die Zeile mit den fertigen Aufgaben. Ab jetzt zählt das Board."""
    leaves: tuple[Card | Question, ...] = ()
    """Hing am Board, bevor in einer älteren Version wieder die Datei galt, und steht nicht mehr
    darin: bleibt ausgeblendet."""

    @property
    def arrival(self) -> Arrival:
        hidden = [replace(item, hidden=True) for item in self.leaves]
        cards = [*(each.item for each in self.cards)]
        cards += [item for item in hidden if isinstance(item, Card)]
        questions = [*(each.item for each in self.questions)]
        questions += [item for item in hidden if isinstance(item, Question)]
        return Arrival(tuple(cards), tuple(questions))


def move(
    stock: Stock,
    before: Before,
    people: Iterable[Person],
    roles: Iterable[str],
    wishes: Wishes | None = None,
    language: Language = Language.GERMAN,
) -> Move:
    """`people`, `roles` und `language` sind die des Büros."""
    wishes = wishes or Wishes()
    return _Moving(stock, before, tuple(people), tuple(roles), wishes, language).move()


@dataclass(slots=True)
class _Item[T: Listed | Asked]:
    key: str
    found: T
    number: int = 0
    known_as: str = ""
    old: Card | Question | None = None
    was: T | None = None
    """Wie die Datei `old` beschreibt, wenn sich nichts geändert hat."""
    revived: bool = False
    """Ob `old` am Board ausgeblendet war."""


@dataclass(frozen=True, slots=True)
class _Says:
    """Womit eine Karte oder Frage sagt, was in keines ihrer Felder passt."""

    who: str
    needs: str
    more_answers: str
    found_in: str


_SAYS = {
    Language.GERMAN: _Says(
        "Wer",  # kein Text: je Sprache.
        "Braucht",  # kein Text: je Sprache.
        "Weitere Antworten",  # kein Text: je Sprache.
        "Steht in",  # kein Text: je Sprache.
    ),  # kein Text: für die Sitzungen.
    Language.ENGLISH: _Says("Who", "Needs", "More answers", "Found in"),
}


class _Moving:
    def __init__(
        self,
        stock: Stock,
        before: Before,
        people: Sequence[Person],
        roles: Sequence[str],
        wishes: Wishes,
        language: Language,
    ) -> None:
        self._before = before
        self._aside, self._others = before.contents.split(before.aside)
        """Was von früher daliegt und wiederkommen kann, und was jetzt am Board hängt."""
        self._language = language
        self._says = _SAYS[language]
        self._present = [
            each
            for each in people
            # Wessen Start scheiterte, sitzt noch da, arbeitet aber an nichts.
            if each.condition is not Condition.AWAY
            and not (each.terminal and each.terminal.is_lost)
        ]
        self._people = people
        self._roles = {role.casefold(): role for role in roles}
        self._wishes = wishes
        self._cards = [
            _Item(f"p{each.passages[0].key}" if each.written else key, each)
            for key, each in _with_keys("k", stock.listed)
        ]
        self._questions = [_Item(key, each) for key, each in _with_keys("f", stock.asked)]
        # Nur hier, vor den Wünschen: Was der Nutzer von einer Karte nimmt, steht sonst nirgends.
        self._found = without_unread(stock.rest, before.contents)
        self._rest = list(self._found)
        self._there = _by_title(self._others)

    def move(self) -> Move:
        self._route()
        gone = self._recognise()
        self._give_numbers()
        self._numbers = {
            number.casefold(): item.number
            for item in reversed([*self._cards, *self._questions])
            for number in (str(item.number), _number_in_file(item))
            if number
        }
        old = self._before.contents
        there = {name.casefold(): number for number, name in labels(self._others).items()}
        self._numbers = there | self._numbers
        questions = tuple(map(self._question, self._questions))
        cards = self._placed(self._without_circles([self._card(item) for item in self._cards]))
        counted = next((each.text for each in self._rest if is_count(each.text)), "")
        stays = with_headings(self._found, staying(self._rest, old))
        return Move(cards, questions, stays, counted, gone)

    def _route(self) -> None:
        wanted = self._wishes.passages
        routed: list[tuple[str, Passage]] = []

        def sort_out(passages: Iterable[Passage]) -> tuple[Passage, ...]:
            kept: list[Passage] = []
            for each in passages:
                if each.key in wanted:
                    routed.append((wanted[each.key], each))
                else:
                    kept.append(each)
            return tuple(kept)

        self._rest = list(sort_out(self._rest))
        cards: list[_Item[Listed]] = []
        for item in self._cards:
            passages = item.found.passages
            own: tuple[Passage, ...] = ()
            if item.found.written:
                goal = wanted.get(passages[0].key, IDEA)
                if goal not in (IDEA, item.key):
                    # Mit dem ersten Absatz geht die ganze Idee.
                    title = item.found.task.title
                    if not set(words(title)) <= set(words(passages[0].text)):
                        passages = (replace(passages[0], title=title), *passages[1:])
                    routed += [(goal, each) for each in passages]
                    continue
                own, passages = passages[:1], passages[1:]
            item.found = replace(item.found, passages=(*own, *sort_out(passages)))
            cards.append(item)
        for question in self._questions:
            question.found = replace(question.found, passages=sort_out(question.found.passages))
        self._cards = cards
        for goal, passage in routed:
            self._deliver(goal, replace(passage, sure=True))

    def _deliver(self, goal: str, passage: Passage) -> None:
        if goal == IDEA:
            line = " ".join(passage.text.split())
            title = passage.title or shortened(line.lstrip("-*+# ") or line)
            task = Task("", title, "", "", "", Stage.NEXT)
            passage = replace(passage, title="")
            idea = Listed(task, idea=True, passages=(passage,), written=True)
            self._cards.append(_Item(f"p{passage.key}", idea))
            return
        for item in self._cards:
            if item.key == goal:
                item.found = replace(item.found, passages=(*item.found.passages, passage))
                return
        for question in self._questions:
            if question.key == goal:
                found = question.found
                question.found = replace(found, passages=(*found.passages, passage))
                return
        self._rest.append(passage)

    def _recognise(self) -> tuple[Card | Question, ...]:
        """Findet, was schon am Board hängt, und liefert, was davon in der Datei fehlt."""
        contents = self._before.contents
        gone = self._match(self._aside, (_same_line, _same_number, _same_title))
        # Ausgeblendet hat es vielleicht nur eine Sicherung von davor. Eine Nummer allein genügt da
        # nicht: Die kann inzwischen etwas anderes meinen.
        cards = {at: replace(each, hidden=not each.hidden) for at, each in contents.cards.items()}
        asked = {
            at: replace(each, hidden=not each.hidden, answer=None, answered_at=None)
            for at, each in contents.questions.items()
        }
        self._match(Contents(cards, asked), (_same_line, _same_title), revived=True)
        return gone

    def _match(
        self, contents: Contents, rules: Sequence[_Rule], *, revived: bool = False
    ) -> tuple[Card | Question, ...]:
        names = {name.casefold(): number for number, name in labels(contents).items()}
        stock = read_back(contents, self._language)
        cards = {names[each.task.number.casefold()]: each for each in stock.listed}
        asked = {names[each.question.number.casefold()]: each for each in stock.asked}
        _match(self._cards, cards, contents.cards, rules, revived=revived)
        _match(self._questions, asked, contents.questions, rules, revived=revived)
        found = {item.old.number for item in (*self._cards, *self._questions) if item.old}
        everything: Mapping[int, Card | Question] = {**contents.cards, **contents.questions}
        return tuple(everything[number] for number in (*cards, *asked) if number not in found)

    def _give_numbers(self) -> None:
        """Eine freie Nummer bleibt, wie sie war. „5a“ und eine, die es schon gibt, bekommen eine
        neue und heißen dazu weiter wie bisher. Eine, von der noch ein Text spricht, bekommt keine:
        „Zu 12“ meinte sonst auf einmal etwas anderes."""
        contents = self._before.contents
        taken = set(contents.items)
        items = [*self._cards, *self._questions]
        for item in items:
            if item.old:
                item.number, item.known_as = item.old.number, item.old.known_as
                continue
            wanted = _number_in_file(item)
            if _PLAIN.fullmatch(wanted) and int(wanted) not in taken:
                item.number = int(wanted)
                taken.add(item.number)
        found = [passage for item in items for passage in item.found.passages] + self._rest
        needed = [item.found.task.needs for item in self._cards]
        texts = chain(needed, *((*each.under, each.text) for each in found))
        spoken_of = {int(number) for text in texts for number in _SPOKEN_OF.findall(text)}
        free = filterfalse(spoken_of.__contains__, count(max(taken, default=0) + 1))
        for item in items:
            if not item.number:
                item.number = next(free)
                item.known_as = _number_in_file(item)[:LONGEST_NAME]

    def _card(self, item: _Item[Listed]) -> Moved[Card]:
        wish = self._wishes.cards.get(item.key, Wish())
        task = item.found.task
        # Der Wunsch gilt, als stünde er so in der Datei.
        task = replace(
            task,
            who=task.who if wish.role is None else wish.role,
            needs=task.needs if wish.needs is None else wish.needs,
        )
        item.found = replace(item.found, task=task)
        old = item.old if isinstance(item.old, Card) else None
        doubts = [*_torn(item.found), *self._twice(task.title)]
        if item.known_as.isdigit():
            doubts.append((Aspect.NUMBER, sentence("move.doubt_number", number=item.known_as)))
        card = self._written(item, old, doubts)
        if not (old and _lies_still(item) and wish.column in (None, old.column)):
            column = wish.column or (Column.IDEAS if item.found.idea else _COLUMNS[task.stage])
            card = self._in_column(card, column, task.who, doubts)
        if card.meant_for and only_examiner(card.meant_for, self._people):
            if card.column in (Column.IDEAS, Column.NEXT):
                doubts.append((Aspect.ROLE, sentence("move.doubt_examiner")))
            card = replace(card, meant_for=None)
        return Moved(
            item.key, card, task.needs, tuple(doubts), item.found.passages, is_new=old is None
        )

    def _written(self, item: _Item[Listed], old: Card | None, doubts: list[Doubt]) -> Card:
        """Texte, Rolle und „Braucht“. Hat sich an einem davon in der Datei nichts geändert, bleibt
        es, wie es am Board stand: Dort steht oft mehr, als in eine Zeile passt."""
        found, task, was = item.found, item.found.task, item.was
        extra: list[str] = []
        title = shortened(task.title)
        if title != task.title and not (was and was.task.title == task.title):
            extra.append(task.title)
            doubts.append((Aspect.TITLE, sentence("move.doubt_title")))
        if not all(each.sure for each in found.passages):
            doubts.append((Aspect.TEXT, sentence("move.doubt_text")))
        meant, more = self._meant(task.who, doubts)
        if more:
            extra.append(f"{self._says.who}: {task.who}")
        needs, unclear = self._needed(task.needs, item.number)
        if unclear:
            extra.append(f"{self._says.needs}: {task.needs}")
            words = sentence("move.doubt_needs", needs=task.needs)
            doubts.append((Aspect.NEEDS, words))
        texts = Texts(title, self._description(found, extra), task.done_when, (), needs)
        if old is None or was is None:
            return Card(
                item.number,
                texts,
                meant_for=meant,
                reopened=task.reopened,
                known_as=item.known_as,
            )
        same = was.task
        texts = replace(
            old.texts,
            title=old.texts.title if same.title == task.title else texts.title,
            description=old.texts.description
            if was.passages == found.passages and not extra
            else texts.description,
            done_when=old.texts.done_when if same.done_when == task.done_when else texts.done_when,
        ).needing(old.texts.needs if same.needs == task.needs else needs)
        return replace(
            old,
            texts=texts,
            version=old.version + (texts != old.texts),
            meant_for=old.meant_for if same.who == task.who else meant,
            reopened=task.reopened,
        )

    def _in_column(self, card: Card, column: Column, who: str, doubts: list[Doubt]) -> Card:
        # Was schon in der Datei unter den Ideen stand, kennt der Nutzer. Was die Leitung am Board
        # zurückgestellt hatte, darf sie auch danach wieder einplanen.
        known = Verdict.SHELVED if card.verdict is Verdict.SHELVED else Verdict.LATER
        card = replace(card, verdict=known if column is Column.IDEAS else None)
        if column in (Column.IDEAS, Column.NEXT):
            return replace(card, column=column, holder=None)
        here = [each for each in self._present if is_meant(who, each)]
        actor = _actor(here[0]) if here else None
        if column is Column.RUNNING:
            if actor is None:
                key = "move.doubt_nobody" if who else "move.doubt_no_who"
                doubts.append((Aspect.COLUMN, sentence(key, who=who)))
                return replace(card, column=Column.NEXT, holder=None)
            if len(here) > 1:
                doubts.append((Aspect.COLUMN, sentence("move.doubt_several", name=actor.name)))
            others = tuple(each for each in card.builders if each.id != actor.id)
            return replace(card, column=column, holder=actor, builders=(*others, actor))
        builders = (actor,) if actor and len(here) == 1 else ()
        return replace(card, column=column, holder=None, builders=card.builders or builders)

    def _meant(self, who: str, doubts: list[Doubt]) -> tuple[Meant | None, bool]:
        """Für wen die Karte ist, und ob in der Datei noch mehr dazu steht."""
        if says_nothing(who):
            return None, False
        whole = who.casefold() in self._roles or self._named(who) is not None
        names = [who] if whole else [each for each in _LISTED.split(who) if each]
        known = [name for name in names if name.casefold() in self._roles or self._named(name)]
        first = (known or names)[0]
        if not known:
            doubts.append((Aspect.ROLE, sentence("move.doubt_role", who=first)))
        elif len(names) > 1:
            role = self._roles.get(first.casefold(), first)
            doubts.append((Aspect.ROLE, sentence("move.doubt_more", who=who, name=role)))
        person = None if first.casefold() in self._roles else self._named(first)
        cut = first[:LONGEST_NAME]
        meant = (
            Meant(person.name, person.id) if person else Meant(self._roles.get(cut.casefold(), cut))
        )
        return meant, len(names) > 1 or cut != first

    def _named(self, name: str) -> Person | None:
        wanted = name.casefold()
        return next((each for each in self._present if each.name.casefold() == wanted), None)

    def _needed(self, needs: str, own: int) -> tuple[tuple[int, ...], bool]:
        """Die Nummern, die wir kennen, und ob noch etwas anderes dasteht."""
        if says_nothing(needs):
            return (), False
        numbers: list[int] = []
        unclear = False
        for part in filter(None, _NEEDS.split(needs.strip(" ."))):
            # Zuerst, wie es dasteht: Eine Nummer darf selbst „Task-7“ heißen.
            whole = part.casefold() in self._numbers
            name = part if whole else _BEFORE_NUMBER.sub("", part, count=1)
            number = self._numbers.get(name.casefold())
            if number is None or number == own:
                begin = re.match(r"[\w-]+(?=[\s:(])", name)
                number = self._numbers.get(begin[0].casefold()) if begin else None
                unclear = True
            if number is not None and number != own:
                numbers.append(number)
        found = tuple(dict.fromkeys(numbers))
        return found[:MOST_NEEDS], unclear or len(found) > MOST_NEEDS

    def _description(self, found: Listed, extra: Sequence[str]) -> str:
        alone = found.written and len(found.passages) == 1 and not extra
        if alone and _bare(found.passages[0].text) == _bare(found.task.title):
            return ""  # Der Titel sagt schon alles.
        return self._fitting(extra, found.passages, LONGEST_DESCRIPTION)

    def _without_circles(self, moved: Sequence[Moved[Card]]) -> list[Moved[Card]]:
        cards = {
            **self._before.contents.cards,
            **{each.item.number: _with_needs(each.item, ()) for each in moved},
        }
        result: list[Moved[Card]] = []
        for each in moved:
            kept: list[int] = []
            for need in each.item.texts.needs:
                if circle(each.item.number, (*kept, need), cards):
                    words = sentence("move.doubt_circle", needs=str(need))
                    each = replace(each, doubts=(*each.doubts, (Aspect.NEEDS, words)))
                else:
                    kept.append(need)
            card = _with_needs(each.item, tuple(kept))
            cards[card.number] = card
            result.append(replace(each, item=card))
        return result

    def _placed(self, moved: Sequence[Moved[Card]]) -> tuple[Moved[Card], ...]:
        """In der Reihenfolge der Datei, hinter allem, was schon am Board hängt."""
        ours = {each.item.number for each in moved}
        places = dict.fromkeys(Column, 0)
        for card in self._others.cards.values():
            if card.number not in ours:
                places[card.column] = max(places[card.column], card.place + 1)
        # Woran jemand arbeitete, liegt vorn, auch wenn gerade niemand dafür da ist.
        stages = [item.found.task.stage is not Stage.RUNNING for item in self._cards]
        placed: dict[int, Moved[Card]] = {}
        for at in sorted(range(len(moved)), key=stages.__getitem__):
            card = moved[at].item
            placed[at] = replace(moved[at], item=replace(card, place=places[card.column]))
            places[card.column] += 1
        return tuple(placed[at] for at in range(len(moved)))

    def _question(self, item: _Item[Asked]) -> Moved[Question]:
        found, asked = item.found, item.found.question
        old = item.old if isinstance(item.old, Question) else None
        doubts = [*_torn(found), *self._twice(asked.text)]
        if old and item.was and _says_the_same(item.was, found):
            return Moved(item.key, old, "", tuple(doubts), found.passages, is_new=False)
        extra: list[str] = []
        text = shortened(asked.text, 2 * LONGEST_TITLE)
        if text != asked.text:
            extra.append(asked.text)
            doubts.append((Aspect.TITLE, sentence("move.doubt_title")))
        wanted = [*asked.answers, *asked.further]
        if asked.recommendation and asked.recommendation not in wanted:
            wanted.insert(0, asked.recommendation)
        answers = tuple(each for each in wanted if len(each) <= LONGEST_ANSWER)[:MOST_ANSWERS]
        if more := [each for each in wanted if each not in answers]:
            extra.append(f"{self._says.more_answers}: {' / '.join(more)}")
        if len(answers) < 2 or more:
            doubts.append((Aspect.ANSWERS, sentence("move.doubt_answers")))
        if asked.found_in:
            extra.append(f"{self._says.found_in}: {asked.found_in}")
        question = Question(
            number=item.number,
            text=text,
            background=self._fitting(extra, found.passages, LONGEST_NOTE),
            answers=answers,
            recommendation=asked.recommendation if asked.recommendation in answers else "",
            asked_by=self._lead(),
            asked_at=asked.since,
            known_as=item.known_as,
        )
        if old:
            question = replace(
                question,
                asked_by=old.asked_by,
                asked_at=old.asked_at,
                card=old.card,
                version=old.version + 1,
            )
        return Moved(item.key, question, "", tuple(doubts), found.passages, is_new=old is None)

    def _twice(self, title: str) -> list[Doubt]:
        """Begann das Board mit einer Karte, hat vielleicht schon jemand etwas übertragen."""
        number = self._there.get(words(title))
        return [(Aspect.TITLE, sentence("move.doubt_twice", number=number))] if number else []

    def _lead(self) -> Actor:
        """Wer in der Datei fragte, steht dort nicht. Meist schreibt sie die Leitung."""
        lead = lead_of(self._present[0].office, self._present) if self._present else None
        return _actor(lead) if lead else Actor("leitung", LEAD, LEAD)

    def _fitting(self, extra: Iterable[str], passages: Iterable[Passage], limit: int) -> str:
        """Was nicht mehr hineinpasst, bleibt in der Datei."""
        kept = [Passage(text) for text in extra]
        for passage in passages:
            if len(joined([*kept, passage])) > limit:
                self._rest.append(passage)
            else:
                kept.append(passage)
        return joined(kept)


def _by_title(contents: Contents) -> dict[tuple[str, ...], int]:
    cards = ((each.texts.title, each) for each in contents.cards.values())
    asked = ((each.text, each) for each in contents.questions.values())
    return {words(title): each.number for title, each in (*cards, *asked) if not each.hidden}


def _torn(found: Listed | Asked) -> list[Doubt]:
    return [(Aspect.ROW, sentence("move.doubt_row"))] if found.torn else []


def _lies_still(item: _Item[Listed]) -> bool:
    found, was = item.found, item.was
    # Wer sie vor dem Ausblenden hatte, ist vielleicht nicht mehr da.
    return (
        not item.revived
        and was is not None
        and (
            (found.idea, found.task.stage, found.task.who)
            == (was.idea, was.task.stage, was.task.who)
        )
    )


def _says_the_same(was: Asked, found: Asked) -> bool:
    asked = replace(found.question, since=was.question.since)
    return was.question == asked and was.passages == found.passages


def _number_in_file(item: _Item[Listed] | _Item[Asked]) -> str:
    found = item.found
    return found.task.number if isinstance(found, Listed) else found.question.number


def _match[T: Listed | Asked](
    items: Iterable[_Item[T]],
    known: Mapping[int, T],
    old: Mapping[int, Card | Question],
    rules: Iterable[_Rule],
    *,
    revived: bool,
) -> None:
    """Zu jeder Zeile die Karte oder Frage, die sie einmal war: nach Nummer und Titel, dann nach der
    Nummer, zuletzt nach dem Titel. Jede gibt es nur einmal."""
    waiting, free = [item for item in items if not item.old], dict(known)
    for same in rules:
        for item in tuple(waiting):
            number = next((at for at, each in free.items() if same(item.found, each)), None)
            if number is not None:
                item.old, item.was = old[number], free.pop(number)
                item.revived = revived
                waiting.remove(item)


def _named_in(found: Listed | Asked) -> tuple[str, str]:
    if isinstance(found, Listed):
        return found.task.number.casefold(), " ".join(found.task.title.casefold().split())
    return found.question.number.casefold(), " ".join(found.question.text.casefold().split())


def _with_keys[T: Listed | Asked](kind: str, found: Sequence[T]) -> Iterator[tuple[str, T]]:
    """Kennungen aus Nummer und Titel, nicht aus der Stelle: Fügt jemand darüber eine Zeile ein,
    hängt ein Wunsch weiter an derselben Aufgabe. Steht etwas mehrmals da, gehört dazu, wie oft:
    Kommt eine dazu oder fällt eine weg, ist nicht mehr klar, welche gemeint war."""
    names = [_named_in(each) for each in found]
    often, seen = Counter(names), Counter[tuple[str, str]]()
    for name, each in zip(names, found, strict=True):
        seen[name] += 1
        said = "\n".join(name).encode("utf-8", "surrogatepass")
        twin = f"-{seen[name]}-{often[name]}" if often[name] > 1 else ""
        yield f"{kind}{hashlib.sha256(said).hexdigest()[:12]}{twin}", each


def _same_line(one: Listed | Asked, other: Listed | Asked) -> bool:
    return _named_in(one) == _named_in(other)


def _same_number(one: Listed | Asked, other: Listed | Asked) -> bool:
    return bool(_named_in(one)[0]) and _named_in(one)[0] == _named_in(other)[0]


def _same_title(one: Listed | Asked, other: Listed | Asked) -> bool:
    return not _named_in(one)[0] and _named_in(one)[1] == _named_in(other)[1]


def shortened(text: str, limit: int = LONGEST_TITLE) -> str:
    """Endet nach einem ganzen Wort, wenn es geht."""
    if len(text) <= limit:
        return text
    cut = text[: limit - 1]
    return (cut.rpartition(" ")[0] or cut).rstrip(" ,;:–-") + "…"


def _bare(text: str) -> str:
    return text.strip(" .:*_")


def _with_needs(card: Card, needs: tuple[int, ...]) -> Card:
    return replace(card, texts=card.texts.needing(needs))


def _actor(person: Person) -> Actor:
    return Actor(person.id, person.name, person.own_role)
