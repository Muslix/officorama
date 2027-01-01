"""Fragt GitHub nach einem Projekt: eine einzige Abfrage, die nichts ändern kann.

Angemeldet wird mit dem, was `gh` schon hat. Das Büro merkt es sich nicht.
"""

import shutil
import subprocess
from collections.abc import Callable, Iterable
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, BeforeValidator, Field, ValidationError

from officorama.git.adapters.web_calls import Answer, Line, limited
from officorama.git.domain.refusals import ForgeError, LoginError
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

SERVER = "https://api.github.com"
PAGE = 25
MOST = 50
"""So viele Pull Requests sehen wir uns an. Den Rest zählen wir nur."""
RUNS = 10
GH_PATIENCE = 8.0
_NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_MAY_MERGE = ("ADMIN", "MAINTAIN", "WRITE")

_CHECKS = """
statusCheckRollup { state contexts(first: 100) { pageInfo { hasNextPage } nodes {
  __typename ... on CheckRun { name status conclusion } ... on StatusContext { context state }
} } }
"""
_QUESTION = (
    """
query($owner: String!, $name: String!, $first: Int!, $after: String, $runs: Int!) {
  viewer { login }
  repository(owner: $owner, name: $name) {
    viewerPermission
    all: pullRequests { totalCount }
    pullRequests(states: OPEN, first: $first, after: $after,
                 orderBy: {field: CREATED_AT, direction: DESC}) {
      totalCount
      pageInfo { hasNextPage endCursor }
      nodes {
        number title headRefName isCrossRepository isDraft createdAt mergeable reviewDecision
        author { login }
        reviewRequests(first: 20) { nodes { requestedReviewer { ... on User { login } } } }
        commits(last: 1) { nodes { commit { """
    + _CHECKS
    + """ } } }
      }
    }
    defaultBranchRef { name target { ... on Commit { history(first: $runs) { nodes {
      oid messageHeadline committedDate """
    + _CHECKS
    + """ } } } } }
  }
}
"""
)


def gh_token() -> str:
    """Wirft `LoginError`, wenn `gh` fehlt oder niemand angemeldet ist."""
    program = shutil.which("gh")
    if program is None:
        raise LoginError(sentence("forge.gh_missing"), asked=False)
    try:
        found = subprocess.run(  # noqa: S603 (fester Befehl, keine Shell)
            [program, "auth", "token", "--hostname", "github.com"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=GH_PATIENCE,
            check=False,
            creationflags=_NO_WINDOW,
        )
    except OSError, subprocess.TimeoutExpired:
        raise ForgeError(sentence("forge.gh_silent")) from None
    token = found.stdout.decode("ascii", errors="replace").strip()
    if found.returncode or not is_token(token):
        raise LoginError(sentence("forge.gh_signed_out"), asked=False)
    return token


def _list(raw: object) -> object:
    """GitHub lässt Einträge `null`, die wir nicht sehen dürfen."""
    return [] if raw is None else raw


class _Page(BaseModel):
    more: bool = Field(alias="hasNextPage")
    end: str | None = Field(alias="endCursor", default=None)


class _Check(BaseModel):
    kind: str = Field(alias="__typename")
    name: str = ""
    status: str = ""
    conclusion: str | None = None
    context: str = ""
    state: str = ""


class _Contexts(BaseModel):
    page: _Page = Field(alias="pageInfo")
    nodes: Annotated[list[_Check | None], BeforeValidator(_list)]


class _Rollup(BaseModel):
    state: str
    contexts: _Contexts


class _Commit(BaseModel):
    rollup: _Rollup | None = Field(alias="statusCheckRollup", default=None)


class _Logged(_Commit):
    oid: str
    title: str = Field(alias="messageHeadline")
    at: datetime = Field(alias="committedDate")


class _Login(BaseModel):
    login: str | None = None


class _Asked(BaseModel):
    who: _Login | None = Field(alias="requestedReviewer", default=None)


class _Nodes[T](BaseModel):
    nodes: Annotated[list[T], BeforeValidator(_list)]


class _Head(BaseModel):
    commit: _Commit


class _Request(BaseModel):
    number: int
    title: str
    branch: str = Field(alias="headRefName")
    foreign: bool = Field(alias="isCrossRepository")
    draft: bool = Field(alias="isDraft")
    created: datetime = Field(alias="createdAt")
    mergeable: str
    decision: str | None = Field(alias="reviewDecision")
    author: _Login | None
    asked: _Nodes[_Asked] | None = Field(alias="reviewRequests")
    commits: _Nodes[_Head]


class _Requests(BaseModel):
    count: int = Field(alias="totalCount")
    page: _Page = Field(alias="pageInfo")
    nodes: list[_Request]


class _Count(BaseModel):
    count: int = Field(alias="totalCount")


class _Target(BaseModel):
    history: _Nodes[_Logged]


class _Branch(BaseModel):
    name: str
    target: _Target


class _Repository(BaseModel):
    permission: str | None = Field(alias="viewerPermission")
    all: _Count
    requests: _Requests = Field(alias="pullRequests")
    main: _Branch | None = Field(alias="defaultBranchRef")


class _Data(BaseModel):
    viewer: _Login
    repository: _Repository | None = None


class _Complaint(BaseModel):
    type: str = ""


class _Reply(BaseModel):
    data: _Data | None = None
    errors: list[_Complaint] = []


class GitHub(Forge):
    def __init__(
        self,
        now: Callable[[], datetime],
        token: Callable[[], str] = gh_token,
        line: Callable[..., Line] = Line,
        server: str = SERVER,
    ) -> None:
        self._now = now
        self._token = token
        self._line = line
        self._server = server

    def look(self, remote: Remote) -> Desk:
        headers = {"Authorization": f"Bearer {self._token()}"}
        with self._line(self._server, headers, self._now) as line:
            first = page = self._page(line, remote, None)
            found = list(first.repository.requests.nodes)
            while page.repository.requests.page.more and len(found) < MOST:
                page = self._page(line, remote, page.repository.requests.page.end)
                found += page.repository.requests.nodes
        repository = first.repository
        # Kommt zwischen zwei Seiten einer dazu, stünde sonst einer doppelt da.
        once = {each.number: each for each in found}
        return Desk(
            requests=tuple(_request(each, remote, first.login) for each in once.values()),
            open=max(repository.requests.count, len(once)),
            ever=repository.all.count > 0,
            branch=repository.main.name if repository.main else None,
            runs=tuple(_runs(repository.main, remote)),
            may_merge=repository.permission in _MAY_MERGE,
        )

    def _page(self, line: Line, remote: Remote, after: str | None) -> _Seen:
        wanted = {
            "owner": remote.owner,
            "name": remote.name,
            "first": PAGE,
            "after": after,
            "runs": 1 if after else RUNS,
        }
        answer = line.post("/graphql", {"query": _QUESTION, "variables": wanted})
        return self._understood(answer, remote)

    def _understood(self, answer: Answer, remote: Remote) -> _Seen:
        if answer.status == 401:
            raise LoginError(sentence("forge.gh_expired"), asked=True)
        if answer.status == 403:
            raise ForgeError(sentence("forge.no_access", project=_named(remote)))
        if answer.status != 200:
            raise ForgeError(sentence("forge.status", server="GitHub", status=answer.status))
        try:
            reply = _Reply.model_validate(answer.json())
        except ValidationError:
            raise ForgeError(sentence("forge.unclear")) from None
        if any(each.type == "RATE_LIMITED" for each in reply.errors):
            raise limited(answer.headers, "GitHub", self._now())
        if reply.data and reply.data.repository:
            return _Seen(reply.data.viewer.login, reply.data.repository)
        if any(each.type in ("NOT_FOUND", "FORBIDDEN") for each in reply.errors):
            raise ForgeError(sentence("forge.no_access", project=_named(remote)))
        raise ForgeError(sentence("forge.unclear"))


class _Seen:
    def __init__(self, login: str | None, repository: _Repository) -> None:
        self.login = login
        self.repository = repository


def _named(remote: Remote) -> str:
    return f"{remote.owner}/{remote.name}"


_DECISIONS = {
    "APPROVED": Approval.GIVEN,
    "CHANGES_REQUESTED": Approval.REFUSED,
    "REVIEW_REQUIRED": Approval.PENDING,
}
_CONFLICTS = {"CONFLICTING": True, "MERGEABLE": False}


def _request(raw: _Request, remote: Remote, login: str | None) -> PullRequest:
    asked = [each.who.login for each in (raw.asked.nodes if raw.asked else []) if each.who]
    decision = _DECISIONS.get(raw.decision or "")
    head = raw.commits.nodes[0].commit if raw.commits.nodes else _Commit()
    return PullRequest(
        number=raw.number,
        title=raw.title,
        branch=raw.branch,
        author=raw.author.login if raw.author else None,
        created=raw.created,
        address=f"{remote.page}/pull/{raw.number}",
        checks=_checks(head.rollup),
        conflict=_CONFLICTS.get(raw.mergeable),
        approval=decision or (Approval.PENDING if asked else None),
        draft=raw.draft,
        foreign=raw.foreign,
        asked=login is not None and login in asked,
    )


def _runs(main: _Branch | None, remote: Remote) -> Iterable[Run]:
    for each in main.target.history.nodes if main else ():
        address = f"{remote.page}/commit/{each.oid}"
        yield Run(each.oid, each.title, each.at, address, _checks(each.rollup))


_CONCLUSIONS = {
    **dict.fromkeys(("SUCCESS", "NEUTRAL", "SKIPPED"), CheckState.GREEN),
    **dict.fromkeys(("CANCELLED", "STALE"), CheckState.CANCELLED),
}
_STATES = {
    "SUCCESS": CheckState.GREEN,
    **dict.fromkeys(("PENDING", "EXPECTED"), CheckState.RUNNING),
}


def _checks(rollup: _Rollup | None) -> Checks:
    if rollup is None:
        return Checks()
    seen = judged(map(_check, filter(None, rollup.contexts.nodes)))
    if rollup.contexts.page.more and seen.state is not CheckState.RED:
        # Mehr als hundert: Was wir nicht einzeln sehen, sagt nur die Summe.
        return Checks(_STATES.get(rollup.state, CheckState.RED))
    return seen


def _check(raw: _Check) -> tuple[str, CheckState]:
    if raw.kind == "StatusContext":
        return raw.context, _STATES.get(raw.state, CheckState.RED)
    if raw.status != "COMPLETED":
        return raw.name, CheckState.RUNNING
    return raw.name, _CONCLUSIONS.get(raw.conclusion or "", CheckState.RED)
