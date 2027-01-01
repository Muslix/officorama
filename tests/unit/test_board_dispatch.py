"""Welche Karte zu wem hinausgeht, und dass sie nur einmal hinausgeht (Spec 5 und 8)."""

import threading
from collections.abc import Collection
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Arrangement, Arrival, Before
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Priority
from officorama.board.domain.dispatch import Dispatch, Ready, fits
from officorama.board.domain.history import What
from tests.unit.boards import ART, EXAMINER, GAME, LEAD, SECOND_GAME, Desk, moved_out

TESTER = Actor("p-tester", "Tester", "Tester")
CREW = (LEAD, GAME, SECOND_GAME, ART)


class Round:
    """Ein Board und wer es zustellt."""

    def __init__(self, folder: Path) -> None:
        self.desk = Desk(folder)
        self.board = self.desk.board
        self.store = BoardFile(folder)
        self.delivering = Delivering(self.store, self.desk.clock)

    @property
    def now(self) -> Dispatch:
        return Counting(self.store).tallies()["hafen"].dispatch

    @property
    def ready(self) -> list[int]:
        return [card.number for card in self.now.ready]

    @property
    def out(self) -> list[tuple[int, str]]:
        return [(each.number, each.to.id) for each in self.now.out]

    def card(self, number: int) -> Ready:
        return next(card for card in self.now.ready if card.number == number)

    def deliver(self, number: int, to: Actor = GAME, crew: Collection[Actor] = CREW) -> bool:
        return self.delivering.deliver("hafen", number, to, crew)

    def left(self, number: int, by: Actor = GAME) -> bool:
        return self.delivering.left("hafen", number, by.id)

    def withdrawn(self, number: int, by: Actor = GAME) -> bool:
        return self.delivering.withdrawn("hafen", number, by.id)

    def to_lead(self, number: int) -> bool:
        return self.delivering.to_lead("hafen", number)

    def lies_twice(self, number: int) -> None:
        for _ in range(2):
            assert self.deliver(number)
            assert self.left(number)


@pytest.fixture
def round_(tmp_path: Path) -> Round:
    return Round(tmp_path)


def test_urgent_first_then_as_they_lie(round_: Round) -> None:
    desk = round_.desk
    low = desk.add("Boje", priority=Priority.LOW)
    first, second = desk.add("Kran"), desk.add("Steg")
    desk.board.move("hafen", second, Column.NEXT, USER)
    urgent = desk.add("Leck", priority=Priority.URGENT)
    checking = desk.in_column(Column.CHECKING)
    assert round_.ready == [urgent, checking, first, second, low]


def test_only_what_someone_may_begin(round_: Round) -> None:
    desk = round_.desk
    waited_for = desk.add("Grundriss")
    desk.add("Wartet", needs=(waited_for,))
    desk.add("Nicht verteilt", meant_for=None)
    desk.add("Idee", Column.IDEAS)
    desk.in_column(Column.RUNNING)
    desk.board.hide_card("hafen", desk.add("Ausgeblendet"), USER)
    assert round_.ready == [waited_for]


def test_a_card_goes_out_once(round_: Round) -> None:
    number = round_.desk.add()
    assert round_.deliver(number)
    assert round_.ready == []
    assert round_.out == [(number, GAME.id)]
    assert not round_.deliver(number, SECOND_GAME)
    assert round_.desk.history(number) == [What.CREATED, What.DELIVERED]


def test_two_at_once_get_two_cards(round_: Round) -> None:
    numbers = [round_.desk.add() for _ in range(3)]
    together, won = threading.Barrier(2), list[tuple[str, int]]()

    def ask(who: Actor) -> None:
        for number in numbers:
            together.wait()
            if round_.deliver(number, who):
                won.append((who.id, number))

    threads = [threading.Thread(target=ask, args=(who,)) for who in (GAME, SECOND_GAME)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len({number for _, number in won}) == len({who for who, _ in won}) == len(won) == 2


def test_nobody_gets_a_second_one(round_: Round) -> None:
    held = round_.desk.in_column(Column.RUNNING)
    number = round_.desk.add()
    assert not round_.deliver(number)
    round_.board.submit("hafen", held, GAME)
    assert round_.deliver(number)
    assert not round_.deliver(round_.desk.add())


def test_it_is_for_whom_the_lead_said(round_: Round) -> None:
    number = round_.desk.add(meant_for=Meant("Spiel 2", SECOND_GAME.id))
    assert not round_.deliver(number, GAME)
    assert not round_.deliver(number, ART)
    assert round_.deliver(number, SECOND_GAME)


def test_who_takes_it_ends_the_delivery(round_: Round) -> None:
    number = round_.desk.add()
    round_.deliver(number)
    round_.board.take("hafen", number, GAME)
    assert (round_.ready, round_.now.out) == ([], ())
    assert not round_.left(number)
    assert not round_.withdrawn(number)


def test_distributed_anew_it_is_free_again(round_: Round) -> None:
    number = round_.desk.add()
    round_.deliver(number)
    round_.board.assign("hafen", number, Meant("Grafik"), LEAD)
    assert round_.ready == [number]
    assert round_.deliver(number, ART)


def test_left_twice_it_goes_to_the_lead(round_: Round) -> None:
    number = round_.desk.add()
    round_.deliver(number)
    round_.left(number)
    assert not round_.to_lead(number)
    round_.deliver(number, SECOND_GAME)
    round_.left(number, SECOND_GAME)
    assert round_.card(number).troubled
    assert round_.to_lead(number)
    assert round_.desk.card(number).meant_for == Meant("Leitung")
    assert round_.desk.history(number)[-1] is What.TO_LEAD
    card = round_.card(number)
    assert (card.with_lead, card.troubled) == (True, False)
    assert not round_.to_lead(number)
    assert not round_.deliver(number, GAME)
    assert round_.deliver(number, LEAD)


def test_after_the_lead_distributed_it_counts_anew(round_: Round) -> None:
    number = round_.desk.add()
    round_.lies_twice(number)
    round_.to_lead(number)
    round_.board.assign("hafen", number, Meant("Spiel"), LEAD)
    assert not round_.card(number).troubled
    assert round_.deliver(number, GAME)


def test_withdrawn_does_not_count(round_: Round) -> None:
    number = round_.desk.add()
    for _ in range(3):
        assert round_.deliver(number)
        assert round_.withdrawn(number)
    assert not round_.card(number).troubled


def test_what_an_older_version_laid_aside_goes_to_nobody(round_: Round) -> None:
    """Die Karten von damals kommen erst mit dem Übernehmen wieder (Spec 3.13)."""
    out, waiting = round_.desk.add(), round_.desk.add()
    assert round_.deliver(out)
    moved_out(round_.desk.folder)
    assert not round_.deliver(waiting, SECOND_GAME)
    assert not round_.left(out)
    assert not round_.withdrawn(out)
    assert round_.delivering.look("hafen") == Dispatch()
    assert [round_.desk.history(each)[-1] for each in (out, waiting)] == [
        What.DELIVERED,
        What.CREATED,
    ]


def test_what_moved_in_anew_begins_anew(round_: Round) -> None:
    number = round_.desk.add()
    round_.lies_twice(number)
    assert round_.card(number).troubled
    assert round_.deliver(number)
    moved_out(round_.desk.folder)

    def arrive(before: Before) -> tuple[Arrival, str]:
        card = before.contents.cards[number]
        return Arrival((replace(card, texts=replace(card.texts, title="Neu")),)), ""

    round_.board.move_in("hafen", round_.board.before_move("hafen").change, "# Aufgaben", arrive)
    assert (round_.out, round_.ready) == ([], [number])
    assert not round_.card(number).troubled


def test_only_the_one_taken_back_comes_back(round_: Round) -> None:
    first, second = round_.desk.add(), round_.desk.add()
    assert round_.deliver(first)
    assert round_.deliver(second, SECOND_GAME)
    assert round_.withdrawn(second, SECOND_GAME)
    assert (round_.out, round_.ready) == ([(first, GAME.id)], [second])


def test_back_twice_it_goes_to_the_lead(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING)
    round_.board.reopen("hafen", number, LEAD, "Das Tor klemmt")
    assert not round_.card(number).troubled
    round_.board.take("hafen", number, GAME)
    round_.board.give_back("hafen", number, GAME, "Ich komme nicht weiter")
    assert round_.to_lead(number)


def test_what_the_user_takes_back_does_not_count(round_: Round) -> None:
    number = round_.desk.add()
    for _ in range(3):
        round_.board.take("hafen", number, GAME)
        round_.board.give_back("hafen", number, USER)
    assert not round_.card(number).troubled


def test_back_twice_it_can_still_be_checked(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING)
    for _ in range(2):
        round_.board.reopen("hafen", number, LEAD, "Das Tor klemmt")
        round_.board.take("hafen", number, GAME)
        round_.board.submit("hafen", number, GAME)
    assert not round_.card(number).troubled


def test_a_check_left_twice_goes_to_the_lead(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING)
    crew = (*CREW, TESTER)
    for _ in range(2):
        assert round_.deliver(number, TESTER, crew)
        round_.left(number, TESTER)
    assert round_.to_lead(number)
    assert round_.desk.card(number).meant_for == Meant("Spiel")
    assert not round_.deliver(number, TESTER, crew)
    assert round_.deliver(number, LEAD, crew)


def test_a_check_is_for_the_tester(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING)
    assert not round_.deliver(number, ART, (*CREW, TESTER))
    assert round_.deliver(number, TESTER, (*CREW, TESTER))


@pytest.mark.parametrize(
    ("crew", "able"),
    [
        (CREW, {SECOND_GAME.id, ART.id}),
        ((LEAD, GAME), {LEAD.id}),
        ((GAME,), set[str]()),
        ((GAME, Actor("p-test", "Test", "Test"), ART), {"p-test"}),
    ],
)
def test_without_a_tester_someone_else_checks(
    round_: Round, crew: tuple[Actor, ...], able: set[str]
) -> None:
    card = round_.card(round_.desk.in_column(Column.CHECKING))
    assert {actor.id for actor in crew if fits(card, actor, crew)} == able


def test_a_tester_does_not_check_their_own(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING, SECOND_GAME)
    round_.board.reopen("hafen", number, LEAD, "Das Tor klemmt")
    round_.board.assign("hafen", number, Meant("Tester"), LEAD)
    round_.board.take("hafen", number, TESTER)
    round_.board.submit("hafen", number, TESTER)
    crew = (TESTER, SECOND_GAME, ART)
    assert [who for who in crew if fits(round_.card(number), who, crew)] == [ART]


@pytest.mark.parametrize("examiner", [EXAMINER, replace(EXAMINER, role="Examiner")])
def test_the_examiner_never_gets_a_card(round_: Round, examiner: Actor) -> None:
    built = round_.desk.in_column(Column.CHECKING)
    assigned = round_.desk.add_before(Meant(examiner.role or ""))
    crew = (GAME, examiner)
    assert not round_.deliver(built, examiner, crew)
    assert not round_.deliver(assigned, examiner, crew)
    assert round_.out == []


def test_whom_the_user_spares_checks_nothing(round_: Round) -> None:
    card = round_.card(round_.desk.in_column(Column.CHECKING))

    def able(crew: tuple[Actor, ...], *spared: str) -> list[str]:
        return [who.name for who in crew if fits(card, who, crew, spared)]

    assert able((LEAD, SECOND_GAME, ART), "grafik") == [SECOND_GAME.name]
    assert able((LEAD, ART), "Grafik") == [LEAD.name]
    assert able((LEAD, ART), "Grafik", "Leitung") == []
    assert able((TESTER, ART), "Tester") == [TESTER.name]


def test_whoever_judges_first_the_other_is_told_once(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING)
    crew = (*CREW, TESTER)
    round_.deliver(number, TESTER, crew)
    assert round_.board.look("hafen").checking == {number: TESTER}
    assert round_.desk.detail(number).checked_by == TESTER
    round_.board.approve("hafen", number, LEAD)
    assert round_.board.look("hafen").checking == {}
    [late] = round_.now.overtaken
    assert (late.out.number, late.out.to, late.by) == (number, TESTER, LEAD)
    recalled = round_.delivering.recalled
    assert not recalled("hafen", number, ART.id, read=True)
    assert recalled("hafen", number, TESTER.id, read=True)
    assert not recalled("hafen", number, TESTER.id, read=True)
    assert (round_.now, round_.desk.history(number)[-1]) == (Dispatch(), What.SPARED)


def test_who_judges_what_they_got_overtakes_nobody(round_: Round) -> None:
    number = round_.desk.in_column(Column.CHECKING)
    round_.deliver(number, TESTER, (*CREW, TESTER))
    round_.board.approve("hafen", number, TESTER)
    assert round_.now == Dispatch()


def test_calling_one_off_does_not_touch_who_has_it_now(round_: Round) -> None:
    """Wieder offen, neu gebaut und schon beim Nächsten: Erst dann erfährt es der Erste."""
    number = round_.desk.in_column(Column.CHECKING)
    round_.deliver(number, TESTER, (*CREW, TESTER))
    round_.board.reopen("hafen", number, LEAD, "Das Tor klemmt")
    round_.board.take("hafen", number, GAME)
    round_.board.submit("hafen", number, GAME)
    assert round_.deliver(number, ART)
    assert [late.out.to for late in round_.now.overtaken] == [TESTER]
    assert round_.delivering.recalled("hafen", number, TESTER.id, read=False)
    assert (round_.now.overtaken, round_.out) == ((), [(number, ART.id)])


def test_with_a_new_need_it_goes_out_after_the_other(round_: Round) -> None:
    desk = round_.desk
    first, second = desk.add("Kran"), desk.add("Tor", priority=Priority.URGENT)
    round_.board.arrange("hafen", second, Arrangement(column=Column.IDEAS), LEAD)
    wishes = Arrangement(column=Column.NEXT, needs=(first,))
    round_.board.arrange("hafen", second, wishes, LEAD)
    assert round_.ready == [first]
    round_.board.take("hafen", first, GAME)
    round_.board.submit("hafen", first, GAME)
    round_.board.approve("hafen", first, LEAD)
    assert round_.ready == [second]


def test_what_waited_becomes_free(round_: Round) -> None:
    desk = round_.desk
    first, other = desk.in_column(Column.CHECKING), desk.in_column(Column.CHECKING)
    waiting = desk.add(needs=(first,))
    both = desk.add(needs=(first, other))
    idea = desk.add(column=Column.IDEAS, needs=(first,))
    desk.board.hide_card("hafen", hidden := desk.add(needs=(first,)), USER)
    desk.board.approve("hafen", first, LEAD)
    last = desk.detail(waiting).entries[-1]
    assert (last.what, last.text) == (What.FREED, str(first))
    assert What.FREED in desk.history(idea)
    assert What.FREED not in [*desk.history(both), *desk.history(hidden)]
    desk.board.approve("hafen", other, LEAD)
    assert desk.detail(both).entries[-1].text == str(other)


def test_an_answer_frees_too_but_only_the_first(round_: Round) -> None:
    question = round_.desk.ask()
    waiting = round_.desk.add(needs=(question,))
    round_.desk.answer(question)
    round_.desk.answer(question, "Nein", version=2)
    assert round_.desk.history(waiting) == [What.CREATED, What.FREED]


def test_a_card_for_a_person_named_like_the_lead_is_theirs() -> None:
    assert Meant("Leitung").leads
    assert not Meant("Leitung", GAME.id).leads
