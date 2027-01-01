"""Der Einstieg: was eine Sitzung wissen muss, um anzufangen (docs/adr/0040-einstieg.md).

Er entsteht nur aus dem, was am Board steht. Er bleibt danach im Kontext und kostet bei jedem
Schritt, darum hat er eine feste Länge. Was nicht hineinpasst, fehlt nie still: Dann steht da, womit
man es liest.
"""

from collections.abc import Callable, Iterator, Sequence
from dataclasses import replace
from datetime import datetime

from officorama.board.application.observing import voices_of
from officorama.board.application.wordings import (
    cut,
    named,
    numbers_of,
    priority_of,
    questions_of,
    recent_answers,
    visible,
)
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Column, Contents, Verdict, called
from officorama.board.domain.catching_up import CatchUp, first_step
from officorama.board.domain.handing_over import at_same_files, latest_at, latest_of_role
from officorama.board.domain.history import Entry
from officorama.board.domain.knowledge import fitting
from officorama.board.domain.observations import Observation
from officorama.board.domain.roster import Roster
from officorama.board.domain.rules import held_by, holds_back, named_needs
from officorama.shared.language import Say, Value, sentence
from officorama.shared.moments import clock_of
from officorama.shared.roles import Part, is_examiner, part_of

LONGEST = 2_700
"""Zeichen. Gemessen sind das auf Deutsch knapp 1.500 Tokens."""
FOR_THE_CARD = 300
"""So viel bleibt der Aufgabe selbst auch neben der längsten Übergabe und vollen Listen."""
ROWS = 3
"""So viele Zeilen hat jede Liste."""
TITLE = 55
ANSWER = 100
DOES = 200
"""So viel davon, was die Rolle macht."""
OTHERS = 50
"""So viel davon bei den anderen im Team: Es reicht, um zu wissen, an wen man sich wendet."""
FILES = 120
DECLINED = 8
"""So viele abgelehnte Titel liest, wer für Ideen da ist."""
NAME = 80
"""So viel vom Namen einer Rolle oder Person, dort, wo nichts weichen kann."""


class Briefing:
    def __init__(
        self,
        contents: Contents,
        handovers: Sequence[Entry],
        actor: Actor,
        does: str,
        say: Say,
        now: datetime,
        observations: Sequence[Observation] = (),
        step: CatchUp | None = None,
        roster: Roster = (),
        commissions: Sequence[str] = (),
    ) -> None:
        """`does`: was seine Rolle macht; leer, wenn das niemand weiß. `step`: Sein Branch liegt
        weit zurück. `roster`: die Rollen im Team. `commissions`: je Auftrag des Nutzers, der
        noch nicht ganz aufgeteilt ist, eine Zeile."""
        self._commissions = commissions
        self._step = step
        mine = (actor.role or "").casefold()
        self._others = tuple(each for each in roster if each.name.casefold() != mine)
        self._observations = observations
        self._contents = contents
        self._handovers = handovers
        self._me = actor
        self._does = does
        self._say = say
        self._now = now

    def is_bare(self) -> bool:
        """Ob es an einem leeren Board auch sonst nichts zu sagen gibt: keine Übergabe, kein Wissen,
        nichts Abgelehntes und niemand sonst im Team."""
        handover = latest_of_role(self._me, self._handovers)
        said = any(self._knowledge("")) or any(self._declined())
        return not (handover or said or self._others)

    def text(self) -> str:
        mine = held_by(self._contents, self._me.id)
        # Die zuletzt genommene liegt in ihrer Spalte nicht immer oben, der Verlauf wüsste es. Bei
        # mehreren geht vor, woran jemand übergab, denn dort soll sie weitermachen, und dann, was
        # dringender ist: So liegen sie.
        mine = sorted(mine, key=lambda each: latest_at(each.number, self._handovers) is None)
        card = mine[0] if mine else None
        head = [self._words("entry.head", when=self._when(self._now)), *self._who(), *self._first()]
        end = [self._words("entry.tools")]
        if card:
            number = str(card.number)
            head.append(self._words("entry.card", number=called(card), title=card.texts.title))
            if against := holds_back(card, self._contents):
                needs = named_needs(card, against, self._contents)
                head.append(self._words("entry.refused", needs=needs))
            handover, work = latest_at(card.number, self._handovers), self._work(card)
            about = " ".join((card.texts.title, card.texts.done_when, *card.texts.files))
            lists = [
                self._knowledge(about),
                self._more_cards(mine[1:]),
                shared_with(card, self._contents, self._words),
                self._declined(),
                self._to_split(),
                self._answers(),
            ]
            end.insert(0, self._words("entry.more", number=number))
        else:
            head.append(self._words("entry.no_card"))
            handover, work = latest_of_role(self._me, self._handovers), ""
            about = " ".join(card.texts.title for card in self._next_for_me())
            lists = [
                self._knowledge(about),
                self._coming(),
                self._declined(),
                self._to_split(),
                self._answers(),
            ]
        if self._me.leads:
            # Zuerst, weil es als Erstes weicht: Wie die Leitung ordnet, steht auch im Ablauf.
            lists.insert(0, iter([self._words("entry.lead")]))
        told = self._handover(handover) if handover else ""
        # Was hier abgeht, ist nach oben begrenzt. Darum bleibt die Übergabe immer ganz: Wo es
        # weitergeht, steht in ihr. Zuerst weicht die Beschreibung der Karte, bis auf
        # `FOR_THE_CARD`, dann die Listen.
        room = LONGEST - _length([*head, told, *end])
        kept = min(len(work), FOR_THE_CARD) + 1
        shown = [list(each) for each in lists]
        rows = self._with_team(shown, room - kept)
        if card:
            work = self._fitting(work, room - _length(rows) - 1, card)
        return "\n".join(filter(None, [*head, work, told, *rows, *end]))

    def _who(self) -> Iterator[str]:
        if self._me.role:
            yield self._words("entry.role", role=cut(self._me.role, NAME))
        if self._me.role and self._does:
            yield self._words("entry.does", does=cut(" ".join(self._does.split()), DOES))

    def _first(self) -> Iterator[str]:
        """Vor der Karte: Wer erst danach aufholt, baut auf altem Stand."""
        if self._step:
            files = (cut(", ".join(self._step.files), FILES),) if self._step.files else ()
            branch = cut(self._step.branch, NAME)
            yield self._say(first_step(replace(self._step, branch=branch, files=files)))

    def _work(self, card: Card) -> str:
        texts = card.texts
        lines = [
            self._words("desk.done_when", text=texts.done_when) if texts.done_when else "",
            texts.description,
            self._words("desk.files", files=", ".join(texts.files)) if texts.files else "",
        ]
        return "\n".join(filter(None, lines))

    def _handover(self, entry: Entry) -> str:
        who = cut(entry.who.name, NAME)
        return self._words("entry.handover", when=self._when(entry.at), who=who, text=entry.text)

    def _with_team(self, lists: Sequence[list[str]], room: int) -> list[str]:
        """Wer noch im Team ist. Wird es eng, stehen dort nur die Namen, und dann weicht es
        zuerst."""
        if not self._others:
            return self._shortened(lists, room)
        whole = ", ".join(
            f"{each.name} ({cut(' '.join(each.does.split()), OTHERS)})" if each.does else each.name
            for each in self._others
        )
        team = self._words("entry.team", roles=whole)
        if _length([team, *(row for each in lists for row in each)]) > room:
            team = self._words("entry.team", roles=", ".join(each.name for each in self._others))
        return self._shortened([[team], *lists], room)

    def _shortened(self, lists: Sequence[list[str]], room: int) -> list[str]:
        """Passen nicht alle hinein, fehlen die letzten Zeilen, zuerst die der ersten Liste. Zuletzt
        stehen die Antworten des Nutzers, sie bleiben am längsten."""
        rows = [row for each in lists for row in each]
        if _length(rows) <= room:
            return rows
        rest = self._words("entry.cut_lists")
        room -= len(rest) + 1
        for each in lists:
            while each and _length([row for every in lists for row in every]) > room:
                each.pop()
        return [*(row for each in lists for row in each), rest]

    def _knowledge(self, about: str) -> Iterator[str]:
        """Nur Titel. Diese Liste weicht als erste: Was darin fehlt, findet die Suche."""
        insights = self._contents.insights
        voices = {
            number: len(list(voices_of(each, self._observations)))
            for number, each in insights.items()
        }
        found = fitting(insights.values(), self._me, about, voices)
        for each in found[:ROWS]:
            row = f"{each.number} {cut(each.title, TITLE)}"
            if each.proposed:
                row = self._words("entry.proposed", row=row)
            yield "\n".join((self._words("entry.knowledge"), row)) if each is found[0] else row
        if len(found) > ROWS:
            yield self._words("entry.more_knowledge", count=len(found) - ROWS)

    def _more_cards(self, others: Sequence[Card]) -> Iterator[str]:
        if others:
            yield from self._rows(self._words("entry.also_yours"), others)

    def _next_for_me(self) -> list[Card]:
        if is_examiner(self._me.role):
            return []  # Was noch für ihn dasteht, verteilt gleich wieder die Leitung (ADR 0064).
        return [
            card
            for card in visible(self._contents)
            if card.column is Column.NEXT and card.meant_for and card.meant_for.means(self._me)
        ]

    def _coming(self) -> Iterator[str]:
        if coming := self._next_for_me():
            yield from self._rows(self._words("entry.coming"), coming)
        cards = visible(self._contents)
        left = [card for card in cards if card.column is Column.NEXT and card.meant_for is None]
        if self._me.leads and left:
            yield self._words("desk.undistributed", numbers=numbers_of(left))
        shelved = [card for card in cards if card.verdict is Verdict.SHELVED]
        if self._me.leads and shelved:
            yield self._words("entry.shelved", numbers=numbers_of(shelved))

    def _to_split(self) -> Iterator[str]:
        yield from self._commissions[:ROWS]
        if len(self._commissions) > ROWS:
            yield self._words("entry.more_commissions", count=len(self._commissions) - ROWS)

    def _rows(self, title: str, cards: Sequence[Card]) -> Iterator[str]:
        """Die Überschrift gehört zur ersten Zeile, damit sie nie allein dasteht."""
        for card in cards[:ROWS]:
            waiting = holds_back(card, self._contents)
            needs = named_needs(card, waiting, self._contents)
            waits = sentence("desk.waits", needs=needs) if waiting else None
            about = [self._say(each) for each in (priority_of(card), waits) if each]
            said = f" ({', '.join(about)})" if about else ""
            row = f"{called(card)} {cut(card.texts.title, TITLE)}{said}"
            yield f"{title}\n{row}" if card is cards[0] else row
        if len(cards) > ROWS:
            yield self._words("entry.more_cards", count=len(cards) - ROWS)

    def _declined(self) -> Iterator[str]:
        """Sonst schlüge er dem Nutzer dasselbe noch einmal vor. Alle, mit Grund, nennt
        `aufgaben`."""
        if part_of(self._me.role) is not Part.IDEAS:
            return
        cards = self._contents.cards.values()
        titles = [cut(card.texts.title, TITLE) for card in cards if card.verdict is Verdict.NO]
        head = self._words("entry.declined")
        for at, title in enumerate(reversed(titles[-DECLINED:])):
            yield title if at else f"{head}\n{title}"
        if len(titles) > DECLINED:
            yield self._words("entry.declined_more", count=len(titles) - DECLINED)

    def _answers(self) -> Iterator[str]:
        mine = questions_of(self._me, self._contents)
        yield from recent_answers(mine, self._now, self._say, ANSWER)
        if still := [each for each in mine if each.answer is None]:
            yield self._words("desk.open_questions", numbers=numbers_of(still))

    def _fitting(self, text: str, room: int, card: Card) -> str:
        if len(text) <= room:
            return text
        rest = self._words("entry.cut", number=str(card.number))
        return text[: room - len(rest)].rstrip() + rest

    def _when(self, moment: datetime) -> str:
        return self._say(clock_of(moment.astimezone(self._now.tzinfo)))

    def _words(self, key: str, **values: Value) -> str:
        return self._say(sentence(key, **values))


def _length(lines: Sequence[str]) -> int:
    """Mit dem Umbruch hinter jeder."""
    return sum(len(line) + 1 for line in lines if line)


def shared_with(card: Card, contents: Contents, words: Callable[..., str]) -> Iterator[str]:
    """Wer gerade an denselben Dateien arbeitet, soweit es an den Karten steht."""
    found = at_same_files(card, contents)
    for other, files in found[:ROWS]:
        yield words(
            "entry.shared",
            who=named(other.holder) if other.holder else "",
            number=called(other),
            files=cut(", ".join(files), FILES),
        )
    if len(found) > ROWS:
        rest = [other for other, _ in found[ROWS:]]
        yield words("entry.shared_more", numbers=numbers_of(rest))
