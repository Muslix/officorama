"""Etwas in Auftrag geben, so wie die Seite es tut: was die Leitung davon erfährt
(docs/adr/0082-auftraege.md)."""

from typing import Any

import pytest

from officorama.board.application.answers import IN_A_LETTER
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft
from officorama.steuerung.domain.post import DeliveredError
from tests.unit.boards import LEAD
from tests.unit.offices import person
from tests.unit.test_ideas_web import Round, ideas, persons

__all__ = ["ideas"]

WISHES = "Der Hafen bei Nacht:\n- Laternen\n- Leuchtturm"


def write(ideas: Round, text: str = WISHES) -> Any:
    answer = ideas.site.post("auftraege", {"text": text})
    assert answer.status_code == 201, answer.text
    return answer.json()


def put_away(ideas: Round, number: int = 1, action: str = "ausblenden") -> Any:
    answer = ideas.site.post(f"auftraege/{number}/{action}", {})
    assert answer.status_code == 200, answer.text
    return answer.json()


def test_the_lead_gets_the_whole_text_and_what_to_do(ideas: Round) -> None:
    said = write(ideas)
    assert said["leitung"] == "benachrichtigt"
    commission = said["auftrag"]
    assert commission.pop("zeit").startswith("2026-12-28T")
    assert commission == {
        "nummer": 1,
        "text": WISHES,
        "stand": "neu",
        "karten": [],
        "fertig": 0,
        "wartet_auf_dich": [],
        "aufgeteilt": None,
        "ausgeblendet": False,
    }
    [letter] = ideas.letters
    assert WISHES in letter
    assert "`anlegen` und `auftrag: 1`" in letter
    assert "`melden` mit `aufgeteilt: 1`" in letter
    card = ideas.desk.board.create(
        "hafen", Draft(Texts("Laternen"), Column.NEXT, commission=1), LEAD
    )
    board = ideas.site.get("board")
    assert [(each["stand"], each["karten"]) for each in board["auftraege"]] == [("laeuft", [card])]
    assert [each["auftrag"] for each in board["karten"]] == [1]


def test_a_long_one_says_where_the_rest_is(ideas: Round) -> None:
    write(ideas, "x" * (IN_A_LETTER + 1))
    assert "x … (ganz: Werkzeug `aufgaben`, `auftrag: 1`)" in ideas.letters[0]


def test_taken_back_before_the_lead_read_it_leaves_no_trace(ideas: Round) -> None:
    write(ideas)
    said = put_away(ideas)
    assert (said["leitung"], said["auftrag"]["ausgeblendet"], ideas.letters) == (None, True, [])
    assert ideas.site.get("board")["auftraege"] == []
    assert put_away(ideas)["leitung"] is None
    assert put_away(ideas, action="einblenden")["leitung"] == "benachrichtigt"
    assert len(ideas.letters) == 1


def test_a_letter_already_read_is_followed_by_another(
    ideas: Round, monkeypatch: pytest.MonkeyPatch
) -> None:
    def delivered(*_: str) -> tuple[str, ...]:
        raise DeliveredError

    monkeypatch.setattr(ideas.post, "withdraw", delivered)
    write(ideas)
    assert put_away(ideas)["leitung"] == "benachrichtigt"
    assert ideas.letters[-1].startswith("Auftrag 1 hat sich erledigt")


def test_an_old_window_does_not_put_away_what_is_running_by_now(ideas: Round) -> None:
    """Dort steht noch „Zurückziehen“, während die Leitung gerade die erste Karte anlegte."""
    write(ideas)
    number = ideas.desk.board.create("hafen", Draft(Texts("Laternen"), commission=1), LEAD)
    for _ in range(2):  # Auch aufgeteilt läuft er noch, bis die Karte fertig ist.
        answer = ideas.site.post("auftraege/1/ausblenden", {})
        assert (answer.status_code, "Auftrag 1 läuft" in answer.text) == (409, True)
        ideas.desk.board.commissions.split("hafen", 1, "Laternen sind Karte 1", LEAD)
    [shown] = ideas.site.get("board")["auftraege"]
    assert (shown["stand"], shown["karten"], len(ideas.letters)) == ("laeuft", [number], 1)


def test_without_a_card_in_sight_it_can_be_withdrawn_before_it_is_split(ideas: Round) -> None:
    """Die Leitung hörte mittendrin auf, und der Nutzer blendete ihre eine Karte aus."""
    write(ideas)
    ideas.desk.board.create("hafen", Draft(Texts("Laternen"), commission=1), LEAD)
    ideas.desk.board.hide_card("hafen", 1, USER)
    said = put_away(ideas)["auftrag"]
    assert (said["stand"], said["ausgeblendet"], ideas.letters) == ("laeuft", True, [])
    assert ideas.site.get("board")["auftraege"] == []


def test_with_cards_putting_it_away_is_none_of_the_leads_business(ideas: Round) -> None:
    write(ideas)
    ideas.desk.board.create("hafen", Draft(Texts("Laternen"), commission=1), LEAD)
    ideas.desk.board.commissions.split("hafen", 1, "Laternen sind Karte 1", LEAD)
    ideas.desk.board.hide_card("hafen", 1, USER)
    for action in ("ausblenden", "einblenden"):
        assert put_away(ideas, action=action)["leitung"] is None
    assert len(ideas.letters) == 1


@pytest.mark.parametrize(
    ("people", "told"), [((), "keine"), ((person("p2", role="Leitung"),), "nicht_erreicht")]
)
def test_without_a_lead_it_is_on_the_board_all_the_same(
    ideas: Round, people: tuple[Any, ...], told: str
) -> None:
    ideas.world.people.answer = people
    while {each["id"] for each in persons(ideas)} != {each.id for each in people}:
        pass
    assert write(ideas)["leitung"] == told
    assert [each["nummer"] for each in ideas.site.get("board")["auftraege"]] == [1]


def test_what_cannot_be_is_refused(ideas: Round) -> None:
    for path, body, status in [
        ("auftraege", {"text": " "}, 422),
        ("auftraege", {}, 422),
        ("auftraege/9/ausblenden", {}, 404),
        ("auftraege/1/loeschen", {}, 422),
    ]:
        assert ideas.site.post(path, body).status_code == status, path
    assert ideas.letters == []
