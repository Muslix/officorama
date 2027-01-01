"""Was an einer Karte unter „Prüfen“ steht: wer sie prüft oder auf wen sie wartet
(docs/adr/0064-wer-prueft-und-wer-zurueckholt.md)."""

from collections.abc import Collection
from dataclasses import dataclass
from enum import StrEnum

from officorama.board.domain.actors import Actor
from officorama.board.domain.dispatch import Dispatch, checkers


class Stage(StrEnum):
    """Die Werte stehen so in der Schnittstelle."""

    CHECKS = "prueft"
    WAITS = "wartet"
    NOBODY = "niemand"


@dataclass(frozen=True, slots=True)
class Check:
    number: int
    stage: Stage
    names: tuple[str, ...] = ()
    """Wer sie hat oder als Nächstes haben könnte."""
    by_tester: bool = False
    tester_built: bool = False
    """Ein Tester hat selbst daran gebaut, und kein anderer Tester kann."""
    busy: bool = False
    """Von ihnen hat gerade niemand Zeit."""


def checks_of(
    dispatch: Dispatch, crew: Collection[Actor], spared: Collection[str], free: Collection[str]
) -> tuple[Check, ...]:
    """`crew` sind alle im Büro, `free` die Kennungen derer, die gerade nichts zu tun haben."""

    having = [
        Check(
            out.number,
            Stage.CHECKS,
            (out.to.name,),
            by_tester=out.to.tests,
            tester_built=out.tester_built and not out.to.tests,
        )
        for out in dispatch.out
        if out.checking
    ]
    waiting: list[Check] = []
    for card in dispatch.ready:
        if not card.checking:
            continue
        able = checkers(card.builders, crew, spared, with_lead=card.with_lead)
        by_tester = any(each.tests for each in able)
        waiting.append(
            Check(
                card.number,
                Stage.WAITS if able else Stage.NOBODY,
                tuple(each.name for each in able),
                by_tester=by_tester,
                tester_built=card.tester_built and not by_tester,
                busy=bool(able) and all(each.id not in free for each in able),
            )
        )
    return (*having, *waiting)
