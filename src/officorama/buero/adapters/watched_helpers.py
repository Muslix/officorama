"""Die Quelle „Helfer“ am echten PC: Aufträge an Codex und Unteragenten von Claude."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from datetime import datetime

from officorama.buero.domain.helpers import (
    CodexUse,
    Helper,
    HelperKind,
    Helpers,
    in_one_sentence,
)
from officorama.buero.domain.offices import office_of
from officorama.buero.domain.readings import Limit, Limits, Offices, People, Person
from officorama.buero.ports.sources import Reading
from officorama.codex.application.following import CodexFollower
from officorama.codex.domain.entries import Level, Tokens
from officorama.codex.domain.entries import Limits as CodexLimits
from officorama.codex.domain.runs import Followed, Run
from officorama.last.domain.programs import CODEX
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.application.helping import Employer, HelperFollower
from officorama.sitzungen.domain.helper import Does, Stage, Subagent


class WatchedHelpers:
    name = "Helfer"
    interval = 2.0

    def __init__(
        self,
        codex: CodexFollower,
        subagents: HelperFollower,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        runs: Callable[[], Sequence[Run] | None],
        began: Callable[[], Mapping[str, datetime | None]],
    ) -> None:
        self._codex = codex
        self._subagents = subagents
        self._offices = offices
        self._people = people
        self._runs = runs
        """Welche Codex gerade laufen; `None`, wenn das niemand sieht."""
        self._began = began
        """Zu jeder laufenden Sitzung, seit wann ihr Prozess läuft."""

    def read(self) -> Reading[Helpers]:
        offices, began = self._offices(), self._began()
        employers = {
            session: (person, Employer(session, person.folder, began.get(session)))
            for person in self._people()
            for session in person.all_sessions
        }
        helping = self._subagents.look([employer for _, employer in employers.values()])
        look = self._codex.look(self._runs())
        inside = [
            (office.id, each)
            for each in look.jobs
            if (office := office_of(each.job.folder, offices))
        ]
        helpers = (
            *(_from_codex(office, each) for office, each in inside if not each.job.nested),
            *(
                _from_claude(employers[session][0], session, each)
                for session, each in helping.subagents
            ),
        )
        return Reading(
            Helpers(helpers, _used(inside), _limits(look.limits)),
            hint=_hint(look.unreadable or helping.unreadable, look.strange),
        )


def _hint(unreadable: bool, strange: bool) -> Sentence | None:
    if strange:
        return sentence("helper.strange_log")
    return sentence("helper.unreadable") if unreadable else None


def _used(jobs: Iterable[tuple[str, Followed]]) -> dict[str, CodexUse]:
    """Auch, was die Helfer von Codex selbst brauchen: Es geht vom selben Limit ab."""
    found: defaultdict[str, list[Followed]] = defaultdict(list)
    for office, each in jobs:
        found[office].append(each)
    return {
        office: CodexUse(
            jobs=sum(not each.job.nested for each in here),
            tokens=sum((each.job.tokens for each in here), Tokens()),
        )
        for office, here in found.items()
    }


def _limits(limits: CodexLimits | None) -> Limits | None:
    return limits and Limits(_limit(limits.week), _limit(limits.five_hours), limits.measured)


def _limit(level: Level | None) -> Limit | None:
    return level and Limit(level.percent, level.resets_at)


def _from_codex(office: str, followed: Followed) -> Helper:
    job, works = followed.job, followed.stage is Stage.WORKING
    return Helper(
        id=job.id,
        kind=HelperKind.CODEX,
        office=office,
        session=followed.session,
        name=CODEX,
        title=in_one_sentence(job.task),
        task=job.task,
        stage=followed.stage,
        does=job.does if works else Does.NOTHING,
        sentence=job.sentence if works else "",
        since=job.began,
        ended=followed.ended,
        tokens=job.tokens.total,
        model=job.model,
        effort=job.effort,
        folder=job.folder,
        result="" if works else job.result,
    )


def _from_claude(person: Person, session: str, agent: Subagent) -> Helper:
    works = agent.stage is Stage.WORKING
    return Helper(
        id=agent.id,
        kind=HelperKind.SUBAGENT,
        office=person.office,
        session=session,
        name=agent.about.kind,
        title=in_one_sentence(agent.about.title or agent.task),
        task=agent.task,
        stage=agent.stage,
        does=agent.does,
        sentence=agent.sentence or (sentence("doing.thinks") if works else ""),
        since=agent.began,
        ended=None if works else agent.last,
        tokens=agent.tokens,
        model=agent.model,
        effort=None,
        folder=person.folder,
        result=agent.result,
    )
