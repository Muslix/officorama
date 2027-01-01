"""Was aus Meetings auf den Nutzer wartet: eine Änderung zum Entscheiden, und dass wieder eines
fällig ist (Spec 6). Beides eilt nicht."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime

from officorama.board.application.examining import MEASURES, value_in_words
from officorama.board.domain.meetings import awaits_lead
from officorama.board.domain.tally import Tally
from officorama.buero.domain.readings import Office
from officorama.buero.domain.rhythm import Rhythm, advice
from officorama.shared.language import Sentence, sentence
from officorama.team.domain.team import Team


@dataclass(frozen=True, slots=True)
class Proposal:
    """Alles, was der Nutzer für ein Ja oder Nein braucht."""

    number: int
    meeting: int | None
    """`None`: eine Arbeitsregel, die die Leitung vorschlägt. Ihre Nummer zählt für sich."""
    change: str
    roles: tuple[str, ...]
    """Leer: für alle."""
    measured: Sentence | None
    """Woran man sieht, ob sie hilft, und wie es bisher ist; `None`: Das misst niemand."""
    since: datetime
    by_lead: bool = False
    """Der Nutzer überlässt es der Leitung. Er kann ihr zuvorkommen."""


def proposal_in(board: Tally) -> Proposal | None:
    found = board.proposal
    if not (found and found.reform.rule and found.reform.since):
        return None
    reform, before = found.reform, found.before.counted
    measure = MEASURES[reform.measure] if reform.measure else reform.own
    return Proposal(
        reform.number,
        found.reform.rule.meeting,
        reform.change,
        found.reform.rule.roles,
        sentence(
            "rule.measured",
            measure=measure,
            per=reform.per or sentence("measure.card"),
            value=value_in_words(before.mean, reform.measure),
            count=before.count,
        ),
        found.reform.since,
        awaits_lead(reform, entrusted=board.lead_decides),
    )


def guidelines_in(board: Tally) -> Iterator[Proposal]:
    """Was die Leitung vorschlug, das Älteste zuerst."""
    for each in board.guidelines:
        if each.is_open:
            yield Proposal(each.number, None, each.text, each.roles, None, each.since)


def is_due(office: Office, team: Team | None, board: Tally, at: datetime) -> bool:
    """Zum Feierabend fragt schon der Feierabend selbst, und auf Knopfdruck fragt niemand."""
    if team is None or not office.roles.adopted or board.running_meeting:
        return False
    rhythm = office.meetings
    return rhythm in (Rhythm.TASKS, Rhythm.WEEK) and advice(rhythm, office.due, team, at).hold
