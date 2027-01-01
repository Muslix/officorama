"""Über Ideen entscheiden, so wie die Seite es tut: Was die Leitung davon erfährt und was danach
am Board steht (docs/adr/0051-ideen-entscheiden.md)."""

from collections.abc import Generator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from officorama.board.application.answers import IN_A_LETTER
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.rules import Draft
from officorama.buero.domain.readings import Condition
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.post import DeliveredError
from tests.unit.boards import GAME, LEAD, Desk
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_board_web import Site, opened

LEADER = person("p-leitung", role="Leitung", mailbox="k-1", steerable=True)


class Round:
    """Ein Büro, an dessen Board eine Sitzung Ideen gelegt hat."""

    def __init__(self, site: Site, desk: Desk, world: FakeWorld, post: FakeMailboxes) -> None:
        self.site = site
        self.desk = desk
        self.world = world
        self.post = post

    def suggest(self, title: str = "Möwen", actor: Actor = GAME) -> int:
        return self.desk.board.create("hafen", Draft(Texts(title)), actor)

    def decide(self, number: int, decision: str, remark: str = "") -> Any:
        answer = self.site.post(f"karten/{number}/idee", {"entscheidung": decision, "satz": remark})
        assert answer.status_code == 200, answer.text
        return answer.json()

    @property
    def letters(self) -> list[str]:
        return [letter.text for letter in self.post.boxes["k-1"].letters]


@pytest.fixture
def ideas(tmp_path: Path) -> Generator[Round]:
    post, world = FakeMailboxes(), FakeWorld()
    post.reports("k-1", session="s-1")
    world.people.answer = (LEADER,)
    steering = Steering(post, FakeEnclosures(), lambda: NOON, lambda: "x")
    with opened(tmp_path, world, steering) as site:
        yield Round(site, Desk(tmp_path), world, post)


def test_do_tells_the_lead_once_and_puts_the_card_under_next(ideas: Round) -> None:
    number = ideas.suggest()
    said = ideas.decide(number, "machen", "Aber nur\ndrei.")
    assert (said["leitung"], said["karte"]["spalte"]) == ("benachrichtigt", "als_naechstes")
    [letter] = ideas.letters
    assert letter.startswith(
        "Der Nutzer will die Idee 1 umsetzen, „Möwen“. Er sagt dazu: „Aber nur drei.“ Sie liegt"
    )
    # Ein Doppelklick, oder die Antwort ging verloren.
    again = ideas.decide(number, "machen", "Aber nur\ndrei.")
    assert (again["leitung"], again["karte"]) == (None, said["karte"])
    assert len(ideas.letters) == 1


def test_many_at_once_are_still_one_letter(ideas: Round) -> None:
    number = ideas.suggest()
    with ThreadPoolExecutor(6) as pool:
        steps = [pool.submit(ideas.decide, number, "machen") for _ in range(6)]
    told = [step.result()["leitung"] for step in steps]
    assert sorted(told, key=str) == [None] * 5 + ["benachrichtigt"]
    assert len(ideas.letters) == 1
    assert ideas.letters[0].startswith("Der Nutzer will die Idee 1 umsetzen, „Möwen“. Sie liegt")


def test_later_and_no_are_none_of_the_leads_business(ideas: Round) -> None:
    later, no = ideas.suggest(), ideas.suggest("Nebel")
    assert ideas.decide(later, "spaeter")["leitung"] is None
    said = ideas.decide(no, "nein", "Zu düster.")
    assert (said["leitung"], ideas.letters) == (None, [])
    card = said["karte"]
    assert (card["entschieden"], card["ausgeblendet"], card["spalte"]) == ("nein", True, "ideen")
    assert (card["verlauf"][-1]["was"], card["verlauf"][-1]["text"]) == ("abgelehnt", "Zu düster.")
    shown = ideas.site.get("board")["karten"]
    assert [(card["nummer"], card["entschieden"]) for card in shown] == [(later, "spaeter")]


def test_what_the_lead_put_off_says_so_and_why(ideas: Round) -> None:
    by_lead, by_user = ideas.suggest(), ideas.suggest("Nebel")
    board = ideas.desk.board
    for number, actor in ((by_lead, LEAD), (by_user, USER)):
        board.move("hafen", number, Column.NEXT, USER)
        board.move("hafen", number, Column.IDEAS, actor, reason="Erst der Kran.")
    shown = {card["nummer"]: card for card in ideas.site.get("board")["karten"]}
    said = {number: (c["entschieden"], c["zurueckgestellt_weil"]) for number, c in shown.items()}
    assert said == {by_lead: ("zurueckgestellt", "Erst der Kran."), by_user: ("spaeter", None)}


def test_an_unread_letter_is_taken_back_with_the_decision(ideas: Round) -> None:
    number = ideas.suggest()
    ideas.decide(number, "machen")
    said = ideas.decide(number, "offen")
    assert (said["leitung"], ideas.letters) == (None, [])
    assert (said["karte"]["spalte"], said["karte"]["entschieden"]) == ("ideen", None)
    # Noch einmal „Machen“ ist wieder etwas Neues.
    assert ideas.decide(number, "machen")["leitung"] == "benachrichtigt"
    assert len(ideas.letters) == 1


def test_a_letter_the_lead_has_read_is_followed_by_another(
    ideas: Round, monkeypatch: pytest.MonkeyPatch
) -> None:
    def delivered(*_: str) -> tuple[str, ...]:
        raise DeliveredError

    monkeypatch.setattr(ideas.post, "withdraw", delivered)
    number = ideas.suggest()
    ideas.decide(number, "machen")
    assert ideas.decide(number, "nein", "Doch nicht.")["leitung"] == "benachrichtigt"
    [_, letter] = ideas.letters
    assert letter.startswith("Karte 1, „Möwen“, ist doch keine Aufgabe")
    assert ideas.desk.card(number).hidden


@pytest.mark.parametrize(
    ("people", "told"),
    [
        ((), "keine"),
        ((person("p2", role="Leitung", condition=Condition.AWAY),), "keine"),
        ((person("p2", role="Leitung"),), "nicht_erreicht"),
    ],
)
def test_without_a_lead_the_decision_still_counts(
    ideas: Round, people: tuple[Any, ...], told: str
) -> None:
    ideas.world.people.answer = people
    number = ideas.suggest()
    while {each["id"] for each in persons(ideas)} != {each.id for each in people}:
        pass
    said = ideas.decide(number, "machen")
    assert (said["leitung"], said["karte"]["spalte"]) == (told, "als_naechstes")
    assert ideas.desk.card(number).column is Column.NEXT
    assert ideas.letters == []
    assert ideas.decide(number, "offen")["leitung"] == told
    assert ideas.desk.card(number).column is Column.IDEAS


def persons(ideas: Round) -> list[Any]:
    [office] = ideas.site.client.get("/api/stand").json()["bueros"]
    return office["personen"]


def test_a_long_remark_is_cut_in_the_letter_and_whole_on_the_card(ideas: Round) -> None:
    number, remark = ideas.suggest(), "x" * (IN_A_LETTER + 1)
    ideas.decide(number, "machen", remark)
    assert "x … (ganz: Werkzeug `karte`, Nummer 1)“ Sie liegt" in ideas.letters[0]
    assert ideas.desk.detail(number).entries[-1].text == remark


def test_what_cannot_be_decided_changes_nothing(ideas: Round) -> None:
    number = ideas.suggest()
    ideas.decide(number, "machen")
    ideas.desk.board.take("hafen", number, LEAD)
    before = ideas.desk.detail(number)
    for path, body, status, words in [
        (f"karten/{number}/idee", {"entscheidung": "offen"}, 409, "liegt unter „In Arbeit“"),
        ("karten/9/idee", {"entscheidung": "machen"}, 404, "Nummer 9"),
        (f"karten/{number}/idee", {"entscheidung": "vielleicht"}, 422, ""),
    ]:
        answer = ideas.site.post(path, body)
        assert (answer.status_code, words in answer.text) == (status, True)
    assert ideas.desk.detail(number) == before
    assert len(ideas.letters) == 1


def test_new_ideas_are_one_line_for_the_user_behind_the_questions(ideas: Round) -> None:
    for title in ("Möwen", "Nebel"):
        ideas.suggest(title)
    ideas.desk.ask()
    ideas.decide(ideas.suggest("Wal"), "spaeter")

    def notices() -> list[Any]:
        return ideas.site.client.get("/api/stand").json()["fuer_dich"]

    while len(found := notices()) < 2:
        pass
    assert [(each["art"], each["id"]) for each in found] == [
        ("aufgabe", "aufgabe:hafen:3"),
        ("ideen", "ideen:hafen"),
    ]
    assert (found[1]["text"], found[1]["buero"], found[1]["person"]) == (
        "2 neue Ideen",
        "hafen",
        None,
    )
    assert ideas.site.tally()["neue_ideen"] == 2
    ideas.decide(1, "nein")
    ideas.decide(2, "machen")
    while len(notices()) > 1:
        pass
    assert ideas.site.tally()["neue_ideen"] == 0


def test_the_user_writes_and_changes_what_belongs_to_an_idea(ideas: Round) -> None:
    given = {"nutzen": "Leben", "aufwand": "klein", "erster_schritt": "Zeichnen"}
    card = ideas.site.post("karten", {"titel": "Möwen", **given}).json()
    assert {name: card[name] for name in given} == given
    assert card["entschieden"] == "spaeter"  # Er kennt sie, sie ist nicht neu.
    changed = ideas.site.post("karten/1", {"fassung": 1, "aufwand": "gross"}).json()
    assert {name: changed[name] for name in given} == given | {"aufwand": "gross"}
    changed = ideas.site.post("karten/1", {"fassung": 2, "aufwand": "", "nutzen": ""}).json()
    assert (changed["aufwand"], changed["nutzen"]) == (None, "")
    assert changed["erster_schritt"] == "Zeichnen"
    assert changed["verlauf"][-1]["vorher"] == {"nutzen": "Leben", "aufwand": "gross"}
    assert ideas.desk.detail(1).entries[0].who == USER
