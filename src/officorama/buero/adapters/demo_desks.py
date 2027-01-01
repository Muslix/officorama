"""Ein erfundenes Forgejo für die Vorführung. Hier geht nichts ins Netz, und jedes Token gilt."""

from collections.abc import Callable
from datetime import datetime, timedelta

from officorama.buero.adapters.demo_branches import MAIN, commit_id
from officorama.buero.adapters.demo_script import Script, ScriptForge, ScriptRequest, ScriptRun
from officorama.buero.adapters.office_desks import OfficeDesks
from officorama.buero.domain.readings import Office
from officorama.git.application.desks import Desks
from officorama.git.application.passing_keyring import PassingKeyring
from officorama.git.domain.refusals import LoginError
from officorama.git.domain.remote import Remote, Service, remote_of
from officorama.git.domain.requests import Checks, Desk, PullRequest, Run
from officorama.shared.language import sentence


class _DemoForge:
    def __init__(self, script: Script, keyring: PassingKeyring) -> None:
        self._begin = script.begin
        self._keyring = keyring
        self._projects = {
            remote: office.forge
            for office in script.offices
            if office.forge and (remote := remote_of(office.forge.origin))
        }

    def look(self, remote: Remote) -> Desk:
        if self._keyring.read(remote.server) is None:
            raise LoginError(sentence("forge.token_missing", server=remote.host), asked=False)
        project = self._projects[remote]
        return Desk(
            requests=tuple(self._request(each, remote) for each in project.requests),
            open=len(project.requests),
            ever=True,
            branch=MAIN,
            runs=tuple(self._run(each, remote) for each in project.runs),
            may_merge=True,
        )

    def _request(self, row: ScriptRequest, remote: Remote) -> PullRequest:
        return PullRequest(
            number=row.number,
            title=row.title,
            branch=row.branch,
            author=row.author,
            created=self._at(row.hours_ago),
            address=f"{remote.page}/pulls/{row.number}",
            checks=Checks(row.checks, row.failed),
            conflict=row.conflict,
            approval=row.approval,
            draft=row.draft,
            foreign=row.foreign,
            asked=row.asked,
        )

    def _run(self, row: ScriptRun, remote: Remote) -> Run:
        commit = commit_id(f"{remote.name}-{row.hours_ago}")
        address = f"{remote.page}/commit/{commit}"
        checks = Checks(row.checks, row.failed)
        return Run(commit, row.title, self._at(row.hours_ago), address, checks)

    def _at(self, hours_ago: float) -> datetime:
        return self._begin - timedelta(hours=hours_ago)


def demo_desks(script: Script, now: Callable[[], datetime]) -> OfficeDesks:
    keyring = PassingKeyring()
    projects: dict[str, ScriptForge] = {
        office.folder: office.forge for office in script.offices if office.forge
    }

    def origin(office: Office) -> str | None:
        found = projects.get(office.folder)
        return found.origin if found else None

    return OfficeDesks(Desks({Service.FORGEJO: _DemoForge(script, keyring)}, keyring, now), origin)
