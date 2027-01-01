"""`GET /api/personen/<id>/gespraech`: Soll ist das Beispiel in docs/spec.md, Abschnitt 5."""

from dataclasses import replace
from datetime import timedelta
from typing import Any, cast

import httpx2
import pytest

from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Person
from officorama.buero.ports.talks import Talks
from officorama.sitzungen.domain.talk import Part, PartKind, TalkPage
from tests.unit.offices import NOON, FakeWorld
from tests.unit.test_app import running
from tests.unit.test_wire import differences, example


class FakeTalks(Talks):
    def __init__(self) -> None:
        self.asked: list[tuple[str, str, str | None]] = []
        self.broken = False
        self.page = TalkPage(
            (
                Part("s:0:0", PartKind.USER, NOON, "Bau <b>ein</b> Tor", count=1),
                Part("s:9:0", PartKind.STEPS, NOON, until=NOON + timedelta(minutes=3), count=12),
                Part("s:20:0", PartKind.SESSION, NOON, "Halbes Emoji \ud83d"),
                Part("t:neu", PartKind.AFRESH, None),
            ),
            "s:0",
            "s:99",
        )

    def _answer(self, person: Person, way: str, place: str | None = None) -> TalkPage:
        self.asked.append((person.id, way, place))
        if self.broken:
            raise PermissionError
        return self.page

    def latest(self, person: Person) -> TalkPage:
        return self._answer(person, "latest")

    def before(self, person: Person, place: str) -> TalkPage:
        return self._answer(person, "before", place)

    def after(self, person: Person, place: str) -> TalkPage:
        return self._answer(person, "after", place)


def asked(talks: Talks | None, *paths: str) -> list[httpx2.Response]:
    sources = replace(FakeWorld().sources(), talks=talks)
    building = Building(sources, lambda: NOON, Pace(publish=0.01))
    with running(building) as (client, _, _):
        return [client.get(f"/api/personen/{path}") for path in paths]


def test_the_page_gets_the_talk_as_the_spec_says() -> None:
    [answer] = asked(FakeTalks(), "p1/gespraech")
    content = cast("dict[str, Any]", answer.json())
    wanted = example("/api/personen/<id>/gespraech")
    assert list(differences(wanted, content, "gespraech")) == []
    assert [part["art"] for part in content["teile"]] == ["du", "schritte", "sitzung", "neubeginn"]
    assert content["teile"][0]["text"] == "Bau <b>ein</b> Tor"
    assert content["teile"][1] | {"anzahl": 12} == content["teile"][1]
    assert content["teile"][2]["text"] == "Halbes Emoji \ufffd"
    assert (content["aelter"], content["neuer"], content["von_vorn"]) == ("s:0", "s:99", False)


def test_the_page_asks_for_older_and_newer_parts_by_their_place() -> None:
    talks = FakeTalks()
    asked(talks, "p1/gespraech", "p1/gespraech?vor=s:5", "p1/gespraech?nach=s:99")
    assert talks.asked == [("p1", "latest", None), ("p1", "before", "s:5"), ("p1", "after", "s:99")]


@pytest.mark.parametrize("talks", [FakeTalks(), None])
def test_nobody_reads_the_talk_of_someone_unknown(talks: Talks | None) -> None:
    [answer] = asked(talks, "niemand/gespraech" if talks else "p1/gespraech")
    assert answer.status_code == 404
    assert answer.json() == {"detail": "Diese Person ist nicht mehr da."}


def test_an_unreadable_transcript_is_a_sentence() -> None:
    talks = FakeTalks()
    talks.broken = True
    [answer] = asked(talks, "p1/gespraech")
    assert answer.status_code == 503
    assert answer.json() == {"detail": "Das Protokoll dieser Session ist gerade nicht zu lesen."}
