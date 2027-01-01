"""Datum und Uhrzeit in beiden Sprachen, und wo das Board sie sagt (ADR 0061)."""

from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

from officorama.board.application.examining import NumberDesk
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.card import Column
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.reforms import ReformDraft
from officorama.shared.language import Language, speaking
from officorama.shared.moments import clock_of, day_of, full_clock_of, full_day_of
from tests.unit.boards import GAME, Desk
from tests.unit.workshop import EXAMINER, OFFICE, Workshop, at

NEW_YEAR = datetime(2027, 1, 1, 0, 5, tzinfo=UTC)
LATE = datetime(2026, 12, 28, 23, 59, tzinfo=UTC)


@pytest.mark.parametrize(
    ("language", "at", "said"),
    [
        (Language.GERMAN, NEW_YEAR, ("01.01.", "01.01.2027", "01.01. 00:05", "01.01.2027 00:05")),
        (Language.GERMAN, LATE, ("28.12.", "28.12.2026", "28.12. 23:59", "28.12.2026 23:59")),
        (Language.ENGLISH, NEW_YEAR, ("1 Jan", "1 Jan 2027", "1 Jan, 00:05", "1 Jan 2027, 00:05")),
        (
            Language.ENGLISH,
            LATE,
            ("28 Dec", "28 Dec 2026", "28 Dec, 23:59", "28 Dec 2026, 23:59"),
        ),
    ],
)
def test_a_moment(language: Language, at: datetime, said: tuple[str, ...]) -> None:
    say = speaking(language)
    assert tuple(say(of(at)) for of in (day_of, full_day_of, clock_of, full_clock_of)) == said


@pytest.mark.parametrize("month", range(1, 13))
def test_german_writes_every_day_as_before(month: int) -> None:
    for day in (1, 9, 10, 28):
        at = datetime(2026, month, day, 7, 3, tzinfo=UTC)
        assert speaking(Language.GERMAN)(full_clock_of(at)) == f"{at:%d.%m.%Y %H:%M}"
        assert speaking(Language.GERMAN)(clock_of(at)) == f"{at:%d.%m. %H:%M}"


@pytest.mark.parametrize(
    ("language", "entry", "note", "insight"),
    [
        (Language.GERMAN, "Stand 28.12. 1", "vom 28.12. 1", "28.12.2026"),
        (Language.ENGLISH, "as of 28 Dec, 1", "from 28 Dec, 1", "28 Dec 2026"),
    ],
)
def test_the_board_says_when_in_the_language_of_the_office(
    tmp_path: Path, language: Language, entry: str, note: str, insight: str
) -> None:
    desk = Desk(tmp_path)
    number = desk.in_column(Column.RUNNING)
    at_work = ToolDesk(desk.board, desk.office, GAME, speaking(language), desk.clock)
    at_work.hand_over(number, "Der Arm dreht.")
    known = desk.board.knowledge.note(desk.office, InsightDraft(Kind.PITFALL, "Greifer"), GAME)
    assert entry in at_work.begin().splitlines()[0]
    assert note in at_work.card(number)
    assert insight in at_work.card(known)


@pytest.mark.parametrize(
    ("language", "since", "also"),
    [
        (Language.GERMAN, "seit 28.12. 1", "Seit 28.12. gilt"),
        (Language.ENGLISH, "since 28 Dec, 1", "Since 28 Dec change"),
    ],
)
def test_the_examiner_reads_when_in_the_language_of_the_office(
    tmp_path: Path, language: Language, since: str, also: str
) -> None:
    shop = Workshop(tmp_path)
    shop.create(0)
    shop.now = at(120)
    crane = ReformDraft("Immer derselbe Spielstand.", own="Versuche", per="Probe", enough=2)
    crane = replace(crane, before=(("Montag", 4),))
    first = shop.numbers.propose(OFFICE, crane, EXAMINER)
    shop.now = at(180)
    shop.numbers.propose(OFFICE, replace(crane, change="Kurz."), EXAMINER)
    said = NumberDesk(shop.board, OFFICE, EXAMINER, speaking(language)).look(first)
    assert since in said.splitlines()[1]
    [other] = [line for line in said.splitlines() if "Kurz." in line]
    assert also in other
