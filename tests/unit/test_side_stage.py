"""Der zweite Server im selben Programm: Er ist da, solange jemand hinsieht, und nie doppelt."""

import socket
import time
from collections.abc import Callable
from threading import Event

import pytest

from officorama.programm.adapters import side_stage
from officorama.programm.adapters.side_stage import Patience, Play, SideStage
from officorama.programm.domain.stage import StageError

QUICK = Patience(start=5, unwatched=0.05, pause=0.005, end=5)
HOST = "127.0.0.1"


class FakeServer:
    """Läuft, bis er enden soll. `breaks`: Er bricht gleich ab. `hangs`: Er startet nie."""

    def __init__(self, breaks: bool = False, hangs: bool = False) -> None:
        self.started = self.should_exit = False
        self.ended = Event()
        self._breaks, self._hangs = breaks, hangs

    def run(self, sockets: list[socket.socket] | None = None) -> None:
        assert sockets
        if self._breaks:
            raise SystemExit(3)
        sockets[0].listen()
        self.started = not self._hangs
        while not self.should_exit:
            time.sleep(0.002)
        self.ended.set()


class Theatre:
    """Merkt sich, was es gab."""

    def __init__(self, make: Callable[[], FakeServer] = FakeServer) -> None:
        self.played: list[tuple[str, int, FakeServer]] = []
        self.watched = True
        self._make = make

    def build(self, kind: str, port: int) -> Play:
        running = self._make()
        self.played.append((kind, port, running))
        return Play(running, lambda: self.watched)


def test_the_same_kind_is_opened_once_and_another_replaces_it() -> None:
    theatre = Theatre()
    stage = SideStage(HOST, theatre.build, QUICK)
    first = stage.open("de")
    assert first == f"http://{HOST}:{theatre.played[0][1]}/"
    time.sleep(3 * QUICK.unwatched)  # Jemand sieht hin, also bleibt er.
    assert stage.open("de") == first
    assert len(theatre.played) == 1
    stage.open("en")
    assert theatre.played[0][2].ended.is_set()
    assert [kind for kind, _, _ in theatre.played] == ["de", "en"]
    stage.close()
    assert theatre.played[1][2].ended.is_set()
    stage.close()  # Zweimal schadet nicht.


def test_nobody_watching_ends_it_and_the_next_look_starts_anew() -> None:
    theatre = Theatre()
    theatre.watched = False
    stage = SideStage(HOST, theatre.build, QUICK)
    stage.open("de")
    assert theatre.played[0][2].ended.wait(5)
    theatre.watched = True
    stage.open("de")
    assert len(theatre.played) == 2
    stage.close()


@pytest.mark.parametrize("how", ["breaks", "hangs"])
def test_what_does_not_start_is_reported_and_leaves_nothing_behind(how: str) -> None:
    theatre = Theatre(lambda: FakeServer(breaks=how == "breaks", hangs=how == "hangs"))
    stage = SideStage(HOST, theatre.build, Patience(start=0.1, unwatched=1, pause=0.005, end=5))
    with pytest.raises(StageError):
        stage.open("de")
    [(_, port, running)] = theatre.played
    assert running.should_exit
    assert how == "breaks" or running.ended.wait(5)
    until = time.monotonic() + 5
    while (taken := side_stage.claim(HOST, port)) is None:
        assert time.monotonic() < until
    taken.close()
    stage.close()


def test_without_a_free_port_there_is_none(monkeypatch: pytest.MonkeyPatch) -> None:
    def nothing(_host: str, _port: int) -> None: ...

    monkeypatch.setattr(side_stage, "claim", nothing)
    with pytest.raises(StageError):
        SideStage(HOST, Theatre().build).open("de")
