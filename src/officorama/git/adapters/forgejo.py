"""Fragt ein Forgejo nach einem Projekt, nur mit `GET` und einem Token, das nur lesen darf."""

from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Annotated
from urllib.parse import quote, urlsplit

from pydantic import BaseModel, BeforeValidator, Field, TypeAdapter, ValidationError

from officorama.git.adapters.web_calls import Answer, Line
from officorama.git.domain.refusals import ForgeError, KeyringError, LoginError
from officorama.git.domain.remote import Remote, is_token
from officorama.git.domain.requests import (
    Approval,
    Checks,
    CheckState,
    Desk,
    PullRequest,
    Run,
    judged,
)
from officorama.git.ports.forge import Forge
from officorama.shared.language import sentence

MOST = 20
"""So viele Pull Requests sehen wir uns an. Den Rest zählen wir nur. Jeder kostet zwei Anfragen, und
ein Server im Netz braucht für eine gern eine halbe Sekunde: Mehr schaffte er nie rechtzeitig."""
RUNS = 10


def _list(raw: object) -> object:
    """Forgejo schreibt statt einer leeren Liste manchmal `null`."""
    return [] if raw is None else raw


class _User(BaseModel):
    login: str = ""


class _Rights(BaseModel):
    push: bool = False


class _Repository(BaseModel):
    main: str = Field(alias="default_branch", default="")
    empty: bool = False
    rights: _Rights | None = Field(alias="permissions", default=None)


class _Project(BaseModel):
    id: int


class _Head(BaseModel):
    ref: str
    sha: str
    project: int = Field(alias="repo_id", default=0)


class _Request(BaseModel):
    number: int
    title: str
    user: _User | None = None
    draft: bool = False
    mergeable: bool = False
    created: datetime = Field(alias="created_at")
    head: _Head
    base: _Head
    asked: Annotated[list[_User | None], BeforeValidator(_list)] = Field(
        alias="requested_reviewers", default=[]
    )
    teams: Annotated[list[_Project | None], BeforeValidator(_list)] = Field(
        alias="requested_reviewers_teams", default=[]
    )


class _Review(BaseModel):
    user: _User | None = None
    state: str = ""
    dismissed: bool = False


class _Status(BaseModel):
    context: str = ""
    status: str = ""
    description: str = ""


class _Statuses(BaseModel):
    statuses: Annotated[list[_Status], BeforeValidator(_list)] = []


class _Message(BaseModel):
    message: str = ""


class _Commit(BaseModel):
    sha: str
    created: datetime
    commit: _Message


class Forgejo(Forge):
    def __init__(
        self,
        now: Callable[[], datetime],
        token: Callable[[str], str | None],
        line: Callable[..., Line] = Line,
    ) -> None:
        self._now = now
        self._token = token
        """Zu einem Server, was der Nutzer dafür hinterlegt hat. Wirft `KeyringError`."""
        self._line = line

    def look(self, remote: Remote) -> Desk:
        try:
            token = self._token(remote.server)
        except KeyringError as error:
            raise ForgeError(error.why) from None
        if token is None or not is_token(token):
            raise LoginError(sentence("forge.token_missing", server=remote.host), asked=False)
        server = urlsplit(remote.server)
        headers = {"Authorization": f"token {token}"}
        with self._line(f"{server.scheme}://{server.netloc}", headers, self._now) as line:
            return _Round(line, remote, f"{server.path}/api/v1").desk()


class _Round:
    """Alle Fragen zu einem Projekt, nacheinander über eine Verbindung."""

    def __init__(self, line: Line, remote: Remote, base: str) -> None:
        self._line = line
        self._remote = remote
        self._base = base
        self._project = f"repos/{quote(remote.owner)}/{quote(remote.name)}"

    def desk(self) -> Desk:
        repository = self._one(_Repository, self._project)
        login = self._login()
        requests, count = self._requests()
        return Desk(
            requests=tuple(self._request(each, login) for each in requests),
            open=count,
            ever=count > 0 or self._ever(),
            branch=repository.main if repository.main and not repository.empty else None,
            runs=() if repository.empty else tuple(self._runs(repository.main)),
            may_merge=repository.rights is not None and repository.rights.push,
        )

    def _login(self) -> str | None:
        """Darf das Token das nicht sagen, wissen wir nur nicht, wer den Nutzer fragt."""
        answer = self._line.get(f"{self._base}/user")
        if answer.status in (403, 404):
            return None
        return _read(_User, self._good(answer)).login or None

    def _requests(self) -> tuple[list[_Request], int]:
        found: dict[int, _Request] = {}
        page = 0
        while True:
            page += 1
            answer = self._ask(
                f"{self._project}/pulls?state=open&sort=newest&limit={MOST}&page={page}"
            )
            rows = _read(list[_Request], answer)
            found |= {each.number: each for each in rows}
            count = _total(answer)
            # Der Server darf weniger je Seite geben, als wir wollen.
            if not rows or len(found) >= min(count or MOST, MOST):
                break
        return list(found.values())[:MOST], max(count or 0, len(found))

    def _ever(self) -> bool:
        answer = self._ask(f"{self._project}/pulls?state=all&limit=1&page=1")
        return bool(_read(list[_Request], answer))

    def _request(self, raw: _Request, login: str | None) -> PullRequest:
        reviews = _read(
            list[_Review], self._ask(f"{self._project}/pulls/{raw.number}/reviews?limit=50")
        )
        asked = {each.login for each in raw.asked if each}
        return PullRequest(
            number=raw.number,
            title=raw.title,
            branch=raw.head.ref,
            author=raw.user.login or None if raw.user else None,
            created=raw.created,
            address=f"{self._remote.page}/pulls/{raw.number}",
            checks=self._checks(raw.head.sha),
            # Bei einem Entwurf sagt Forgejo immer, er lasse sich nicht zusammenführen.
            conflict=None if raw.draft else not raw.mergeable,
            approval=_approval(reviews, bool(asked or raw.teams)),
            draft=raw.draft,
            foreign=raw.head.project != raw.base.project,
            asked=login is not None and login in asked,
        )

    def _runs(self, branch: str) -> Iterable[Run]:
        only = "stat=false&verification=false&files=false"
        answer = self._ask(
            f"{self._project}/commits?sha={quote(branch, '')}&limit={RUNS}&page=1&{only}"
        )
        for each in _read(list[_Commit], answer)[:RUNS]:
            title = each.commit.message.partition("\n")[0]
            address = f"{self._remote.page}/commit/{quote(each.sha)}"
            yield Run(each.sha, title, each.created, address, self._checks(each.sha))

    def _checks(self, commit: str) -> Checks:
        """Seite für Seite: Die Summe unterscheidet nicht, was scheiterte und was jemand abbrach."""
        found: dict[str, CheckState] = {}
        page = 0
        while True:
            page += 1
            answer = self._ask(
                f"{self._project}/commits/{quote(commit, '')}/status?limit=50&page={page}"
            )
            rows = {each.context: _state(each) for each in _read(_Statuses, answer).statuses}
            new = rows.keys() - found.keys()
            found |= rows
            total = _total(answer)
            # Bringt eine Seite nichts Neues, zählt der Server mehr, als er zeigt.
            if not new or (total is not None and len(found) >= total):
                return judged(found.items())

    def _one[T: BaseModel](self, kind: type[T], path: str) -> T:
        return _read(kind, self._ask(path))

    def _ask(self, path: str) -> Answer:
        return self._good(self._line.get(f"{self._base}/{path}"))

    def _good(self, answer: Answer) -> Answer:
        host = self._remote.host
        match answer.status:
            case 200:
                return answer
            case 401:
                raise LoginError(sentence("forge.token_expired", server=host), asked=True)
            case 403:
                raise LoginError(sentence("forge.token_rights", server=host), asked=True)
            case 404:
                project = f"{self._remote.owner}/{self._remote.name}"
                raise ForgeError(sentence("forge.no_access", project=project))
            case status:
                raise ForgeError(sentence("forge.status", server=host, status=status))


_STATES = {
    **dict.fromkeys(("success", "warning", "skipped"), CheckState.GREEN),
    "pending": CheckState.RUNNING,
}


_CANCELLED = "Has been cancelled"
"""So sagt es Forgejo Actions, immer auf Englisch. Der Status ist derselbe wie bei einem Fehler."""


def _state(raw: _Status) -> CheckState:
    if raw.description == _CANCELLED:
        return CheckState.CANCELLED
    return _STATES.get(raw.status, CheckState.RED)


def _total(answer: Answer) -> int | None:
    said = answer.headers.get("X-Total-Count", "")
    return int(said) if said.isdecimal() else None


def _approval(reviews: Iterable[_Review], asked: bool) -> Approval | None:
    """Je Person zählt, was sie zuletzt entschied. Eine Ablehnung wiegt mehr als jede Freigabe."""
    last: dict[str, str] = {}
    for each in reviews:
        if each.state in ("APPROVED", "REQUEST_CHANGES") and not each.dismissed:
            last[each.user.login if each.user else ""] = each.state
    if "REQUEST_CHANGES" in last.values():
        return Approval.REFUSED
    if asked:
        return Approval.PENDING
    return Approval.GIVEN if last else None


def _read[T](kind: type[T], answer: Answer) -> T:
    try:
        return TypeAdapter(kind).validate_python(answer.json())
    except ValidationError:
        raise ForgeError(sentence("forge.unclear")) from None
