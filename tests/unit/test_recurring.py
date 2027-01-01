"""Wiederkehrende Karten (Spec 3.9, ADR 0080): Jede kommt zu ihrer Zeit genau einmal ans Board, und
keine geht verloren."""

import json
import threading
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.readable import as_markdown
from officorama.board.application.recurring import Step
from officorama.board.domain.actors import THE_OFFICE, USER, Meant
from officorama.board.domain.card import Card, Column, Priority
from officorama.board.domain.history import OFFICE, What
from officorama.board.domain.recurring import (
    MOST_RECURRING,
    Every,
    Recurring,
    Schedule,
    Seen,
    Wanted,
)
from officorama.board.domain.refusals import Reason
from officorama.board.domain.rules import QuestionDraft
from officorama.board.ports.store import Store
from officorama.buero.adapters.demo_board import DemoBoard
from tests.unit.boards import GAME, refused, rename
from tests.unit.language import german
from tests.unit.test_safekeeping import Office

BERLIN = ZoneInfo("Europe/Berlin")
MONDAY = datetime(2026, 12, 28, 12, tzinfo=BERLIN)
CHECK = "Abhängigkeiten prüfen"
WEEKLY = Schedule(Every.WEEK, 1)
DAILY = Schedule(Every.DAY)


FOR_THE_EXAMINER = ("Prüfer", "Examiner")


class Wall:
    """Ein Board und die Uhr an der Wand."""

    def __init__(self, store: Store, now: datetime = MONDAY) -> None:
        self.store = store
        self.now = now
        self.board = Board(store, lambda: self.now)
        self.recurring = self.board.recurring

    def add(self, title: str = CHECK, schedule: Schedule = WEEKLY, role: str = "") -> Recurring:
        return self.recurring.add("hafen", Wanted(title, schedule, role=role))

    def goes_on(self, **more: float) -> bool:
        """Die Zeit vergeht, und das Büro sieht nach."""
        self.now += timedelta(**more)
        return self.recurring.lay("hafen")

    @property
    def cards(self) -> list[Card]:
        return list(self.board.look("hafen").contents.cards.values())

    def one(self, number: int = 1) -> Recurring:
        return next(
            shown.each for shown in self.recurring.look("hafen") if shown.each.number == number
        )

    def seen(self, number: int = 1, version: int | None = None) -> Seen:
        each = self.one(number)
        return Seen(number, each.since, version or each.version)

    def change(self, number: int, wanted: Wanted, version: int | None = None) -> None:
        self.recurring.change("hafen", self.seen(number, version), wanted)

    def pause(self, number: int, pause: bool) -> None:
        self.recurring.pause("hafen", self.seen(number), pause)

    def remove(self, number: int) -> None:
        self.recurring.remove("hafen", self.seen(number))

    def finish(self) -> None:
        for card in self.cards:
            if card.column is Column.NEXT:
                self.board.assign("hafen", card.number, Meant("Spiel"), USER)
                self.board.take("hafen", card.number, GAME)
                self.board.submit("hafen", card.number, GAME, "Steht.")
                self.board.approve("hafen", card.number, USER)

    @property
    def steps(self) -> list[str]:
        with self.store.reading("hafen") as sheet:
            told = [each for each in sheet.entries(OFFICE) if each.what is What.RECURRING]
        return [each.before["schritt"] for each in told]


@pytest.fixture(params=["Datei", "Vorführung"])
def wall(request: pytest.FixtureRequest, tmp_path: Path) -> Wall:
    return Wall(BoardFile(tmp_path) if request.param == "Datei" else DemoBoard())


# Wann


def on(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=BERLIN)


@pytest.mark.parametrize(
    ("schedule", "now", "latest", "following"),
    [
        (
            DAILY,
            on(2026, 12, 28, 7, 59),
            date(2026, 12, 27),
            date(2026, 12, 28),
        ),
        (DAILY, on(2026, 12, 28, 8), date(2026, 12, 28), date(2026, 12, 29)),
        (WEEKLY, on(2026, 12, 28, 7), date(2026, 12, 21), date(2026, 12, 28)),
        (WEEKLY, on(2026, 12, 31, 7), date(2026, 12, 28), date(2027, 1, 4)),
        (
            Schedule(Every.MONTH, 31),
            on(2027, 3, 1),
            date(2027, 2, 28),
            date(2027, 3, 31),
        ),
        (
            Schedule(Every.MONTH, 30),
            on(2028, 3, 1),
            date(2028, 2, 29),
            date(2028, 3, 30),
        ),
        (
            Schedule(Every.MONTH, 1),
            on(2027, 1, 1, 9),
            date(2027, 1, 1),
            date(2027, 2, 1),
        ),
    ],
)
def test_the_days_it_falls_on(
    schedule: Schedule, now: datetime, latest: date, following: date
) -> None:
    assert schedule.latest(now) == latest
    assert schedule.after(latest) == following


def test_every_monday_one_card_and_never_at_once(wall: Wall) -> None:
    wanted = Wanted(CHECK, WEEKLY, "Nachsehen.", "Liste steht da.", "Spiel", Priority.HIGH)
    new = wall.recurring.add("hafen", wanted)
    assert new.next_day == date(2027, 1, 4)
    assert not wall.goes_on()
    assert not wall.goes_on(days=6, hours=19, minutes=59)
    assert wall.goes_on(minutes=1)
    [card] = wall.cards
    texts = card.texts
    assert (texts.title, texts.description, texts.done_when) == (
        CHECK,
        "Nachsehen.",
        "Liste steht da.",
    )
    assert (card.column, card.priority, card.meant_for) == (
        Column.NEXT,
        Priority.HIGH,
        Meant("Spiel"),
    )
    assert card.holder is None
    [entry] = wall.board.card("hafen", card.number).entries
    assert (entry.who, entry.what) == (THE_OFFICE, What.CREATED)
    assert not wall.goes_on(hours=1)
    assert wall.one().next_day == date(2027, 1, 11)
    assert wall.steps == [Step.CREATED, Step.LAID]


def test_who_was_away_for_weeks_finds_one(wall: Wall) -> None:
    wall.add()
    assert wall.goes_on(days=40)
    assert not wall.goes_on(minutes=1)
    assert len(wall.cards) == 1


def test_an_unfinished_one_is_not_joined_by_a_second(wall: Wall) -> None:
    wall.add()
    wall.goes_on(days=7)
    [shown] = wall.recurring.look("hafen")
    assert shown.is_open
    assert wall.goes_on(days=7)
    assert len(wall.cards) == 1
    wall.finish()
    [shown] = wall.recurring.look("hafen")
    assert not shown.is_open
    assert not wall.goes_on(), "was ausfiel, kommt nicht nach"
    wall.goes_on(days=7)
    assert len(wall.cards) == 2
    assert wall.steps == [Step.CREATED, Step.LAID, Step.PASSED, Step.LAID]


def test_a_hidden_one_waits_for_nobody(wall: Wall) -> None:
    wall.add()
    wall.goes_on(days=7)
    wall.board.hide_card("hafen", 1, USER)
    wall.goes_on(days=7)
    assert len([card for card in wall.cards if not card.hidden]) == 1


def test_several_at_the_same_time_each_get_their_own(wall: Wall) -> None:
    wall.add()
    wall.add("Branches durchsehen")
    wall.goes_on(days=7)
    assert [(card.number, card.texts.title) for card in wall.cards] == [
        (1, CHECK),
        (2, "Branches durchsehen"),
    ]
    assert [wall.one(number).card for number in (1, 2)] == [1, 2]


def test_the_change_to_summer_time_brings_no_second(tmp_path: Path) -> None:
    """Am 25. Oktober 2026 gibt es 02:30 zweimal, am 28. März 2027 gar nicht."""
    wall = Wall(BoardFile(tmp_path), datetime(2026, 10, 24, 12, tzinfo=BERLIN))
    wall.add(schedule=Schedule(Every.DAY, at=time(2, 30)))
    wall.now = datetime(2026, 10, 25, 2, 40, tzinfo=BERLIN)
    assert wall.goes_on()
    wall.finish()
    wall.now = datetime(2026, 10, 25, 2, 10, tzinfo=BERLIN, fold=1)
    assert not wall.goes_on()
    wall.now = datetime(2026, 10, 25, 2, 40, tzinfo=BERLIN, fold=1)
    assert not wall.goes_on()
    wall.now = datetime(2027, 3, 27, 12, tzinfo=BERLIN)
    assert wall.goes_on()
    wall.finish()
    wall.now = datetime(2027, 3, 28, 3, 0, tzinfo=BERLIN)
    assert wall.goes_on()


def test_from_two_programmes_at_once_there_is_one(tmp_path: Path) -> None:
    wall = Wall(BoardFile(tmp_path))
    wall.add()
    wall.now += timedelta(days=7)
    begun, laid = threading.Barrier(4), list[bool]()

    def lay() -> None:
        other = Board(BoardFile(tmp_path), lambda: wall.now)
        begun.wait()
        laid.append(other.recurring.lay("hafen"))

    threads = [threading.Thread(target=lay) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert (sorted(laid), len(wall.cards)) == ([False, False, False, True], 1)


def test_broken_off_in_the_middle_it_comes_whole_the_next_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    wall = Wall(BoardFile(tmp_path))
    wall.add()
    with monkeypatch.context() as patched:

        def crash(*_: object) -> None:
            raise KeyboardInterrupt

        patched.setattr("officorama.board.application.recurring.noted", crash)
        with pytest.raises(KeyboardInterrupt):
            wall.goes_on(days=7)
    assert wall.cards == []
    assert wall.goes_on()
    assert len(wall.cards) == 1


# Ändern, anhalten, entfernen


def test_changed_it_counts_from_now_on(wall: Wall) -> None:
    wall.add()
    wall.change(1, Wanted("Neu", WEEKLY), 1)
    assert wall.one().seen == date(2026, 12, 28)
    wall.now += timedelta(days=3)
    wall.change(1, Wanted("Neu", DAILY), 2)
    assert (wall.one().next_day, wall.one().version) == (date(2027, 1, 1), 3)
    assert not wall.goes_on()
    wall.change(1, Wanted(" Neu ", DAILY))  # Steht schon so da.
    assert wall.one().version == 3
    with refused(Reason.RECURRING_STALE):
        wall.change(1, Wanted("Anders", DAILY), 1)
    assert wall.steps == [Step.CREATED, Step.CHANGED, Step.CHANGED]
    with wall.store.reading("hafen") as sheet:
        [*_, last] = sheet.entries(OFFICE)
    assert json.loads(last.before["vorher"])["rhythmus"] == ["woche", 1, "08:00"]


def test_moved_to_later_the_first_comes_the_same_day(wall: Wall) -> None:
    """Um 12:00 angelegt für 08:00 und gleich auf 18:00 geändert."""
    wall.add()
    evening = Schedule(Every.WEEK, 1, time(18))
    wall.change(1, Wanted(CHECK, evening))
    assert wall.one().next_day == MONDAY.date()
    assert not wall.goes_on(hours=5, minutes=59)
    assert wall.goes_on(minutes=1)
    assert len(wall.cards) == 1


def test_moved_to_later_no_second_comes_the_same_day(wall: Wall) -> None:
    wall.add()
    assert wall.goes_on(days=7)
    wall.finish()
    wall.change(1, Wanted(CHECK, Schedule(Every.WEEK, 1, time(18))))
    assert not wall.goes_on(hours=8)
    assert wall.one().next_day == date(2027, 1, 11)


def test_paused_nothing_comes_and_nothing_afterwards(wall: Wall) -> None:
    wall.add()
    wall.pause(1, True)
    wall.pause(1, True)
    assert wall.one().next_day is None
    assert not wall.goes_on(days=10)
    wall.pause(1, False)
    assert not wall.goes_on()
    assert wall.one().next_day == date(2027, 1, 11)
    assert wall.steps == [Step.CREATED, Step.PAUSED, Step.RESUMED]


def test_removed_its_cards_stay(wall: Wall) -> None:
    wall.add()
    wall.goes_on(days=7)
    seen = wall.seen()
    wall.remove(1)
    assert not wall.goes_on(days=7)
    assert (wall.recurring.look("hafen"), len(wall.cards)) == ((), 1)
    with refused(Reason.NO_RECURRING):
        wall.recurring.remove("hafen", seen)


def from_old_window(wall: Wall, seen: Seen, reason: Reason) -> None:
    """Alles, was dort noch anzuklicken ist."""
    for click in (
        lambda: wall.recurring.change("hafen", seen, Wanted("Aus dem alten Fenster", DAILY)),
        lambda: wall.recurring.pause("hafen", seen, True),
        lambda: wall.recurring.remove("hafen", seen),
    ):
        with refused(reason):
            click()


def test_an_old_window_never_touches_one_that_came_later(wall: Wall) -> None:
    """Dort steht noch die alte, die es nicht mehr gibt. Die neue bekommt nie ihre Nummer."""
    wall.add("Alt")
    seen = wall.seen()
    wall.remove(1)
    new = wall.add("Neu angelegt")
    assert new.number == 2
    from_old_window(wall, seen, Reason.NO_RECURRING)
    assert [shown.each for shown in wall.recurring.look("hafen")] == [new]


def test_an_old_window_never_touches_what_changed_meanwhile(wall: Wall) -> None:
    wall.add()
    seen = wall.seen()
    wall.change(1, Wanted("Heute so", WEEKLY))
    now = wall.one()
    from_old_window(wall, seen, Reason.RECURRING_STALE)
    assert wall.one() == now


@pytest.mark.parametrize(
    ("wanted", "reason"),
    [
        (Wanted("  ", WEEKLY), Reason.MISSING),
        (Wanted("Neu", Schedule(Every.WEEK, 8)), Reason.RECURRING_DAY),
        (Wanted("Neu", Schedule(Every.MONTH, 0)), Reason.RECURRING_DAY),
        (Wanted("Neu", Schedule(Every.DAY, 1)), Reason.RECURRING_DAY),
        (Wanted(CHECK.upper(), WEEKLY), Reason.RECURRING_KNOWN),
    ],
)
def test_what_cannot_be_is_refused(wall: Wall, wanted: Wanted, reason: Reason) -> None:
    wall.add()
    wall.add("Zweite")
    with refused(reason):
        wall.recurring.add("hafen", wanted)
    with refused(reason):
        wall.change(2, wanted, 1)
    assert len(wall.recurring.look("hafen")) == 2


def test_there_is_an_end_to_how_many(wall: Wall) -> None:
    for number in range(MOST_RECURRING):
        wall.add(f"Karte {number}")
    with refused(Reason.RECURRING_FULL):
        wall.add("Eine noch")


def test_two_offices_have_their_own(wall: Wall) -> None:
    wall.add()
    assert wall.recurring.look("verein") == ()
    assert not wall.recurring.lay("verein")


def test_a_renamed_role_keeps_hers(wall: Wall) -> None:
    wall.add(role="Grafik")
    wall.add("Für alle")
    rename(wall.board, "hafen", "Grafik", "Bilder")
    assert [wall.one(number).wanted.role for number in (1, 2)] == ["Bilder", ""]
    # Das Formular war schon offen, als die Rolle noch anders hieß.
    assert wall.add("Neu", role="Grafik").wanted.role == "Bilder"
    assert wall.steps.count(Step.RENAMED) == 1


# Lesung und Kopie


def test_the_reading_knows_them(tmp_path: Path) -> None:
    wall = Wall(BoardFile(tmp_path))
    new = wall.add()
    counting = Counting(BoardFile(tmp_path))
    assert counting.tallies()["hafen"].recurring == (new,)
    wall.remove(1)
    assert counting.tallies()["hafen"].recurring == ()


def test_they_are_in_the_readable_copy(wall: Wall) -> None:
    assert "Wiederkehrende" not in as_markdown(wall.store, "hafen", "Hafen", german)
    wall.add(role="Spiel")
    wall.add("Täglich", Schedule(Every.DAY, at=time(18)))
    wall.add("Monatlich", Schedule(Every.MONTH, 31))
    wall.pause(3, True)
    told = as_markdown(wall.store, "hafen", "Hafen", german)
    assert (
        "## Wiederkehrende Karten\n\n"
        f"- **{CHECK}**: Jeden Montag um 08:00. Für Spiel\n"
        "- **Täglich**: Jeden Tag um 18:00\n"
        "- **Monatlich**: Jeden Monat am 31. um 08:00. Angehalten" in told
    )


# Sichern und zurückholen


class Kept:
    def __init__(self, folder: Path) -> None:
        self.office = Office(folder)
        self.wall = Wall(BoardFile(self.office.home), self.office.now)

    def save(self) -> str:
        self.office.attend()
        name = self.office.names()[0]
        self.later(days=1)
        return name

    def later(self, **more: float) -> None:
        self.office.later(**more)
        self.wall.now = self.office.now

    @property
    def titles(self) -> list[str]:
        return [shown.each.wanted.title for shown in self.wall.recurring.look("hafen")]


@pytest.fixture
def kept(tmp_path: Path) -> Kept:
    return Kept(tmp_path)


def test_after_a_loss_they_come_back_once(kept: Kept) -> None:
    kept.wall.add(role="Spiel")
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    old = kept.save()
    before = kept.wall.one()
    for path in kept.office.home.glob(f"{NAME}*"):
        path.unlink()
    kept.later(days=20)
    kept.office.restore(old)
    back = kept.wall.one()
    assert (back.wanted, back.since, back.card) == (before.wanted, before.since, before.card)
    kept.wall.finish()
    assert kept.wall.goes_on()
    assert len(kept.wall.cards) == 2, "eine, nicht für jede Woche eine"
    kept.later(minutes=1)
    again = kept.wall.one()
    kept.office.restore(old)
    assert len(kept.titles) == 1, "keine steht doppelt da"
    assert kept.wall.one() == replace(again, card=1), "ihre Karte ist die von damals"


def test_an_older_backup_changes_none_of_today(kept: Kept) -> None:
    """Auch keine, die der Nutzer seither änderte oder entfernte."""
    kept.wall.add("Bleibt")
    kept.wall.now += timedelta(minutes=1)
    kept.wall.add("Entfernt")
    old = kept.save()
    kept.wall.change(1, Wanted("Heute so", WEEKLY), 1)
    kept.wall.remove(2)
    kept.wall.add("Seither neu")
    kept.wall.board.create("hafen", Wanted("Tor", WEEKLY).draft(), USER)
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.titles == ["Heute so", "Seither neu"]
    assert kept.wall.add("Danach").number == 4


def test_after_a_loss_an_old_window_does_not_touch_the_new_one(kept: Kept) -> None:
    """Der Verlauf ist auch weg, also zählt das Board wieder von vorn."""
    kept.wall.add("Alt")
    seen = kept.wall.seen()
    for path in kept.office.home.glob(f"{NAME}*"):
        path.unlink()
    kept.later(minutes=1)
    new = kept.wall.add("Neu angelegt")
    assert new.number == seen.number
    from_old_window(kept.wall, seen, Reason.RECURRING_STALE)
    assert kept.wall.one() == new


def test_begun_anew_the_old_ones_come_behind_the_new(kept: Kept) -> None:
    kept.wall.add("Alt")
    old = kept.save()
    for path in kept.office.home.glob(f"{NAME}*"):
        path.unlink()
    kept.wall.add("Neu")
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.titles == ["Neu", "Alt"]
    assert kept.wall.steps == [Step.CREATED, Step.RETURNED]
    assert kept.wall.one(2).card is None


def begun_anew(kept: Kept) -> None:
    for path in kept.office.home.glob(f"{NAME}*"):
        path.unlink()
    kept.later(minutes=1)


def test_the_same_one_begun_anew_does_not_stand_there_twice(kept: Kept) -> None:
    kept.wall.add(role="Spiel")
    old = kept.save()
    begun_anew(kept)
    new = kept.wall.add(CHECK.upper(), role="spiel")
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.wall.one() == new
    assert kept.titles == [CHECK.upper()], "die von heute gilt"
    assert kept.wall.goes_on(days=7)
    assert len(kept.wall.cards) == 1
    kept.wall.change(1, replace(new.wanted, description="Auch das."))


def test_the_same_one_begun_anew_knows_the_open_card_of_then(kept: Kept) -> None:
    """Sonst hingen nach dem nächsten Termin zwei gleiche am Board."""
    kept.wall.board.create("hafen", Wanted("Tor", WEEKLY).draft(), USER)
    kept.wall.add()
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    old = kept.save()
    begun_anew(kept)
    kept.wall.add()
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    assert kept.wall.one().card == 1
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.wall.one().card == 2
    kept.wall.goes_on(days=7)
    assert [card.texts.title for card in kept.wall.cards if not card.hidden] == ["Tor", CHECK]


def test_no_strange_card_holds_one_up(kept: Kept) -> None:
    """Unter der Nummer ihrer letzten Karte kommt nach dem Neuanfang eine andere zurück."""
    kept.wall.board.create("hafen", Wanted("Tor", WEEKLY).draft(), USER)
    old = kept.save()
    begun_anew(kept)
    kept.wall.add()
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    assert kept.wall.one().card == 1
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.wall.one().card is None
    assert kept.wall.goes_on(days=7)
    assert [card.texts.title for card in kept.wall.cards] == ["Tor", CHECK]


def test_what_stays_as_it_is_today_stays_its_card(kept: Kept) -> None:
    """Damals eine Frage, heute ihre Karte: Die Nummer bleibt, wie sie heute ist."""
    question = QuestionDraft("Wie hoch?", ("5 m", "8 m"), "5 m")
    kept.wall.board.ask("hafen", question, GAME)
    old = kept.save()
    begun_anew(kept)
    kept.wall.add()
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.wall.one().card == 1
    kept.wall.goes_on(days=7)
    assert len(kept.wall.cards) == 1


def test_there_and_back_again_each_has_its_card(kept: Kept) -> None:
    """Auch die Karte geht mit zurück, und mit dem Stand von vorher wieder vor."""
    kept.wall.add()
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    old = kept.save()
    kept.wall.finish()
    kept.wall.goes_on(days=7)
    kept.office.now = kept.wall.now
    assert kept.wall.one().card == 2
    kept.later(minutes=1)
    kept.office.restore(old)
    assert kept.wall.one().card == 1
    before = next(name for name in kept.office.names() if name != old)
    kept.later(minutes=1)
    kept.office.restore(before)
    assert kept.wall.one().card == 2


@pytest.mark.parametrize("role", FOR_THE_EXAMINER)
def test_none_is_for_the_examiner(tmp_path: Path, role: str) -> None:
    """Ihre Karten gingen nie hinaus (ADR 0064)."""
    wall = Wall(BoardFile(tmp_path))
    with refused(Reason.EXAMINER):
        wall.add(role=role)
    known = wall.add()
    with refused(Reason.EXAMINER):
        wall.recurring.change(
            "hafen", Seen(known.number, known.since, 1), Wanted(CHECK, WEEKLY, role=role)
        )
    assert [each.each for each in wall.recurring.look("hafen")] == [known]


@pytest.mark.parametrize("role", FOR_THE_EXAMINER)
def test_one_from_before_for_the_examiner_goes_to_the_lead(tmp_path: Path, role: str) -> None:
    """Und sie hält die anderen nicht auf."""
    store = BoardFile(tmp_path)
    wall = Wall(store)
    before, other = wall.add(), wall.add("Steg streichen", role="Spiel")
    with store.changing("hafen") as sheet:
        sheet.save_recurring((replace(before, wanted=replace(before.wanted, role=role)),))
    assert wall.goes_on(days=7)
    cards = wall.board.look("hafen").contents.cards.values()
    assert [(card.texts.title, card.meant_for) for card in cards] == [
        (CHECK, None),
        (other.wanted.title, Meant("Spiel")),
    ]


def test_if_the_role_becomes_the_examiner_the_lead_gives_them_out(tmp_path: Path) -> None:
    wall = Wall(BoardFile(tmp_path))
    wall.add(role="Spiel")
    rename(wall.board, "hafen", "Spiel", "Prüfer")
    assert [each.each.wanted.role for each in wall.recurring.look("hafen")] == [""]
    assert wall.goes_on(days=7)
    [card] = wall.board.look("hafen").contents.cards.values()
    assert (card.column, card.meant_for) == (Column.NEXT, None)
