"""Ideen: Nur der Nutzer entscheidet, und was er nicht will, kommt nicht wieder
(docs/adr/0051-ideen-entscheiden.md)."""

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.application.board import Arrangement, Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Column, Effort, Texts, Verdict
from officorama.board.domain.history import What
from officorama.board.domain.ideas import Declined
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rules import Decision, Draft
from officorama.board.domain.tally import NewIdeas, Tally
from tests.unit.boards import ART, GAME, LEAD, NOON, Clock, Desk, refused
from tests.unit.language import german
from tests.unit.test_board_entry import at_work
from tests.unit.test_board_tools import Talk

IDEAS = Actor("p-ideen", "Ideen", "Ideen")
GULLS = Texts(
    "Möwen", benefit="Der Hafen lebt.", effort=Effort.SMALL, first_step="Eine Möwe zeichnen."
)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def suggest(desk: Desk, texts: Texts | str = "Möwen", actor: Actor = GAME) -> int:
    texts = Texts(texts) if isinstance(texts, str) else texts
    return desk.board.create("hafen", Draft(texts), actor)


def decide(desk: Desk, number: int, decision: Decision, remark: str = "") -> bool:
    return desk.board.decide("hafen", number, decision, remark, USER)


def tally_of(folder: Path) -> Tally:
    return Counting(BoardFile(folder)).tallies()["hafen"]


def test_do_makes_a_task_that_the_lead_has_to_distribute(desk: Desk) -> None:
    number = suggest(desk, GULLS)
    assert decide(desk, number, Decision.DO, "Aber nur drei.")
    card = desk.card(number)
    assert (card.column, card.verdict, card.meant_for, card.hidden) == (
        Column.NEXT,
        None,
        None,
        False,
    )
    assert card.texts == GULLS
    entry = desk.detail(number).entries[-1]
    assert (entry.who, entry.what, entry.text) == (USER, What.PLANNED, "Aber nur drei.")


def test_later_stays_and_no_disappears_with_its_reason(desk: Desk) -> None:
    later, no = suggest(desk), suggest(desk, "Nebel")
    decide(desk, later, Decision.LATER)
    decide(desk, no, Decision.NO, "Zu düster.")
    assert desk.titles(Column.IDEAS) == ["Möwen"]
    assert (desk.card(later).verdict, desk.card(later).hidden) == (Verdict.LATER, False)
    assert (desk.card(no).verdict, desk.card(no).hidden) == (Verdict.NO, True)
    assert desk.history(later) == [What.CREATED, What.LATER]
    assert desk.board.declined("hafen") == (Declined(no, "Nebel", "Zu düster."),)


@pytest.mark.parametrize("decision", [Decision.DO, Decision.LATER, Decision.NO])
def test_every_decision_can_be_taken_back(desk: Desk, decision: Decision) -> None:
    number = suggest(desk)
    before = desk.card(number)
    decide(desk, number, decision, "Mal sehen.")
    assert decide(desk, number, Decision.OPEN)
    assert desk.card(number) == before
    assert desk.history(number)[-1] is What.UNDECIDED
    assert desk.board.declined("hafen") == ()


def test_from_one_decision_straight_to_another(desk: Desk) -> None:
    number = suggest(desk)
    for decision, column, hidden in (
        (Decision.NO, Column.IDEAS, True),
        (Decision.DO, Column.NEXT, False),
        (Decision.LATER, Column.IDEAS, False),
        (Decision.NO, Column.IDEAS, True),
        (Decision.LATER, Column.IDEAS, False),
    ):
        assert decide(desk, number, decision)
        assert (desk.card(number).column, desk.card(number).hidden) == (column, hidden)


@pytest.mark.parametrize("decision", Decision)
def test_the_same_decision_twice_happens_once(desk: Desk, decision: Decision) -> None:
    number = suggest(desk)
    if decision is Decision.OPEN:
        decide(desk, number, Decision.NO)
    assert decide(desk, number, decision, "Gern.")
    after = desk.detail(number)
    assert not decide(desk, number, decision, "Gern.")  # Die Antwort ging verloren.
    assert not decide(desk, number, decision)
    assert desk.detail(number) == after
    assert not decide(desk, number, decision, "Und bald.")
    assert desk.detail(number).entries[-1].text == "Und bald."


def test_once_somebody_works_on_it_nothing_is_taken_back(desk: Desk) -> None:
    number = suggest(desk)
    decide(desk, number, Decision.DO)
    desk.board.take("hafen", number, LEAD)
    with refused(Reason.WRONG_COLUMN, "liegt unter „In Arbeit“"):
        decide(desk, number, Decision.OPEN)
    assert desk.card(number).holder == LEAD


@pytest.mark.parametrize("actor", [LEAD, GAME])
def test_only_the_user_makes_a_task_of_an_idea(desk: Desk, actor: Actor) -> None:
    number = suggest(desk)
    before = desk.board.look("hafen")
    steps: list[Callable[[], object]] = [
        lambda: desk.board.move("hafen", number, Column.NEXT, actor),
        lambda: desk.board.arrange("hafen", number, Arrangement(column=Column.NEXT), actor),
        *(
            lambda each=each: desk.board.decide("hafen", number, each, "", actor)
            for each in Decision
        ),
    ]
    for step in steps:
        with refused(Reason.USER_DECIDES):
            step()
    assert desk.board.look("hafen") == before


def test_the_lead_cannot_go_around_it_with_a_second_card(desk: Desk) -> None:
    suggest(desk)
    with refused(Reason.TWIN, "Karte 1"):
        desk.board.create("hafen", Draft(Texts("Möwen!"), Column.NEXT), LEAD)


def test_nobody_gets_an_idea_as_the_next_task(desk: Desk, tmp_path: Path) -> None:
    """Auch dann nicht, wenn sich jeder von selbst die nächste nimmt."""
    number = suggest(desk)
    desk.board.arrange("hafen", number, Arrangement(role="Spiel"), LEAD)
    assert tally_of(tmp_path).coming == ()
    with refused(Reason.WRONG_COLUMN):
        desk.board.take("hafen", number, GAME)
    decide(desk, number, Decision.DO)
    assert [each.number for each in tally_of(tmp_path).coming] == [number]


@pytest.mark.parametrize("title", ["Möwen", " MÖWEN ", "„Möwen“ …"])
def test_the_same_idea_comes_only_once(desk: Desk, title: str) -> None:
    number = suggest(desk)
    with refused(Reason.TWIN, f"Karte {number}"):
        suggest(desk, title)
    decide(desk, number, Decision.DO)
    with refused(Reason.TWIN):
        suggest(desk, title)
    decide(desk, number, Decision.NO)
    for column in (Column.IDEAS, Column.NEXT):
        with refused(Reason.DECLINED, f"schon abgelehnt: Karte {number}"):
            desk.board.create("hafen", Draft(Texts(title), column), LEAD)
    assert len(desk.board.look("hafen").contents.cards) == 1
    # Er selbst darf es sich anders überlegen.
    assert suggest(desk, title, USER) == 2


def test_what_is_done_or_hidden_may_come_again(desk: Desk) -> None:
    done, hidden = desk.in_column(Column.DONE), suggest(desk)
    desk.board.hide_card("hafen", hidden, USER)
    suggest(desk, desk.card(done).texts.title)
    suggest(desk)
    assert desk.titles(Column.IDEAS) == ["Kran", "Möwen"]


def test_titles_without_a_letter_are_compared_too(desk: Desk) -> None:
    suggest(desk, "🏗")
    suggest(desk, "🌊")
    with refused(Reason.TWIN):
        suggest(desk, "🏗")


def test_a_declined_idea_that_is_shown_again_is_open(desk: Desk) -> None:
    number = suggest(desk)
    decide(desk, number, Decision.NO)
    desk.board.hide_card("hafen", number, USER, hidden=False)
    assert desk.card(number).is_new_idea
    desk.board.hide_card("hafen", number, USER)
    assert desk.card(number).verdict is None  # Ausgeblendet ist nicht abgelehnt.
    suggest(desk)


def test_new_are_only_ideas_the_user_has_not_seen(desk: Desk, tmp_path: Path) -> None:
    first = suggest(desk)
    suggest(desk, "Nebel", ART)
    suggest(desk, "Von mir", USER)
    since = desk.detail(first).entries[0].at
    assert tally_of(tmp_path).ideas == NewIdeas(2, since)
    decide(desk, first, Decision.LATER)
    ideas = tally_of(tmp_path).ideas
    assert ideas
    assert (ideas.count, ideas.since > since) == (1, True)
    decide(desk, 2, Decision.NO)
    assert tally_of(tmp_path).ideas is None


def shelve(desk: Desk, number: int, actor: Actor = LEAD, reason: str = "Erst der Kran") -> None:
    wishes = Arrangement(column=Column.IDEAS, reason=reason)
    desk.board.arrange("hafen", number, wishes, actor)


def plan(desk: Desk, number: int, actor: Actor = LEAD) -> None:
    desk.board.arrange("hafen", number, Arrangement(column=Column.NEXT), actor)


def test_what_was_put_off_is_no_new_idea_and_says_why(desk: Desk, tmp_path: Path) -> None:
    by_lead, by_user = desk.add(), desk.add("Tor")
    shelve(desk, by_lead)
    shelve(desk, by_user, USER)
    assert not desk.card(by_lead).is_new_idea
    assert not desk.card(by_user).is_new_idea
    assert tally_of(tmp_path).ideas is None
    shelved = desk.board.look("hafen").shelved
    assert {number: entry.text for number, entry in shelved.items()} == {by_lead: "Erst der Kran"}
    desk.board.move("hafen", by_user, Column.NEXT, USER)
    assert desk.card(by_user).verdict is None


def test_what_the_lead_put_off_the_lead_brings_back(desk: Desk) -> None:
    number = desk.add()
    shelve(desk, number)
    with refused(Reason.USER_DECIDES):
        plan(desk, number, GAME)
    plan(desk, number)
    assert (desk.card(number).column, desk.card(number).verdict) == (Column.NEXT, None)
    assert desk.history(number)[-2:] == [What.SHELVED, What.PLANNED]
    shelve(desk, number, reason="Doch noch nicht")
    assert desk.board.look("hafen").shelved[number].text == "Doch noch nicht"
    plan(desk, number, USER)  # Der Nutzer darf es natürlich auch.


@pytest.mark.parametrize("decision", [Decision.LATER, Decision.NO])
def test_what_the_user_said_about_it_the_lead_never_undoes(desk: Desk, decision: Decision) -> None:
    number = desk.add()
    shelve(desk, number)
    decide(desk, number, decision)
    before = desk.detail(number)
    with pytest.raises(RefusedError):
        plan(desk, number)
    assert desk.detail(number) == before
    # Nimmt er es zurück, gilt wieder, was vorher galt.
    decide(desk, number, Decision.SHELVED)
    plan(desk, number)
    assert desk.card(number).column is Column.NEXT


def test_what_the_user_put_off_stays_until_they_say_so(desk: Desk) -> None:
    number = desk.add()
    shelve(desk, number, USER)
    with refused(Reason.USER_DECIDES):
        plan(desk, number)
    assert desk.card(number).column is Column.IDEAS


def test_on_an_older_board_only_what_the_lead_put_off_is_theirs(tmp_path: Path) -> None:
    [step] = [at for at, each in enumerate(STEPS) if "SET verdict = 'zurueckgestellt'" in each]
    lead, user = [LEAD.id, LEAD.name, LEAD.role], [USER.id, USER.name, USER.role]
    trails = {
        1: [("angelegt", user), ("zurueckgestellt", lead), ("kommentiert", user)],
        2: [("angelegt", user), ("zurueckgestellt", user)],
        3: [("angelegt", [GAME.id, GAME.name, GAME.role])],
        4: [("angelegt", user), ("zurueckgestellt", lead), ("zurueckgenommen", user)],
        5: [("angelegt", user), ("zurueckgestellt", lead), ("spaeter", user)],
    }
    with closing(sqlite3.connect(tmp_path / NAME, autocommit=True)) as file:
        for each in STEPS[:step]:
            file.executescript(each)
        file.execute(f"PRAGMA user_version = {step}")
        for number, trail in trails.items():
            verdict = {2: "spaeter", 5: "spaeter"}.get(number)
            file.execute(
                "INSERT INTO card (office, number, title, description, done_when, files, needs,"
                " version, stage, place, priority, builders, reopened, hidden, known_as, verdict)"
                " VALUES ('hafen', ?, ?, '', '', '[]', '[]', 1, 'ideen', ?, 'normal', '[]', 0, 0,"
                " '', ?)",
                (number, f"Idee {number}", number, verdict),
            )
            file.executemany(
                "INSERT INTO entry (office, number, at, who, what, text, before)"
                " VALUES ('hafen', ?, ?, ?, ?, '', '{}')",
                [(number, NOON.timestamp(), json.dumps(who), what) for what, who in trail],
            )
    board = Board(BoardFile(tmp_path), Clock())
    cards = board.look("hafen").contents.cards
    assert {number: card.verdict for number, card in cards.items()} == {
        1: Verdict.SHELVED,
        2: Verdict.LATER,
        3: None,
        4: None,
        5: Verdict.LATER,
    }
    board.arrange("hafen", 1, Arrangement(column=Column.NEXT), LEAD)
    assert board.look("hafen").contents.cards[1].column is Column.NEXT


def test_an_older_board_gets_the_new_layout_and_keeps_its_ideas(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / NAME, autocommit=True)) as file:
        for step in STEPS[:2]:
            file.executescript(step)
        file.execute("PRAGMA user_version = 2")
        file.execute(
            "INSERT INTO card VALUES ('hafen', 1, 'Möwen', '', '', '[]', '[]', 1, 'ideen', 0,"
            " 'normal', NULL, NULL, '[]', 0, 0, '')"
        )
        file.execute(
            "INSERT INTO entry (office, number, at, who, what, text, before)"
            " VALUES ('hafen', 1, ?, ?, 'angelegt', '', '{}')",
            (NOON.timestamp(), json.dumps([GAME.id, GAME.name, GAME.role])),
        )
    board = Board(BoardFile(tmp_path), Clock())
    assert board.card("hafen", 1).card.texts == Texts("Möwen")
    assert tally_of(tmp_path).ideas == NewIdeas(1, NOON)
    board.decide("hafen", 1, Decision.NO, "", USER)
    assert Board(BoardFile(tmp_path), Clock()).card("hafen", 1).card.verdict is Verdict.NO


def test_what_changed_in_an_idea_stays_in_its_history(desk: Desk) -> None:
    number = suggest(desk, GULLS)
    new = Texts("Möwen", benefit="Mehr Leben.", first_step="Eine Möwe zeichnen.")
    desk.board.edit("hafen", number, lambda _: new, 1, GAME)
    assert desk.card(number).texts == new
    assert desk.detail(number).entries[-1].before == {
        "nutzen": "Der Hafen lebt.",
        "aufwand": "klein",
    }


def test_a_session_suggests_with_or_without_effort_and_reads_it_all(
    desk: Desk, tmp_path: Path
) -> None:
    talk = Talk(tmp_path)
    given = {"nutzen": "Der Hafen lebt.", "aufwand": "klein", "erster_schritt": "Eine zeichnen."}
    talk.reads("vorschlagen", titel="Möwen", **given)
    talk.reads("vorschlagen", titel="Nebel")
    assert (desk.card(1).texts.effort, desk.card(2).texts.effort) == (Effort.SMALL, None)
    whole = talk.reads("karte", nummer=1)
    assert "\nNutzen: Der Hafen lebt.\nAufwand: klein\nErster Schritt: Eine zeichnen." in whole
    assert "Aufwand" not in talk.reads("karte", nummer=2)
    said, refusal = talk.call("vorschlagen", {"titel": "Wal", "aufwand": "riesig"})
    assert (refusal, "„aufwand“ passt nicht" in said) == (True, True)
    decide(desk, 1, Decision.DO, "Aber nur drei.")
    assert "der Nutzer, eingeplant: Aber nur drei." in talk.reads("karte", nummer=1)


def test_who_looks_for_ideas_learns_first_what_the_user_does_not_want(
    desk: Desk, tmp_path: Path
) -> None:
    talk = Talk(tmp_path)
    number = suggest(desk)
    assert talk.reads("aufgaben", spalte="ideen") == "Ideen, 1 bis 1 von 1:\n1 Möwen"
    decide(desk, number, Decision.NO, "Zu\nlaut.")
    assert talk.reads("aufgaben", spalte="ideen").splitlines() == [
        "Unter „Ideen“ liegt nichts.",
        "Vom Nutzer abgelehnt, nicht noch einmal vorschlagen:",
        "1 Möwen: Zu laut.",
    ]
    decide(desk, suggest(desk, "Nebel"), Decision.NO)
    suggest(desk, "Wal")
    assert talk.reads("aufgaben", spalte="ideen").splitlines() == [
        "Ideen, 1 bis 1 von 1:",
        "3 Wal",
        "Vom Nutzer abgelehnt, nicht noch einmal vorschlagen:",
        "2 Nebel",
        "1 Möwen: Zu laut.",
    ]
    assert "vom Nutzer abgelehnt" in talk.reads("karte", nummer=1)
    assert "abgelehnt" not in talk.reads("aufgaben", spalte="fertig")
    for number in range(40):
        decide(desk, suggest(desk, f"Idee {number}"), Decision.NO)
    lines = talk.reads("aufgaben", spalte="ideen").splitlines()
    assert (lines[3], lines[-1]) == ("43 Idee 39", "… und 2 ältere")


def test_the_role_for_ideas_begins_with_the_declined_titles(desk: Desk, tmp_path: Path) -> None:
    decide(desk, suggest(desk), Decision.NO)
    entry = at_work(desk, IDEAS).begin()
    assert "Das hat der Nutzer abgelehnt, schlag es nicht noch einmal vor:\nMöwen\n" in entry
    assert "abgelehnt" not in at_work(desk, GAME).begin()
    for number in range(10):
        decide(desk, suggest(desk, f"Idee {number}"), Decision.NO)
    entry = at_work(desk, IDEAS).begin()
    assert "vor:\nIdee 9\nIdee 8\n" in entry
    assert "… und 3 weitere, siehe `aufgaben` mit `spalte: ideen`" in entry
    desk.board.take("hafen", desk.add(meant_for=None), LEAD)
    assert tally_of(tmp_path).ideas is None


def test_the_copy_names_what_helps_to_decide(desk: Desk) -> None:
    suggest(desk, GULLS)
    copy = desk.board.as_markdown("hafen", "Hafen", german)
    assert "- Aufwand: klein\n\n**Nutzen:**\n\n> Der Hafen lebt.\n\n**Erster Schritt:**" in copy
