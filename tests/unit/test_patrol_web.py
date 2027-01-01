"""Die Wachrunde über echtes HTTP (ADR 0090): mit echter Einstellungsdatei, echtem Board und dem
eigenen Takt des Büros."""

import time
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx2
import pytest

from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Column
from officorama.board.domain.refusals import BoardError
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.own_files import PatrolFile
from officorama.buero.application.building import Building
from officorama.buero.application.mending import Mending
from officorama.buero.application.rehoming import Rehoming
from officorama.buero.domain import findings
from officorama.buero.domain.readings import Alert, Checkout, Condition
from officorama.buero.ports.sources import SourceError, Sources
from officorama.git.domain.repository import Branch, Commit, Repository, Taken
from officorama.shared.language import sentence
from officorama.steuerung.domain.post import NotSteerableError
from tests.unit.offices import NOON, person
from tests.unit.post import FakeMailboxes
from tests.unit.test_app import Office, running
from tests.unit.test_dispatch_web import QUICK
from tests.unit.test_dispatch_web import Harbour as Dispatched

ADVICE = "Du hängst. Sieh nach."


class Harbour(Dispatched):
    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.nudges = False

    def sources(self, sources: Sources) -> Sources:
        assert sources.attachments
        nudges = self.nudges
        sources.attachments.change(self.id, lambda office: replace(office, nudges=nudges))
        return replace(super().sources(sources), patrol=PatrolFile(self.own))

    def hangs(self) -> None:
        alert = Alert("haengt:a", self.id, "a", "Hängt.", NOON, ADVICE, can_nudge=True)
        self.world.alerts.answer = (alert,)

    def for_you(self, kind: str) -> list[dict[str, Any]]:
        state = self.office.client.get("/api/stand").json()
        return [each for each in state["fuer_dich"] if each["art"] == kind]

    def waits_for(self, there: Callable[[], object]) -> None:
        end = time.monotonic() + 8
        while not there():
            assert time.monotonic() < end, self.office.client.get("/api/stand").json()
            time.sleep(0.01)

    def sent(self) -> list[str]:
        return [each.text for each in self.post.boxes["k-a"].letters]

    def merged(self) -> int:
        """Eine Karte, deren Branch schon im Hauptbranch ist."""
        number = self.add()
        commit = Commit("c1", NOON, "Kran", worktree="D:\\Hafen\\kran")
        branch = Branch(f"karte-{number}", "c1", taken=Taken.MERGED)
        repository = Repository(NOON, commits=(commit,), branches=(branch,))
        self.world.checkouts.answer = {self.id: Checkout(repository)}
        return number

    def notice(self) -> str:
        self.waits_for(lambda: self.for_you("fund"))
        [found] = self.for_you("fund")
        return found["id"]

    def fixes(self, notice: str) -> tuple[int, Any]:
        return self.office.says(f"funde/{quote(notice, safe='')}/richten")


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


def test_switched_on_it_nudges_once_also_after_a_restart(harbour: Harbour) -> None:
    harbour.hangs()
    with harbour.open():
        harbour.waits_for(lambda: harbour.for_you("warnung"))
        time.sleep(0.05)
        assert harbour.sent() == []
    harbour.nudges = True
    with harbour.open():
        harbour.waits_for(harbour.sent)
        harbour.waits_for(lambda: not harbour.for_you("warnung"))
    with harbour.open():
        time.sleep(0.1)
        assert harbour.sent() == [ADVICE]
        assert harbour.for_you("warnung") == []


def test_a_nudge_taken_back_is_not_sent_again(harbour: Harbour) -> None:
    harbour.hangs()
    harbour.nudges = True
    with harbour.open():
        harbour.waits_for(harbour.sent)
        [letter] = harbour.post.boxes["k-a"].letters
        assert harbour.office.says(f"personen/a/nachrichten/{letter.id}/zurueckziehen")[0] == 204
        harbour.waits_for(lambda: harbour.for_you("warnung"))
        time.sleep(0.05)
        assert harbour.sent() == []


@pytest.mark.parametrize("source", ["alerts", "helpers", "people"])
def test_on_old_data_nobody_is_nudged(harbour: Harbour, source: str) -> None:
    """Und der Nutzer liest jede Warnung selbst."""
    harbour.nudges = True
    with harbour.open():
        time.sleep(0.05)
        getattr(harbour.world, source).answer = SourceError(sentence("source.silent"))
        time.sleep(0.1)
        if source != "alerts":
            harbour.hangs()
            harbour.waits_for(lambda: harbour.for_you("warnung"))
        time.sleep(0.1)
        assert harbour.sent() == []


def test_a_card_in_main_is_finished_with_one_click(harbour: Harbour) -> None:
    number = harbour.merged()
    with harbour.open():
        notice = harbour.notice()
        [found] = harbour.for_you("fund")
        assert found["fund"] == {"art": "schon_im_hauptbranch", "knopf": True}
        assert harbour.fixes(notice) == (204, None)
        assert harbour.board.card(harbour.id, number).card.column is Column.DONE
        harbour.waits_for(lambda: not harbour.for_you("fund"))
        assert harbour.fixes(notice) == (404, {"detail": "Das hat sich inzwischen erledigt."})


def test_what_is_fine_stays_away_after_a_restart(harbour: Harbour) -> None:
    number = harbour.merged()
    with harbour.open():
        notice = harbour.notice()
        assert harbour.office.says(f"warnungen/{quote(notice, safe='')}/verstanden") == (204, None)
        assert harbour.office.says(f"warnungen/{quote(notice, safe='')}/verstanden")[0] == 404
    with harbour.open():
        time.sleep(0.1)
        assert harbour.for_you("fund") == []
    assert harbour.board.card(harbour.id, number).card.column is Column.NEXT


@pytest.mark.parametrize(
    ("error", "status", "says"),
    [
        (NotSteerableError(), 409, "Die Nachricht hat gerade niemanden erreicht."),
        (PermissionError(), 503, "Das ließ sich nicht speichern, darum ging nichts hinaus."),
        (BoardError(sentence("source.silent")), 503, ""),
    ],
)
def test_what_did_not_work_is_said(
    harbour: Harbour,
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
    status: int,
    says: str,
) -> None:
    harbour.merged()

    def refuses(*_: object) -> None:
        raise error

    with harbour.open():
        notice = harbour.notice()
        monkeypatch.setattr(Mending, "fix", refuses)
        answer = harbour.fixes(notice)
        assert answer[0] == status
        assert says in answer[1]["detail"]


def test_who_left_gives_the_card_on_with_one_click(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(findings, "SOON", timedelta())  # Die Uhr steht hier.
    number = harbour.add()
    gone = Actor("weg", "Boje", "Spiel")
    harbour.board.take(harbour.id, number, gone)
    later = harbour.world.people.answer
    assert not isinstance(later, Exception)
    given: list[str] = []
    give = Rehoming.give

    def notes(self: Rehoming, office: str, card: int, to: str) -> None:
        given.append(to)
        give(self, office, card, to)

    monkeypatch.setattr(Rehoming, "give", notes)
    left = person(
        "weg",
        harbour.id,
        name="Boje",
        role="Spiel",
        condition=Condition.AWAY,
        since=NOON - timedelta(hours=1),
    )
    harbour.world.people.answer = (*later, left)
    with harbour.open():
        assert harbour.fixes(harbour.notice()) == (204, None)
    assert given == ["a"]
    holder = harbour.board.card(harbour.id, number).card.holder
    assert holder
    assert holder.id == "a"
    assert harbour.board.card(harbour.id, number).entries[-1].who == USER


def test_in_the_demo_a_nudge_stays_known_until_it_ends() -> None:
    """Und ab Sekunde 165 ist der Branch einer Karte schon im Hauptbranch."""

    def until(client: httpx2.Client, there: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
        end = time.monotonic() + 20
        while not there(state := client.get("/api/stand").json()):
            assert time.monotonic() < end, state["fuer_dich"]
            time.sleep(0.02)
        return state

    def warned(state: dict[str, Any]) -> bool:
        return any(each["person"] == "mondhafen-industrie" for each in state["fuer_dich"])

    building = Building(*demo(standing_at=75), QUICK)
    with running(building) as (client, _, _):
        until(client, warned)
        switch = "bueros/mondhafen/einstellungen/stupst_an"
        assert Office(client, FakeMailboxes()).says(switch, wert=True)[0] == 200

        def nudged() -> list[str]:
            known = building.patrolling and building.patrolling.shown()
            return [each.person for each in known.nudges.values()] if known else []

        # Fällig ist sie, sobald der Schalter an ist. Hinaus geht sie mit der nächsten Runde.
        until(client, lambda state: nudged() and not warned(state))
        assert nudged() == ["mondhafen-industrie"]
    with running(Building(*demo(standing_at=170), QUICK)) as (client, _, _):
        state = until(client, lambda state: any(each["fund"] for each in state["fuer_dich"]))
        [found] = [each["fund"] for each in state["fuer_dich"] if each["fund"]]
        assert found == {"art": "schon_im_hauptbranch", "knopf": True}
