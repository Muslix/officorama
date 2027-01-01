"""Wer wann an welcher Karte saß."""

from datetime import timedelta
from itertools import pairwise
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Card, Contents, Texts
from officorama.board.domain.history import Entry, What
from officorama.board.domain.stints import Stint, WorkedCard, worked_cards
from officorama.buero.adapters.office_boards import OfficeBoards
from tests.claude import BEGIN
from tests.unit.boards import GAME, LEAD, SECOND_GAME, Desk


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def worked(desk: Desk, folder: Path) -> dict[int, list[tuple[str, bool]]]:
    """Je Karte, wer daran saß und ob er fertig ist."""
    cards = Counting(BoardFile(folder)).tallies()[desk.office].worked
    return {
        card.number: [(each.person, each.until is not None) for each in card.stints]
        for card in cards
    }


def test_from_taking_to_handing_in_and_every_further_round(desk: Desk, tmp_path: Path) -> None:
    crane = desk.add()
    assert worked(desk, tmp_path) == {}
    desk.board.take(desk.office, crane, GAME)
    assert worked(desk, tmp_path) == {crane: [(GAME.id, False)]}
    desk.board.submit(desk.office, crane, USER)
    desk.board.reopen(desk.office, crane, LEAD, "Die dritte Kiste fällt.")
    assert worked(desk, tmp_path) == {crane: [(GAME.id, True)]}
    desk.board.take(desk.office, crane, SECOND_GAME)
    desk.board.give_back(desk.office, crane, SECOND_GAME)
    assert worked(desk, tmp_path) == {crane: [(GAME.id, True), (SECOND_GAME.id, True)]}
    desk.board.hide_card(desk.office, crane, USER)
    assert worked(desk, tmp_path) == {}


def test_who_takes_over_counts_from_then_on(desk: Desk, tmp_path: Path) -> None:
    crane = desk.add()
    desk.board.take(desk.office, crane, GAME)
    desk.board.pass_on(desk.office, GAME.id, SECOND_GAME)
    relieved = {crane: [(GAME.id, True), (SECOND_GAME.id, False)]}
    assert worked(desk, tmp_path) == relieved
    desk.board.submit(desk.office, crane, SECOND_GAME)
    assert worked(desk, tmp_path) == {crane: [(GAME.id, True), (SECOND_GAME.id, True)]}


def test_a_card_only_meant_for_someone_was_not_worked_on(desk: Desk) -> None:
    crane = desk.add()
    log = [Entry(crane, BEGIN, USER, What.PASSED_ON, "Kran")]
    assert worked_cards(desk.board.look(desk.office).contents, log) == ()


@pytest.mark.parametrize("handed_in", [False, True])
def test_an_older_entry_only_names_who_takes_over(desk: Desk, handed_in: bool) -> None:
    crane = desk.add()
    desk.board.take(desk.office, crane, GAME)
    desk.board.pass_on(desk.office, GAME.id, SECOND_GAME)
    log = [entry(crane, 0, What.TAKEN), entry(crane, 1, What.PASSED_ON, USER)]
    if handed_in:
        log.append(entry(crane, 2, What.SUBMITTED, SECOND_GAME))
    [card] = worked_cards(desk.board.look(desk.office).contents, log)
    assert [each.person for each in card.stints] == [GAME.id, SECOND_GAME.id]


def test_with_two_cards_the_last_one_taken_counts(desk: Desk) -> None:
    def at(minute: int) -> Stint:
        return Stint(
            GAME.id, BEGIN + timedelta(minutes=minute), BEGIN + timedelta(minutes=minute + 1)
        )

    log = [
        entry(1, 0, What.TAKEN),
        entry(2, 1, What.TAKEN),
        entry(2, 2, What.SUBMITTED),
        entry(1, 3, What.SUBMITTED),
    ]
    assert worked_cards(contents(2), log) == (
        WorkedCard(1, "Karte 1", (at(0), at(2))),
        WorkedCard(2, "Karte 2", (at(1),)),
    )


def test_the_source_hands_on_what_it_read_last(desk: Desk, tmp_path: Path) -> None:
    source = OfficeBoards(Counting(BoardFile(tmp_path)), lambda: BEGIN)
    assert source.latest() == {}
    desk.add()
    assert source.read().value == source.latest() != {}


@given(st.lists(st.tuples(st.integers(1, 4), st.sampled_from([GAME, SECOND_GAME])), max_size=20))
def test_nobody_is_at_two_cards_at_once(moves: list[tuple[int, Actor]]) -> None:
    holders: dict[int, Actor] = {}
    log: list[Entry] = []
    for minute, (number, actor) in enumerate(moves):
        if holder := holders.pop(number, None):
            log.append(entry(number, minute, What.SUBMITTED, holder))
        else:
            holders[number] = actor
            log.append(entry(number, minute, What.TAKEN, actor))
    end = BEGIN + timedelta(minutes=len(moves))
    cards = worked_cards(contents(4), reversed(log))
    for person in (GAME, SECOND_GAME):
        mine = sorted(
            (each.since, each.until or end)
            for card in cards
            for each in card.stints
            if each.person == person.id
        )
        assert all(one[1] <= other[0] for one, other in pairwise(mine))


def entry(number: int, minute: int, what: What, who: Actor = GAME) -> Entry:
    return Entry(number, BEGIN + timedelta(minutes=minute), who, what)


def contents(count: int) -> Contents:
    numbers = range(1, count + 1)
    return Contents({each: Card(each, Texts(f"Karte {each}")) for each in numbers}, {})
