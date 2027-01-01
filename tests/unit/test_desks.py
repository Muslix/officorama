"""Wie oft wirklich etwas hinausgeht, und was dasteht, wenn es nicht klappt."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event

import pytest

from officorama.git.application.desks import Desks
from officorama.git.application.passing_keyring import PassingKeyring
from officorama.git.domain.refusals import ForgeError, LimitError, LoginError
from officorama.git.domain.remote import Remote, Service, remote_of
from officorama.git.domain.requests import Broken, Checks, CheckState, Desk, Run, Seen
from officorama.shared.language import sentence
from tests.unit.forge import NOON
from tests.unit.language import said

WHY = sentence("forge.token_missing", server="nas")


def at_nas(name: str) -> Remote:
    remote = remote_of(f"https://nas/hafen/{name}")
    assert remote
    return remote


MOON, SUN = at_nas("mond"), at_nas("sonne")


def red(commit: str) -> Run:
    return Run(commit, commit, NOON, "x", Checks(CheckState.RED, ("Tests",)))


class World:
    def __init__(self) -> None:
        self.time = NOON
        self.answer: Desk | ForgeError = Desk(open=1)
        self.asked: list[Remote] = []
        self.keyring = PassingKeyring()
        self.desks = Desks({Service.FORGEJO: self}, self.keyring, lambda: self.time)

    def look(self, remote: Remote) -> Desk:
        self.asked.append(remote)
        if isinstance(self.answer, ForgeError):
            raise self.answer
        return self.answer

    def later(self, **time: float) -> Seen:
        self.time += timedelta(**time)
        return self.desks.look(MOON)


@pytest.fixture
def world() -> World:
    return World()


def test_at_most_every_two_minutes(world: World) -> None:
    assert world.desks.latest(MOON) == Seen()
    assert world.desks.look(MOON) == Seen(Desk(open=1), NOON)
    world.answer = Desk(open=2)
    seen = world.later(seconds=119)
    assert (len(world.asked), seen.desk) == (1, Desk(open=1))
    seen = world.later(seconds=1)
    assert (len(world.asked), seen.desk) == (2, Desk(open=2))
    assert world.desks.latest(MOON) == seen


def test_who_must_know_now_does_not_wait_two_minutes(world: World) -> None:
    world.desks.look(MOON)
    world.answer = Desk(open=2)
    assert world.desks.look(MOON, fresh=True).desk == Desk(open=2)
    until = NOON + timedelta(minutes=10)
    world.answer = LimitError(sentence("forge.unreachable", server="nas"), until)
    assert world.desks.look(MOON, fresh=True).trouble
    # Will der Server nicht mehr gefragt werden, geht auch dafür nichts hinaus.
    assert world.desks.look(MOON, fresh=True).trouble
    assert len(world.asked) == 3


def test_a_clock_set_back_does_not_silence_it(world: World) -> None:
    world.desks.look(MOON)
    world.later(hours=-3)
    assert len(world.asked) == 2


def test_two_windows_at_once_ask_once() -> None:
    begun, go_on = Event(), Event()

    class Slow(World):
        def look(self, remote: Remote) -> Desk:
            begun.set()
            assert go_on.wait(5)
            return super().look(remote)

    world = Slow()
    with ThreadPoolExecutor(4) as pool:
        first = pool.submit(world.desks.look, MOON)
        assert begun.wait(5)
        others = [pool.submit(world.desks.look, MOON) for _ in range(3)]
        assert world.desks.latest(MOON) == Seen(), "der Stand wartet nicht aufs Netz"
        go_on.set()
        assert {each.result(5) for each in (first, *others)} == {Seen(Desk(open=1), NOON)}
    assert len(world.asked) == 1


def test_without_a_network_the_last_answer_stays(world: World) -> None:
    world.desks.look(MOON)
    world.answer = ForgeError(sentence("forge.unreachable", server="nas"))
    seen = world.later(minutes=3)
    assert (seen.desk, seen.at, seen.signed_out) == (Desk(open=1), NOON, False)
    assert seen.trouble
    world.later(minutes=1)
    assert len(world.asked) == 2, "auch nach einem Fehler nicht öfter"
    world.answer = Desk(open=3)
    assert world.later(minutes=1) == Seen(Desk(open=3), world.time)


def test_a_limit_counts_for_the_whole_server(world: World) -> None:
    world.desks.look(SUN)
    why = sentence("forge.limit", server="nas", until="13:02")
    world.answer = LimitError(why, NOON + HOUR + 2 * MINUTE)
    world.time += 2 * MINUTE
    assert world.desks.look(MOON) == Seen(trouble=why)
    # Auch wer nicht selbst ins Limit lief, erfährt, warum nichts Neues kommt.
    assert world.desks.look(SUN) == Seen(Desk(open=1), NOON, trouble=why)
    assert world.desks.look(at_nas("stern")) == Seen(trouble=why)
    world.later(minutes=59)
    assert world.asked == [SUN, MOON]
    world.answer = Desk()
    assert world.later(minutes=1).trouble is None
    assert world.desks.look(SUN).desk == Desk()


HOUR, MINUTE = timedelta(hours=1), timedelta(minutes=1)


def test_after_an_expired_login_a_new_token_asks_at_once(world: World) -> None:
    world.desks.look(SUN)
    world.answer = LoginError(WHY, asked=True)
    seen = world.desks.look(MOON)
    assert (seen.signed_out, seen.desk) == (True, None)
    assert seen.trouble
    assert said(WHY) == "Für nas fehlt noch ein Token."
    world.desks.look(MOON)
    assert len(world.asked) == 2, "mit demselben Token fragen wir nicht gleich wieder"
    world.answer = Desk()
    world.desks.sign_in("https://nas", "neu")
    assert world.desks.has_token("https://nas")
    assert world.desks.look(MOON) == Seen(Desk(), NOON)


def test_without_any_login_it_goes_on_as_soon_as_there_is_one(world: World) -> None:
    world.answer = LoginError(WHY, asked=False)
    assert world.desks.look(MOON).signed_out
    world.answer = Desk()
    assert world.desks.look(MOON) == Seen(Desk(), NOON)


def test_signing_out_forgets_the_token_and_asks_again(world: World) -> None:
    world.desks.sign_in("https://nas", "eins")
    world.desks.look(MOON)
    world.desks.sign_out("https://anderswo")
    world.desks.look(MOON)
    assert len(world.asked) == 1
    world.desks.sign_out("https://nas")
    assert not world.desks.has_token("https://nas")
    world.desks.look(MOON)
    assert len(world.asked) == 2


def test_red_remembers_where_it_began(world: World) -> None:
    def rounds() -> Iterator[Broken | None]:
        for runs in ((red("1"),), (red("2"), red("1")), (red("3"), red("2")), ()):
            world.answer = Desk(runs=runs)
            yield world.later(minutes=2).broken

    assert [each and (each.first.commit, each.latest.commit) for each in rounds()] == [
        ("1", "1"),
        ("1", "2"),
        ("1", "3"),
        None,
    ]


def test_red_begins_anew_when_nothing_of_last_time_is_in_sight(world: World) -> None:
    """Lange sah niemand hin. Dazwischen kann es grün gewesen sein."""
    world.answer = Desk(runs=(red("1"),))
    world.later(minutes=2)
    world.answer = Desk(runs=(red("9"), red("8")))
    assert world.later(minutes=2).broken == Broken(red("8"), red("9"))
