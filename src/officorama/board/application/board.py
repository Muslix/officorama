"""Was man mit dem Board eines Büros tun kann. Jeder Schritt gilt ganz oder gar nicht."""

from collections import defaultdict
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime

from officorama.board.application.commissions import Commissions
from officorama.board.application.gating import Gating
from officorama.board.application.guiding import Guidelines, Rulebook, history_of, rulebook_of
from officorama.board.application.knowledge import Knowledge, remember
from officorama.board.application.landing import LandingCards
from officorama.board.application.measuring import Measuring
from officorama.board.application.meeting import Meetings
from officorama.board.application.observing import Observing
from officorama.board.application.readable import as_markdown
from officorama.board.application.recurring import RecurringCards
from officorama.board.application.replying import Replying
from officorama.board.application.roles import RoleList
from officorama.board.application.rows import save_row
from officorama.board.application.searching import search_cards
from officorama.board.domain.actors import THE_OFFICE, USER, Actor, Meant
from officorama.board.domain.card import (
    Card,
    Column,
    Contents,
    OnlyIf,
    Priority,
    Question,
    Texts,
    Verdict,
)
from officorama.board.domain.commission import (
    Commission,
    Progress,
    commission_of,
    progress_of,
    robbed,
)
from officorama.board.domain.dispatch import MATTERS, dispatch_of, to_build
from officorama.board.domain.gates import answers_in
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.handing_over import number_for
from officorama.board.domain.history import (
    DESCRIPTION,
    FILE,
    OFFICE,
    RECEIVER,
    TITLE,
    UNSEEN,
    Entry,
    What,
    comes_from_file,
    last_move,
    sent_back,
)
from officorama.board.domain.ideas import Declined, declined, declined_before
from officorama.board.domain.insight import Insight
from officorama.board.domain.observations import Observation
from officorama.board.domain.order import ANYWHERE, Spot, placed
from officorama.board.domain.recurring import Recurring
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.roster import Roster
from officorama.board.domain.rules import (
    Decision,
    Draft,
    QuestionDraft,
    Step,
    answered,
    approved,
    asked,
    assigned,
    belonging,
    card_hidden,
    card_of,
    created,
    decided,
    edited,
    finished,
    freed_by,
    given_back,
    needing,
    ordered,
    passed_on,
    prioritised,
    question_hidden,
    question_of,
    reopened,
    step_to,
    submitted,
    taken,
    waits_for,
)
from officorama.board.domain.same_files import Obstacles, Work, in_the_way
from officorama.board.domain.searching import Hit
from officorama.board.domain.stints import BEGINS, ENDS, last_begun
from officorama.board.domain.wording import LONGEST_HANDOVER, block, note
from officorama.board.ports.store import Sheet, Store
from officorama.shared.language import Say, sentence


@dataclass(frozen=True, slots=True)
class Overview:
    contents: Contents
    change: int
    """Dieselbe Zahl wie `Tally.change`; 0, solange nie etwas am Board hing."""
    observations: tuple[Observation, ...] = ()
    """Die Beiträge, der älteste zuerst."""
    checking: Mapping[int, Actor] = field(default_factory=dict[int, Actor])
    """Wem das Büro eine Karte zum Prüfen gab, solange er nicht geurteilt hat."""
    shelved: Mapping[int, Entry] = field(default_factory=dict[int, Entry])
    """Je Karte, die die Leitung zurückgestellt hat, wann und warum."""
    sent_back: Mapping[int, int] = field(default_factory=dict[int, int])
    """Je Karte, die wieder offen war, wie oft sie nur vom Prüfen zurückkam."""
    roster: Roster = ()
    """Die Rollen des Büros."""
    commissions: tuple[Commission, ...] = ()
    """Die Aufträge des Nutzers, der älteste zuerst, auch abgelegte."""


@dataclass(frozen=True, slots=True)
class Before:
    contents: Contents
    change: int = 0
    """Wie `Overview.change`, aber ohne `UNSEEN`: Was sich das Büro nebenher merkt, macht eine
    Vorschau nicht alt."""
    aside: Collection[int] = ()
    """`Sheet.laid_aside`, hier so, wie es damals dalag. Gleiche Nummern in der Datei sind dieselben
    Karten."""


@dataclass(frozen=True, slots=True)
class Arrival:
    """Neue und geänderte Karten und Fragen, fertig für das Board."""

    cards: tuple[Card, ...] = ()
    questions: tuple[Question, ...] = ()


@dataclass(frozen=True, slots=True)
class CardDetail:
    card: Card
    waits_for: tuple[int, ...]
    questions: tuple[Question, ...]
    """Die an dieser Karte hängen, ohne die ausgeblendeten."""
    entries: tuple[Entry, ...]
    """Kommentare und Verlauf, das Älteste zuerst."""
    checked_by: Actor | None = None
    """Wer sie vom Büro zum Prüfen bekam und noch nicht geurteilt hat."""
    needed: Contents = field(default_factory=Contents)
    """Was sie braucht, auch Fertiges."""


@dataclass(frozen=True, slots=True)
class Everything:
    cards: tuple[CardDetail, ...]
    questions: tuple[Question, ...]
    insights: tuple[Insight, ...]
    observations: tuple[Observation, ...]
    commissions: tuple[Progress, ...]
    roster: Roster
    rulebook: Rulebook
    rule_history: Mapping[int, Sequence[Entry]]
    """Je eigener Arbeitsregel, was mit ihr geschah, das Älteste zuerst."""
    recurring: tuple[Recurring, ...] = ()


@dataclass(frozen=True, slots=True)
class Arrangement:
    """Was die Leitung an einer Karte in einem Schritt ordnet. `None`: bleibt, wie es ist."""

    column: Column | None = None
    priority: Priority | None = None
    role: str | None = None
    """Leer: für niemanden bestimmt."""
    spot: Spot = ANYWHERE
    needs: tuple[int, ...] | None = None
    """Worauf sie wartet, statt dem, was dastand. Leer: auf nichts."""
    reason: str = ""
    """Warum sie in eine andere Spalte kommt."""
    only_if: tuple[OnlyIf, ...] = ()
    """Zu `needs`: welche Fragen nur mit diesen Antworten freigeben. Was hier fehlt, bleibt."""
    commission: int | None = None
    """Zu welchem Auftrag sie gehört."""


class Board:
    def __init__(self, store: Store, now: Callable[[], datetime]) -> None:
        self._store = store
        self._now = now
        self.knowledge = Knowledge(store, now)
        self.numbers = Measuring(store, now)
        self.observing = Observing(store, now)
        self.meetings = Meetings(store, now)
        self.commissions = Commissions(store, now)
        self.guidelines = Guidelines(store, now)
        self.landing = LandingCards(store, now)
        self.gating = Gating(store)
        self.recurring = RecurringCards(store, now)
        self.replying = Replying(store, now)
        self.roles = RoleList(store, now)

    def look(self, office: str) -> Overview:
        # Die Zahl zuerst: Ändert sich danach noch etwas, liest die Seite einmal zu viel, nie zu
        # wenig.
        change = self._store.changes().get(office, 0)
        if not change:
            return Overview(Contents(), 0)
        with self._store.reading(office) as sheet:
            contents = sheet.contents()
            return Overview(
                contents,
                change,
                tuple(sheet.observations()),
                _checking(sheet, contents),
                _shelved(sheet, contents),
                _sent_back(sheet, contents),
                sheet.roster(),
                tuple(sheet.commissions()),
            )

    def before_move(self, office: str) -> Before:
        """Was beim Übernehmen schon da ist. Wirft `RefusedError`, wenn das Büro die Datei schon
        übernommen hat."""
        with self._store.reading(office) as sheet:
            _refuse_twice(sheet)
            return Before(sheet.as_left(), sheet.last_change(UNSEEN), sheet.laid_aside())

    def move_in(
        self,
        office: str,
        change: int,
        text: str,
        arrive: Callable[[Before], tuple[Arrival, str]],
    ) -> None:
        """Holt `AUFGABEN.md` aufs Board, und ihr `text` bleibt im Verlauf. `change` ist
        die Zahl aus der Vorschau. `arrive` liefert auch, was in der Datei bleiben soll. Alles kommt
        an oder nichts."""
        with self._store.changing(office) as sheet:
            _refuse_twice(sheet)
            if sheet.last_change(UNSEEN) != change:
                raise RefusedError(Reason.MOVED_ON)
            before = Before(sheet.as_left(), change, sheet.laid_aside())
            arrival, rest = arrive(before)
            sheet.save_cards(arrival.cards)
            for question in arrival.questions:
                sheet.save_question(question)
            for item in (*arrival.cards, *arrival.questions):
                self._note_arrival(sheet, before.contents, item)
            self._note(sheet, OFFICE, USER, What.MOVED_IN, rest, {FILE: text})

    def left_in_file(self, office: str) -> str:
        """Was nach dem Übernehmen in `AUFGABEN.md` stehen soll. Wirft `RefusedError`, wenn das Büro
        nichts übernommen hat."""
        with self._store.reading(office) as sheet:
            move = last_move(sheet.entries(OFFICE))
        if move is None or not move.text:
            raise RefusedError(Reason.NOT_MOVED)
        return move.text

    def card(self, office: str, number: int) -> CardDetail:
        """Auch eine ausgeblendete."""
        with self._store.reading(office) as sheet:
            contents = sheet.contents()
            card = card_of(contents, number, hidden=True)
            return _detail(sheet, contents, card, _checking(sheet, contents))

    def everything(self, office: str) -> Everything:
        """Auch Ausgeblendetes. Karten und Fragen passen zueinander, auch wenn jemand schreibt."""
        with self._store.reading(office) as sheet:
            contents = sheet.contents()
            checking = _checking(sheet, contents)
            cards = tuple(
                _detail(sheet, contents, card, checking) for card in contents.cards.values()
            )
            rulebook, entries = rulebook_of(sheet), sheet.entries(OFFICE)
            return Everything(
                cards,
                tuple(contents.questions.values()),
                tuple(contents.insights.values()),
                tuple(sheet.observations()),
                tuple(progress_of(each, contents) for each in sheet.commissions()),
                sheet.roster(),
                rulebook,
                {each.number: history_of(entries, each.number) for each in rulebook.guidelines},
                tuple(sheet.recurring()),
            )

    def as_markdown(self, office: str, name: str, say: Say) -> str:
        return as_markdown(self._store, office, name, say)

    def search(self, office: str, words: str) -> Sequence[Hit]:
        return search_cards(self._store, office, words)

    def question(self, office: str, number: int) -> Question:
        """Auch eine ausgeblendete."""
        with self._store.reading(office) as sheet:
            return question_of(sheet.contents(), number, hidden=True)

    def create(self, office: str, draft: Draft, actor: Actor) -> int:
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            outdated = frozenset[int]()
            if draft.commission is not None:
                asked = commission_of(sheet.commissions(), draft.commission)
                outdated = declined_before(asked.at, sheet.latest(What.DECLINED))
            card = created(draft, actor, contents, outdated)
            save_row(sheet, placed(card, contents))
            self._note(sheet, card.number, actor, What.CREATED)
        return card.number

    def edit(
        self,
        office: str,
        number: int,
        change: Callable[[Texts], Texts],
        version: int,
        actor: Actor,
    ) -> None:
        """`change` macht aus den jetzigen Texten die neuen. Wirft `StaleError`, wenn sie
        inzwischen jemand geändert hat."""
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            card = card_of(contents, number)
            new = edited(card, change(card.texts), version, actor, contents)
            self._save_texts(sheet, card, new, actor)

    def move(
        self,
        office: str,
        number: int,
        column: Column,
        actor: Actor,
        *,
        spot: Spot = ANYWHERE,
        reason: str = "",
    ) -> None:
        """Zieht sie in eine andere Spalte oder in ihrer eigenen an einen anderen Platz."""
        with self._store.changing(office) as sheet:
            self._move(sheet, number, column, actor, spot, reason)

    def arrange(self, office: str, number: int, wishes: Arrangement, actor: Actor) -> None:
        """Alles davon oder nichts."""
        with self._store.changing(office) as sheet:
            if wishes.needs is not None:
                contents = sheet.contents()
                card = card_of(contents, number)
                new = needing(card, wishes.needs, wishes.only_if, actor, contents)
                self._save_texts(sheet, card, new, actor)
            if wishes.commission is not None:
                self._belong(sheet, number, wishes.commission, actor)
            if wishes.role is not None:
                role = wishes.role.strip()
                self._assign(sheet, number, Meant(role) if role else None, actor)
            if wishes.priority is not None:
                self._prioritise(sheet, number, wishes.priority, actor)
            if wishes.column is not None or wishes.spot != ANYWHERE:
                column = wishes.column or card_of(sheet.contents(), number).column
                self._move(sheet, number, column, actor, wishes.spot, wishes.reason)

    def take(self, office: str, number: int, actor: Actor) -> None:
        """Nehmen es zwei zugleich, bekommt sie einer, der andere `Reason.TAKEN`."""
        self._step(office, number, actor, taken, What.TAKEN)

    def in_the_way(self, office: str, number: int, actor: Actor, work: Work) -> Obstacles:
        """Wer außer `actor` gerade ändert, was diese Karte braucht."""
        with self._store.reading(office) as sheet:
            contents = sheet.contents()
            card = to_build(card_of(contents, number))
            return in_the_way(card, actor.id, dispatch_of(contents, sheet.every(MATTERS)), work)

    def give_back(
        self,
        office: str,
        number: int,
        actor: Actor,
        reason: str = "",
        files: tuple[str, ...] = (),
    ) -> None:
        self._step(office, number, actor, given_back, What.GIVEN_BACK, reason, files)

    def submit(
        self,
        office: str,
        number: int,
        actor: Actor,
        remark: str = "",
        files: tuple[str, ...] = (),
        handed_in: HandedIn | None = None,
    ) -> None:
        """Gibt sie zum Prüfen. Ohne neuen Stand gilt der vom letzten Mal weiter: Was damals
        abgegeben wurde, braucht immer noch, wer auf sie wartet."""

        def step(card: Card, actor: Actor, contents: Contents) -> Card:
            new = submitted(card, actor, contents)
            return replace(new, handed_in=handed_in or card.handed_in)

        self._step(office, number, actor, step, What.SUBMITTED, remark, files)

    def approve(self, office: str, number: int, actor: Actor, remark: str = "") -> None:
        self._step(office, number, actor, approved, What.APPROVED, remark)

    def finish(self, office: str, number: int, actor: Actor) -> None:
        """Gleich unter „Fertig“, auch aus „Als Nächstes“ und „In Arbeit“. Alles oder nichts."""
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            card = card_of(contents, number)
            if card.column is Column.RUNNING:
                self._carry_out(sheet, contents, card, actor, submitted, What.SUBMITTED, "")
                contents = sheet.contents()
                card = card_of(contents, number)
            self._carry_out(sheet, contents, card, actor, finished, What.APPROVED, "")

    def reopen(self, office: str, number: int, actor: Actor, reason: str) -> None:
        self._step(office, number, actor, reopened, What.REOPENED, reason)

    def merged(self, office: str, number: int, commit: str, actor: Actor) -> None:
        """Ihr Branch ist mit diesem Commit im Hauptbranch. Steht das schon da, geschieht nichts:
        Nach einem Absturz meldet es das Büro ein zweites Mal."""
        with self._store.changing(office) as sheet:
            card_of(sheet.contents(), number, hidden=True)
            for each in reversed(sheet.entries(number)):
                if each.what is What.APPROVED:
                    break
                if (each.what, each.text) == (What.MERGED, commit):
                    return
            self._note(sheet, number, actor, What.MERGED, commit)

    def prioritise(self, office: str, number: int, priority: Priority, actor: Actor) -> None:
        with self._store.changing(office) as sheet:
            self._prioritise(sheet, number, priority, actor)

    def assign(self, office: str, number: int, meant_for: Meant | None, actor: Actor) -> None:
        with self._store.changing(office) as sheet:
            self._assign(sheet, number, meant_for, actor)

    def decide(
        self, office: str, number: int, decision: Decision, remark: str, actor: Actor
    ) -> bool:
        """`False`, wenn er es schon so entschieden hatte. Auch dann bleibt ein neuer Satz
        stehen, aber derselbe nur einmal."""
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            card = card_of(contents, number, hidden=True)
            new = decided(card, decision, actor)
            remark = block(remark, sentence("cards.field_remark"))
            what = _DECIDED[decision]
            if new != card:
                save_row(sheet, (new,) if new.column is card.column else placed(new, contents))
                self._note(sheet, number, actor, what, remark)
            elif remark and remark not in _texts_of(sheet.entries(number), what):
                self._note(sheet, number, actor, what, remark)
            return new != card

    def declined(self, office: str) -> tuple[Declined, ...]:
        """Was der Nutzer nicht will. Wer neue Ideen sucht, soll es vorher wissen."""
        with self._store.reading(office) as sheet:
            return declined(sheet.contents(), sheet.latest(What.DECLINED))

    def comment(
        self, office: str, number: int, text: str, actor: Actor, files: tuple[str, ...] = ()
    ) -> None:
        with self._store.changing(office) as sheet:
            card_of(sheet.contents(), number)
            text = note(text, sentence("cards.field_comment"))
            self._note(sheet, number, actor, What.COMMENTED, text, files=files)

    def hand_over(
        self,
        office: str,
        number: int | None,
        text: str,
        actor: Actor,
        files: tuple[str, ...] = (),
    ) -> int:
        """Ohne `number` an die eigene Karte. Liefert, woran sie steht; `NO_CARD`, wenn er keine
        hat oder genau das angab: Dann gilt sie für seine Rolle. Übergaben stehen nur hier
        (docs/adr/0072)."""
        with self._store.changing(office) as sheet:
            number = number_for(sheet.contents(), number, actor)
            text = note(text, sentence("cards.field_handover"), LONGEST_HANDOVER)
            self._note(sheet, number, actor, What.HANDED_OVER, text, files=files)
        return number

    def handovers(self, office: str) -> Sequence[Entry]:
        """Je Karte und Person die letzte."""
        with self._store.reading(office) as sheet:
            return sheet.latest(What.HANDED_OVER)

    def begun(self, office: str) -> Mapping[tuple[int, str], datetime]:
        """Je Karte und Person, wann sie sie zuletzt bekam."""
        with self._store.reading(office) as sheet:
            return last_begun(sheet.contents(), sheet.every((*BEGINS, *ENDS)))

    def pass_on(
        self, office: str, person: str, to: Actor, only: Collection[int] | None = None
    ) -> tuple[int, ...]:
        """Der Nutzer löst `person` ab, und `to` macht mit ihren Karten weiter, mit `only` nur mit
        diesen. Liefert die Nummern derer, die mitgingen: Was inzwischen jemand anderes hat, bleibt
        bei ihm."""

        def changed(sheet: Sheet) -> list[Card]:
            aside, cards = sheet.laid_aside(), sheet.contents().cards
            pairs = (
                (card, passed_on(card, person, to))
                for card in cards.values()
                if only is None or card.number in only
            )
            return [new for card, new in pairs if new is not card and card.number not in aside]

        if person == to.id:
            return ()  # Dieselbe Person kommt mit ihrem Gespräch zurück.
        # Erst nachsehen: Ohne solche Karten soll hier kein Board entstehen.
        with self._store.reading(office) as sheet:
            if not changed(sheet):
                return ()
        with self._store.changing(office) as sheet:
            cards = changed(sheet)
            sheet.save_cards(cards)
            for card in cards:
                self._note(sheet, card.number, USER, What.PASSED_ON, to.name, {RECEIVER: to.id})
        return tuple(card.number for card in cards)

    def ask(self, office: str, draft: QuestionDraft, actor: Actor) -> int:
        with self._store.changing(office) as sheet:
            at = self._now()
            question = asked(draft, actor, at, sheet.contents())
            sheet.save_question(question)
            sheet.add(Entry(question.number, at, actor, What.ASKED))
        return question.number

    def answer(
        self,
        office: str,
        number: int,
        answer: str,
        version: int,
        actor: Actor,
        *,
        reason: str | None = None,
    ) -> bool:
        """`False`, wenn genau das schon dastand. Wirft `StaleError`, wenn es inzwischen eine andere
        Antwort gibt. Mit `reason`, auch leer, wird daraus eine Entscheidung im Wissen."""
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            question, at = question_of(contents, number), self._now()
            new = answered(question, answer, version, actor, at)
            if new is not question:
                sheet.save_question(new)
                sheet.add(Entry(number, at, actor, What.ANSWERED, new.answer or ""))
                self._note_freed(sheet, number, contents)
            remember(sheet, new, reason, at)
            return new is not question

    def hide_card(self, office: str, number: int, actor: Actor, *, hidden: bool = True) -> None:
        """Mit `hidden=False` ist sie wieder da, so wie sie war."""
        with self._store.changing(office) as sheet:
            card = card_of(sheet.contents(), number, hidden=True)
            new = card_hidden(card, hidden, actor)
            if new != card:
                sheet.save_cards((new,))
                self._note(sheet, number, actor, What.HIDDEN if hidden else What.SHOWN)

    def hide_question(self, office: str, number: int, actor: Actor, *, hidden: bool = True) -> None:
        with self._store.changing(office) as sheet:
            question = question_of(sheet.contents(), number, hidden=True)
            new = question_hidden(question, hidden, actor)
            if new != question:
                sheet.save_question(new)
                self._note(sheet, number, actor, What.HIDDEN if hidden else What.SHOWN)

    def _note_arrival(self, sheet: Sheet, before: Contents, item: Card | Question) -> None:
        old = before.cards.get(item.number) or before.questions.get(item.number)
        if old is None:
            self._note(sheet, item.number, USER, What.ARRIVED, item.known_as)
        elif isinstance(old, Card) and isinstance(item, Card) and old != item:
            what = What.HIDDEN if item.hidden and not old.hidden else What.ARRIVED
            if replace(old, place=item.place) != item:
                self._note(sheet, item.number, USER, what, before=replaced(old, item))
        elif old != item:
            self._note(sheet, item.number, USER, What.HIDDEN if item.hidden else What.ARRIVED)

    def _move(
        self,
        sheet: Sheet,
        number: int,
        column: Column,
        actor: Actor,
        spot: Spot,
        reason: str = "",
    ) -> None:
        contents = sheet.contents()
        card = card_of(contents, number)
        if card.column is column:
            save_row(sheet, placed(ordered(card, actor), contents, spot))
            text = block(reason, sentence("cards.field_reason"))
            self._note(sheet, number, actor, What.ORDERED, text)
        else:
            step, what = step_to(card, column)
            self._carry_out(sheet, contents, card, actor, step, what, reason, spot)

    def _save_texts(self, sheet: Sheet, card: Card, new: Card, actor: Actor) -> None:
        if new is not card:
            sheet.save_cards((new,))
            self._note(sheet, card.number, actor, What.EDITED, before=replaced(card, new))

    def _prioritise(self, sheet: Sheet, number: int, priority: Priority, actor: Actor) -> None:
        contents = sheet.contents()
        card = card_of(contents, number)
        new = prioritised(card, priority, actor)
        if new != card:
            save_row(sheet, placed(new, contents))
            self._note(sheet, number, actor, What.PRIORITISED, priority.value)

    def _assign(self, sheet: Sheet, number: int, meant_for: Meant | None, actor: Actor) -> None:
        card = card_of(sheet.contents(), number)
        new = assigned(card, meant_for, actor)
        if new != card:
            sheet.save_cards((new,))
            name = new.meant_for.name if new.meant_for else ""
            self._note(sheet, number, actor, What.ASSIGNED, name)

    def _belong(self, sheet: Sheet, number: int, commission: int, actor: Actor) -> None:
        before, known = sheet.contents(), sheet.commissions()
        card = card_of(before, number)
        new = belonging(card, commission, actor)
        commission_of(known, commission)
        if new != card:
            sheet.save_cards((new,))
            again = robbed(known, before, sheet.contents())
            sheet.save_commissions(again)
            for each in again:
                self._note(sheet, OFFICE, actor, What.COMMISSIONED, str(each.number))
            self._note(sheet, number, actor, What.COMMISSIONED, str(commission))

    def _step(
        self,
        office: str,
        number: int,
        actor: Actor,
        step: Step,
        what: What,
        text: str = "",
        files: tuple[str, ...] = (),
    ) -> None:
        with self._store.changing(office) as sheet:
            contents = sheet.contents()
            card = card_of(contents, number)
            self._carry_out(sheet, contents, card, actor, step, what, text, files=files)

    def _carry_out(
        self,
        sheet: Sheet,
        contents: Contents,
        card: Card,
        actor: Actor,
        step: Step,
        what: What,
        text: str,
        spot: Spot = ANYWHERE,
        files: tuple[str, ...] = (),
    ) -> None:
        new = step(card, actor, contents)
        # Ohne Grund wüsste niemand, was noch fehlt.
        if what is What.REOPENED:
            text = note(text, sentence("cards.field_reason"))
        else:
            text = block(text, sentence("cards.field_remark"))
        if new is not card:
            save_row(sheet, placed(new, contents, spot))
            self._note(sheet, card.number, actor, what, text, files=files)
            self._note_freed(sheet, card.number, contents)

    def _note_freed(self, sheet: Sheet, number: int, before: Contents) -> None:
        """An jede Karte, die nur noch auf diese gewartet hat."""
        for card in freed_by(number, before, sheet.contents()):
            self._note(sheet, card.number, THE_OFFICE, What.FREED, str(number))

    def _note(
        self,
        sheet: Sheet,
        number: int,
        actor: Actor,
        what: What,
        text: str = "",
        before: Mapping[str, str] | None = None,
        files: tuple[str, ...] = (),
    ) -> None:
        sheet.add(Entry(number, self._now(), actor, what, text, before or {}, files))


_DECIDED = {
    Decision.DO: What.PLANNED,
    Decision.LATER: What.LATER,
    Decision.NO: What.DECLINED,
    Decision.OPEN: What.UNDECIDED,
    Decision.SHELVED: What.UNDECIDED,
}


def _texts_of(entries: Iterable[Entry], what: What) -> set[str]:
    return {entry.text for entry in entries if entry.what is what}


def _refuse_twice(sheet: Sheet) -> None:
    """Ein Board, das ohne Datei begann, darf noch eine aufnehmen."""
    move = last_move(sheet.entries(OFFICE))
    if move and move.what is What.MOVED_IN and comes_from_file(move):
        raise RefusedError(Reason.MOVED_ALREADY)


def _checking(sheet: Sheet, contents: Contents) -> Mapping[int, Actor]:
    out = dispatch_of(contents, sheet.every(MATTERS)).out
    return {each.number: each.to for each in out if each.checking}


def _shelved(sheet: Sheet, contents: Contents) -> Mapping[int, Entry]:
    last = {
        entry.number: entry
        for entry in sorted(sheet.latest(What.SHELVED), key=lambda entry: entry.at)
    }
    shelved = (card.number for card in contents.cards.values() if card.verdict is Verdict.SHELVED)
    return {number: last[number] for number in shelved if number in last}


def _sent_back(sheet: Sheet, contents: Contents) -> Mapping[int, int]:
    logs: defaultdict[int, list[Entry]] = defaultdict(list)
    whats = (What.SUBMITTED, What.APPROVED, What.REOPENED)
    for entry in sorted(sheet.every(whats), key=lambda entry: entry.at):
        logs[entry.number].append(entry)
    return {
        number: sent_back(logs[number], card.reopened)
        for number, card in contents.cards.items()
        if card.reopened
    }


def _detail(
    sheet: Sheet, contents: Contents, card: Card, checking: Mapping[int, Actor]
) -> CardDetail:
    return CardDetail(
        card,
        waits_for(card, contents),
        tuple(
            question
            for question in contents.questions.values()
            if question.card == card.number and not question.hidden
        ),
        tuple(sheet.entries(card.number)),
        checking.get(card.number),
        contents.split(card.texts.needs)[0],
    )


def replaced(old: Card, new: Card) -> dict[str, str]:
    """Was vorher dastand, nur die geänderten Texte. Die Namen sind die der Schnittstelle."""
    before, after = (
        {
            TITLE: card.texts.title,
            DESCRIPTION: card.texts.description,
            "fertig_wenn": card.texts.done_when,
            "dateien": "\n".join(card.texts.files),
            "braucht": ", ".join(map(str, card.texts.needs)),
            "nur_bei": "\n".join(
                f"{e.number}: {answers_in(e.answers)}" for e in card.texts.only_if
            ),
            "nutzen": card.texts.benefit,
            "aufwand": card.texts.effort or "",
            "erster_schritt": card.texts.first_step,
        }
        for card in (old, new)
    )
    return {name: text for name, text in before.items() if text != after[name]}
