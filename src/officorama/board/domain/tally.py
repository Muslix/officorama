"""Was der Stand von einem Board braucht: Zahlen, offene Fragen und wer woran arbeitet. Die Karten
selbst holt die Seite erst, wenn sie sie zeigt."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from officorama.board.domain.actors import Meant
from officorama.board.domain.card import Card, Column, Contents
from officorama.board.domain.dispatch import NOTHING, Dispatch
from officorama.board.domain.finishing import Coming, Finished, coming
from officorama.board.domain.gate_notices import Notice
from officorama.board.domain.guidelines import Guideline, Heard, Pace
from officorama.board.domain.handing_over import Handed, Held, handed, held
from officorama.board.domain.history import Entry
from officorama.board.domain.knowledge import origins
from officorama.board.domain.meetings import Meeting
from officorama.board.domain.observations import Observation, Outcome
from officorama.board.domain.open_cards import OpenCard
from officorama.board.domain.recurring import Recurring
from officorama.board.domain.reforms import Judged, Reform
from officorama.board.domain.replies import Reply, replies_in
from officorama.board.domain.stints import WorkedCard


@dataclass(frozen=True, slots=True)
class CardInBrief:
    number: int
    title: str
    person: str | None
    """Kennung dessen, der daran arbeitet oder zuletzt daran gearbeitet hat."""
    reopened: int = 0


@dataclass(frozen=True, slots=True)
class OpenQuestion:
    number: int
    text: str
    since: datetime
    by: str = ""
    """Kennung dessen, der fragt."""
    card: int | None = None
    """An dieser Karte hängt sie."""

    def holds(self, number: int, holder: str) -> bool:
        """Ob diese Karte darauf wartet. Nennt die Frage keine, vielleicht die dessen, der fragt."""
        return self.card == number if self.card is not None else self.by == holder


@dataclass(frozen=True, slots=True)
class NewIdeas:
    """Über die der Nutzer noch nicht entschieden hat."""

    count: int
    since: datetime
    """Seit wann die älteste wartet."""


@dataclass(frozen=True, slots=True)
class Known:
    """Was das Board kennt. Damit lässt sich sagen, was nur in `AUFGABEN.md` steht."""

    titles: frozenset[str] = frozenset()
    """Titel der Karten und Texte der Fragen, auch frühere."""
    hidden: frozenset[str] = frozenset()
    """Dasselbe von Ausgeblendetem."""
    before: str | None = None
    """`AUFGABEN.md`, wie sie beim Übernehmen war; `None`, solange niemand sie übernommen hat."""
    rest: str = ""
    """Wie sie danach sein soll."""
    returned: bool = False
    """In einer älteren Version galt zuletzt wieder die Datei: Was damals am Board hing, ist
    ausgeblendet und kommt erst mit dem Übernehmen zurück."""

    @property
    def filed(self) -> tuple[str, ...]:
        """Beide Fassungen, denn einiges schreibt das Büro für `rest` neu. Leer, solange niemand
        die Datei übernommen hat."""
        return () if self.before is None else (self.before, self.rest)


LATEST = 10


@dataclass(frozen=True, slots=True)
class Observed:
    """Was im Kasten am schwarzen Brett liegt (docs/adr/0057-beitraege.md)."""

    open: int = 0
    latest: tuple[tuple[int, str], ...] = ()
    """Die letzten Beiträge und wer sie meldete, der älteste zuerst."""


@dataclass(frozen=True, slots=True)
class Tally:
    questions: int
    """Offene."""
    columns: Mapping[Column, int]
    reopened: int
    """Karten, die schon einmal als fertig galten und es noch nicht wieder sind."""
    change: int
    """Steigt mit jeder Änderung. Daran merkt die Seite, dass sie neu lesen muss."""
    held: tuple[Held, ...] = ()
    """Wer gerade welche Karte hat."""
    handed: tuple[Handed, ...] = ()
    """Je Person, wann sie zuletzt übergeben hat."""
    asked: tuple[OpenQuestion, ...] = ()
    """Die älteste zuerst."""
    running: tuple[CardInBrief, ...] = ()
    done: tuple[CardInBrief, ...] = ()
    dispatch: Dispatch = NOTHING
    """Was als Nächstes hinausgehen kann und was schon unterwegs ist."""
    origins: frozenset[str] = frozenset()
    """Was aus Dateien des Projekts schon im Wissen steht."""
    completed: tuple[datetime, ...] = ()
    """Wann die Karten unter „Fertig“ fertig wurden, soweit es im Verlauf steht."""
    known: Known = field(default=Known(), repr=False)
    finished: tuple[Finished, ...] = ()
    """Je Person, welche Karte sie zuletzt abgab."""
    coming: tuple[Coming, ...] = ()
    """Was verteilt ist und auf nichts wartet, das Dringendste zuerst."""
    personal: tuple[tuple[int, Meant], ...] = ()
    """Karten unter „Als Nächstes“, die für eine bestimmte Person sind."""
    worked: tuple[WorkedCard, ...] = ()
    """Wer wann an welcher Karte saß."""
    ideas: NewIdeas | None = None
    waiting: tuple[Observation, ...] = ()
    """Beiträge, die jemanden jetzt betreffen und noch bei niemandem sind."""
    observed: Observed = Observed()
    replies: tuple[Reply, ...] = ()
    """Antworten des Nutzers, die noch nicht angekommen sind."""
    notices: tuple[Notice, ...] = ()
    """Wer noch nicht weiß, dass seine Karte nicht mehr oder wieder freigegeben ist."""
    rules: tuple[Reform, ...] = ()
    """Die Änderungen aus Meetings, die älteste zuerst."""
    proposal: Judged | None = None
    """Die, über die noch niemand entschieden hat."""
    lead_decides: bool = False
    """Der Nutzer überlässt der Leitung die Entscheidung darüber."""
    guidelines: tuple[Guideline, ...] = ()
    """Die eigenen Arbeitsregeln, auch vorgeschlagene und abgeschaffte."""
    heard: Mapping[str, Heard] = field(default_factory=dict[str, Heard])
    """Je Person, was sie davon schon weiß."""
    pace: Pace | None = None
    """„Nächste Aufgabe von selbst“, wie es die Leitung am Board liest."""
    recurring: tuple[Recurring, ...] = ()
    """Karten, die nach einem Zeitplan kommen."""
    running_meeting: Meeting | None = None
    held_meeting: Meeting | None = None
    """Das letzte gehaltene."""
    open_cards: tuple[OpenCard, ...] = ()
    """Was als Nächstes dran, in Arbeit oder zu prüfen ist, für die Wachrunde."""
    filed_change: str = ""
    """Was es änderte, wenn es aus einer Datei von früher kommt."""


def tally(
    contents: Contents,
    change: int,
    handovers: Sequence[Entry] = (),
    completed: Mapping[int, datetime] | None = None,
    known: Known | None = None,
    last: Sequence[Finished] = (),
    worked: Sequence[WorkedCard] = (),
    proposed: Sequence[Entry] = (),
    observations: Sequence[Observation] = (),
) -> Tally:
    """`proposed`: wann Karten unter „Ideen“ kamen."""
    cards = sorted(
        (card for card in contents.cards.values() if not card.hidden), key=lambda card: card.place
    )
    count = Counter(card.column for card in cards)
    asked = [
        OpenQuestion(
            question.number,
            question.text,
            question.asked_at,
            question.asked_by.id,
            question.card,
        )
        for question in contents.questions.values()
        if question.answer is None and not question.hidden
    ]

    def in_brief(column: Column) -> tuple[CardInBrief, ...]:
        return tuple(_in_brief(card) for card in cards if card.column is column)

    return Tally(
        questions=len(asked),
        columns={column: count[column] for column in Column},
        reopened=sum(card.reopened > 0 and card.column is not Column.DONE for card in cards),
        change=change,
        held=held(contents, handovers),
        handed=handed(handovers),
        asked=tuple(sorted(asked, key=lambda question: (question.since, question.number))),
        running=in_brief(Column.RUNNING),
        done=in_brief(Column.DONE),
        origins=origins(contents),
        completed=tuple(sorted((completed or {}).values())),
        known=known or Known(),
        finished=tuple(last),
        coming=coming(contents),
        personal=tuple(
            (card.number, card.meant_for)
            for card in cards
            if card.column is Column.NEXT and card.meant_for and card.meant_for.person
        ),
        worked=tuple(worked),
        ideas=_new_ideas(cards, proposed),
        waiting=tuple(each for each in observations if each.outcome is Outcome.WAITING),
        observed=Observed(
            sum(each.is_open for each in observations),
            tuple((each.number, each.by.id) for each in observations[-LATEST:]),
        ),
        replies=tuple(replies_in(contents)),
    )


def _new_ideas(cards: Sequence[Card], proposed: Sequence[Entry]) -> NewIdeas | None:
    since = {entry.number: entry.at for entry in sorted(proposed, key=lambda entry: entry.at)}
    waiting = [since[card.number] for card in cards if card.is_new_idea and card.number in since]
    return NewIdeas(len(waiting), min(waiting)) if waiting else None


def _in_brief(card: Card) -> CardInBrief:
    builder = card.builders[-1].id if card.builders else None
    return CardInBrief(card.number, card.texts.title, builder, card.reopened)


EMPTY = tally(Contents(), 0)
"""Ein Board, an dem noch nie etwas hing. So beginnt jedes Büro."""
