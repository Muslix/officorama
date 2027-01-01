"""Die Merge-Schlange mit echtem Git, echter Gegenstelle und echtem Board, über echtes HTTP
(Spec 3.4, ADR 0065)."""

from dataclasses import replace
from pathlib import Path
from threading import Event
from typing import Any

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column
from officorama.board.domain.history import What
from officorama.buero.adapters import demo_merging
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.wire_queue import queue_as_json
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.merging import OfficeMerging, Stop
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.queue import Queue
from officorama.buero.domain.readings import Office
from officorama.git.domain.merging import Landing
from tests.unit.boards import GAME
from tests.unit.language import german
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_git_merging import GREEN, PYTHON, Crash, Dying, git
from tests.unit.test_merging_web import CARD, Pc, until

QUICK = Pace(publish=0.01, dispatch=0.02)


class Queued(Pc):
    """Wie `Pc`, aber das Büro führt von selbst zusammen."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.full = False
        self.world.offices.answer = (
            replace(self.office, merging=OfficeMerging(GREEN, 1, alone=True)),
        )
        self.world.boards.before = self.count
        self.more["attachments"] = self
        self.pace = QUICK

    def count(self) -> None:
        self.world.boards.answer = Counting(BoardFile(self.desk.folder)).tallies()

    def change(self, office: str, change: Any) -> None:
        here = self.now
        if office != here.id:
            raise UnknownOfficeError
        if self.full:
            raise PermissionError
        self.world.offices.answer = (change(here),)

    @property
    def now(self) -> Office:
        assert isinstance(self.world.offices.answer, tuple)
        return self.world.offices.answer[0]

    def column(self) -> Column:
        return self.desk.card(CARD).column


@pytest.fixture
def pc(own_settings: Path) -> Queued:
    return Queued(own_settings)


def queue(site: Site) -> dict[str, Any] | None:
    offices = site.client.get("/api/stand").json()["bueros"]
    return next(each["schlange"] for each in offices if each["id"] == site.office)


def test_by_itself_from_the_good_to_the_commit(pc: Queued) -> None:
    with pc.open() as site:
        until(pc.commits)
        until(lambda: nothing_runs(site) and not (queue(site) or {})["wartet"])
        look = queue(site)
    assert pc.commits() == [pc.yard.there()] == [pc.yard.head()]
    last = pc.desk.detail(CARD).entries[-1]
    assert (last.what, last.who.id) == (What.MERGED, "buero")
    assert look
    assert (look["von_selbst"], look["laeuft"], look["wartet"]) == (True, None, [])
    assert pc.yard.leftovers() == []


def conflicting(pc: Queued) -> None:
    """Der Kran und jemand anderes ändern dieselbe Zeile."""
    pc.yard.elsewhere("kran.gd", "Anders\n")


def test_a_conflict_comes_back_solved_and_is_checked_again(pc: Queued) -> None:
    conflicting(pc)
    before = pc.yard.there()
    with pc.open():
        until(lambda: pc.column() is Column.NEXT)
        text = pc.desk.detail(CARD).entries[-1].text
        assert "- kran.gd" in text
        assert "Von drüben: kran.gd" in text
        assert pc.yard.there() == before
        folder = pc.worktree()
        git(folder, "fetch", "--quiet", "origin")
        git(folder, "merge", "--quiet", "--no-ff", "-X", "ours", "-m", "main herein", "origin/main")
        git(folder, "push", "--quiet", "origin", "karte-12-kran")
        pc.desk.board.take("hafen", CARD, GAME)
        pc.desk.board.submit("hafen", CARD, GAME)
        until(lambda: pc.column() is Column.CHECKING)
        pc.desk.board.move("hafen", CARD, Column.DONE, USER)
        until(pc.commits)
    assert pc.commits() == [pc.yard.there()]
    assert (pc.yard.folder / "kran.gd").read_text(encoding="utf-8") == "Kran\n"


def test_a_main_branch_that_is_red_itself_stops_the_queue(pc: Queued) -> None:
    red = f"{PYTHON} -c \"print('schon lange'); raise SystemExit(1)\""
    pc.world.offices.answer = (replace(pc.now, merging=OfficeMerging(red, 1, alone=True)),)
    before = pc.yard.there()
    with pc.open() as site:
        until(lambda: (queue(site) or {}).get("halt"))
        look = queue(site)
        assert look
        assert (look["halt"], look["bei"]) == ("hauptbranch_rot", CARD)
        assert look["satz"].startswith("Der Hauptbranch ist selbst rot, das zeigte sich bei")
        run = site.get(f"karten/{CARD}/zusammenfuehren")["lauf"]
        assert (run["ergebnis"], run["ausgabe"].strip()) == ("hauptbranch_rot", "schon lange")
        pc.world.offices.answer = (replace(pc.now, merging=replace(pc.now.merging, check=GREEN)),)
        assert site.post("schlange/weiter").status_code == 204
        until(pc.commits)
    assert before != pc.yard.there()
    assert pc.column() is Column.DONE


def test_the_buttons(pc: Queued) -> None:
    pc.yard.git("push", "--quiet", "origin", ":karte-12-kran")
    with pc.open() as site:
        assert site.post("schlange/anhalten").status_code == 204
        until(lambda: (queue(site) or {}).get("halt") == "von_hand")
        assert pc.now.merging.stop is Stop.BY_HAND
        pc.full = True
        answer = site.post("schlange/weiter")
        assert (answer.status_code, answer.json()["detail"]) == (
            503,
            "Das ließ sich nicht speichern. Es bleibt, wie es war.",
        )
        site.office = "weg"
        assert site.post("schlange/weiter").status_code == 404


def test_after_a_crash_in_the_middle_it_arrives_exactly_once(pc: Queued) -> None:
    with pytest.raises(Crash):
        pc.yard.merge(GREEN, bench=Dying(pc.yard.bench, "push", after=True))
    arrived = pc.yard.there()
    with pc.open():
        until(pc.commits)
    assert pc.commits() == [arrived] == [pc.yard.there()]
    assert pc.desk.detail(CARD).entries[-1].who.id == "buero"
    with pc.open():
        pass
    assert pc.commits() == [arrived]


def test_before_the_push_a_crash_leaves_nothing_and_it_begins_anew(pc: Queued) -> None:
    with pytest.raises(Crash):
        pc.yard.merge(GREEN, bench=Dying(pc.yard.bench, "check", after=True))
    with pc.open():
        until(pc.commits)
    assert pc.commits() == [pc.yard.there()]
    assert pc.yard.leftovers() == []


def test_a_card_that_is_gone_since_the_crash_holds_nothing_up(
    pc: Queued, caplog: pytest.LogCaptureFixture
) -> None:
    """Etwa weil das Board inzwischen neu angelegt ist."""
    bench, project = pc.yard.bench, pc.yard.folder
    bench.stand(project, "main", Event())  # Der Ordner für die Notiz ist danach da.
    bench.note(project, Landing("99", "karte-99-alt", pc.yard.there(), "main"))
    with pc.open():
        until(pc.commits)
    assert pc.commits() == [pc.yard.there()]
    assert bench.noted(project) is None
    assert caplog.text.count("Karte 99 bekommt keinen Vermerk mehr") == 1


def test_trouble_while_clearing_up_does_not_stop_the_queue(
    pc: Queued, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    tidy = pc.yard.bench.tidy
    times: list[Path] = []

    def broken_at_first(project: Path) -> None:
        times.append(project)
        if len(times) == 1:
            raise ZeroDivisionError
        tidy(project)

    monkeypatch.setattr(pc.yard.bench, "tidy", broken_at_first)
    with pc.open():
        until(pc.commits)
    assert pc.commits() == [pc.yard.there()]
    assert "Zusammenführen nach dem Neustart" in caplog.text


def test_a_round_that_fails_is_told_once_and_the_next_one_goes(
    pc: Queued, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    landing = pc.desk.board.landing
    times: list[str] = []

    def broken(office: str) -> None:
        times.append(office)
        raise ZeroDivisionError

    with monkeypatch.context() as patch:
        patch.setattr(landing, "look", broken)
        with pc.open():
            until(lambda: len(times) > 3)
            patch.undo()
            until(pc.commits)
    assert caplog.text.count("Die Merge-Schlange setzt aus") == 1


def test_it_waits_until_git_and_board_are_known(pc: Queued) -> None:
    pc.world.people.answer = OSError()
    with pc.open() as site:
        site.client.get("/api/stand")
        reads = pc.world.people.reads
        until(lambda: pc.world.people.reads > reads + 100)
        assert pc.commits() == []
        pc.world.people.answer = ()
        until(pc.commits)


@pytest.mark.parametrize("stop", list(Stop))
def test_every_stop_says_why(stop: Stop) -> None:
    look = queue_as_json(Queue(on=True, stop=stop, stopped_at=8), german)
    assert (look["halt"], look["satz"][-1]) == (stop.value, ".")


def test_the_demo_merges_two_and_gives_the_third_back(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo_merging, "A_STEP", 0.02)
    sources, now = demo(standing_at=20)
    with running(Building(sources, now, QUICK)) as (client, _, _):
        site = Site(client, "mondhafen")
        assert queue(site) is None
        path = "einstellungen/von_selbst_zusammenfuehren"
        assert site.post(path, {"wert": True}).status_code == 200
        until(lambda: queue(site) and not (queue(site) or {})["wartet"] and nothing_runs(site))
        for number in (9, 10):
            done = [each["was"] for each in site.get(f"karten/{number}")["verlauf"]]
            assert "zusammengefuehrt" in done
        card = site.get("karten/8")
        assert (card["spalte"], card["fuer"]["name"]) == ("als_naechstes", Meant("Spiel").name)
        why = card["verlauf"][-1]
        assert why["was"] == "nicht_zusammengefuehrt"
        assert "game/hafen/kai.gd" in why["text"]


def test_the_demo_also_merges_what_was_made_today(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(demo_merging, "A_STEP", 0.02)
    sources, now = demo(standing_at=108)
    with running(Building(sources, now, QUICK)) as (client, _, _):
        site = Site(client, "mondhafen")
        assert site.post("karten/12/zusammenfuehren", {}).status_code == 204
        until(lambda: site.get("karten/12/zusammenfuehren")["commit"])
        [crane] = [each for each in site.get("git")["branches"] if each["name"] == "kran"]
        assert (crane["uebernommen"], crane["vor"]) == ("ganz", 0)


def nothing_runs(site: Site) -> bool:
    look = queue(site)
    return look is not None and look["laeuft"] is None and look["dauerte"] is not None
