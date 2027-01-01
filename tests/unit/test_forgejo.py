"""Ein Forgejo, nachgestellt: seine Antworten, seine Seiten und jede Störung."""

import re
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from officorama.git.adapters.forgejo import Forgejo
from officorama.git.domain.refusals import ForgeError, KeyringError, LimitError, LoginError
from officorama.git.domain.remote import remote_of
from officorama.git.domain.requests import Approval, Checks, CheckState, Desk, broken
from officorama.shared.language import sentence
from tests.unit.forge import NOON, TOKEN, Asked, FakeServer, Reply, serving, shown
from tests.unit.language import said

RED, GREEN, RUNNING = CheckState.RED, CheckState.GREEN, CheckState.RUNNING
HERE = "/api/v1/repos/hafen/mond"


def request(number: int, **more: Any) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"Nummer {number}",
        "user": {"login": "hafenmeister"},
        "draft": False,
        "mergeable": True,
        "created_at": "2026-12-29T11:00:00+01:00",
        "head": {"ref": f"zweig-{number}", "sha": f"s{number}", "repo_id": 5},
        "base": {"ref": "main", "sha": "m", "repo_id": 5},
        "requested_reviewers": None,
        "requested_reviewers_teams": None,
        **more,
    }


def status(context: str, state: str, description: str = "") -> dict[str, Any]:
    return {"context": context, "status": state, "description": description}


class Harbour:
    """Was auf dem Server liegt."""

    def __init__(self, *requests: dict[str, Any]) -> None:
        self.repository: dict[str, Any] = {
            "default_branch": "main",
            "empty": False,
            "permissions": {"admin": False, "push": True, "pull": True},
        }
        self.requests = list(requests)
        self.closed = 0
        self.largest = 50
        """Mehr gibt der Server je Seite nicht, was auch immer man will."""
        self.counts = True
        self.reviews: dict[int, list[dict[str, Any]]] = {}
        self.statuses: dict[str, list[dict[str, Any]]] = {}
        self.hidden = 0
        """So viele Status zählt der Server mit, ohne sie je zu zeigen."""
        self.commits: list[dict[str, Any]] = []
        self.instead: dict[str, Reply] = {}
        """Zu einem Pfad etwas anderes."""

    def __call__(self, asked: Asked) -> Reply:
        parts = urlsplit(asked.path)
        path = parts.path
        query = {name: values[0] for name, values in parse_qs(parts.query).items()}
        if path in self.instead:
            return self.instead[path]
        if path == "/api/v1/user":
            return Reply({"login": "ich"})
        if path == HERE:
            return Reply(self.repository)
        if path == f"{HERE}/pulls":
            return self._listed(query)
        if path == f"{HERE}/commits":
            return Reply(self.commits)
        if found := re.fullmatch(f"{HERE}/pulls/(\\d+)/reviews", path):
            return Reply(self.reviews.get(int(found[1]), []))
        if found := re.fullmatch(f"{HERE}/commits/(\\w+)/status", path):
            return self._checked(found[1], query)
        return Reply(status=404)

    def _checked(self, commit: str, query: dict[str, str]) -> Reply:
        """Wie Forgejo: `total_count` zählt alle, `statuses` ist nur eine Seite davon."""
        rows = self.statuses.get(commit)
        if rows is None:
            return Reply({"state": "pending", "total_count": 0, "statuses": None})
        size = min(int(query["limit"]), self.largest)
        start = (int(query.get("page", "1")) - 1) * size
        shown = rows[start : start + size]
        return Reply(
            {"state": "failure", "total_count": len(rows) + self.hidden, "statuses": shown},
            headers={"X-Total-Count": str(len(rows) + self.hidden)} if self.counts else {},
        )

    def _listed(self, query: dict[str, str]) -> Reply:
        if query["state"] == "all":
            everything = [*self.requests, *(request(n) for n in range(self.closed))]
            return Reply(everything[: int(query["limit"])])
        size = min(int(query["limit"]), self.largest)
        start = (int(query["page"]) - 1) * size
        headers = {"X-Total-Count": str(len(self.requests))} if self.counts else {}
        return Reply(self.requests[start : start + size], headers=headers)


def look(server: FakeServer, token: Callable[[str], str | None] = lambda _: TOKEN) -> Desk:
    remote = remote_of(f"{server.address}/hafen/mond.git")
    assert remote
    return Forgejo(lambda: NOON, token).look(remote)


def seen(harbour: Harbour) -> Desk:
    with serving(harbour) as server:
        desk = look(server)
    assert {each.method for each in server.asked} == {"GET"}
    return desk


def refused(answer: Callable[[Asked], Reply] | Reply) -> ForgeError:
    with serving(answer) as server, pytest.raises(ForgeError) as caught:
        look(server)
    assert TOKEN not in str(caught.getrepr(style="native"))
    return caught.value


def test_a_pull_request_with_everything() -> None:
    harbour = Harbour(request(7))
    harbour.statuses["s7"] = [
        status("Tests", "failure", "Failing after 1m2s"),
        status("Bau", "success"),
        status("Stil", "pending"),
    ]
    with serving(harbour) as server:
        desk = look(server)
    assert {each.headers["Authorization"] for each in server.asked} == {f"token {TOKEN}"}
    [found] = desk.requests
    assert (found.title, found.branch, found.author) == ("Nummer 7", "zweig-7", "hafenmeister")
    assert found.address == f"{server.address}/hafen/mond/pulls/7"
    assert shown(found.checks) == Checks(RED, ("Tests",))
    assert (found.conflict, found.approval, found.asked, found.foreign) == (
        False,
        None,
        False,
        False,
    )
    assert (desk.open, desk.ever, desk.branch, desk.may_merge) == (1, True, "main", True)


def test_a_project_that_merges_without_any() -> None:
    desk = seen(Harbour())
    assert (desk.requests, desk.open, desk.ever) == ((), 0, False)


def test_a_project_whose_requests_are_all_closed() -> None:
    harbour = Harbour()
    harbour.closed = 3
    assert (seen(harbour).open, seen(harbour).ever) == (0, True)


def test_an_empty_project() -> None:
    harbour = Harbour()
    harbour.repository = {"default_branch": "main", "empty": True}
    desk = seen(harbour)
    assert (desk.branch, desk.runs, desk.may_merge) == (None, (), False)


@pytest.mark.parametrize("counts", [True, False])
@pytest.mark.parametrize("largest", [10, 50])
def test_many_come_in_pages(largest: int, counts: bool) -> None:
    harbour = Harbour(*(request(n) for n in range(70, 0, -1)))
    harbour.largest, harbour.counts = largest, counts
    desk = seen(harbour)
    assert [each.number for each in desk.requests] == list(range(70, 50, -1))
    # Sagt der Server nicht, wie viele es sind, zählen wir nur, was wir sehen.
    assert desk.open == (70 if counts else 20)


def test_a_count_that_is_too_high_does_not_loop() -> None:
    harbour = Harbour(request(1))
    listed = harbour._listed  # pyright: ignore[reportPrivateUsage]
    harbour._listed = lambda query: Reply(listed(query).body, headers={"X-Total-Count": "9"})  # pyright: ignore[reportPrivateUsage]
    assert len(seen(harbour).requests) == 1


def test_draft_conflict_foreign_and_no_account() -> None:
    copied = {"ref": "main", "sha": "k", "repo_id": 6}
    desk = seen(
        Harbour(
            request(1, draft=True, mergeable=False),
            request(2, mergeable=False, user=None),
            request(3, head=copied, user={"login": ""}),
        )
    )
    told = [(each.conflict, each.draft, each.foreign, each.author) for each in desk.requests]
    assert told == [
        (None, True, False, "hafenmeister"),
        (True, False, False, None),
        (False, False, True, None),
    ]


def review(who: str | None, state: str, **more: Any) -> dict[str, Any]:
    return {"user": {"login": who} if who else None, "state": state, **more}


def test_who_approved() -> None:
    harbour = Harbour(
        *(request(n) for n in range(1, 6)),
        request(6, requested_reviewers=[{"login": "ich"}, None]),
        request(7, requested_reviewers_teams=[{"id": 1}]),
    )
    harbour.reviews = {
        1: [review("a", "APPROVED")],
        2: [review("a", "APPROVED"), review("b", "REQUEST_CHANGES")],
        3: [review("a", "REQUEST_CHANGES"), review("a", "APPROVED")],
        4: [review("a", "REQUEST_CHANGES", dismissed=True), review(None, "COMMENT")],
        5: [review(None, "APPROVED")],
        7: [review("a", "APPROVED")],
    }
    desk = seen(harbour)
    assert [each.approval for each in desk.requests] == [
        Approval.GIVEN,
        Approval.REFUSED,
        Approval.GIVEN,
        None,
        Approval.GIVEN,
        Approval.PENDING,
        Approval.PENDING,
    ]
    assert [each.number for each in desk.requests if each.asked] == [6]


def test_the_last_commits_on_main() -> None:
    harbour = Harbour()
    harbour.repository["default_branch"] = "haupt/zweig"
    harbour.commits = [
        {"sha": f"c{n}", "created": "2026-12-29T11:00:00Z", "commit": {"message": "Kran\n\nMehr"}}
        for n in range(12)
    ]
    harbour.statuses = {
        "c0": [status("a", "error")],
        "c1": [status("a", "success"), status("b", "pending")],
        "c2": [status("a", "warning"), status("b", "skipped")],
    }
    with serving(harbour) as server:
        desk = look(server)
    assert len(desk.runs) == 10
    assert (desk.runs[0].title, desk.runs[0].address) == (
        "Kran",
        f"{server.address}/hafen/mond/commit/c0",
    )
    assert [each.checks.state for each in desk.runs[:4]] == [RED, RUNNING, GREEN, None]
    assert any("commits?sha=haupt%2Fzweig&" in path for path in server.paths())


CANCELLED = "Has been cancelled"
"""So sagt es Forgejo Actions. Der Status daneben heißt `failure`, wie bei einem Fehler."""


def on_main(harbour: Harbour, **statuses: list[dict[str, Any]]) -> Desk:
    """Je Commit seine Status, der neueste Commit zuerst."""
    harbour.commits = [
        {"sha": sha, "created": "2026-12-29T11:00:00Z", "commit": {"message": sha}}
        for sha in statuses
    ]
    harbour.statuses = statuses
    return seen(harbour)


def test_a_cancelled_run_is_not_red() -> None:
    """Zwei Pushes kurz nacheinander: Der zweite bricht den Lauf des ersten ab."""
    desk = on_main(
        Harbour(),
        neu=[status("Tests", "pending", "Has started running")],
        davor=[status("Tests", "failure", CANCELLED), status("Bau", "success")],
        zuerst=[status("Tests", "success", "Successful in 3m")],
    )
    assert [each.checks.state for each in desk.runs] == [RUNNING, CheckState.CANCELLED, GREEN]
    assert broken(desk.runs) is None


def test_what_failed_beside_a_cancelled_run_is_red() -> None:
    tests, build = (
        status("Tests", "failure", "Failing after 9s"),
        status("Bau", "failure", CANCELLED),
    )
    desk = on_main(Harbour(), neu=[build, tests], davor=[status("Tests", "success")])
    assert shown(desk.runs[0].checks) == Checks(RED, ("Tests",))
    found = broken(desk.runs)
    assert found
    assert found.first.commit == "neu"


@pytest.mark.parametrize("counts", [True, False])
@pytest.mark.parametrize("last", [CANCELLED, "Failing after 9s"])
def test_every_page_of_checks_is_read(last: str, counts: bool) -> None:
    harbour = Harbour()
    harbour.largest, harbour.counts = 5, counts
    many = [status(f"Teil {n}", "success") for n in range(11)]
    [run] = on_main(harbour, neu=[*many, status("Tests", "failure", last)]).runs
    expected = Checks(CheckState.CANCELLED) if last == CANCELLED else Checks(RED, ("Tests",))
    assert shown(run.checks) == expected


def test_checks_the_server_only_counts_do_not_loop() -> None:
    harbour = Harbour()
    harbour.hidden = 9
    [run] = on_main(harbour, neu=[status("Tests", "success")]).runs
    assert shown(run.checks) == Checks(GREEN)


def test_a_forgejo_in_a_folder() -> None:
    harbour = Harbour()

    def below(asked: Asked) -> Reply:
        assert asked.path.startswith("/git/api/v1/")
        return harbour(Asked("GET", asked.path.removeprefix("/git"), asked.headers, None))

    with serving(below) as server:
        remote = remote_of(f"{server.address}/git/hafen/mond")
        assert remote
        asked: list[str] = []

        def token(address: str) -> str:
            asked.append(address)
            return TOKEN

        assert Forgejo(lambda: NOON, token).look(remote).open == 0
    assert asked == [f"{server.address}/git"]


@pytest.mark.parametrize("status", [403, 404])
def test_a_token_that_may_not_say_whose_it_is(status: int) -> None:
    harbour = Harbour(request(1, requested_reviewers=[{"login": "ich"}]))
    harbour.instead["/api/v1/user"] = Reply(status=status)
    [found] = seen(harbour).requests
    assert (found.asked, found.approval) == (False, Approval.PENDING)


@pytest.mark.parametrize(
    ("status", "words"), [(401, "nimmt das Token nicht mehr an"), (403, "darf auf 127.0.0.1")]
)
def test_an_expired_or_weak_token_says_what_to_do(status: int, words: str) -> None:
    error = refused(Reply({"message": "nein"}, status=status))
    assert isinstance(error, LoginError)
    assert error.asked
    assert words in said(error.why)


@pytest.mark.parametrize("kept", [None, "", "zwei Worte"])
def test_without_a_token_nothing_goes_out(kept: str | None) -> None:
    with serving(Harbour()) as server, pytest.raises(LoginError) as caught:
        look(server, lambda _: kept)
    assert not caught.value.asked
    assert server.asked == []
    assert said(caught.value.why) == "Für 127.0.0.1 fehlt noch ein Token."


def test_a_keyring_that_does_not_open() -> None:
    def locked(_: str) -> str:
        raise KeyringError(sentence("forge.keyring", code="5"))

    with serving(Harbour()) as server, pytest.raises(ForgeError) as caught:
        look(server, locked)
    assert "Fehler 5" in said(caught.value.why)
    assert server.asked == []


def test_the_limit() -> None:
    error = refused(Reply(status=429, headers={"Retry-After": "300"}))
    assert isinstance(error, LimitError)
    assert "bis 12:05 Uhr" in said(error.why)


@pytest.mark.parametrize(
    ("answer", "words"),
    [
        (Reply(status=404), "hafen/mond gibt es dort nicht"),
        (Reply(status=500), "Status 500"),
        (Reply(raw=b"<html>Gitea?</html>"), "nicht zu verstehen"),
        (Reply(["etwas anderes"]), "nicht zu verstehen"),
    ],
)
def test_other_troubles(answer: Reply, words: str) -> None:
    assert words in said(refused(answer).why)


def test_a_moved_server_never_hears_the_token() -> None:
    with serving(Harbour()) as other:
        away = Reply(status=302, headers={"Location": f"{other.address}{HERE}"})
        assert f"leitet auf {other.address} um" in said(refused(away).why)
    assert other.asked == []
