"""Was der Moderator eines Meetings liest und am Ende einträgt, und wie die Leitung über seinen
Vorschlag entscheidet, wo der Nutzer es ihr überlässt."""

from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import replace
from datetime import datetime

from officorama.board.application.board import Board
from officorama.board.application.examining import NumberDesk
from officorama.board.application.wordings import named
from officorama.board.domain.actors import Actor
from officorama.board.domain.meetings import Conclusion, after_look
from officorama.board.domain.observations import Observation
from officorama.board.domain.reforms import VERDICTS, Judged
from officorama.board.domain.rule import Decision, Standing
from officorama.board.domain.wording import as_sentence
from officorama.shared.language import Say, Value, sentence
from officorama.shared.moments import clock_of

MOST = 40
"""So viele Beiträge nennt es, die neuesten. Mehr liest auch ein Mensch in keinem Meeting."""


class MeetingDesk:
    def __init__(
        self,
        board: Board,
        office: str,
        actor: Actor,
        say: Say,
        now: Callable[[], datetime],
        today: Callable[[str], str],
    ) -> None:
        """`today`: wie eine Rolle heute heißt."""
        self._board = board
        self._office = office
        self._actor = actor
        self._say = say
        self._now = now
        self._today = today
        self._numbers = NumberDesk(board, office, actor, say)

    def agenda(self) -> str:
        """Alles, was er braucht. Ganze Protokolle liest er nicht."""
        agenda = self._board.meetings.agenda(self._office)
        return "\n".join(
            [
                self._words("meeting.head", number=str(agenda.meeting.number)),
                self._numbers.look(),
                *self._looks(agenda.looks),
                *self._contributions(agenda.observations),
                self._words("meeting.how"),
            ]
        )

    def conclude(self, wanted: Conclusion, closing: Iterable[tuple[int, str]]) -> str:
        looks = self._board.meetings.agenda(self._office).looks
        wanted = replace(wanted, roles=tuple(map(self._today, wanted.roles)))
        _, proposal = self._board.meetings.conclude(self._office, wanted, closing, self._actor)
        lines = [self._words("meeting.done")]
        lines += (self._came_of(found) for found in looks)
        if proposal:
            by_lead = self._board.meetings.for_lead(self._office)
            key = "meeting.done_for_lead" if by_lead else "meeting.done_proposed"
            lines.append(self._words(key, number=str(proposal.number)))
        return "\n".join(lines)

    def is_asked(self) -> bool:
        """Ob diese Sitzung über einen Vorschlag entscheiden soll."""
        return self._actor.leads and self._board.meetings.for_lead(self._office) is not None

    def proposal(self) -> str:
        """Alles, was die Leitung für ein Ja oder Nein braucht."""
        meetings = self._board.meetings
        reform = meetings.for_lead(self._office) if self._actor.leads else None
        if reform is None or reform.rule is None:
            return self._words("meeting.nothing_to_decide")
        rule = reform.rule
        roles = ", ".join(rule.roles) or self._words("meeting.everyone")
        known = self._board.observing.every(self._office)
        return "\n".join(
            [
                self._words("meeting.decide", number=str(rule.meeting), roles=roles),
                self._numbers.look(reform.number),
                *self._came_out(rule.meeting),
                *self._rows([each for each in known if each.number in rule.sources]),
                self._words("meeting.how_to_decide", number=str(reform.number)),
            ]
        )

    def decide(
        self, number: int, good: bool, change: str, roles: Sequence[str] | None, reason: str
    ) -> str:
        decision = Decision.CONFIRM if good else Decision.DECLINE
        reform = self._board.meetings.decide(
            self._office, number, decision, self._actor, change=change, roles=roles, reason=reason
        )
        key = "meeting.agreed" if good else "meeting.declined"
        return self._words(key, number=str(number), change=as_sentence(reform.change))

    def _came_out(self, number: int) -> Iterator[str]:
        """Was der Moderator damals dazu schrieb."""
        for each in self._board.meetings.every(self._office):
            if each.number == number:
                yield self._words("meeting.said_then", text=each.summary)
                if each.conflicts:
                    yield self._words("meeting.disagreed", text=each.conflicts)

    def _looks(self, looks: Sequence[Judged]) -> Iterator[str]:
        if not looks:
            yield self._words("meeting.no_looks")
            return
        yield self._words("meeting.looks")
        for found in looks:
            yield self._numbers.look(found.reform.number)

    def _contributions(self, observations: Sequence[Observation]) -> Iterator[str]:
        if not observations:
            yield self._words("meeting.no_contributions")
            return
        yield self._words("meeting.contributions")
        if len(observations) > MOST:
            yield self._words("desk.workflow_older", count=len(observations) - MOST)
        yield from self._rows(observations[-MOST:])

    def _rows(self, observations: Iterable[Observation]) -> Iterator[str]:
        for each in observations:
            yield self._row(each.number, each.by, each.at, each.text, each.proof)
            for voice in each.voices:
                yield self._row(each.number, voice.by, voice.at, voice.text, voice.proof)

    def _row(self, number: int, by: Actor, at: datetime, text: str, proof: str) -> str:
        place: dict[str, Value] = {
            "number": str(number),
            "when": clock_of(at.astimezone(self._now().tzinfo)),
            "who": by.role or named(by),
            "text": text,
        }
        if proof:
            return self._words("meeting.row_proof", **place, proof=proof)
        return self._words("meeting.row", **place)

    def _came_of(self, found: Judged) -> str:
        rule = after_look(found, self._actor, self._now()).rule
        standing = rule.standing if rule else Standing.VALID
        return self._words(
            _CAME_OF[standing],
            number=str(found.reform.number),
            verdict=VERDICTS[found.verdict],
        )

    def _words(self, key: str, **values: Value) -> str:
        return self._say(sentence(key, **values))


_CAME_OF = {
    Standing.VALID: "meeting.stays",
    Standing.FIRM: "meeting.firm",
    Standing.DROPPED: "meeting.dropped",
}
