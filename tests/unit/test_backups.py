"""Sicherungen, ohne Platte: Namen, Fristen, und was es heißt, zu einer zurückzugehen."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta, timezone

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.backups import (
    KEPT,
    Aspect,
    Backup,
    Fate,
    Occasion,
    Return,
    back_to,
    due,
    expired,
    missing,
)
from officorama.board.domain.card import (
    Card,
    Column,
    Contents,
    Item,
    OnlyIf,
    Priority,
    Question,
    Texts,
    Verdict,
)
from officorama.board.domain.delivery import Delivery, Stand
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import Entry, What
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.rules import waits_for
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from tests.unit.boards import ART, GAME, NOON

DAILY = Occasion.DAILY


def backup(days_ago: float, occasion: Occasion = DAILY) -> Backup:
    return Backup.of(NOON - timedelta(days=days_ago), occasion)


def test_the_name_says_when_and_why() -> None:
    at = datetime(2026, 12, 28, 9, 5, 7, 900_000).astimezone()
    found = Backup.of(at, Occasion.RESTORE)
    assert found.name == "2026-12-28-090507-wiederherstellen"
    assert Backup.named(found.name) == found
    assert Backup.named(found.name, aside=True) == replace(found, aside=True)


@pytest.mark.parametrize(
    "name",
    [
        "",
        "board",
        "2026-12-28-090507",
        "2026-12-28-090507-urlaub",
        "2026-13-28-090507-taeglich",
        "2026-12-28-9057-taeglich",
        "../2026-12-28-090507-taeglich",
    ],
)
def test_a_name_that_is_not_ours(name: str) -> None:
    assert Backup.named(name) is None


def test_one_a_day_and_only_the_daily_one_counts() -> None:
    assert due([], NOON)
    assert due([backup(0, Occasion.RESTORE), backup(1)], NOON)
    assert not due([backup(0), backup(1)], NOON)


def test_the_day_is_the_one_of_this_pc() -> None:
    morning = datetime.now().astimezone().replace(hour=0, minute=1, second=0, microsecond=0)
    elsewhere = morning.astimezone(timezone(timedelta(hours=14)))
    assert due([Backup.of(morning - timedelta(minutes=2), DAILY)], elsewhere)
    assert not due([Backup.of(morning, DAILY)], elsewhere + timedelta(hours=1))


def test_after_thirty_days_they_go_but_never_the_newest() -> None:
    kept = [backup(29), backup(30), backup(31), backup(40, Occasion.LAYOUT)]
    assert expired(kept, NOON) == (backup(31), backup(40, Occasion.LAYOUT))
    assert expired([backup(90), backup(80)], NOON) == (backup(90),)
    assert expired([], NOON) == ()


def test_the_user_says_how_long_they_stay() -> None:
    kept = [backup(0), backup(7), backup(8), backup(200)]
    assert expired(kept, NOON, timedelta(days=7)) == (backup(8), backup(200))
    assert expired(kept, NOON, timedelta(days=365)) == ()


KRAN = Card(1, Texts("Kran"), version=2, place=0)
LEUCHTTURM = Card(2, Texts("Leuchtturm"), place=1)
STURM = Question(3, "Bei Sturm offen?", "", ("Ja", "Nein"), "Ja", GAME, NOON)
DREHEN = Insight(4, Kind.TECHNIQUE, "Drehen", "Erst heben, dann drehen.", GAME, NOON, NOON)


def contents(*items: Item) -> Contents:
    return Contents(
        {item.number: item for item in items if isinstance(item, Card)},
        {item.number: item for item in items if isinstance(item, Question)},
        {item.number: item for item in items if isinstance(item, Insight)},
    )


def test_nothing_changed_means_nothing_happens() -> None:
    now = contents(replace(KRAN, version=5), STURM)
    assert back_to(contents(KRAN, STURM), now) == Return()


@pytest.mark.parametrize(
    ("then", "fate", "aspects"),
    [
        (replace(KRAN, column=Column.DONE), Fate.CHANGES, (Aspect.COLUMN,)),
        (replace(KRAN, priority=Priority.HIGH), Fate.CHANGES, (Aspect.PRIORITY,)),
        (replace(KRAN, meant_for=Meant("Spiel")), Fate.CHANGES, (Aspect.MEANT_FOR,)),
        (replace(KRAN, builders=(ART,)), Fate.CHANGES, (Aspect.WORK,)),
        (replace(KRAN, reopened=1), Fate.CHANGES, (Aspect.WORK,)),
        (replace(KRAN, place=4), Fate.MOVES, ()),
        (replace(KRAN, hidden=True), Fate.HIDES, ()),
        (
            replace(KRAN, column=Column.RUNNING, holder=GAME),
            Fate.CHANGES,
            (Aspect.COLUMN, Aspect.WORK),
        ),
    ],
)
def test_what_changes_on_a_card(then: Card, fate: Fate, aspects: tuple[Aspect, ...]) -> None:
    [change] = back_to(contents(replace(then, version=1)), contents(KRAN)).changes
    assert (change.now, change.fate, change.aspects) == (KRAN, fate, aspects)
    assert change.then == replace(then, version=KRAN.version)  # Die Texte sind noch dieselben.
    moved = then.column is not KRAN.column
    assert change.columns == ((KRAN.column, then.column) if moved else None)


def test_an_idea_that_was_put_off_since_is_new_again() -> None:
    new = replace(KRAN, column=Column.IDEAS)
    later = replace(new, verdict=Verdict.LATER)
    [change] = back_to(contents(new), contents(later)).changes
    assert (change.fate, change.aspects, change.then) == (Fate.CHANGES, (Aspect.VERDICT,), new)
    # Eingeplant ist sie nicht mehr zurückgestellt. Das sagt schon die Spalte.
    [change] = back_to(contents(later), contents(replace(KRAN, column=Column.NEXT))).changes
    assert change.aspects == (Aspect.COLUMN,)


def test_old_texts_come_back_as_a_new_version() -> None:
    saved = replace(KRAN, texts=Texts("Alter Kran"), version=1)
    [change] = back_to(contents(saved), contents(KRAN)).changes
    assert (change.aspects, change.then) == ((Aspect.TEXTS,), replace(saved, version=3))


def test_what_git_said_since_about_the_same_state_stays() -> None:
    saved = replace(KRAN, handed_in=HandedIn(Tip("c1", "kran")))
    merged = HandedIn(Tip("c1", "kran"), Whereabouts(Reach.THERE))
    assert back_to(contents(saved), contents(replace(KRAN, handed_in=merged))) == Return()
    # Von einem anderen Stand gilt, was damals galt.
    newer = replace(KRAN, handed_in=HandedIn(Tip("c2", "kran")))
    [change] = back_to(contents(saved), contents(newer)).changes
    assert change.then == saved


def test_an_answer_from_back_then_is_not_sent_again() -> None:
    answered = replace(STURM, answer="Ja", answered_at=NOON, version=2, delivery=Delivery())
    sent = replace(answered, delivery=Delivery(Stand.SENT, GAME, NOON, read=True))
    assert back_to(contents(answered), contents(sent)) == Return()
    # Hier gilt inzwischen eine andere, und hier gibt es die Frage nicht mehr.
    for now in (contents(replace(sent, answer="Nein", version=3)), contents()):
        [change] = back_to(contents(answered), now).changes
        assert isinstance(change.then, Question)
        assert (change.then.answer, change.then.delivery) == ("Ja", None)


def test_an_answer_given_since_is_open_again() -> None:
    answered = replace(STURM, answer="Ja", answered_at=NOON, version=2)
    [change] = back_to(contents(STURM), contents(answered)).changes
    assert (change.fate, change.aspects) == (Fate.CHANGES, (Aspect.ANSWER,))
    assert change.then == replace(STURM, version=3)
    assert change.columns is None
    [change] = back_to(contents(replace(STURM, text="Offen?")), contents(STURM)).changes
    assert change.aspects == (Aspect.TEXTS,)


@pytest.mark.parametrize(
    ("then", "aspects"),
    [
        (replace(DREHEN, text="Erst drehen, dann heben."), (Aspect.TEXTS,)),
        (replace(DREHEN, outdated=True), (Aspect.VALIDITY,)),
        (replace(DREHEN, outdated=True, replaced_by=5), (Aspect.VALIDITY,)),
        (replace(DREHEN, title="Heben", outdated=True), (Aspect.TEXTS, Aspect.VALIDITY)),
    ],
)
def test_what_changes_on_an_insight(then: Insight, aspects: tuple[Aspect, ...]) -> None:
    now = replace(DREHEN, read=NOON + timedelta(days=1))
    [change] = back_to(contents(then), contents(now)).changes
    assert (change.now, change.fate, change.aspects) == (now, Fate.CHANGES, aspects)
    assert change.then == replace(then, read=now.read)  # Gelesen bleibt gelesen.
    assert change.columns is None


def test_an_insight_that_was_only_read_since_stays_as_it_is() -> None:
    now = replace(DREHEN, read=NOON + timedelta(days=1))
    assert back_to(contents(DREHEN), contents(now)) == Return()


def test_what_is_newer_is_hidden_and_what_was_hidden_since_returns() -> None:
    saved = contents(LEUCHTTURM)
    now = contents(KRAN, replace(LEUCHTTURM, hidden=True), STURM)
    back = back_to(saved, now)
    assert [(change.then.number, change.fate) for change in back.changes] == [
        (1, Fate.HIDES),
        (2, Fate.RETURNS),
        (3, Fate.HIDES),
    ]
    assert back.changes[0].then == replace(KRAN, hidden=True)


def test_a_hidden_card_nobody_sees_changes_without_a_word() -> None:
    hidden = replace(KRAN, hidden=True)
    [change] = back_to(contents(replace(hidden, column=Column.DONE)), contents(hidden)).changes
    assert change.fate is Fate.MOVES


def test_after_a_loss_numbers_can_be_gone_or_mean_something_else() -> None:
    now = contents(replace(STURM, number=1), Card(3, Texts("Neu")))
    back = back_to(contents(KRAN, LEUCHTTURM, STURM), now)
    assert back.left_out == (1, 3)
    [change] = back.changes
    assert (change.now, change.then, change.fate) == (None, LEUCHTTURM, Fate.RETURNS)


def test_what_is_missing_in_the_history() -> None:
    said = Entry(1, NOON, GAME, What.COMMENTED, "Ja")
    edited = Entry(1, NOON, GAME, What.EDITED, before={"titel": "Kai", "beschreibung": ""})
    other = replace(edited, before={"titel": "Mole"})
    assert missing([said, edited], [replace(edited, before=dict(edited.before)), said]) == ()
    assert missing([said, said, edited], [said, other]) == (said, edited)
    assert missing([], [said]) == ()


_CARDS = st.builds(
    Card,
    number=st.integers(1, 6),
    texts=st.builds(
        Texts,
        st.sampled_from(["Kran", "Kai"]),
        needs=st.lists(st.integers(1, 8), max_size=3, unique=True).map(tuple),
        only_if=st.sampled_from([(), (OnlyIf(4, ("Ja",)),), (OnlyIf(4, ("Nein",)),)]),
    ),
    version=st.integers(1, 3),
    column=st.sampled_from(Column),
    place=st.integers(0, 3),
    holder=st.sampled_from([None, Actor("p", "P")]),
    hidden=st.booleans(),
)
_QUESTIONS = st.builds(
    Question,
    number=st.integers(4, 7),
    text=st.sampled_from(["Offen?", "Zu?"]),
    background=st.just(""),
    answers=st.just(("Ja", "Nein")),
    recommendation=st.just("Ja"),
    asked_by=st.just(GAME),
    asked_at=st.just(datetime(2026, 12, 1, tzinfo=UTC)),
    answer=st.sampled_from([None, "Ja"]),
    version=st.integers(1, 3),
    hidden=st.booleans(),
)
_INSIGHTS = st.builds(
    Insight,
    number=st.integers(5, 8),
    kind=st.just(Kind.TECHNIQUE),
    title=st.sampled_from(["Drehen", "Anlegen"]),
    text=st.just(""),
    by=st.just(GAME),
    at=st.just(NOON),
    read=st.sampled_from([NOON, NOON + timedelta(days=1)]),
    outdated=st.booleans(),
    hidden=st.booleans(),
)


def board_of(items: list[Item]) -> Contents:
    """Wie am echten Board: Jede Nummer gibt es einmal, und gebraucht wird nur, was da ist."""
    once = {item.number: item for item in items}
    usable = {number for number, item in once.items() if not isinstance(item, Insight)}
    return contents(
        *(
            replace(item, texts=replace(item.texts, needs=_only(item.texts.needs, usable)))
            if isinstance(item, Card)
            else item
            for item in once.values()
        )
    )


def _only(needs: tuple[int, ...], usable: set[int]) -> tuple[int, ...]:
    return tuple(need for need in needs if need in usable)


# Die Nummern überlappen: Nach einem Verlust kann jede etwas anderes sein als in der Sicherung.
_CONTENTS = st.lists(_CARDS | _QUESTIONS | _INSIGHTS).map(board_of)


def seen(board: Contents, left_out: tuple[int, ...]) -> dict[int, object]:
    """Was der Nutzer davon sieht, ohne `left_out`. Die Fassung ist Buchhaltung."""

    def plain(item: Item) -> object:
        return replace(item, read=NOON) if isinstance(item, Insight) else replace(item, version=0)

    return {
        number: plain(item)
        for number, item in board.items.items()
        if not item.hidden and number not in left_out
    }


@given(_CONTENTS, _CONTENTS)
def test_afterwards_the_board_looks_as_it_did_and_no_number_is_lost(
    saved: Contents, now: Contents
) -> None:
    back = back_to(saved, now)
    left_out = back.left_out
    after = contents(
        *({**now.items} | {each.then.number: each.then for each in back.changes}).values()
    )
    assert seen(after, left_out) == seen(saved, left_out)
    assert {number: after.items[number] for number in left_out} == {
        number: now.items[number] for number in left_out
    }
    assert after.next_number >= now.next_number
    assert KEPT.days == 30
    for card in after.cards.values():  # Lesbar bleibt es auch, wenn eine Nummer jetzt Wissen ist.
        assert set(waits_for(card, after)) <= {*card.texts.needs} - after.insights.keys()
    # Und wieder zurück.
    again = back_to(now, after)
    assert again.left_out == ()
    before = {each.then.number: each.then for each in again.changes}
    assert seen(contents(*({**after.items} | before).values()), ()) == seen(now, ())
