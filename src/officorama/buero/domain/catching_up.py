"""Wer hinter dem Hauptbranch zurückliegt und wer ihn einholen soll (docs/adr/0066). Hereinholen
muss ihn immer die Sitzung: Das Büro sagt es nur."""

from dataclasses import dataclass
from enum import StrEnum

from officorama.board.domain.card import Column, Contents
from officorama.board.domain.catching_up import CatchUp
from officorama.buero.domain.branches import BranchRow, Standing
from officorama.buero.domain.commits import is_working_there
from officorama.buero.domain.offices import nearest
from officorama.buero.domain.readings import Checkout, Person
from officorama.git.domain.drift import Drift, Lag


class Need(StrEnum):
    """Ob ein wartender Branch aufholen soll. Die Werte stehen so in der Schnittstelle."""

    POSSIBLE = "moeglich"
    DUE = "noetig"


class Stage(StrEnum):
    WAITING = "wartet"
    ASKED = "gebeten"
    LEFT = "liegen_geblieben"
    """Sie hat es gelesen und nichts daraus gemacht, oder es kam nie bei ihr an."""


class Hitch(StrEnum):
    """Warum gerade niemand an diesen Branch geht."""

    NOBODYS = "ohne_rolle"
    """Niemand weiß, wem er gehört."""
    AWAY = "nicht_da"
    BUSY = "nicht_frei"


@dataclass(frozen=True, slots=True)
class Turn:
    """Ein Branch in der Reihe."""

    branch: str
    who: str | None
    """Die Rolle oder die Person, der er gehört."""
    stage: Stage = Stage.WAITING
    hitch: Hitch | None = None
    waiting: int = 0
    """So viele Karten warten auf seine."""


def is_due(lag: Lag, after: int) -> bool:
    return lag.behind > after or bool(lag.conflicts)


def branch_of(person: Person, checkout: Checkout) -> str | None:
    """Der Branch im Worktree dieser Person. Im Hauptordner arbeiten oft mehrere: Dort gehört er
    niemandem."""
    return branch_in(person.folder, checkout) if is_working_there(person) else None


def branch_in(folder: str, checkout: Checkout) -> str | None:
    repository = checkout.repository
    place = nearest(folder, repository.worktrees, lambda each: each.folder)
    if place is None or place.main:
        return None
    found = (each.name for each in repository.branches if each.worktree == place.folder)
    return next(found, None)


def step_of(branch: str, drift: Drift, after: int) -> CatchUp | None:
    """`None`, wenn er nah genug am Hauptbranch ist oder ihn nicht hereinholen kann. Ist er dort
    schon angekommen, zählt er trotzdem: Wer dort weiterarbeitet, baute sonst auf altem Stand."""
    lag = drift.lags.get(branch)
    if lag is None or lag.unrelated or not is_due(lag, after):
        return None
    return CatchUp(branch, drift.main.name, lag.behind, lag.conflicts)


def need_of(row: BranchRow, after: int) -> Need | None:
    """Nur bei einem, an dem gerade niemand arbeitet und der noch in den Hauptbranch soll. Es
    zählt dessen neuester Stand, wie bei der Bitte: Der lokale hinkt oft hinterher."""
    lag = row.state.lag
    if row.standing is not Standing.WAITING or not row.state.branch.name:
        return None
    if lag is None or not lag.can_be_asked:
        return None
    return Need.DUE if is_due(lag, after) else Need.POSSIBLE


def cards_waiting(contents: Contents) -> dict[int, int]:
    """Je Karte, wie viele offene auf sie bauen, auch über andere offene hinweg. Eine fertige zählt
    mit: Solange ihr Branch nicht im Hauptbranch ist, fehlt er den anderen."""
    needs = {
        number: card.texts.needs
        for number, card in contents.cards.items()
        if card.column is not Column.DONE and not card.hidden
    }
    found: dict[int, int] = {}
    for number, first in needs.items():
        before, seen = list(first), {number}
        while before:
            if (each := before.pop()) not in seen:
                seen.add(each)
                found[each] = found.get(each, 0) + 1
                before += needs.get(each, ())
    return found
