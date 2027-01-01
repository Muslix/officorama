"""Meetings und Änderungen von früher kommen einmal aufs Board (docs/spec.md, Abschnitt 7.1)."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from officorama.board.application.counting import Counting
from officorama.board.application.guiding import Wanted
from officorama.board.application.roles import RoleList
from officorama.board.domain.former import FiledRound, former_meetings, is_filed
from officorama.board.domain.meetings import Meeting, Stage
from officorama.board.domain.reforms import Filed
from officorama.board.domain.roster import BoardRole
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.domain.former import filed_changes, filed_rounds
from officorama.buero.domain.held_meeting import with_last_meeting
from officorama.shared.language import Language
from officorama.team.domain.team import Check, Former, Role, Round, SpeechKind, Team
from tests.unit.boards import NOON
from tests.unit.test_board_meeting import NOTHING
from tests.unit.test_board_meeting import Round as Office
from tests.unit.workshop import OFFICE, at

LONG_AGO = datetime(2026, 11, 2, 17, tzinfo=UTC)
FIRST = Round(1, LONG_AGO, "Die Übergaben\nstimmten", "Zu viele Rückfragen!", "Erst fragen.")
SECOND = Round(2, LONG_AGO + timedelta(days=3), "", "Zwei warteten", "")
FORMER = Former((FIRST, SECOND))
SAID = "Lief gut: Die Übergaben stimmten. Lief schlecht: Zu viele Rückfragen!"


@pytest.fixture
def shop(tmp_path: Path) -> Office:
    return Office(tmp_path)


def take(shop: Office, former: Former = FORMER) -> None:
    shop.numbers.take_over(OFFICE, filed_changes(former), filed_rounds(former))


def missing(shop: Office, former: Former = FORMER) -> int:
    return shop.numbers.still_in_files(OFFICE, filed_changes(former), filed_rounds(former))


def listed(shop: Office) -> list[Meeting]:
    return sorted(shop.meetings.every(OFFICE), key=lambda each: each.number)


def test_they_stand_in_the_same_list_afterwards(shop: Office) -> None:
    assert missing(shop) == 3  # Zwei Meetings und die Änderung, die niemand maß.
    take(shop)
    first, second = listed(shop)
    assert (first.number, first.begun, first.ended, first.stage) == (
        1,
        LONG_AGO,
        LONG_AGO,
        Stage.HELD,
    )
    assert (first.summary, second.summary) == (SAID, "Lief schlecht: Zwei warteten.")
    assert (first.reform, second.reform) == (1, None)
    assert shop.reform().filed == Filed(1, "Erst fragen.")
    assert is_filed(first)
    assert is_filed(second)
    # Das nächste zählt weiter.
    assert shop.hold()[0].number == 3
    assert not is_filed(listed(shop)[-1])


def test_a_second_time_changes_nothing(shop: Office) -> None:
    take(shop)
    before, changes = listed(shop), shop.store.changes()
    assert missing(shop) == 0
    take(shop)
    assert (listed(shop), shop.store.changes()) == (before, changes)


def test_two_at_once_bring_everything_once(shop: Office) -> None:
    with ThreadPoolExecutor(4) as pool:
        for each in [pool.submit(take, shop) for _ in range(4)]:
            each.result()
    assert [each.number for each in listed(shop)] == [1, 2]
    assert len(shop.store_reforms()) == 1


def test_what_was_written_since_then_comes_along(shop: Office) -> None:
    take(shop)
    grown = Former((FIRST, replace(SECOND, good="Alle Karten fertig"), Round(3, NOON, "Ruhig")))
    assert missing(shop, grown) == 2
    take(shop, grown)
    assert missing(shop, grown) == 0
    assert [each.summary for each in listed(shop)] == [
        SAID,
        "Lief gut: Alle Karten fertig. Lief schlecht: Zwei warteten.",
        "Lief gut: Ruhig.",
    ]
    assert listed(shop)[1].begun == SECOND.held


def test_the_meetings_of_the_board_keep_their_numbers(shop: Office) -> None:
    """Wer schon am Board tagte, bevor er übernimmt, verliert nichts: weder dort noch hier."""
    own, _ = shop.hold()
    late = replace(FIRST, held=at(600))  # Geschätzt, und zu spät: Am Board war längst eines.
    former = Former((late, replace(SECOND, held=at(601))))
    take(shop, former)
    kept, first, second = listed(shop)
    assert kept == own
    assert [(each.number, each.summary) for each in (first, second)] == [
        (2, SAID),
        (3, "Lief schlecht: Zwei warteten."),
    ]
    assert first.begun < second.begun < own.begun
    assert missing(shop, former) == 0
    take(shop, former)
    assert listed(shop) == [kept, first, second]
    # Auch eine Runde, deren Nummer jetzt eine andere von früher trägt, verdrängt niemanden.
    grown = Former((*former.rounds, Round(3, at(602), "Ruhig")))
    take(shop, grown)
    assert [each.summary for each in listed(shop)[1:]] == [
        SAID,
        "Lief schlecht: Zwei warteten.",
        "Lief gut: Ruhig.",
    ]
    assert missing(shop, grown) == 0
    assert len({each.begun for each in listed(shop)}) == 4


def test_new_words_find_a_meeting_that_got_another_number(shop: Office) -> None:
    own, _ = shop.hold()
    take(shop)
    former = Former((replace(FIRST, good="Alles stand"), replace(SECOND, bad="Drei warteten")))
    assert missing(shop, former) == 2
    take(shop, former)
    assert missing(shop, former) == 0
    assert [(each.number, each.summary) for each in listed(shop)] == [
        (own.number, own.summary),
        (2, "Lief gut: Alles stand. Lief schlecht: Zu viele Rückfragen!"),
        (3, "Lief schlecht: Drei warteten."),
    ]
    # Wurde die Datei inzwischen gekürzt, verdrängt eine neue Runde keine, die nur noch hier steht.
    take(shop, Former((Round(3, NOON, "Ruhig"),)))
    assert [each.number for each in listed(shop)] == [1, 2, 3, 4]
    assert listed(shop)[1].summary.startswith("Lief gut: Alles stand.")


def test_back_from_a_backup_they_are_known_by_their_words() -> None:
    """Dann weiß niemand mehr, welche Runde es war."""
    first, second, third = filed_rounds(Former((*FORMER.rounds, Round(3, NOON, "Ruhig"))))

    def back(number: int, each: FiledRound) -> Meeting:
        return Meeting(number, each.held, Stage.HELD, each.held, summary=each.summary)

    assert former_meetings((first, second), (back(1, first), back(2, second)), (), {}) == ()
    assert former_meetings((first, second), (back(2, first), back(3, second)), (), {}) == ()
    changed = replace(second, summary="Neu")
    [(where, new)] = former_meetings((first, changed), (back(1, first), back(2, second)), (), {})
    assert (where, new.number, new.summary) == (changed, 2, "Neu")
    # Manche kennt der Verlauf noch, andere nicht.
    known = (back(1, first), back(4, second))
    [(where, new)] = former_meetings((first, second, third), known, (), {1: 1})
    assert (where, new.number) == (third, 3)


def test_an_english_file_is_told_in_english(shop: Office) -> None:
    each = Round(1, LONG_AGO, "Quiet", "Too many questions?", language=Language.ENGLISH)
    take(shop, Former((each,)))
    assert listed(shop)[0].summary == "Went well: Quiet. Went badly: Too many questions?"


def test_the_room_plays_the_last_one_before_and_after(shop: Office) -> None:
    team = Team(former=Former((SECOND, replace(FIRST, number=3))))
    before = with_last_meeting(team, None).review
    assert before
    assert (before.number, before.change, before.held) == (3, "Erst fragen.", LONG_AGO)
    assert [(each.kind, each.text) for each in before.speeches] == [
        (SpeechKind.SUMMARY, SAID),
        (SpeechKind.CHANGE, "Erst fragen."),
    ]
    take(shop, team.former)
    after = with_last_meeting(team, shop.tally()).review
    assert after
    assert (after.number, after.change, after.speeches) == (3, "Erst fragen.", before.speeches)


@pytest.mark.parametrize(
    ("roles", "language", "lead"),
    [
        (("Sound", "Lead"), Language.ENGLISH, "Lead"),
        (("Ton", "Leitung"), Language.ENGLISH, "Leitung"),  # An ihrem Namen findet die Seite sie.
        (("Sound",), Language.ENGLISH, "Lead"),
        (("Ton",), Language.GERMAN, "Leitung"),
    ],
)
def test_the_lead_who_speaks_has_the_name_of_this_office(
    shop: Office, roles: tuple[str, ...], language: Language, lead: str
) -> None:
    last = Round(2, LONG_AGO, "The crane", "Loading", "Load twice.", language)
    team = Team(roles=tuple(Role(each, each) for each in roles), former=Former((last,)))
    before = with_last_meeting(team, None).review
    take(shop, team.former)
    after = with_last_meeting(team, shop.tally()).review
    assert before
    assert after
    assert [each.role for each in before.speeches] == [lead, lead]
    assert after.speeches == before.speeches


def test_when_the_files_are_gone_the_lead_keeps_her_name(shop: Office) -> None:
    take(shop, Former((Round(2, LONG_AGO, "The crane", language=Language.ENGLISH),)))
    for roles, lead in (((Role("Lead", "lead"),), "Lead"), ((), "Leitung")):
        review = with_last_meeting(Team(roles=roles), shop.tally()).review
        assert review
        assert [each.role for each in review.speeches] == [lead]


def test_without_a_word_nobody_speaks() -> None:
    last = with_last_meeting(Team(former=Former((Round(4, LONG_AGO),))), None).review
    assert last
    assert (last.number, last.speeches) == (4, ())


def test_the_page_does_not_play_what_was_long_ago(shop: Office) -> None:
    source = OfficeBoards(Counting(shop.store), lambda: NOON)
    shop.create(0)
    assert source.read().events == ()
    take(shop)
    assert source.read().events == ()
    shop.hold(NOTHING)
    assert len(source.read().events) == 1


def test_a_team_begins_only_once(shop: Office) -> None:
    roles = RoleList(shop.store, lambda: NOON)
    rules = [Wanted("Erst testen.")]
    harbour, garden = (BoardRole("Hafen", "baut Kräne"),), (BoardRole("Garten", "pflanzt"),)
    first, second = (roles.begin(OFFICE, roster, rules) for roster in (harbour, garden))
    assert (first, second) == (True, False)
    assert roles.look(OFFICE).roster == harbour
    assert [each.text for each in shop.board.guidelines.look(OFFICE).guidelines] == ["Erst testen."]


# --- Der Wortlaut einer Änderung ----------------------------------------------------------------


def row(number: int | None, change: str, *said: str) -> Check:
    """Eine Zeile aus `PRUEFUNG.md`: woran gemessen, vorher, nachher, Urteil."""
    measure, before, after, verdict = (*said, *[""] * (4 - len(said)))
    return Check(number, change, measure, before, after, verdict)


LONG = "Jede Karte nennt vor dem Bau den Prüfbefehl, sonst geht sie zurück."
DECIDED = Round(2, LONG_AGO, "Ruhig", "", LONG)


def settled(shop: Office, former: Former) -> list[tuple[int, str, int | None]]:
    """Übernimmt und zeigt den Endzustand: je Änderung Nummer, Wortlaut und Runde."""
    take(shop, former)
    assert missing(shop, former) == 0
    before, changes = (listed(shop), shop.store_reforms()), shop.store.changes()
    take(shop, former)
    assert ((listed(shop), shop.store_reforms()), shop.store.changes()) == (before, changes)
    for each in shop.store_reforms():
        assert each.filed
        assert each.filed.change == each.change
    return [
        (each.number, each.change, each.filed and each.filed.round) for each in shop.store_reforms()
    ]


def told(shop: Office) -> str:
    """Welche Änderung das letzte Meeting zeigt und spricht."""
    review = with_last_meeting(Team(), shop.tally()).review
    assert review
    assert review.speeches[-1].text == review.change
    return review.change


@pytest.mark.parametrize("number", [2, None])
@pytest.mark.parametrize("text", [LONG, LONG.rstrip("."), LONG.replace(" ", "  ")])
def test_the_same_words_in_both_files_are_one_change(
    shop: Office, text: str, number: int | None
) -> None:
    former = Former((DECIDED,), (row(number, text, "Rückläufer", "4", "1", "wirkt"),))
    assert missing(shop, former) == 2
    assert settled(shop, former) == [(1, text, 2)]
    assert shop.reform().filed == Filed(2, text, "Rückläufer", "4", "1", "wirkt")
    assert told(shop) == text


@pytest.mark.parametrize("number", [2, None])
def test_other_words_in_the_other_file_are_a_change_of_their_own(
    shop: Office, number: int | None
) -> None:
    short = row(number, "Prüfbefehl in jeder Karte", "Rückläufer", "4", "1")
    former = Former((DECIDED,), (short,))
    assert missing(shop, former) == 3
    assert settled(shop, former) == [(1, short.change, number), (2, LONG, 2)]
    assert told(shop) == LONG


def test_a_meeting_that_names_no_change_shows_the_one_measured(shop: Office) -> None:
    former = Former((replace(DECIDED, change=""),), (row(2, "Kürzer", "Tokens", "9"),))
    assert settled(shop, former) == [(1, "Kürzer", 2)]
    assert told(shop) == "Kürzer"


def test_two_meetings_with_the_same_change_keep_one_each(shop: Office) -> None:
    former = Former((replace(DECIDED, number=1), DECIDED), (row(None, LONG, "Rückläufer", "4"),))
    assert settled(shop, former) == [(1, LONG, 1), (2, LONG, 2)]
    assert [each.reform for each in listed(shop)] == [1, 2]


def test_a_change_worded_anew_stays_the_same_change(shop: Office) -> None:
    take(shop)
    for text in ("Erst die Leitung fragen.", "Erst die Leitung fragen"):
        former = Former((replace(FIRST, change=text), SECOND))
        assert missing(shop, former) == 1
        assert settled(shop, former) == [(1, text, 1)]
        assert shop.meetings.every(OFFICE)[0].reform == 1


def test_it_is_found_even_if_the_meeting_got_another_number(shop: Office) -> None:
    own, _ = shop.hold()
    take(shop)
    former = Former((replace(FIRST, good="Alles stand", change="Erst die Leitung fragen."),))
    take(shop, former)
    assert missing(shop, former) == 0
    [change] = [each for each in shop.store_reforms() if each.filed]
    assert change.change == "Erst die Leitung fragen."
    assert [each.reform for each in listed(shop)] == [own.reform, change.number, None]


def test_a_change_worded_anew_and_measured_by_now_is_still_the_same(shop: Office) -> None:
    take(shop, Former((DECIDED,)))
    text = "Jede Karte nennt den Prüfbefehl."
    former = Former((replace(DECIDED, change=text),), (row(2, text, "Rückläufer", "4"),))
    assert settled(shop, former) == [(1, text, 2)]
    assert shop.reform().filed == Filed(2, text, "Rückläufer", "4")


def test_numbers_stay_with_the_words_they_were_measured_for(shop: Office) -> None:
    """Steht die Zeile aus `PRUEFUNG.md` nicht mehr da, weiß das Board trotzdem noch, was sie
    sagte."""
    take(shop, Former((DECIDED,), (row(2, LONG, "Rückläufer", "4", "1", "wirkt"),)))
    assert settled(shop, Former((DECIDED,))) == [(1, LONG, 2)]
    assert shop.reform().filed == Filed(2, LONG, "Rückläufer", "4", "1", "wirkt")
    other = Former((replace(DECIDED, change="Kürzer"),))
    assert settled(shop, other) == [(1, LONG, 2), (2, "Kürzer", 2)]
    assert told(shop) == "Kürzer"


def test_only_the_change_of_the_meeting_gets_new_words(shop: Office) -> None:
    """Eine Zeile ohne Zahlen, die niemand mehr nennt, war nicht dieser Beschluss."""
    take(shop, Former((DECIDED,), (row(2, "Prüfbefehl nennen"),)))
    former = Former((replace(DECIDED, change="Kürzer"),))
    assert settled(shop, former) == [(1, "Prüfbefehl nennen", 2), (2, "Kürzer", 2)]
    assert told(shop) == "Kürzer"


@pytest.mark.parametrize(("first", "then"), [(None, 2), (2, None)])
def test_a_number_that_comes_or_goes_makes_no_second_change(
    shop: Office, first: int | None, then: int | None
) -> None:
    take(shop, Former((), (row(first, LONG, "Rückläufer", "4"),)))
    former = Former((), (row(then, LONG, "Rückläufer", "4", "1"),))
    assert settled(shop, former) == [(1, LONG, 2)]
    assert shop.reform().filed == Filed(2, LONG, "Rückläufer", "4", "1")
