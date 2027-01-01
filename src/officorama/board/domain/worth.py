"""Ob sich die Meetings lohnen: nach je drei, was sie kosteten und wie viele der Änderungen daraus
halfen (docs/adr/0077-meeting-mit-moderator.md)."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta

from officorama.board.domain.former import is_filed
from officorama.board.domain.measuring import MeasuredCard
from officorama.board.domain.meetings import Meeting, Stage
from officorama.board.domain.reforms import Reform, Verdict, judged
from officorama.board.domain.rule import Standing

ROUNDS = 3


@dataclass(frozen=True, slots=True)
class Worth:
    rounds: tuple[Meeting, ...]
    """Die letzten vollen drei, das älteste zuerst."""
    helped: int = 0
    not_helped: int = 0
    open: int = 0
    """Noch nicht messbar. Das zählt weder als geholfen noch als nicht geholfen."""

    @property
    def is_measured(self) -> bool:
        return all(each.measured for each in self.rounds)

    @property
    def spent(self) -> int | None:
        """Alle zusammen, soweit messbar; `None`, wenn es bei keinem ging, und nie 0."""
        known = [each.spent for each in self.rounds if each.spent is not None]
        return sum(known) if known else None

    @property
    def unknown(self) -> int:
        """Bei so vielen ließ es sich nicht messen."""
        return sum(each.measured and each.spent is None for each in self.rounds)

    @property
    def in_vain(self) -> bool:
        """Keine half. Solange alle noch offen sind, weiß das niemand."""
        return not self.helped and (self.not_helped > 0 or not self.open)

    @property
    def is_declined(self) -> bool:
        return any(each.declined for each in self.rounds)

    @property
    def apart(self) -> timedelta:
        """So weit lagen sie im Schnitt auseinander."""
        return (self.rounds[-1].begun - self.rounds[0].begun) / (ROUNDS - 1)


def held_here(meetings: Iterable[Meeting]) -> list[Meeting]:
    """Gehaltene, das älteste zuerst. Was aus einer Datei von früher kam, leitete hier niemand: Es
    kostete nichts, das jemand messen könnte, und zählt nicht mit."""
    held = (each for each in meetings if each.stage is Stage.HELD and not is_filed(each))
    return sorted(held, key=lambda each: each.begun)


def worth_of(
    meetings: Iterable[Meeting], reforms: Sequence[Reform], cards: Sequence[MeasuredCard]
) -> Worth | None:
    """`None` vor dem dritten. Abgebrochene und die aus einer Datei zählen nicht."""
    held = held_here(meetings)
    full = len(held) // ROUNDS * ROUNDS
    if not full:
        return None
    rounds = tuple(held[full - ROUNDS : full])
    verdicts = [_verdict(each, reforms, cards) for each in rounds]
    return Worth(
        rounds,
        helped=verdicts.count(Verdict.HELPED),
        not_helped=verdicts.count(Verdict.NOT_HELPED),
        open=verdicts.count(Verdict.UNMEASURABLE),
    )


def _verdict(
    meeting: Meeting, reforms: Sequence[Reform], cards: Sequence[MeasuredCard]
) -> Verdict | None:
    """`None`, wenn es nichts zu beurteilen gibt und auch nie geben wird: Es schlug nichts vor, der
    Nutzer oder die Leitung lehnte ab, oder er beendete sie, bevor sie zu messen war."""
    reform = next((each for each in reforms if each.number == meeting.reform), None)
    if reform is None or reform.rule is None or reform.rule.standing is Standing.DECLINED:
        return None
    verdict = judged(reform, cards).verdict
    ended = reform.rule.standing is Standing.DROPPED
    return None if ended and verdict is Verdict.UNMEASURABLE else verdict
