"""Steht eine Übergabe nur in der Datei, bietet das Büro der Rolle an, sie ans Board mitzunehmen."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import Actor
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.own_files import AlertsFile
from officorama.buero.adapters.watched_alerts import WatchedAlerts
from officorama.buero.application.building import Building
from officorama.buero.application.lookout import Lookout
from officorama.buero.domain.readings import Addressee, Alert, Condition, Person, handed_in
from officorama.buero.domain.taking_along import FromBefore, OldFiles, from_before
from officorama.team.domain.old_handovers import OldHandover
from officorama.team.domain.team import Team
from tests.unit.boards import GAME, Desk
from tests.unit.language import said
from tests.unit.offices import NOON, person
from tests.unit.test_app import running
from tests.unit.test_squads_web import QUICK

FILES = {
    "Spiel": "docs/spiel/UEBERGABE.md",
    "Prüfer": "docs/pruefer/UEBERGABE.md",
    "Ton": "docs/sound/ton/UEBERGABE.md",
}


def old(written: datetime | None = NOON, *roles: str) -> Team:
    """Ein Projekt, in dem die Dateien von früher noch liegen."""
    found = [OldHandover(role, FILES[role], written) for role in roles or FILES]
    return Team(old_handovers=tuple(found))


class Move:
    """Ein Büro, dessen Rollen bisher in Dateien übergaben."""

    def __init__(self, folder: Path) -> None:
        self.desk = Desk(folder)
        self.team = old()
        self.people: tuple[Person, ...] = (person(GAME.id, role="spiel"),)
        self.counting = Counting(BoardFile(folder))
        self.lookout = Lookout(AlertsFile(folder), lambda: NOON)
        self.alerts = self.watching(self.before)

    def watching(self, before: Callable[[], FromBefore]) -> WatchedAlerts:
        return WatchedAlerts(
            self.lookout,
            lambda: self.people,
            lambda: None,
            lambda: None,
            tuple,
            dict,
            before=before,
        )

    def before(self) -> FromBefore:
        return from_before({"hafen": self.team}, handed_in(self.counting.tallies()), self.people)

    @property
    def offered(self) -> list[str]:
        """Wem es angeboten wird, etwas mitzunehmen."""
        found = self.alerts.read().value
        return [alert.person for alert in found if alert.person]

    @property
    def not_yet(self) -> list[Alert]:
        """Was niemand mitnehmen kann, weil gerade niemand die Rolle hat."""
        return [
            alert
            for alert in self.alerts.read().value
            if alert.person is None and alert.addressee is Addressee.PERSON
        ]

    def hands_over(self, *roles: str) -> None:
        for role in roles:
            self.desk.board.hand_over("hafen", None, "Hält.", Actor(f"p-{role}", role, role))

    @property
    def to_clear(self) -> list[Alert]:
        """Was die Leitung wegräumen soll."""
        return [alert for alert in self.alerts.read().value if alert.addressee is Addressee.LEAD]


@pytest.fixture
def move(tmp_path: Path) -> Move:
    move = Move(tmp_path)
    move.desk.add()
    return move


def test_the_role_is_offered_a_prepared_message(move: Move) -> None:
    [alert] = move.alerts.read().value
    assert (alert.office, alert.person, alert.addressee) == ("hafen", GAME.id, Addressee.PERSON)
    assert said(alert.text).startswith("Die Übergabe von Spiel steht nur in docs/spiel/UEBERGABE")
    message = said(alert.suggestion or "")
    for words in ("docs/spiel/UEBERGABE.md", "`melden`", "1.500 Zeichen", "`wissen`", "lass"):
        assert words in message


def test_it_is_offered_too_where_the_tasks_are_still_in_the_file(tmp_path: Path) -> None:
    assert Move(tmp_path).offered == [GAME.id]


def test_a_file_nobody_wrote_into_is_not_worth_it(move: Move) -> None:
    move.team = old(None)
    assert move.offered == []


def test_once_a_handover_is_on_the_board_the_offer_is_gone(move: Move) -> None:
    move.desk.board.hand_over("hafen", None, "Der Greifer hält.", GAME)
    assert move.offered == []


def test_a_handover_of_an_earlier_session_counts_for_the_role(move: Move) -> None:
    before = Actor("p-frueher", "Spiel gestern", "Spiel")
    move.desk.board.hand_over("hafen", None, "Der Greifer hält.", before)
    assert move.offered == []


def test_only_whoever_is_here_can_bring_it_along(move: Move) -> None:
    here = move.people[0]
    move.people = (
        replace(here, condition=Condition.AWAY),
        person("p-2", office="turm", role="Spiel"),
        person("p-3", role=None),
        person("p-4", role="Prüfer"),
        person("p-5", role="Prüfer"),
    )
    assert move.offered == ["p-4"]
    move.team = Team()
    assert move.offered == []


def test_understood_is_understood_for_the_role(move: Move) -> None:
    [alert] = move.alerts.read().value
    move.lookout.acknowledge(alert.id)
    move.people = (person("p-morgen", role="Spiel"),)
    assert move.offered == []


def test_whoever_has_gone_still_counts_for_what_he_handed_over(move: Move) -> None:
    move.desk.board.hand_over("hafen", None, "Der Greifer hält.", replace(GAME, role=None))
    move.people = (replace(move.people[0], condition=Condition.AWAY),)
    assert [said(each.text) for each in move.not_yet] == [
        "2 Übergaben stehen nur in ihren alten Dateien, und niemand mit diesen Rollen ist da:"
        " docs/pruefer/UEBERGABE.md (Prüfer), docs/sound/ton/UEBERGABE.md (Ton). Sobald jemand da"
        " ist, kannst du sie ans Board mitnehmen lassen. Braucht sie niemand mehr, klick auf"
        " „Verstanden“. Dann können die Dateien weg."
    ]


def test_before_the_board_was_read_nothing_is_missing(move: Move) -> None:
    assert from_before({"hafen": move.team}, None, move.people) == FromBefore()


def test_the_lead_clears_the_files_away_once_nothing_is_left_in_them(move: Move) -> None:
    assert move.to_clear == []  # Erst nimmt jede Rolle mit, was nur dort steht.
    move.hands_over("Spiel", "Prüfer")
    assert move.to_clear == []
    move.hands_over("Ton")
    [alert] = move.to_clear
    assert (alert.office, alert.person) == ("hafen", None)
    assert said(alert.text).startswith("Übergaben stehen nur noch am Board. 3 alte Dateien")
    message = said(alert.suggestion or "")
    for words in (*FILES.values(), "`git rm`", "Regeldateien", "CLAUDE.md", "Committe", "`wissen`"):
        assert words in message
    move.lookout.acknowledge(alert.id)
    assert move.to_clear == []
    # Kommt später noch eine dazu, fragt das Büro nicht noch einmal.
    move.team = old(NOON, "Ton")
    assert move.to_clear == []


def test_the_lead_first_looks_at_what_is_newer_than_the_board(move: Move) -> None:
    move.team = old(NOON, "Spiel", "Ton")
    move.hands_over("Spiel", "Ton")
    [alert] = move.to_clear
    assert "Uhrzeit der Datei" not in said(alert.suggestion or "")
    [board] = [
        each for each in handed_in(move.counting.tallies())["hafen"] if each.by.role == "Ton"
    ]
    late = OldHandover("Ton", FILES["Ton"], board.at + timedelta(minutes=1))
    move.team = Team(old_handovers=(*old(NOON, "Spiel").old_handovers, late))
    [alert] = move.to_clear
    message = said(alert.suggestion or "")
    assert "schrieb dort nach der letzten Übergabe am Board noch jemand hinein" in message
    assert f"fang damit an: {FILES['Ton']}.\n2. " in message
    assert move.offered == []  # Nach dem Wechsel eines Branches ist jede Datei neu.


def test_what_a_role_left_that_nobody_has_right_now_holds_the_clearing_up(move: Move) -> None:
    """Morgens ist zuerst nur die Leitung da: Was die anderen nur in der Datei haben, bleibt."""
    move.team = old(NOON, "Spiel", "Ton")
    move.people = (person("p-1", role="Leitung"),)
    [alert] = move.not_yet
    assert (alert.office, alert.suggestion, move.offered, move.to_clear) == ("hafen", None, [], [])
    # Kommt jemand mit der Rolle, bekommt er sein Angebot wie sonst.
    move.people = (*move.people, person("p-2", role="Ton"))
    assert (move.offered, move.not_yet, move.to_clear) == (["p-2"], [], [])
    move.hands_over("Ton")
    [alert] = move.not_yet
    assert "docs/spiel/UEBERGABE.md (Spiel)" in said(alert.text)
    assert "Ton" not in said(alert.text)
    move.hands_over("Spiel")
    assert (move.offered, move.not_yet, len(move.to_clear)) == ([], [], 1)


def test_for_a_role_nobody_starts_any_more_the_user_can_let_go(move: Move, tmp_path: Path) -> None:
    move.team, move.people = old(NOON, "Spiel", "Ton"), ()
    [alert] = move.not_yet
    move.lookout.acknowledge(alert.id)
    assert (move.not_yet, len(move.to_clear)) == ([], 1)
    move.people = (person("p-1", role="Ton"),)
    assert move.offered == []
    # Auch nach einem Neustart.
    move.lookout = Lookout(AlertsFile(tmp_path), lambda: NOON)
    move.alerts = move.watching(move.before)
    assert (move.offered, move.not_yet, len(move.to_clear)) == ([], [], 1)


def test_letting_go_counts_only_for_the_roles_that_were_named(move: Move) -> None:
    move.team, move.people = old(NOON, "Ton"), ()
    [seen] = move.not_yet
    move.team = old(NOON, "Spiel", "Ton")
    assert len(move.not_yet) == 1
    move.lookout.acknowledge(seen.id)  # Seine Seite zeigte noch den Hinweis von vorhin.
    [alert] = move.not_yet
    assert "docs/spiel/UEBERGABE.md (Spiel)" in said(alert.text)
    assert move.to_clear == []


def test_a_file_nobody_wrote_into_can_go_at_once(move: Move) -> None:
    move.team, move.people = old(None), ()
    assert (move.not_yet, len(move.to_clear)) == ([], 1)


def test_whoever_says_no_to_taking_it_along_can_still_have_it_cleared(move: Move) -> None:
    move.team = old(NOON, "Spiel")
    [alert] = move.alerts.read().value
    move.lookout.acknowledge(alert.id)
    assert (move.offered, len(move.to_clear)) == ([], 1)


def test_a_single_file_is_named(move: Move) -> None:
    move.team = old(NOON, "Spiel")
    move.hands_over("Spiel")
    [alert] = move.to_clear
    assert "docs/spiel/UEBERGABE.md liest niemand mehr" in said(alert.text)
    move.team = Team()
    assert move.to_clear == []


def test_an_open_offer_elsewhere_does_not_hold_it_up(move: Move) -> None:
    here = OldFiles("turm", ("docs/ton/UEBERGABE.md",))
    before = move.before()
    move.alerts = move.watching(lambda: replace(before, files=(*before.files, here)))
    assert [alert.office for alert in move.to_clear] == ["turm"]


def test_the_demo_offers_it_too() -> None:
    with running(Building(*demo(standing_at=140), QUICK)) as (client, _, _):
        for_you = client.get("/api/stand").json()["fuer_dich"]
    [found] = [each for each in for_you if "UEBERGABE.md" in each["text"]]
    assert found["person"] == "mondhafen-grafik"
    assert "docs/grafik/UEBERGABE.md" in found["vorschlag"]


def test_the_demo_names_what_nobody_can_bring_along() -> None:
    with running(Building(*demo(standing_at=143), QUICK)) as (client, _, _):
        for_you = client.get("/api/stand").json()["fuer_dich"]
    [found] = [each for each in for_you if "UEBERGABE.md" in each["text"]]
    assert (found["buero"], found["person"], found["vorschlag"]) == ("mondhafen", None, None)
    assert "docs/pruefer/UEBERGABE.md (Prüfer)" in found["text"]


def test_the_demo_shows_the_files_to_clear_away() -> None:
    with running(Building(*demo(standing_at=147), QUICK)) as (client, _, _):
        for_you = client.get("/api/stand").json()["fuer_dich"]
    [found] = [each for each in for_you if "UEBERGABE.md" in each["text"]]
    assert (found["buero"], found["person"]) == ("mondhafen", None)
    assert "`git rm`" in found["vorschlag"]
