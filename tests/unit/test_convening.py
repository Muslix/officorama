"""„Meeting einberufen“ ohne Feierabend, und was davon in „Für dich“ steht (Spec 6)."""

from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from typing import Any

import pytest

from officorama.board.application.counting import Counting
from officorama.board.application.meeting import Meetings
from officorama.board.domain.actors import USER
from officorama.board.domain.meetings import Stage as Held
from officorama.board.domain.refusals import DamagedError
from officorama.board.domain.rule import Decision
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_board import THINKS
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.convening import Convening
from officorama.buero.application.evening import NotNowError
from officorama.buero.application.evening_meeting import COMES, LIMIT
from officorama.buero.domain.events import MeetingBegins
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.rhythm import Rhythm
from officorama.buero.domain.starting import NoStartsError
from officorama.buero.domain.state import Notice, NoticeKind
from officorama.shared.language import Sentence, sentence
from officorama.shared.roles import EXAMINER
from tests.rounds import Rounds
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.test_app import HEADERS, running
from tests.unit.test_evening_meeting import CHAIRS, Meet
from tests.unit.test_evening_web import office, until

MEETING = "/api/bueros/mondhafen/meeting"


class Call(Meet):
    def __init__(self) -> None:
        self.changes = 0
        super().__init__()

    def open(self) -> None:
        super().open()
        self.convening = Convening(
            self.at_board,
            self.commands,
            self if self.starts else None,  # pyright: ignore[reportArgumentType]
            self.state,
            lambda: self.now,
            self.changed,
        )

    def changed(self) -> None:
        self.changes += 1

    def convenes(self) -> None:
        self.convening.convene("hafen")

    def refuses_it(self, words: str) -> None:
        with pytest.raises(NotNowError) as caught:
            self.convenes()
        assert words in german(caught.value.why)

    def notices(self, kind: NoticeKind) -> list[Notice]:
        return [each for each in self.state().for_you if each.kind is kind]


@pytest.fixture
def scene() -> Call:
    return Call()


def test_it_starts_the_examiner_and_only_once(scene: Call) -> None:
    scene.convenes()
    [(role, words)] = scene.assignments
    assert (role, CHAIRS in words) == (EXAMINER, True)
    assert (scene.stages_at_board(), scene.changes) == ([Held.RUNNING], 1)
    scene.refuses_it("Meeting 2 läuft schon.")
    assert len(scene.assignments) == 1


def test_whoever_can_chair_already_gets_a_message(scene: Call) -> None:
    scene.comes()
    scene.convenes()
    assert (scene.assignments, len(scene.words("pruefer"))) == ([], 1)
    scene.holds_it()
    assert scene.stages_at_board() == [Held.HELD]
    scene.convenes()
    assert len(scene.words("pruefer")) == 2


def test_without_an_examiner_the_lead_chairs(scene: Call) -> None:
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    scene.convenes()
    assert CHAIRS in scene.words("leitung")[-1]
    scene.convening.call_off("hafen")
    scene.goes("leitung")
    scene.refuses_it("Die Leitung ist nicht da")


def test_whoever_cannot_be_reached_is_named(scene: Call, monkeypatch: pytest.MonkeyPatch) -> None:
    """Auch die Leitung: Einen Prüfer, der nicht kam, gibt es hier gar nicht."""

    def full(*_: object) -> None:
        raise OSError

    monkeypatch.setattr(scene.commands, "write", full)
    scene.office = replace(scene.office, roles=replace(scene.office.roles, hidden=(EXAMINER,)))
    name = scene.members["leitung"].name
    scene.refuses_it(f"{name} war nicht zu erreichen. Das Meeting hat nicht begonnen.")
    assert scene.stages_at_board() == [Held.BROKEN]


def broken(*_: object, **__: object) -> None:
    raise DamagedError(sentence("board.unreadable"))


def test_if_it_cannot_begin_none_runs(scene: Call, monkeypatch: pytest.MonkeyPatch) -> None:
    scene.refusal = NoStartsError()
    scene.refuses_it("nur unter Windows")
    assert scene.stages_at_board() == [Held.BROKEN]
    with monkeypatch.context() as without:
        without.setattr(Meetings, "open", broken)
        scene.refuses_it("Das Board ging gerade nicht")
    scene.founds(adopted=False)
    scene.refuses_it("nur in einem Büro mit Team")
    with pytest.raises(UnknownOfficeError):
        scene.convening.convene("werft")

    nowhere = Call()
    nowhere.starts = False
    nowhere.open()
    nowhere.refuses_it("nur unter Windows")


def test_the_user_calls_it_off_and_nothing_has_changed(scene: Call) -> None:
    scene.convening.call_off("hafen")
    scene.convenes()
    scene.convening.call_off("hafen")
    scene.convening.call_off("hafen")
    assert (scene.stages_at_board(), scene.changes) == ([Held.BROKEN], 2)


def test_what_nobody_finishes_is_cleared_away(scene: Call, monkeypatch: pytest.MonkeyPatch) -> None:
    """Er ist noch da, trägt aber nichts ein. Vielleicht fragt er gerade jemanden."""
    assert not scene.convening.tend()
    scene.comes()
    scene.convenes()
    scene.now += COMES + LIMIT
    assert not scene.convening.tend()
    scene.now += timedelta(seconds=1)
    with monkeypatch.context() as locked:
        locked.setattr(Meetings, "abandon", broken)
        assert not scene.convening.tend()
    assert scene.convening.tend()
    assert scene.stages_at_board() == [Held.BROKEN]


def test_it_ends_when_the_chair_leaves(scene: Call) -> None:
    scene.convenes()
    scene.now += timedelta(minutes=1)
    assert not scene.convening.tend()  # Er startet noch.
    scene.comes()
    assert not scene.convening.tend()
    scene.goes("pruefer")
    assert scene.convening.tend()
    assert scene.stages_at_board() == [Held.BROKEN]
    # War er schon fertig, ändert sein Gehen nichts mehr.
    scene.comes()
    scene.convenes()
    scene.holds_it()
    scene.goes("pruefer")
    assert not scene.convening.tend()
    assert scene.stages_at_board() == [Held.BROKEN, Held.HELD]


def test_nobody_waits_long_for_a_chair_who_never_comes(scene: Call) -> None:
    scene.convenes()
    scene.now += COMES
    assert not scene.convening.tend()
    scene.now += timedelta(seconds=1)
    assert scene.convening.tend()
    assert scene.stages_at_board() == [Held.BROKEN]


def test_after_a_restart_only_the_time_counts(scene: Call) -> None:
    scene.convenes()
    scene.open()
    scene.now += COMES + LIMIT
    assert not scene.convening.tend()
    scene.now += timedelta(seconds=1)
    assert scene.convening.tend()


# Für dich


def test_a_proposal_waits_for_the_user_until_he_decides(scene: Call) -> None:
    scene.comes()
    scene.convenes()
    scene.holds_it(change="Hol zuerst main.")
    [notice] = scene.notices(NoticeKind.RULE)
    assert (notice.id, notice.number, notice.text) == ("regel:hafen:1", 1, "Hol zuerst main.")
    assert notice.proposal
    assert (notice.proposal.meeting, notice.proposal.roles) == (2, ())
    assert notice.proposal.measured
    assert german(notice.proposal.measured) == (
        "Gemessen an: Rückfragen, je Karte. Bisher im Schnitt 4, aus einem Fall."
    )
    team = scene.state().offices[0].team
    assert team
    assert team.review
    assert (team.review.proposal, team.review.change) == ("Hol zuerst main.", "")

    scene.at_board.meetings.decide("hafen", 1, Decision.CONFIRM, USER)
    assert scene.notices(NoticeKind.RULE) == []
    team = scene.state().offices[0].team
    assert team
    assert team.review
    assert (team.review.proposal, team.review.change) == ("", "Hol zuerst main.")


def test_left_to_the_lead_it_stays_visible_and_says_so(scene: Call) -> None:
    scene.at_board.meetings.entrust("hafen", lead_decides=True)
    scene.comes()
    scene.convenes()
    scene.holds_it(change="Hol zuerst main.")

    def by_lead() -> bool:
        [notice] = scene.notices(NoticeKind.RULE)
        assert notice.proposal
        return notice.proposal.by_lead

    assert by_lead()
    scene.at_board.meetings.entrust("hafen", lead_decides=False)
    assert not by_lead()


def test_a_meeting_that_is_due_is_told_once_and_not_at_the_evening(scene: Call) -> None:
    done = (NOON, NOON + timedelta(minutes=1), NOON + timedelta(minutes=2))
    scene.completed = done
    assert scene.notices(NoticeKind.MEETING) == []  # Zum Feierabend kommt es ohnehin.
    scene.office = replace(scene.office, meetings=Rhythm.TASKS, meeting_after=3)
    scene.team = replace(scene.team, review=None)
    [notice] = scene.notices(NoticeKind.MEETING)
    assert (notice.id, notice.since) == ("meeting:hafen:0", done[-1])
    assert isinstance(notice.text, Sentence)
    assert "sind 3 Aufgaben fertig" in german(notice.text)
    scene.convenes()
    assert scene.notices(NoticeKind.MEETING) == []
    scene.convening.call_off("hafen")
    scene.founds(adopted=False)  # Ohne Team hält niemand eines.
    assert scene.notices(NoticeKind.MEETING) == []
    scene.founds()
    assert len(scene.notices(NoticeKind.MEETING)) == 1
    scene.convenes()


# Das Ereignis, mit dem die Seite es vorspielt


def test_the_page_hears_of_each_result_once(scene: Call) -> None:
    source = OfficeBoards(Counting(scene.sheets), lambda: NOON)
    scene.comes()

    def begins() -> list[object]:
        return [each for each in source.read().events if isinstance(each, MeetingBegins)]

    scene.convenes()
    assert begins() == []
    scene.holds_it()
    assert begins() == [MeetingBegins("hafen", NOON)]
    assert begins() == []
    scene.convenes()
    scene.holds_it()
    assert begins() == [MeetingBegins("hafen", NOON)]
    # Was beim Start schon da ist, zählt nicht.
    source = OfficeBoards(Counting(scene.sheets), lambda: NOON)
    assert begins() == []


# Über echtes HTTP, in der Vorführung


def test_from_the_button_to_the_rule_in_the_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    rounds, clock = Rounds(monkeypatch), [40.0]
    monkeypatch.setattr(OfficeBoards, "interval", 0.02)
    sources, at = demo(clock=lambda: clock[0])
    clock[0] = 60.0  # Die Vorführung begann bei 40.
    building = Building(sources, at, Pace(freshen=0.01, muster=0.01, dispatch=0.01))
    with running(building) as (client, _, _):
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        client.headers |= HEADERS | {"X-Officorama-Kennzeichen": token}

        def runs(true: Callable[[dict[str, Any]], object]) -> dict[str, Any]:
            while not true(found := client.get("/api/stand").json()):
                assert clock[0] < 110, found["fuer_dich"]
                clock[0] += 1
                rounds.settle(evening=False)
            return found

        assert client.post(MEETING).status_code == 204
        assert client.post(MEETING).status_code == 409
        until(lambda: office(client), lambda one: one["board"]["meeting"])
        assert client.post(MEETING + "/abbrechen").status_code == 204
        until(lambda: office(client), lambda one: not one["board"]["meeting"])
        assert client.post("/api/bueros/werft/meeting").status_code == 404
        assert client.post("/api/bueros/vereinsseite/meeting").status_code == 409

        def proposed(state: dict[str, Any]) -> list[dict[str, Any]]:
            return [each for each in state["fuer_dich"] if each["art"] == "regel"]

        assert client.post(MEETING).status_code == 204
        [notice] = proposed(runs(proposed))
        assert notice["text"] == "Hol vor jedem Push zuerst den Stand von main."
        assert notice["regel"]["fuer"] == ["Leveldesign", "Grafik"]
        path = f"/api/bueros/mondhafen/ablauf/{notice['nummer']}/entscheidung"
        assert client.post(path, json={"art": "vielleicht"}).status_code == 422
        answer = client.post(path, json={"art": "bestaetigen", "fuer": ["Grafik"]})
        [rule] = [each["regel"] for each in answer.json()["aenderungen"] if each["regel"]]
        assert (rule["stand"], rule["fuer"], rule["beitraege"]) == ("gilt", ["Grafik"], [1])
        assert rule["entschieden"]["wer"]["id"] == "du"
        assert client.post(path, json={"art": "bestaetigen"}).status_code == 409

        def heard(state: dict[str, Any]) -> list[str]:
            return [
                person["rolle"]
                for person in state["bueros"][0]["personen"]
                if any(notice["text"] in each["text"] for each in person["post"])
            ]

        assert heard(runs(heard)) == ["Grafik"]


def test_in_the_demo_the_lead_decides_if_the_user_leaves_it_to_it(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rounds, clock = Rounds(monkeypatch), [40.0]
    monkeypatch.setattr(OfficeBoards, "interval", 0.02)
    sources, at = demo(clock=lambda: clock[0])
    clock[0] = 60.0
    building = Building(sources, at, Pace(freshen=0.01, muster=0.01, dispatch=0.01))
    with running(building) as (client, _, _):
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        client.headers |= HEADERS | {"X-Officorama-Kennzeichen": token}
        setting = "/api/bueros/mondhafen/einstellungen/meeting_entscheidet"
        assert client.post(setting, json={"wert": "leitung"}).is_success
        assert client.post(MEETING).status_code == 204

        board = sources.board
        assert board
        while not board.meetings.for_lead("mondhafen"):
            assert clock[0] < 110
            clock[0] += 1
            rounds.settle(evening=False)

        begun = at()

        def decides() -> list[str]:
            state = client.get("/api/stand").json()
            return [each["regel"]["entscheidet"] for each in state["fuer_dich"] if each["regel"]]

        def rule() -> dict[str, Any]:
            numbers = client.get("/api/bueros/mondhafen/ablauf").json()
            [found] = [each["regel"] for each in numbers["aenderungen"] if each["regel"]]
            return found

        assert until(decides, bool) == ["leitung"]
        assert (rule()["stand"], rule()["entscheidet"]) == ("vorgeschlagen", "leitung")
        while at() < begun + THINKS:
            clock[0] += 1
        found = until(rule, lambda one: one["entschieden"])
        assert (found["stand"], found["entscheidet"]) == ("gilt", None)
        assert found["entschieden"]["wer"]["rolle"] == "Leitung"
        assert until(decides, lambda open_ones: not open_ones) == []
