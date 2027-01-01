"""Was wartet auf den Nutzer, und ab wann ist der Hauptbranch rot?"""

from dataclasses import replace

import pytest

from officorama.git.domain.requests import (
    Approval,
    Broken,
    Checks,
    CheckState,
    Desk,
    PullRequest,
    Run,
    broken,
    judged,
)
from tests.unit.forge import NOON

READY = PullRequest(1, "Kran", "kran", "ich", NOON, "x", conflict=False)
RUNNING, GREEN = CheckState.RUNNING, CheckState.GREEN
RED, CANCELLED = CheckState.RED, CheckState.CANCELLED


@pytest.mark.parametrize(
    ("states", "expected"),
    [
        ((), None),
        ((GREEN, GREEN), GREEN),
        ((GREEN, CANCELLED), CANCELLED),
        ((CANCELLED, RUNNING, GREEN), RUNNING),
        ((RUNNING, RED, CANCELLED), RED),
    ],
)
def test_the_worst_check_decides(states: tuple[CheckState, ...], expected: CheckState) -> None:
    assert judged(("Tests", state) for state in states).state is expected


def test_each_red_check_is_named_once() -> None:
    checks = [("Tests", RED), ("Bau", GREEN), ("Tests", RED), ("Stil", RED), ("", RED)]
    assert judged(checks) == Checks(RED, ("Tests", "Stil"), ("Bau",))


def test_a_name_only_passed_when_nothing_else_of_that_name_says_otherwise() -> None:
    checks = [("Tests", GREEN), ("Tests", CANCELLED), ("Bau", GREEN), ("Bau", GREEN), ("", GREEN)]
    assert judged(checks) == Checks(CANCELLED, (), ("Bau",))


@pytest.mark.parametrize(
    ("request_", "may_merge", "waits"),
    [
        (READY, True, True),
        (READY, False, False),
        (replace(READY, checks=Checks(GREEN), approval=Approval.GIVEN), True, True),
        (replace(READY, draft=True), True, False),
        (replace(READY, conflict=True), True, False),
        (replace(READY, conflict=None), True, False),
        (replace(READY, checks=Checks(RUNNING)), True, False),
        (replace(READY, checks=Checks(RED)), True, False),
        (replace(READY, checks=Checks(CANCELLED)), True, False),
        (replace(READY, approval=Approval.PENDING), True, False),
        (replace(READY, approval=Approval.REFUSED), True, False),
        (replace(READY, asked=True, checks=Checks(RED)), False, True),
    ],
)
def test_it_waits_for_him_when_asked_or_when_only_he_is_missing(
    request_: PullRequest, may_merge: bool, waits: bool
) -> None:
    desk = Desk((request_,), 1, may_merge=may_merge)
    assert bool(desk.waiting) is waits


def run(commit: str, state: CheckState | None) -> Run:
    return Run(commit, commit, NOON, "x", Checks(state))


def test_red_begins_with_the_oldest_red_commit_in_a_row() -> None:
    d, c, b, a = run("d", RUNNING), run("c", RED), run("b", RED), run("a", GREEN)
    assert broken([d, c, b, a]) == Broken(first=b, latest=c)
    assert broken([run("e", GREEN), c, b, a]) is None
    assert broken([d, run("x", CANCELLED), a]) is None
    assert broken([run("x", CANCELLED), run("y", None), c, a]) == Broken(c, c)
    assert broken([]) is None


def checked(commit: str, **states: CheckState) -> Run:
    return Run(commit, commit, NOON, "x", judged(states.items()))


def test_green_beside_a_cancelled_check_ends_red_only_for_what_was_red() -> None:
    red = checked("1", Tests=RED, Stil=GREEN)
    assert broken([checked("2", Tests=GREEN, Verteilen=CANCELLED), red]) is None
    assert broken([checked("2", Tests=GREEN, Verteilen=RUNNING), red]) is None
    # Gerade die Tests brach jemand ab: Dass sie wieder gehen, weiß niemand.
    assert broken([checked("2", Tests=CANCELLED, Stil=GREEN), red]) == Broken(red, red)
    # Ein Fehler ohne Namen lässt sich nicht wiederfinden.
    assert broken([checked("2", Tests=GREEN, Verteilen=CANCELLED), run("1", RED)])


def test_red_again_after_such_a_commit_begins_anew() -> None:
    one, two = checked("1", Tests=RED), checked("2", Tests=GREEN, Verteilen=CANCELLED)
    three = checked("3", Tests=RED)
    assert broken([three, two, one], Broken(one, one)) == Broken(three, three)
    # Dazwischen war etwas anderes rot: Es blieb die ganze Zeit rot.
    build = checked("3", Tests=GREEN, Bau=RED)
    four = checked("4", Tests=GREEN, Bau=CANCELLED)
    assert broken([four, build, one]) == Broken(one, build)


def test_the_beginning_stays_known_when_it_scrolls_out_of_sight() -> None:
    first, second, third = run("1", RED), run("2", RED), run("3", RED)
    before = broken([first, run("0", GREEN)])
    assert broken([third, second], before) == Broken(first, third)
    # Dazwischen war es grün: Es ist ein neuer Fehler.
    assert broken([third, run("2", GREEN), first], before) == Broken(third, third)
