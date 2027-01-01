"""GitHub, nachgestellt: was aus seinen Antworten wird, und was bei jeder Störung dasteht."""

import subprocess
from typing import Any

import pytest

from officorama.git.adapters import github
from officorama.git.adapters.github import GitHub, gh_token
from officorama.git.domain.refusals import ForgeError, LimitError, LoginError
from officorama.git.domain.remote import Remote, remote_of
from officorama.git.domain.requests import Approval, Checks, CheckState, Desk
from tests.unit.forge import NOON, TOKEN, Asked, FakeServer, Reply, serving, shown
from tests.unit.language import said

RED, GREEN, RUNNING = CheckState.RED, CheckState.GREEN, CheckState.RUNNING


def _remote() -> Remote:
    remote = remote_of("git@github.com:hafen/mondhafen.git")
    assert remote
    return remote


REMOTE = _remote()


def rollup(*checks: dict[str, Any], state: str = "SUCCESS", more: bool = False) -> dict[str, Any]:
    return {"state": state, "contexts": {"pageInfo": {"hasNextPage": more}, "nodes": [*checks]}}


def check(name: str, conclusion: str | None) -> dict[str, Any]:
    status = "COMPLETED" if conclusion else "IN_PROGRESS"
    return {"__typename": "CheckRun", "name": name, "status": status, "conclusion": conclusion}


def status(name: str, state: str) -> dict[str, Any]:
    return {"__typename": "StatusContext", "context": name, "state": state}


def request(number: int, checks: dict[str, Any] | None = None, **more: Any) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"Nummer {number}",
        "headRefName": f"zweig-{number}",
        "isCrossRepository": False,
        "isDraft": False,
        "createdAt": "2026-12-29T10:00:00Z",
        "mergeable": "MERGEABLE",
        "reviewDecision": None,
        "author": {"login": "hafenmeister"},
        "reviewRequests": {"nodes": []},
        "commits": {"nodes": [{"commit": {"statusCheckRollup": checks}}]},
        **more,
    }


def reply(
    *requests: dict[str, Any],
    count: int | None = None,
    end: str | None = None,
    ever: int = 9,
    runs: tuple[dict[str, Any], ...] = (),
    permission: str | None = "ADMIN",
) -> dict[str, Any]:
    return {
        "data": {
            "viewer": {"login": "ich"},
            "repository": {
                "viewerPermission": permission,
                "all": {"totalCount": ever},
                "pullRequests": {
                    "totalCount": len(requests) if count is None else count,
                    "pageInfo": {"hasNextPage": end is not None, "endCursor": end},
                    "nodes": [*requests],
                },
                "defaultBranchRef": {"name": "main", "target": {"history": {"nodes": [*runs]}}},
            },
        }
    }


def look(server: FakeServer) -> Desk:
    return GitHub(lambda: NOON, lambda: TOKEN, server=server.address).look(REMOTE)


def seen(body: dict[str, Any]) -> Desk:
    with serving(Reply(body)) as server:
        return look(server)


def refused(answer: Reply) -> ForgeError:
    with serving(answer) as server, pytest.raises(ForgeError) as caught:
        look(server)
    assert TOKEN not in str(caught.getrepr(style="native"))
    return caught.value


def test_one_question_that_changes_nothing() -> None:
    with serving(Reply(reply(request(7)))) as server:
        desk = look(server)
    [asked] = server.asked
    assert (asked.method, asked.path) == ("POST", "/graphql")
    assert asked.headers["Authorization"] == f"Bearer {TOKEN}"
    assert asked.body["query"].lstrip().startswith("query(")
    assert "mutation" not in asked.body["query"]
    assert (asked.body["variables"]["owner"], asked.body["variables"]["name"]) == (
        "hafen",
        "mondhafen",
    )
    [found] = desk.requests
    assert (found.number, found.title, found.branch, found.author, found.conflict) == (
        7,
        "Nummer 7",
        "zweig-7",
        "hafenmeister",
        False,
    )
    assert found.address == "https://github.com/hafen/mondhafen/pull/7"
    assert (desk.open, desk.ever, desk.branch, desk.may_merge) == (1, True, "main", True)


def test_a_project_without_any() -> None:
    desk = seen(reply(ever=0, permission="READ"))
    assert (desk.requests, desk.open, desk.ever, desk.may_merge) == ((), 0, False, False)


def test_a_project_without_a_commit() -> None:
    body = reply()
    body["data"]["repository"]["defaultBranchRef"] = None
    assert (seen(body).branch, seen(body).runs) == (None, ())


def test_it_turns_pages_but_not_forever() -> None:
    def pages(asked: Asked) -> Reply:
        start = int(asked.body["variables"]["after"] or 0)
        # Zwischen den Seiten kam einer dazu: Die 24 rückt auf die nächste.
        rows = [request(1000 - n) for n in range(max(start - 1, 0), start + 25)]
        return Reply(reply(*rows, count=130, end=str(start + 25)))

    with serving(pages) as server:
        desk = look(server)
    assert [each.body["variables"]["after"] for each in server.asked] == [None, "25"]
    assert [each.body["variables"]["runs"] for each in server.asked] == [10, 1]
    numbers = [each.number for each in desk.requests]
    assert numbers == list(range(1000, 950, -1))
    assert desk.open == 130


def test_what_the_checks_say() -> None:
    rows = (
        rollup(check("Tests", "SUCCESS"), check("Bau", "SKIPPED"), status("Netz", "SUCCESS")),
        rollup(check("Tests", None), check("Bau", "SUCCESS")),
        rollup(check("Tests", "FAILURE"), status("Netz", "ERROR"), check("Bau", None)),
        rollup(check("Tests", "CANCELLED"), check("Bau", "SUCCESS"), state="FAILURE"),
        rollup(status("Netz", "PENDING")),
        rollup(check("Tests", "TIMED_OUT")),
        None,
    )
    desk = seen(reply(*(request(n, each) for n, each in enumerate(rows))))
    assert [shown(each.checks) for each in desk.requests] == [
        Checks(GREEN),
        Checks(RUNNING),
        Checks(RED, ("Tests", "Netz")),
        Checks(CheckState.CANCELLED),
        Checks(RUNNING),
        Checks(RED, ("Tests",)),
        Checks(),
    ]


def test_more_checks_than_one_page_shows() -> None:
    unseen = rollup(check("Tests", "SUCCESS"), state="FAILURE", more=True)
    named = rollup(check("Tests", "FAILURE"), state="FAILURE", more=True)
    fine = rollup(check("Tests", "SUCCESS"), more=True)
    desk = seen(reply(request(1, unseen), request(2, named), request(3, fine)))
    assert [shown(each.checks) for each in desk.requests] == [
        Checks(RED),
        Checks(RED, ("Tests",)),
        Checks(GREEN),
    ]


def test_conflict_approval_draft_and_who_is_asked() -> None:
    me: dict[str, Any] = {"nodes": [{"requestedReviewer": {"login": "ich"}}]}
    team: dict[str, Any] = {"nodes": [{"requestedReviewer": {}}, {"requestedReviewer": None}]}
    desk = seen(
        reply(
            request(1, mergeable="CONFLICTING", reviewDecision="APPROVED"),
            request(2, mergeable="UNKNOWN", reviewDecision="CHANGES_REQUESTED", isDraft=True),
            request(3, reviewRequests=me, author=None),
            request(4, reviewRequests=team, isCrossRepository=True),
            request(5, reviewRequests=None, commits={"nodes": []}),
            request(6, reviewDecision="REVIEW_REQUIRED"),
        )
    )
    told = [(each.conflict, each.approval, each.draft, each.asked) for each in desk.requests]
    assert told == [
        (True, Approval.GIVEN, False, False),
        (None, Approval.REFUSED, True, False),
        (False, Approval.PENDING, False, True),
        (False, Approval.PENDING, False, False),
        (False, None, False, False),
        (False, Approval.PENDING, False, False),
    ]
    assert (desk.requests[2].author, desk.requests[3].foreign) == (None, True)


def test_the_last_commits_on_main() -> None:
    run = {
        "oid": "abc",
        "messageHeadline": "Kran",
        "committedDate": "2026-12-29T11:00:00Z",
        "statusCheckRollup": rollup(check("Tests", "FAILURE")),
    }
    [found] = seen(reply(runs=(run,))).runs
    assert (found.commit, found.title, shown(found.checks)) == (
        "abc",
        "Kran",
        Checks(RED, ("Tests",)),
    )
    assert found.address == "https://github.com/hafen/mondhafen/commit/abc"


def test_an_expired_login_says_what_to_do() -> None:
    error = refused(Reply({"message": "Bad credentials"}, status=401))
    assert isinstance(error, LoginError)
    assert error.asked
    assert "gh auth login" in said(error.why)


def test_the_limit_of_graphql_comes_with_status_200() -> None:
    body = {"errors": [{"type": "RATE_LIMITED"}]}
    reset = str(int(NOON.timestamp()) + 1800)
    error = refused(Reply(body, headers={"X-RateLimit-Reset": reset}))
    assert isinstance(error, LimitError)
    assert "bis 12:30 Uhr" in said(error.why)


@pytest.mark.parametrize(
    ("answer", "words"),
    [
        (Reply(status=403), "hafen/mondhafen gibt es dort nicht"),
        (
            Reply({"data": {"viewer": {}, "repository": None}, "errors": [{"type": "NOT_FOUND"}]}),
            "hafen/mondhafen gibt es dort nicht",
        ),
        (Reply(status=502), "Status 502"),
        (Reply({"data": None, "errors": [{"type": "ANDERES"}]}), "nicht zu verstehen"),
        (Reply({"data": {"viewer": 1}}), "nicht zu verstehen"),
        (Reply(raw=b"<html>"), "nicht zu verstehen"),
    ],
)
def test_other_troubles(answer: Reply, words: str) -> None:
    error = refused(answer)
    assert not isinstance(error, LoginError)
    assert words in said(error.why)


class _Gh:
    """Statt des echten `gh`."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, found: str | None = "/x/gh") -> None:
        self.commands: list[list[str]] = []
        self.answer: tuple[int, bytes] | Exception = (0, b"gho_abc\r\n")

        def which(_: str) -> str | None:
            return found

        monkeypatch.setattr(github.shutil, "which", which)
        monkeypatch.setattr(github.subprocess, "run", self._run)

    def _run(self, command: list[str], **_: object) -> subprocess.CompletedProcess[bytes]:
        self.commands.append(command)
        if isinstance(self.answer, Exception):
            raise self.answer
        code, out = self.answer
        return subprocess.CompletedProcess(command, code, out, b"")


def test_the_login_of_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    gh = _Gh(monkeypatch)
    assert gh_token() == "gho_abc"
    assert gh.commands == [["/x/gh", "auth", "token", "--hostname", "github.com"]]


def test_without_gh(monkeypatch: pytest.MonkeyPatch) -> None:
    _Gh(monkeypatch, found=None)
    with pytest.raises(LoginError) as caught:
        gh_token()
    assert "winget install GitHub.cli" in said(caught.value.why)
    assert not caught.value.asked


@pytest.mark.parametrize("answer", [(1, b""), (0, b""), (0, b"zwei Worte"), (0, "ü".encode())])
def test_gh_without_a_login(monkeypatch: pytest.MonkeyPatch, answer: tuple[int, bytes]) -> None:
    _Gh(monkeypatch).answer = answer
    with pytest.raises(LoginError) as caught:
        gh_token()
    assert "nicht bei GitHub angemeldet" in said(caught.value.why)


@pytest.mark.parametrize("error", [OSError(), subprocess.TimeoutExpired("gh", 8)])
def test_gh_that_does_not_answer(monkeypatch: pytest.MonkeyPatch, error: Exception) -> None:
    _Gh(monkeypatch).answer = error
    with pytest.raises(ForgeError) as caught:
        gh_token()
    assert not isinstance(caught.value, LoginError)
    assert "gh antwortet nicht" in said(caught.value.why)
