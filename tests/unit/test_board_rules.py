"""Jede Regel des Boards aus docs/spec.md, Abschnitt 3.9, über die echte Datenbank."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from officorama.board.application.board import Board
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Contents, Priority, Texts
from officorama.board.domain.history import Entry, What, sent_back
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.order import Spot
from officorama.board.domain.refusals import Reason, RefusedError, StaleError
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.buero.adapters.demo_board import DemoBoard
from officorama.buero.domain.merging import merged_with
from tests.unit.boards import (
    ART,
    EXAMINER,
    FOR_GAME,
    GAME,
    LEAD,
    NOBODY,
    NOON,
    SECOND_GAME,
    Clock,
    Desk,
    refused,
    rename,
)


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def test_a_card_goes_all_the_way_and_remembers_who_did_what(desk: Desk) -> None:
    draft = Draft(Texts("  Kran \n hält ", "a\r\nb\n", "50 Kisten", ("kran.gd", "kran.gd"), ()))
    number = desk.board.create("hafen", draft, GAME)
    desk.board.assign("hafen", number, FOR_GAME, LEAD)
    desk.board.move("hafen", number, Column.NEXT, USER)
    desk.board.take("hafen", number, GAME)
    assert desk.card(number).holder == GAME
    desk.board.comment("hafen", number, "Hält schon 20", GAME)
    desk.board.submit("hafen", number, GAME, "bitte mit Sturm testen")
    desk.board.approve("hafen", number, ART)

    detail = desk.detail(number)
    assert detail.card.texts == Texts("Kran hält", "a\nb", "50 Kisten", ("kran.gd",))
    assert (detail.card.column, detail.card.holder) == (Column.DONE, None)
    assert [(entry.who.name, entry.what, entry.text) for entry in detail.entries] == [
        (GAME.name, What.CREATED, ""),
        (LEAD.name, What.ASSIGNED, "Spiel"),
        (USER.name, What.PLANNED, ""),
        (GAME.name, What.TAKEN, ""),
        (GAME.name, What.COMMENTED, "Hält schon 20"),
        (GAME.name, What.SUBMITTED, "bitte mit Sturm testen"),
        (ART.name, What.APPROVED, ""),
    ]
    times = [entry.at for entry in detail.entries]
    assert times == sorted(set(times))


def test_a_card_has_at_most_one_person(desk: Desk) -> None:
    number = desk.add()
    desk.board.take("hafen", number, GAME)
    desk.board.take("hafen", number, GAME)  # Noch einmal, weil die Antwort verloren ging.
    with refused(Reason.TAKEN, "Karte 1 hat schon Weiter am Spiel."):
        desk.board.take("hafen", number, SECOND_GAME)
    with refused(Reason.TAKEN):
        desk.board.take("hafen", number, USER)
    assert desk.card(number).holder == GAME
    assert desk.history(number).count(What.TAKEN) == 1
    desk.board.give_back("hafen", number, GAME)
    desk.board.take("hafen", number, USER)
    with refused(Reason.TAKEN, "Karte 1 hat schon der Nutzer."):
        desk.board.take("hafen", number, GAME)


def test_who_built_it_does_not_check_it(desk: Desk) -> None:
    number = desk.add()
    # Der Erste gibt sie zurück, ein Zweiter baut sie fertig: Beide haben daran gebaut.
    desk.board.take("hafen", number, GAME)
    desk.board.give_back("hafen", number, GAME, "Pause")
    desk.board.take("hafen", number, SECOND_GAME)
    desk.board.submit("hafen", number, SECOND_GAME)
    for builder in (GAME, SECOND_GAME, replace(GAME, name="Umbenannt", role="Tester")):
        with refused(Reason.BUILT_IT):
            desk.board.approve("hafen", number, builder)
        with refused(Reason.BUILT_IT):
            desk.board.reopen("hafen", number, builder, "doch nicht")
    desk.board.approve("hafen", number, ART)
    assert desk.card(number).column is Column.DONE


def test_even_the_lead_does_not_check_its_own_work(desk: Desk) -> None:
    number = desk.in_column(Column.CHECKING, LEAD)
    with refused(Reason.BUILT_IT):
        desk.board.approve("hafen", number, LEAD)


def test_the_user_has_the_last_word_even_on_their_own_work(desk: Desk) -> None:
    number = desk.in_column(Column.CHECKING, USER)
    desk.board.approve("hafen", number, USER)
    assert desk.card(number).column is Column.DONE


def test_reopened_counts_and_needs_a_reason(desk: Desk) -> None:
    number = desk.in_column(Column.CHECKING)
    with refused(Reason.MISSING, "Der Grund fehlt"):
        desk.board.reopen("hafen", number, ART, " \n ")
    desk.board.reopen("hafen", number, ART, "Kiste fällt")
    assert (desk.card(number).column, desk.card(number).reopened) == (Column.NEXT, 1)
    assert desk.detail(number).entries[-1].text == "Kiste fällt"
    desk.board.take("hafen", number, GAME)
    desk.board.submit("hafen", number, GAME)
    desk.board.approve("hafen", number, ART)
    # Auch Fertiges geht wieder auf, wenn der Fehler später auffällt.
    desk.board.move("hafen", number, Column.NEXT, USER, reason="Nach dem Laden weg")
    assert (desk.card(number).column, desk.card(number).reopened) == (Column.NEXT, 2)


@pytest.mark.parametrize(
    ("whats", "reopened", "back"),
    [
        ([What.SUBMITTED, What.REOPENED], 1, 1),
        ([What.SUBMITTED, What.APPROVED, What.REOPENED], 1, 0),
        # Nach dem „gut“ kam im Branch etwas dazu: Fertig war sie trotzdem.
        ([What.SUBMITTED, What.APPROVED, What.CHECK_AGAIN, What.REOPENED], 1, 0),
        # Zweimal zählte schon die Datei, aus der sie kam, und dort war sie fertig.
        ([What.ARRIVED, What.SUBMITTED, What.REOPENED], 3, 1),
        # Eine Sicherung von früher kam zurück.
        ([What.SUBMITTED, What.REOPENED, What.SUBMITTED, What.REOPENED, What.RESTORED], 1, 1),
    ],
)
def test_who_only_came_back_from_checking_was_never_done(
    whats: list[What], reopened: int, back: int
) -> None:
    assert sent_back([Entry(1, NOON, LEAD, what) for what in whats], reopened) == back


@pytest.mark.parametrize("actor", [GAME, NOBODY])
def test_only_lead_and_user_order_and_distribute(desk: Desk, actor: Actor) -> None:
    number = desk.add()
    board = desk.board
    forbidden: list[Callable[[], object]] = [
        lambda: board.prioritise("hafen", number, Priority.URGENT, actor),
        lambda: board.assign("hafen", number, None, actor),
        lambda: board.move("hafen", number, Column.NEXT, actor),
        lambda: board.move("hafen", number, Column.IDEAS, actor),
        lambda: board.hide_card("hafen", number, actor),
        lambda: board.create("hafen", Draft(Texts("x"), Column.NEXT), actor),
        lambda: board.create("hafen", Draft(Texts("x"), priority=Priority.HIGH), actor),
        lambda: board.create("hafen", Draft(Texts("x"), meant_for=FOR_GAME), actor),
    ]
    before = board.look("hafen")
    for step in forbidden:
        with refused(Reason.ONLY_LEAD):
            step()
    assert board.look("hafen") == before


def test_lead_and_user_order_and_distribute(desk: Desk) -> None:
    number = desk.add()
    for actor, priority in ((LEAD, Priority.URGENT), (USER, Priority.LOW)):
        desk.board.prioritise("hafen", number, priority, actor)
        assert desk.card(number).priority is priority
    before = desk.history(number)
    desk.board.prioritise("hafen", number, Priority.LOW, USER)
    desk.board.assign("hafen", number, Meant("Spiel"), USER)
    assert desk.history(number) == before  # Nichts geändert, nichts im Verlauf.
    desk.board.assign("hafen", number, None, USER)
    assert desk.card(number).meant_for is None
    desk.board.move("hafen", number, Column.IDEAS, LEAD)
    assert desk.card(number).column is Column.IDEAS


def test_only_who_is_meant_takes_a_card(desk: Desk) -> None:
    for_role, nobody = desk.add(), desk.add(meant_for=None)
    for_person = desk.add(meant_for=Meant("Spiel 2", SECOND_GAME.id))
    with refused(Reason.FOR_OTHERS, "Karte 1 ist für Spiel."):
        desk.board.take("hafen", for_role, ART)
    with refused(Reason.UNASSIGNED):
        desk.board.take("hafen", nobody, GAME)
    with refused(Reason.FOR_OTHERS):
        desk.board.take("hafen", for_person, GAME)
    desk.board.take("hafen", for_person, SECOND_GAME)
    desk.board.take("hafen", for_role, SECOND_GAME)
    desk.board.take("hafen", nobody, LEAD)


def test_what_waits_cannot_be_taken(desk: Desk) -> None:
    first, question = desk.add("Kai"), desk.ask()
    number = desk.add("Kran", needs=(first, question))
    assert desk.detail(number).waits_for == (first, question)
    for actor in (GAME, LEAD, USER):
        with refused(Reason.WAITS, "Karte 3 wartet noch auf 1, 2."):
            desk.board.take("hafen", number, actor)
    desk.answer(question, "Nur bei Tag")
    with refused(Reason.WAITS, "wartet noch auf 1."):
        desk.board.take("hafen", number, GAME)
    desk.board.take("hafen", first, GAME)
    desk.board.submit("hafen", first, GAME)
    with refused(Reason.WAITS):  # Zum Prüfen gegeben ist noch nicht fertig.
        desk.board.take("hafen", number, GAME)
    desk.board.approve("hafen", first, USER)
    desk.board.take("hafen", number, GAME)


def test_nobody_waits_for_what_is_hidden(desk: Desk) -> None:
    first, question = desk.add("Kai"), desk.ask()
    number = desk.add("Kran", needs=(first, question))
    desk.board.hide_card("hafen", first, USER)
    desk.board.hide_question("hafen", question, GAME)  # Wer fragt, kann es zurückziehen.
    assert desk.detail(number).waits_for == ()
    desk.board.hide_card("hafen", first, USER, hidden=False)
    assert desk.detail(number).waits_for == (first,)


def test_a_card_never_waits_for_itself(desk: Desk) -> None:
    one, two = desk.add("eins"), desk.add("zwei")
    three = desk.add("drei", needs=(two,))

    def needs(number: int, *others: int) -> None:
        version = desk.card(number).version
        desk.board.edit("hafen", number, lambda texts: replace(texts, needs=others), version, GAME)

    needs(two, one)
    with refused(Reason.CIRCLE, "Dann wartet Karte 1 auf sich selbst: 1 → 3 → 2 → 1."):
        needs(one, three)
    with refused(Reason.CIRCLE, "2 → 2"):
        needs(two, one, two)
    with refused(Reason.CIRCLE, "Karte 4 auf sich selbst"):  # Ihre eigene, künftige Nummer.
        desk.add("vier", needs=(4,))
    # Auch über eine ausgeblendete: Eingeblendet wäre der Kreis sonst da.
    desk.board.hide_card("hafen", two, USER)
    with refused(Reason.CIRCLE):
        needs(one, three)
    assert desk.card(one).texts.needs == ()


def test_needs_name_something_that_is_there(desk: Desk) -> None:
    gone, number = desk.add(), desk.add()
    desk.board.hide_card("hafen", gone, USER)
    with refused(Reason.UNKNOWN, "Die Nummer 1234 gibt es in diesem Büro nicht."):
        desk.add(needs=(1234,))
    with refused(Reason.UNKNOWN, "Die Nummer 9 gibt es in diesem Büro nicht."):
        desk.add(needs=(9,))
    insight = desk.board.knowledge.note("hafen", InsightDraft(Kind.TECHNIQUE, "Drehen"), GAME)
    with refused(Reason.NOTHING_TO_WAIT_FOR, f"Nummer {insight} ist keine Karte und keine Frage."):
        desk.add(needs=(insight,))
    with refused(Reason.HIDDEN):
        desk.board.edit("hafen", number, lambda texts: replace(texts, needs=(gone,)), 1, USER)


def test_only_lead_and_user_take_away_what_a_card_waits_for(desk: Desk) -> None:
    first = desk.add()
    number = desk.add(needs=(first,))

    def free(actor: Actor) -> None:
        desk.board.edit("hafen", number, lambda texts: replace(texts, needs=()), 1, actor)

    with refused(Reason.ONLY_LEAD):
        free(GAME)
    free(LEAD)
    desk.board.take("hafen", number, GAME)


def test_who_writes_on_an_old_version_gets_the_new_one(desk: Desk) -> None:
    number = desk.add("Kran")

    def write(title: str, version: int, actor: Actor) -> None:
        desk.board.edit("hafen", number, lambda texts: replace(texts, title=title), version, actor)

    write("Kran hält", 1, GAME)
    with pytest.raises(StaleError) as caught:
        write("Kran fällt", 1, USER)
    assert caught.value.current == desk.card(number)
    assert (desk.card(number).texts.title, desk.card(number).version) == ("Kran hält", 2)
    write("Kran hält", 1, GAME)  # Dasselbe noch einmal, weil die Antwort verloren ging.
    assert desk.card(number).version == 2
    write("Kran fällt", 2, USER)
    # Was überschrieben wurde, steht im Verlauf.
    edits = [entry.before for entry in desk.detail(number).entries if entry.what is What.EDITED]
    assert edits == [{"titel": "Kran"}, {"titel": "Kran hält"}]


def test_moving_a_card_does_not_disturb_who_writes(desk: Desk) -> None:
    number = desk.add()
    desk.board.take("hafen", number, GAME)
    desk.board.comment("hafen", number, "läuft", GAME)
    desk.board.prioritise("hafen", number, Priority.HIGH, USER)
    desk.board.edit("hafen", number, lambda texts: replace(texts, title="Neu"), 1, USER)
    card = desk.card(number)
    assert (card.texts.title, card.holder, card.priority) == ("Neu", GAME, Priority.HIGH)


def test_only_the_user_answers_and_a_free_answer_always_works(desk: Desk) -> None:
    card = desk.add()
    number = desk.ask(card)
    for actor in (GAME, LEAD):
        with refused(Reason.ONLY_USER):
            desk.board.answer("hafen", number, "Ja", 1, actor)
    desk.answer(number, "Nur bei\nTag")
    question = desk.board.question("hafen", number)
    assert (question.answer, question.version, question.card) == ("Nur bei\nTag", 2, card)
    assert question.answered_at
    assert question.answered_at > question.asked_at
    assert desk.detail(card).questions == (question,)


def test_the_user_may_change_an_answer_but_only_the_one_they_know(desk: Desk) -> None:
    number = desk.ask()
    desk.answer(number, "Ja")
    desk.answer(number, "Ja")
    with pytest.raises(StaleError) as caught:  # Ein zweites Fenster zeigte sie noch offen.
        desk.answer(number, "Nein", 1)
    assert caught.value.current == desk.board.question("hafen", number)
    desk.answer(number, "Nein", 2)
    assert desk.board.question("hafen", number).answer == "Nein"


@pytest.mark.parametrize(
    ("answers", "recommendation", "reason"),
    [
        (("Ja",), "Ja", Reason.ANSWERS),
        (("a", "b", "c", "d", "e"), "a", Reason.ANSWERS),
        (("Ja", " Ja "), "Ja", Reason.ANSWERS),
        (("Ja", "Nein"), "Vielleicht", Reason.RECOMMENDATION),
        (("Ja", "Nein"), " ", Reason.MISSING),
    ],
)
def test_a_question_offers_two_to_four_answers_and_recommends_one(
    desk: Desk, answers: tuple[str, ...], recommendation: str, reason: Reason
) -> None:
    with refused(reason):
        desk.board.ask("hafen", QuestionDraft("Offen?", answers, recommendation), GAME)
    assert desk.board.look("hafen").contents == Contents()


def test_only_who_asked_or_leads_withdraws_a_question(desk: Desk) -> None:
    number = desk.ask(actor=GAME)
    with refused(Reason.ONLY_LEAD):
        desk.board.hide_question("hafen", number, ART)
    desk.board.hide_question("hafen", number, GAME)
    for actor in (GAME, ART):  # Einblenden dürfen nur Leitung und Nutzer.
        with refused(Reason.ONLY_LEAD):
            desk.board.hide_question("hafen", number, actor, hidden=False)
    for actor in (LEAD, USER):
        desk.board.hide_question("hafen", number, actor, hidden=False)
        assert not desk.board.question("hafen", number).hidden
        desk.board.hide_question("hafen", number, LEAD)
    withdrawn = desk.board.look("hafen")
    desk.board.hide_question("hafen", number, LEAD)
    assert desk.board.look("hafen") == withdrawn
    with refused(Reason.HIDDEN):
        desk.answer(number)


def test_hidden_is_never_gone(desk: Desk) -> None:
    number = desk.add()
    desk.board.take("hafen", number, GAME)
    before = desk.card(number)
    desk.board.hide_card("hafen", number, USER)
    desk.board.hide_card("hafen", number, USER)
    assert desk.card(number) == replace(before, hidden=True)
    with refused(Reason.HIDDEN, "Nummer 1 ist ausgeblendet."):
        desk.board.submit("hafen", number, GAME)
    assert desk.add("Neu") == 2  # Ihre Nummer bekommt niemand sonst.
    desk.board.hide_card("hafen", number, USER, hidden=False)
    assert desk.card(number) == before
    assert desk.history(number)[-2:] == [What.HIDDEN, What.SHOWN]


def test_only_who_has_it_passes_it_on(desk: Desk) -> None:
    number = desk.add()
    desk.board.take("hafen", number, GAME)
    for step in (desk.board.submit, desk.board.give_back):
        with refused(Reason.NOT_YOURS, "hat gerade Weiter am Spiel, nicht du"):
            step("hafen", number, SECOND_GAME)
    with refused(Reason.HELD):
        desk.board.assign("hafen", number, Meant("Grafik"), LEAD)
    desk.board.give_back("hafen", number, LEAD)  # Ihre Sitzung gibt es nicht mehr.
    assert (desk.card(number).column, desk.card(number).holder) == (Column.NEXT, None)
    desk.board.take("hafen", number, SECOND_GAME)
    desk.board.submit("hafen", number, USER)


ALLOWED = {
    (Column.IDEAS, Column.NEXT),
    (Column.NEXT, Column.IDEAS),
    (Column.NEXT, Column.RUNNING),
    (Column.RUNNING, Column.NEXT),
    (Column.RUNNING, Column.CHECKING),
    (Column.CHECKING, Column.DONE),
    (Column.CHECKING, Column.NEXT),
    (Column.DONE, Column.NEXT),
}


@pytest.mark.parametrize("start", Column)
@pytest.mark.parametrize("goal", Column)
def test_the_user_drags_a_card_one_step_at_a_time(desk: Desk, start: Column, goal: Column) -> None:
    number = desk.in_column(start)
    if start is goal or (start, goal) in ALLOWED:
        desk.board.move("hafen", number, goal, USER, reason="weil")
        assert desk.card(number).column is goal
    else:
        with refused(Reason.WRONG_COLUMN, "Von dort geht das nicht"):
            desk.board.move("hafen", number, goal, USER, reason="weil")
        assert desk.card(number).column is start


def test_steps_from_the_wrong_column_change_nothing(desk: Desk) -> None:
    idea = desk.add(column=Column.IDEAS)
    for step in (desk.board.take, desk.board.submit, desk.board.give_back, desk.board.approve):
        with refused(Reason.WRONG_COLUMN, "Karte 1 liegt unter „Ideen“"):
            step("hafen", idea, USER)
    with refused(Reason.START):
        desk.board.create("hafen", Draft(Texts("x"), Column.DONE), USER)


def test_a_card_lies_behind_everything_as_urgent_and_where_it_is_dragged(desk: Desk) -> None:
    for title, priority in [
        ("n1", Priority.NORMAL),
        ("d1", Priority.URGENT),
        ("n2", Priority.NORMAL),
        ("l1", Priority.LOW),
        ("d2", Priority.URGENT),
    ]:
        desk.add(title, priority=priority)
    assert desk.titles(Column.NEXT) == ["d1", "d2", "n1", "n2", "l1"]
    desk.board.move("hafen", 4, Column.NEXT, USER, spot=Spot(before=2))
    assert desk.titles(Column.NEXT) == ["l1", "d1", "d2", "n1", "n2"]
    # Die Karte, vor die sie sollte, hat inzwischen jemand genommen: Dann liegt sie, wo sie von
    # selbst läge.
    desk.board.take("hafen", 2, GAME)
    desk.board.move("hafen", 4, Column.NEXT, USER, spot=Spot(before=2))
    assert desk.titles(Column.NEXT) == ["d2", "n1", "n2", "l1"]
    desk.board.prioritise("hafen", 4, Priority.HIGH, USER)
    assert desk.titles(Column.NEXT) == ["d2", "l1", "n1", "n2"]


@pytest.mark.parametrize(
    ("titles", "card", "spot", "expected"),
    [
        ("n1 n2 l1", 1, Spot(after=3), "n2 l1 n1"),
        ("d1 n1 l1", 1, Spot(after=3), "n1 l1 d1"),
        ("d1 n1 l1", 3, Spot(after=1), "d1 l1 n1"),
        ("d1 n1 l1", 1, Spot(before=3, after=2), "n1 d1 l1"),
        # Die eine Nachbarin gibt es dort nicht (mehr), die andere schon.
        ("d1 n1 l1", 1, Spot(before=9, after=3), "n1 l1 d1"),
        ("d1 n1 l1", 1, Spot(before=3, after=9), "n1 d1 l1"),
        ("d1 n1 l1", 1, Spot(after=9), "d1 n1 l1"),
    ],
)
def test_a_card_can_be_dragged_anywhere_even_to_the_end(
    desk: Desk, titles: str, card: int, spot: Spot, expected: str
) -> None:
    urgency = {"d": Priority.URGENT, "n": Priority.NORMAL, "l": Priority.LOW}
    for title in titles.split():
        desk.add(title, priority=urgency[title[0]])
    desk.board.move("hafen", card, Column.NEXT, USER, spot=spot)
    assert desk.titles(Column.NEXT) == expected.split()


def test_a_card_can_be_dragged_to_the_end_of_another_column(desk: Desk) -> None:
    low = desk.add("l1", Column.IDEAS, priority=Priority.LOW)
    urgent = desk.add("d1", priority=Priority.URGENT)
    desk.board.move("hafen", urgent, Column.IDEAS, USER, spot=Spot(after=low))
    assert desk.titles(Column.IDEAS) == ["l1", "d1"]


def test_done_cards_lie_in_the_order_they_were_done(desk: Desk) -> None:
    low = desk.add("zuerst", priority=Priority.LOW)
    urgent = desk.add("danach", priority=Priority.URGENT)
    for number in (low, urgent):
        for column in (Column.RUNNING, Column.CHECKING, Column.DONE):
            desk.board.move("hafen", number, column, USER)
    assert desk.titles(Column.DONE) == ["zuerst", "danach"]


def test_cards_and_questions_share_their_numbers(desk: Desk) -> None:
    assert (desk.add(), desk.ask(), desk.add()) == (1, 2, 3)
    with refused(Reason.NO_CARD):
        desk.card(2)
    with refused(Reason.NO_QUESTION):
        desk.board.question("hafen", 1)
    with refused(Reason.NO_CARD):
        desk.ask(card=2)
    with refused(Reason.UNKNOWN):
        desk.board.hide_card("hafen", 9, USER)


@pytest.mark.parametrize(
    ("texts", "reason"),
    [
        (Texts(" "), Reason.MISSING),
        (Texts("x" * 141), Reason.TOO_LONG),
        (Texts("x", "x" * 20_001), Reason.TOO_LONG),
        (Texts("x", done_when="x" * 8_001), Reason.TOO_LONG),
        (Texts("x", files=("",)), Reason.MISSING),
        (Texts("x", files=tuple(f"{number}.gd" for number in range(51))), Reason.TOO_MANY),
    ],
)
def test_too_much_or_too_little_text_is_refused_not_cut(
    desk: Desk, texts: Texts, reason: Reason
) -> None:
    with refused(reason):
        desk.board.create("hafen", Draft(texts), USER)
    with refused(Reason.MISSING):
        desk.board.comment("hafen", desk.add(), " \n", GAME)


def test_text_stays_text(desk: Desk) -> None:
    title = "<img src=x onerror=alert(1)> „Kräne“ 'x' \"y\"; DROP TABLE card;"
    number = desk.add(title)
    desk.board.comment("hafen", number, "<b>fett</b>\n\nhalb: \ud83d", GAME)
    detail = desk.detail(number)
    assert detail.card.texts.title == title
    assert detail.entries[-1].text == "<b>fett</b>\n\nhalb: �"


ACTORS = st.sampled_from([USER, LEAD, GAME, SECOND_GAME, ART, NOBODY])
NUMBERS = st.integers(1, 6)
STEPS = st.one_of(
    st.tuples(st.just("move"), NUMBERS, st.sampled_from(Column), ACTORS),
    st.tuples(st.just("take"), NUMBERS, st.none(), ACTORS),
    st.tuples(st.just("submit"), NUMBERS, st.none(), ACTORS),
    st.tuples(st.just("needs"), NUMBERS, st.frozensets(NUMBERS, max_size=3), ACTORS),
    st.tuples(st.just("hide"), NUMBERS, st.booleans(), ACTORS),
    st.tuples(st.just("assign"), NUMBERS, st.sampled_from([None, FOR_GAME]), ACTORS),
)


def _try(board: Board, step: str, number: int, value: object, actor: Actor) -> None:
    match value:
        case Column():
            board.move("hafen", number, value, actor, spot=Spot(before=1, after=2), reason="weil")
        case frozenset():
            needs = tuple(sorted(cast("frozenset[int]", value)))
            version = board.card("hafen", number).card.version
            board.edit("hafen", number, lambda old: replace(old, needs=needs), version, actor)
        case bool():
            board.hide_card("hafen", number, actor, hidden=value)
        case Meant():
            board.assign("hafen", number, value, actor)
        case _ if step == "assign":
            board.assign("hafen", number, None, actor)
        case _:
            (board.take if step == "take" else board.submit)("hafen", number, actor)


def _waits_for_itself(contents: Contents, number: int) -> bool:
    todo, seen = list(contents.cards[number].texts.needs), set[int]()
    while todo:
        need = todo.pop()
        if need == number:
            return True
        if need not in seen:
            seen.add(need)
            todo += contents.cards[need].texts.needs
    return False


@settings(max_examples=150, deadline=None)
@given(st.lists(STEPS, max_size=40))
def test_whatever_anybody_tries_the_board_stays_in_order(
    steps: list[tuple[str, int, object, Actor]],
) -> None:
    board = Board(DemoBoard(), Clock())
    for number in range(1, 7):
        board.create("hafen", Draft(Texts(f"Karte {number}"), Column.NEXT), USER)
    for step in steps:
        before = board.look("hafen")
        try:
            _try(board, *step)
        except RefusedError:
            assert board.look("hafen") == before
        after = board.look("hafen").contents.cards
        assert len(after) == 6
        for number, card in after.items():
            assert (card.holder is not None) == (card.column is Column.RUNNING)
            assert not _waits_for_itself(board.look("hafen").contents, number)
            old = before.contents.cards[number]
            if old.holder and card.holder:
                assert card.holder == old.holder
            if old.column is Column.CHECKING and card.column is Column.DONE:
                actor = step[3]
                assert actor.is_user or actor not in card.builders
        for column in Column:
            places = [card.place for card in after.values() if card.column is column]
            assert len(places) == len(set(places))


def test_a_merge_is_noted_once_per_approval(desk: Desk) -> None:
    number = desk.in_column(Column.DONE)
    for commit in ("a1", "a1"):
        desk.board.merged(desk.office, number, commit, USER)
    assert desk.history(number)[-2:] == [What.APPROVED, What.MERGED]
    desk.board.move(desk.office, number, Column.NEXT, USER, reason="Er kippt")
    for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
        desk.board.move(desk.office, number, step, USER)
    desk.board.merged(desk.office, number, "b2", USER)
    entries = desk.detail(number).entries
    assert [each.text for each in entries if each.what is What.MERGED] == ["a1", "b2"]
    assert merged_with(entries) == "b2"
    # Geht nach einem Absturz ein anderer Commit durch, stehen beide da.
    desk.board.merged(desk.office, number, "c3", USER)
    assert merged_with(desk.detail(number).entries) == "c3"
    other = desk.add()
    desk.board.merged(desk.office, other, "d4", USER)
    assert desk.history(other)[-1] is What.MERGED


def test_what_is_meant_for_a_role_follows_its_new_name(desk: Desk) -> None:
    waiting, held, other = desk.add(), desk.add(), desk.add(meant_for=Meant("Grafik"))
    person = desk.add(meant_for=Meant("Spiel", GAME.id))
    desk.board.take("hafen", held, GAME)
    for _ in range(2):  # Ein zweites Mal ändert nichts.
        rename(desk.board, "hafen", "Spiel", "Bau")
        meant = [desk.card(number).meant_for for number in (waiting, held, other, person)]
        assert meant == [Meant("Bau"), Meant("Bau"), Meant("Grafik"), Meant("Spiel", GAME.id)]
    assert desk.card(held).holder == replace(GAME, role="Bau")
    assert [entry.what for entry in desk.detail(waiting).entries] == [What.CREATED, What.ASSIGNED]


FOR_THE_EXAMINER = [
    Meant("Prüfer"),
    Meant(" examiner "),
]


@pytest.mark.parametrize("meant", FOR_THE_EXAMINER)
def test_nobody_gives_a_card_to_the_examiner(desk: Desk, meant: Meant) -> None:
    """Sie ginge nie hinaus (ADR 0064)."""
    number = desk.add()
    before = desk.detail(number)
    for actor in (USER, LEAD):
        with refused(Reason.EXAMINER, "Der Prüfer bekommt keine Karten"):
            desk.board.assign("hafen", number, meant, actor)
        for column in (Column.IDEAS, Column.NEXT):
            with refused(Reason.EXAMINER):
                draft = Draft(Texts("Farben prüfen"), column, meant_for=meant)
                desk.board.create("hafen", draft, actor)
    assert desk.detail(number) == before
    assert list(desk.board.look("hafen").contents.cards) == [number]


def test_a_role_that_only_sounds_like_it_gets_cards(desk: Desk) -> None:
    """Welche Rolle eine Person hat, weiß das Board nicht, und ihr Name sagt darüber nichts."""
    for meant in (Meant("Prüfer (extern)"), Meant("Prüfer (Hafen)", GAME.id)):
        assert desk.card(desk.add(meant_for=meant)).meant_for == meant


@pytest.mark.parametrize("meant", FOR_THE_EXAMINER)
def test_what_was_meant_for_the_examiner_is_the_leads_again(desk: Desk, meant: Meant) -> None:
    number = desk.add_before(replace(meant, name=meant.name.strip()))
    assert desk.card(number).meant_for is None
    desk.board.assign("hafen", number, FOR_GAME, LEAD)
    desk.board.take("hafen", number, GAME)
    assert desk.card(number).holder == GAME


def test_the_examiner_may_still_take_a_card_of_nobody(desk: Desk) -> None:
    """Schickt ihn der Nutzer, hindert ihn nichts, außer was für andere ist oder noch wartet."""
    free, for_game = desk.add(meant_for=None), desk.add()
    waits = desk.add(meant_for=None, needs=(for_game,))
    with refused(Reason.FOR_OTHERS):
        desk.board.take("hafen", for_game, EXAMINER)
    with refused(Reason.WAITS):
        desk.board.take("hafen", waits, EXAMINER)
    desk.board.take("hafen", free, EXAMINER)
    desk.board.give_back("hafen", free, EXAMINER)
    assert (desk.card(free).column, desk.card(free).meant_for) == (Column.NEXT, None)


def test_who_takes_over_as_examiner_leaves_the_cards_to_the_lead(desk: Desk) -> None:
    waiting, held = (desk.add(meant_for=Meant(GAME.name, GAME.id)) for _ in range(2))
    desk.board.take("hafen", held, GAME)
    desk.board.pass_on("hafen", GAME.id, replace(EXAMINER, name="Kai"))
    assert [desk.card(number).meant_for for number in (waiting, held)] == [None, None]


def test_a_role_that_becomes_the_examiner_leaves_its_cards_to_the_lead(desk: Desk) -> None:
    number = desk.add()
    rename(desk.board, "hafen", "Spiel", "Prüfer")
    assert desk.card(number).meant_for is None
    last = desk.detail(number).entries[-1]
    assert (last.what, last.text) == (What.ASSIGNED, "")
