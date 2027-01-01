"""Was der Prüfer über Zahlen und Änderungen am Ablauf liest und einträgt."""

import math
from collections.abc import Iterable, Iterator, Sequence

from officorama.board.application.board import Board
from officorama.board.application.wordings import SHORT, cut
from officorama.board.domain.actors import Actor
from officorama.board.domain.measuring import TIMES, Measure, MeasuredCard
from officorama.board.domain.reforms import (
    VERDICTS,
    Average,
    Case,
    Half,
    Judged,
    ReformDraft,
    Side,
    Verdict,
)
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.shared.language import Say, Sentence, Value, sentence
from officorama.shared.moments import clock_of

CARDS = 10
"""So viele Karten nennt die Übersicht einzeln, die zuletzt fertigen."""
CASES = 40
"""So viele Fälle nennt eine Änderung, die neuesten."""

MEASURES = {
    Measure.DURATION: sentence("measure.duration"),
    Measure.WAITING: sentence("measure.waiting"),
    Measure.RUNNING: sentence("measure.running"),
    Measure.CHECKING: sentence("measure.checking"),
    Measure.USER: sentence("measure.user"),
    Measure.REOPENED: sentence("measure.reopened"),
    Measure.MESSAGES: sentence("measure.messages"),
    Measure.SPENT: sentence("measure.spent"),
    Measure.READ: sentence("measure.read"),
}
UNMEASURABLE = VERDICTS[Verdict.UNMEASURABLE]
_SIDES = {
    Side.BEFORE: sentence("measure.before"),
    Side.AFTER: sentence("measure.after"),
    Side.BETWEEN: sentence("measure.in_between"),
}


class NumberDesk:
    def __init__(self, board: Board, office: str, actor: Actor, say: Say) -> None:
        self._numbers = board.numbers
        self._office = office
        self._actor = actor
        self._say = say

    def look(self, number: int | None = None) -> str:
        numbers = self._numbers.look(self._office)
        if number is None:
            return "\n".join([*self._cards(numbers.cards), *self._reforms(numbers.reforms)])
        for found in numbers.reforms:
            if found.reform.number == number:
                return "\n".join(self._whole(found))
        raise RefusedError(Reason.NO_CHANGE, number=number)

    def propose(self, draft: ReformDraft) -> str:
        number = self._numbers.propose(self._office, draft, self._actor)
        return self._words("measure.proposed", number=str(number))

    def hint(self, number: int, text: str) -> str:
        self._numbers.hint(self._office, number, text, self._actor)
        return self._words("measure.hinted", number=str(number))

    def add_case(self, number: int, text: str, value: float) -> str:
        self._numbers.add_case(self._office, number, text, value, self._actor)
        return self.look(number)

    def leave_out(self, number: int, case: int, why: str) -> str:
        """Antwortet mit der ganzen Änderung: Das Urteil kann jetzt ein anderes sein."""
        self._numbers.leave_out(self._office, number, case, why, self._actor)
        return self.look(number)

    def _words(self, key: str, **values: Value) -> str:
        return self._say(sentence(key, **values))

    def _cards(self, cards: Sequence[MeasuredCard]) -> Iterator[str]:
        if not cards:
            yield self._words("measure.no_cards")
            return
        yield self._words("measure.cards", count=len(cards))
        for measure in Measure:
            values = [value for card in cards if (value := card.values[measure]) is not None]
            mean = math.fsum(values) / len(values) if values else None
            yield self._words(
                "measure.overall",
                measure=MEASURES[measure],
                value=self._value(mean, measure),
                count=len(values),
            )
        yield self._words("measure.latest")
        for card in cards[:CARDS]:
            known = (
                f"{self._say(MEASURES[measure])} {self._value(value, measure)}"
                for measure, value in card.values.items()
                if value is not None
            )
            facts = ", ".join(known) or self._say(UNMEASURABLE)
            yield f"{card.number} {cut(card.title, SHORT)}: {facts}"

    def _reforms(self, reforms: Iterable[Judged]) -> Iterator[str]:
        for found in reforms:
            yield self._words(
                "measure.reform",
                number=str(found.reform.number),
                change=found.reform.change,
                verdict=VERDICTS[found.verdict],
            )

    def _whole(self, found: Judged) -> Iterator[str]:
        reform = found.reform
        yield from self._reforms([found])
        if filed := reform.filed:
            yield self._words(
                "measure.filed",
                measure=filed.measure or self._say(UNMEASURABLE),
                before=filed.before or "–",
                after=filed.after or "–",
                verdict=filed.verdict or "–",
            )
        else:
            measure = MEASURES[reform.measure] if reform.measure else reform.own
            per = reform.per or self._say(sentence("measure.card"))
            since = clock_of(reform.since) if reform.since else ""
            yield self._words("measure.how", measure=measure, per=per, since=since)
            yield self._half("measure.half_before", found.before, reform.measure)
            yield self._half("measure.half_after", found.after, reform.measure)
        yield from map(self._say, found.remarks)
        for hint in reform.hints:
            yield self._words("measure.hint", text=hint.text)
        for case in found.cases[-CASES:]:
            yield self._case(case, reform.measure)
        if len(found.cases) > CASES:
            yield self._words("measure.more_cases", count=len(found.cases) - CASES)

    def _half(self, key: str, half: Half, measure: Measure | None) -> str:
        def said(average: Average) -> Sentence:
            value = self._value(average.mean, measure)
            return sentence("measure.average", value=value, count=average.count)

        if half.counted == half.everything:
            return self._words(key, value=said(half.counted))
        both = sentence("measure.both", counted=said(half.counted), all=said(half.everything))
        return self._words(key, value=both)

    def _case(self, case: Case, measure: Measure | None) -> str:
        row = self._words(
            "measure.case",
            number=str(case.id),
            side=_SIDES[case.side],
            text=cut(case.text, SHORT),
            value=self._value(case.value, measure),
        )
        if case.left_out is None:
            return row
        return self._words("measure.case_out", case=row, why=case.left_out.why)

    def _value(self, value: float | None, measure: Measure | None) -> str:
        return self._say(value_in_words(value, measure))


def value_in_words(value: float | None, measure: Measure | None) -> Sentence:
    if value is None:
        return UNMEASURABLE
    if measure in TIMES:
        # Abgerundet wie auf der Seite (`duration` in `amounts.mjs`).
        minutes = int(value // 60)
        if value and not minutes:
            return sentence("measure.under_a_minute")
        return sentence("measure.time", hours=minutes // 60, minutes=minutes % 60)
    if value == int(value) or value >= 1000:
        return sentence("measure.number", value=round(value))
    whole, _, tenth = f"{value:.1f}".partition(".")
    return sentence("measure.decimal", whole=whole, tenth=tenth)
