"""Nachsehen, aktualisieren, zurückgehen: die Reihenfolge und jeder Abbruch darin."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from threading import Event

import pytest

from officorama.fassung.application.updating import AGAIN, PATIENCE, STAYS, Updating, aside
from officorama.fassung.domain.release import Release
from officorama.fassung.domain.updating import (
    Loss,
    Notes,
    Outcome,
    Previous,
    Progress,
    Report,
    Step,
    UpdateError,
)
from officorama.fassung.domain.version import Version
from officorama.fassung.ports.door import Door
from officorama.fassung.ports.shelf import Shelf
from officorama.fassung.ports.workshop import Workshop
from officorama.shared.language import Sentence, sentence
from tests.unit.offices import NOON
from tests.unit.test_releases import a_release

NEW = "v0.13.0"
NO_NET = sentence("update.no_answer")


class FakeShelf(Shelf):
    def __init__(self) -> None:
        self.here: list[Release] = [a_release(NEW, "Ein Kran")]
        self.asked = 0
        self.fails: Exception | None = None

    def releases(self) -> Sequence[Release]:
        self.asked += 1
        if self.fails:
            raise self.fails
        return self.here

    def fetch(self, version: Version, name: str, folder: Path) -> None:
        raise AssertionError


class FakeWorkshop(Workshop):
    """Schreibt mit, was geschah, und scheitert auf Wunsch in einem Schritt."""

    def __init__(self) -> None:
        self.log: list[str] = []
        self.fails: dict[str, Exception] = {}
        self.ready = False
        self.kept = Notes()

    def _does(self, step: str) -> None:
        self.log.append(step)
        if step in self.fails:
            raise self.fails[step]

    @property
    def running(self) -> str:
        return "v0.12.0"

    def notes(self) -> Notes:
        return self.kept

    def put_off(self, version: str) -> None:
        self.kept = replace(self.kept, later=version)

    def forget_report(self) -> None:
        self.kept = replace(self.kept, report=None)

    def tidy(self) -> None:
        self._does("tidy")

    def is_ready(self, release: Release) -> bool:
        return self.ready

    def load(self, release: Release) -> None:
        self._does("load")

    def set_up(self, release: Release) -> None:
        self._does("set_up")

    def try_out(self, release: Release) -> None:
        self._does("try_out")

    def save(self) -> str:
        self._does("save")
        return "daten-1"

    def switch(self, release: Release, saved: str) -> None:
        self._does("switch")
        assert (str(release.version), saved) == (NEW, "daten-1")

    def losses(self) -> Sequence[Loss]:
        return (Loss("board.db", 3),)

    def back(self) -> None:
        self._does("back")


class FakeDoor(Door):
    """`coming`: So oft ist noch jemand auf dem Weg."""

    def __init__(self, coming: int = 0) -> None:
        self.coming = coming
        self.is_shut = False

    def shut(self) -> bool:
        self.coming -= 1
        self.is_shut = self.coming < 0
        return self.is_shut

    def open(self) -> None:
        self.is_shut = False


class Bench:
    """Alles geschieht sofort, außer der Test hält es mit `later` an."""

    def __init__(self) -> None:
        self.now = NOON
        self.shelf, self.workshop, self.door = FakeShelf(), FakeWorkshop(), FakeDoor()
        self.slept: list[float] = []
        self.later: list[Callable[[], None]] | None = None
        self.updating = Updating(
            self.shelf, self.workshop, lambda: self.now, self._run, self.slept.append
        )

    def _run(self, action: Callable[[], None]) -> None:
        if self.later is None:
            action()
        else:
            self.later.append(action)

    def leave(self) -> None:
        assert self.door.is_shut
        self.workshop.log.append("leave")

    def looks(self) -> None:
        self.updating.look()
        self.workshop.log.clear()

    def updates(self) -> None:
        self.updating.update(NEW, self.door, self.leave)

    @property
    def progress(self) -> Progress:
        return self.updating.versions().progress

    @property
    def trouble(self) -> str | None:
        why = self.progress.trouble
        return why.key.removeprefix("update.") if isinstance(why, Sentence) else why


@pytest.fixture
def bench() -> Bench:
    return Bench()


def key_of(error: pytest.ExceptionInfo[UpdateError]) -> str:
    assert isinstance(error.value.why, Sentence)
    return error.value.why.key.removeprefix("update.")


def test_it_looks_by_itself_and_then_only_every_few_hours(bench: Bench) -> None:
    assert bench.updating.versions().looked is None
    assert bench.shelf.asked == 0
    seen = bench.updating.versions(look=True)
    assert (seen.running, seen.looked, seen.looking) == ("v0.12.0", NOON, False)
    assert seen.news
    assert seen.news.new == ("Ein Kran",)
    bench.now += AGAIN - timedelta(seconds=1)
    bench.updating.versions(look=True)
    assert bench.shelf.asked == 1
    bench.now += timedelta(seconds=1)
    bench.updating.versions(look=True)
    assert bench.shelf.asked == 2


def test_it_never_looks_by_itself_where_that_is_not_wanted(bench: Bench) -> None:
    quiet = Updating(bench.shelf, bench.workshop, lambda: NOON, lambda _: None, by_itself=False)
    assert quiet.versions(look=True).looking is False
    quiet.look()
    assert quiet.versions().looking is True


def test_two_looks_at_once_are_one(bench: Bench) -> None:
    bench.later = []
    bench.updating.look()
    bench.updating.look()
    [look] = bench.later
    look()
    assert bench.shelf.asked == 1
    assert bench.updating.versions().looking is False


def test_without_net_the_old_news_stay_and_the_reason_is_there(bench: Bench) -> None:
    bench.looks()
    bench.shelf.fails = UpdateError(NO_NET)
    bench.updating.look()
    seen = bench.updating.versions()
    assert (seen.unseen, seen.news is not None) == (NO_NET, True)
    bench.shelf.fails = None
    bench.updating.look()
    assert bench.updating.versions().unseen is None


def test_later_counts_for_this_version_only(bench: Bench) -> None:
    bench.looks()
    assert bench.updating.versions().put_off is False
    bench.updating.put_off(NEW)
    assert bench.updating.versions().put_off is True
    bench.shelf.here = [a_release("v0.14.0")]
    bench.looks()
    assert bench.updating.versions().put_off is False


def test_tidying_happens_once_per_run(bench: Bench) -> None:
    for _ in range(3):
        bench.updating.versions()
    assert bench.workshop.log == ["tidy"]


def test_an_update_prepares_everything_before_the_office_closes(bench: Bench) -> None:
    bench.looks()
    bench.updates()
    assert bench.workshop.log == ["load", "set_up", "try_out", "save", "switch", "leave"]
    assert bench.slept == [STAYS]
    # Wer danach noch lebt, macht weiter wie zuvor.
    assert bench.trouble == "failed_busy"
    assert bench.door.is_shut is False


def test_what_is_ready_already_is_not_loaded_again(bench: Bench) -> None:
    bench.looks()
    bench.workshop.ready = True
    bench.updates()
    assert bench.workshop.log == ["save", "switch", "leave"]


@pytest.mark.parametrize("step", ["load", "set_up", "try_out", "save", "switch"])
@pytest.mark.parametrize(
    ("error", "told"),
    [(UpdateError(sentence("update.full")), "full"), (RuntimeError("Krach"), "unexpected")],
)
def test_whatever_fails_the_office_stays_open(
    bench: Bench, step: str, error: Exception, told: str
) -> None:
    bench.looks()
    bench.workshop.fails[step] = error
    bench.updates()
    assert bench.workshop.log[-1] == step
    assert (bench.progress.step, bench.progress.wanted, bench.trouble) == (None, NEW, told)
    assert bench.door.is_shut is False
    # Beim nächsten Mal klappt es.
    bench.workshop.fails.clear()
    bench.updates()
    assert bench.workshop.log[-1] == "leave"


def test_nothing_begins_while_somebody_is_starting(bench: Bench) -> None:
    bench.looks()
    bench.door.coming = 1
    with pytest.raises(UpdateError) as caught:
        bench.updates()
    assert key_of(caught) == "somebody_starts"
    assert bench.workshop.log == []


def test_whoever_started_meanwhile_arrives_first(bench: Bench) -> None:
    bench.looks()
    bench.later = []
    bench.updates()
    # Solange alles vorbereitet wird, darf weiter jemand starten.
    assert bench.door.is_shut is False
    bench.door.coming = 3
    bench.later[0]()
    assert bench.slept == [1, 1, 1, STAYS]
    assert bench.workshop.log[-1] == "leave"


def test_whoever_never_arrives_keeps_the_old_version(bench: Bench) -> None:
    bench.looks()
    bench.later = []
    bench.updates()
    bench.door.coming = 1000
    bench.later[0]()
    assert len(bench.slept) == PATIENCE
    assert bench.workshop.log == ["load", "set_up", "try_out"]
    assert bench.trouble == "somebody_starts"


def test_only_one_thing_at_a_time(bench: Bench) -> None:
    bench.looks()
    bench.later = []
    bench.updates()
    assert bench.progress.step is Step.LOADING
    with pytest.raises(UpdateError) as caught:
        bench.updates()
    assert key_of(caught) == "under_way"


def test_only_what_the_user_saw_is_installed(bench: Bench) -> None:
    with pytest.raises(UpdateError) as caught:
        bench.updates()
    assert key_of(caught) == "other_version"
    bench.looks()
    with pytest.raises(UpdateError):
        bench.updating.update("v0.99.0", bench.door, bench.leave)


def test_the_way_back(bench: Bench) -> None:
    for step in (
        bench.updating.losses,
        lambda: bench.updating.back("v0.11.0", bench.door, bench.leave),
    ):
        with pytest.raises(UpdateError) as caught:
            step()
        assert key_of(caught) == "no_previous"
    bench.workshop.kept = Notes(previous=Previous("v0.11.0", NOON))
    assert bench.updating.losses() == (Loss("board.db", 3),)
    with pytest.raises(UpdateError) as caught:
        bench.updating.back("v0.10.0", bench.door, bench.leave)
    assert key_of(caught) == "other_version"
    bench.updating.versions()
    bench.workshop.log.clear()
    bench.updating.back("v0.11.0", bench.door, bench.leave)
    assert bench.workshop.log == ["back", "leave"]
    bench.workshop.fails["back"] = UpdateError(sentence("update.disk", problem="kaputt"))
    bench.updating.back("v0.11.0", bench.door, bench.leave)
    assert (bench.workshop.log[-1], bench.trouble) == ("back", "disk")


def test_understood_forgets_the_result_but_not_the_work(bench: Bench) -> None:
    bench.looks()
    bench.workshop.fails["load"] = UpdateError(NO_NET)
    bench.updates()
    bench.workshop.kept = Notes(report=Report("v0.12.0", NEW, False, Outcome.START))
    bench.updating.understood()
    assert (bench.progress, bench.updating.versions().notes) == (Progress(), Notes())
    bench.later = []
    bench.updates()
    bench.updating.understood()
    assert bench.progress.step is Step.LOADING


def test_aside_does_not_wait() -> None:
    done = Event()
    aside(done.set)
    assert done.wait(5)
