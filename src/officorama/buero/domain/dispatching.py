"""Wer als Nächstes welche Karte bekommt und was dagegen spricht
(docs/adr/0050-aufgaben-zustellen.md)."""

from collections.abc import Collection, Iterable
from datetime import datetime, timedelta
from enum import StrEnum

from officorama.board.domain.actors import Actor
from officorama.board.domain.dispatch import Dispatch, Out, Ready, fits
from officorama.board.domain.same_files import NO_WORK, Obstacles, Work, in_the_way
from officorama.board.domain.tally import Tally
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.freshening import is_clearing, was_not_woken
from officorama.buero.domain.helpers import Helpers
from officorama.buero.domain.readings import Condition, Limits, People, Person
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.steuerung.domain.post import Letter

PATIENCE = timedelta(minutes=2)
"""So lange darf eine zugestellte Karte bei jemandem liegen, der nichts tut."""
BREATH = timedelta(seconds=10)
"""So lange ist jemand frei, bevor von selbst etwas kommt: Vielleicht schreibt ihm der Nutzer."""
SAME_MOMENT = timedelta(seconds=30)
"""So kurz nach dem Eintrag am Board entsteht die Nachricht dazu."""


class Halt(StrEnum):
    """Warum gerade nichts von selbst hinausgeht. Die Werte stehen so in der Schnittstelle."""

    OFF = "aus"
    RESTING = "feierabend"
    WEEK = "wochenlimit"
    FULL = "voll"


class Fate(StrEnum):
    """Was aus einer zugestellten Karte wird."""

    WAIT = "abwarten"
    LEFT = "liegen_geblieben"
    BACK = "zuruecknehmen"
    """Sie kam nie an, das zählt nicht."""


class NotFreeError(Exception):
    """Sie arbeitet, hat schon eine Karte oder ist gerade nicht zu erreichen."""


class NothingNextError(Exception):
    """Am Board liegt nichts, was sie jetzt nehmen könnte."""


def crew_in(office: str, people: Iterable[Person]) -> tuple[Actor, ...]:
    """Wen das Büro hier erreicht. Wer keinen Briefkasten hat, erfährt nichts von einer Karte."""
    return tuple(
        Actor(person.id, person.name, person.role)
        for person in people
        if person.office == office
        and person.role
        and person.mailbox
        and person.condition is not Condition.AWAY
    )


def is_free(person: Person, board: Tally, helpers: Helpers, now: datetime) -> bool:
    """Sie hat nichts zu tun und kann gleich anfangen."""
    return is_idle(person, board, helpers, now) and not stands_still(person)


def is_idle(person: Person, board: Tally, helpers: Helpers, now: datetime) -> bool:
    """Sie hat nichts zu tun, und nichts ist zu ihr unterwegs. Vielleicht steht sie aber still."""
    return (
        person.condition is Condition.FREE
        and bool(person.mailbox and person.role)
        and person.pause is None
        and person.relief is None
        and not (person.signals and person.signals.broken)
        and all(_is_done_with(letter, person, now) for letter in person.letters if not letter.quiet)
        and all(held.by.id != person.id for held in board.held)
        and all(out.to.id != person.id for out in board.dispatch.out)
        and not _has_help(person, helpers)
        and not is_clearing(person, now)
    )


def next_for(
    person: Person,
    board: Tally,
    crew: Collection[Actor],
    spared: Collection[str] = (),
    work: Work = NO_WORK,
) -> Ready | None:
    """Was zu oft liegen blieb, kommt zuletzt: Von selbst geht es nicht mehr hinaus. Davor kommt,
    wobei sie jemandem in die Quere käme. `spared`: siehe `checkers`."""
    me = next((actor for actor in crew if actor.id == person.id), None)
    ready = sorted(
        board.dispatch.ready,
        key=lambda card: (card.troubled, bool(stopping(card, person.id, board.dispatch, work))),
    )
    return next((card for card in ready if me and fits(card, me, crew, spared)), None)


def stopping(card: Ready, person: str, dispatch: Dispatch, work: Work) -> Obstacles:
    """Weshalb sie ihr nicht von selbst zugestellt wird. Hat die Leitung schon entschieden, hält sie
    nichts davon mehr auf."""
    return () if card.waived else in_the_way(card, person, dispatch, work)


def was_passed(person: Person, passed: datetime | None) -> bool:
    """`passed`: Da erreichte sie eine Karte nicht. Von selbst kommt erst wieder eine, wenn sie
    seitdem etwas getan hat."""
    return passed is not None and person.since <= passed


def comes_alone(card: Ready, person: Person, passed: datetime | None) -> bool:
    """Ob das Büro sie ihr zustellt, sobald nichts es anhält. Sonst gibt sie ihr nur der Nutzer."""
    return not card.troubled and not was_passed(person, passed)


def busy_in(office: str, people: People, dispatch: Dispatch) -> set[str]:
    """Wer gerade arbeitet oder gleich damit anfängt."""
    at_work = (Condition.WORKING, Condition.WAITING_FOR_USER)
    working = {
        person.id for person in people if person.office == office and person.condition in at_work
    }
    return working | {out.to.id for out in dispatch.out}


def halt(choice: OfficeDispatch, limits: Limits | None, busy: int) -> Halt | None:
    """`limits` gelten jetzt. Ist das Wochenlimit unbekannt, hält es nichts auf."""
    if not choice.on:
        return Halt.OFF
    if choice.resting:
        return Halt.RESTING
    if limits and limits.week and limits.week.percent >= choice.week:
        return Halt.WEEK
    return Halt.FULL if busy >= choice.at_once else None


def letter_of(out: Out, person: Person, known: str | None) -> Letter | None:
    """Die Nachricht zu dieser Karte. `known` ist ihre Kennung; nach einem Neustart fehlt sie."""
    if known:
        return next((letter for letter in person.letters if letter.id == known), None)
    return next(
        (
            letter
            for letter in person.letters
            # Im Briefkasten stehen vielleicht nur ganze Sekunden.
            if -timedelta(seconds=1) <= letter.written - out.since <= SAME_MOMENT
            and not letter.quiet
            and f" {out.number} " in letter.text
        ),
        None,
    )


def fate(
    out: Out, person: Person | None, letter: Letter | None, helpers: Helpers, now: datetime
) -> Fate:
    waited = now - out.since >= PATIENCE
    if person is None or person.condition is Condition.AWAY:
        return Fate.BACK if waited else Fate.WAIT
    if person.terminal and person.terminal.is_lost:
        # Ihr Start scheiterte im Fenster, auch wenn es noch offen ist. Kam es noch nicht in Gang,
        # geht es vielleicht nur langsam.
        failed = person.terminal.trouble is Trouble.FAILED
        return Fate.BACK if failed or waited else Fate.WAIT
    if was_not_woken(person, out.number, out.since, now):
        return Fate.BACK
    if letter and letter.delivered is None:
        if person.pause:
            return Fate.BACK  # Wer anhält, soll nichts Neues vorfinden.
        return Fate.BACK if waited and person.condition is Condition.FREE else Fate.WAIT
    if person.condition is not Condition.FREE or person.pause or _has_help(person, helpers):
        return Fate.WAIT
    if stands_still(person):
        return Fate.WAIT  # Sobald sie weiterläuft, liest sie die Karte. Sonst hätten sie zwei.
    came = letter.delivered if letter and letter.delivered else out.since
    if now - max(came, person.since) < PATIENCE:
        return Fate.WAIT
    # Ohne Nachricht und ohne einen Zug seitdem endete das Programm, bevor es sie schrieb.
    return Fate.LEFT if letter or person.since > out.since else Fate.BACK


def has_given_up(terminal: Terminal, now: datetime) -> bool:
    """Dort kommt niemand mehr. So lange wie `fate` warten wir auf ein Terminal, das noch fehlt."""
    late = terminal.is_lost and now - terminal.since >= PATIENCE
    return late or terminal.trouble is Trouble.FAILED


def stands_still(person: Person) -> bool:
    """Was sie abgeholt hat, liest sie erst, wenn sie weiterläuft. Mehr soll nicht dazukommen."""
    marked = person.terminal is not None and person.terminal.marked is not None
    return marked or bool(person.untouched)


def _is_done_with(letter: Letter, person: Person, now: datetime) -> bool:
    if letter.delivered is None:
        return False
    return person.since > letter.delivered or now - letter.delivered >= PATIENCE


def _has_help(person: Person, helpers: Helpers) -> bool:
    """Ein Helfer arbeitet noch für sie: Sie ist nur scheinbar frei."""
    return any(
        each.ended is None and each.session in person.all_sessions for each in helpers.helpers
    )
