"""Ob sich die Meetings lohnen (docs/spec.md, Abschnitt 6): was sie kosteten, was sie brachten und
wann das Büro vorschlägt, seltener zu tagen. Geprüft wird, was danach in der Datenbank steht."""

import threading
import time
from collections.abc import Collection, Generator
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from sqlite3 import connect

import pytest

from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.meeting import Meetings
from officorama.board.domain.actors import USER
from officorama.board.domain.former import FiledRound
from officorama.board.domain.meetings import Meeting, Stage
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.rule import Decision
from officorama.board.domain.stints import Stint
from officorama.board.domain.worth import Worth
from officorama.buero.adapters.card_meter import SETTLES, Ledger
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.adapters.round_meter import RoundMeter
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Office
from officorama.buero.domain.rhythm import Rhythm, rarer
from officorama.buero.domain.spending import Consumption
from officorama.shared.language import sentence
from officorama.sitzungen.domain.fit import Doubt
from tests.unit.boards import ART, NOON
from tests.unit.offices import FakeWorld
from tests.unit.test_app import running
from tests.unit.test_board_meeting import CHANGE, NOTHING, RESULT, Round
from tests.unit.test_board_web import Site
from tests.unit.test_safekeeping import Office as Keeping
from tests.unit.test_wire import differences, example
from tests.unit.workshop import EXAMINER, OFFICE

ROUTE = "/api/bueros/<id>/meeting"
HARBOUR = Office(OFFICE, "Hafen", "D:\\Hafen")
HELPED, FAILED, OPEN = (1, 2), (6, 5), ()
"""So viele Rückfragen je Lieferung danach. Davor waren es vier und sechs."""


class Rounds(Round):
    """Meetings in einem Rhythmus, je mit dem, was aus ihrer Änderung wurde."""

    rhythm: str = Rhythm.EVENING

    def meet(self, values: tuple[float, ...] | None = None, days: float = 1) -> Meeting:
        """`values` zählten die Fälle danach; `None`: Es schlug keine Änderung vor."""
        self.later(days * 24 * 60)
        self.meetings.open(OFFICE, rhythm=self.rhythm)
        self.later(5)
        change = replace(CHANGE, change=f"Regel aus Meeting {self.count + 1}")
        wanted = NOTHING if values is None else replace(RESULT, change=change)
        held, proposal = self.meetings.conclude(
            OFFICE, replace(wanted, verdict="Gesehen."), (), EXAMINER
        )
        if proposal:
            self.later(1)
            self.decide(proposal.number, Decision.CONFIRM)
            self.meetings.reach(OFFICE, proposal.number, [ART])
            for place, value in enumerate(values or (), 1):
                self.later(1)
                self.numbers.add_case(
                    OFFICE, proposal.number, f"Lieferung {place}", value, EXAMINER
                )
        return held

    @property
    def count(self) -> int:
        return len(self.meetings.every(OFFICE))

    def cost(self, *spent: int | None) -> None:
        for number, each in enumerate(spent, 1):
            self.meetings.record(OFFICE, number, each)

    @property
    def worth(self) -> Worth | None:
        return self.meetings.worth(OFFICE)[1]

    @property
    def found(self) -> Worth:
        worth = self.worth
        assert worth
        return worth

    @property
    def effects(self) -> tuple[int, int, int]:
        """Geholfen, nicht geholfen, noch nicht messbar."""
        return self.found.helped, self.found.not_helped, self.found.open


@pytest.fixture
def shop(tmp_path: Path) -> Rounds:
    return Rounds(tmp_path)


# Nach je dreien


def test_after_two_there_is_nothing_to_say(shop: Rounds) -> None:
    shop.meet(HELPED)
    second = shop.meet()
    assert shop.meetings.worth(OFFICE) == (second, None)


def test_one_that_was_called_off_is_no_round(shop: Rounds) -> None:
    shop.meet()
    shop.meet()
    off = shop.meetings.open(OFFICE)
    shop.meetings.abandon(OFFICE, off.number)
    assert shop.worth is None
    shop.meetings.open(OFFICE)
    assert shop.worth is None, "auch keines, das noch läuft"
    shop.meetings.conclude(OFFICE, NOTHING, (), EXAMINER)
    assert [each.number for each in shop.found.rounds] == [1, 2, 4]


def test_it_looks_back_on_three_until_there_are_three_more(shop: Rounds) -> None:
    for _ in range(5):
        shop.meet()
    assert [each.number for each in shop.found.rounds] == [1, 2, 3]
    shop.meet()
    assert [each.number for each in shop.found.rounds] == [4, 5, 6]


@pytest.mark.parametrize(
    ("changes", "effects", "in_vain"),
    [
        ((HELPED, FAILED, OPEN), (1, 1, 1), False),
        ((FAILED, FAILED, FAILED), (0, 3, 0), True),
        ((FAILED, OPEN, None), (0, 1, 1), True),
        ((HELPED, None, None), (1, 0, 0), False),
        ((None, None, None), (0, 0, 0), True),
        ((OPEN, None, None), (0, 0, 1), False),
        ((None, OPEN, (1,)), (0, 0, 2), False),
    ],
)
def test_it_counts_how_many_of_the_changes_helped(
    shop: Rounds,
    changes: tuple[tuple[float, ...] | None, ...],
    effects: tuple[int, int, int],
    in_vain: bool,
) -> None:
    """Noch nicht messbar zählt für sich. Sind alle so, weiß niemand, ob es umsonst war."""
    for each in changes:
        shop.meet(each)
    assert (shop.effects, shop.found.in_vain) == (effects, in_vain)


def test_what_never_applied_long_enough_says_nothing_about_them(shop: Rounds) -> None:
    """Abgelehnt, oder beendet, bevor sie zu messen war: Das wird auch nie etwas."""
    for decision in (Decision.DECLINE, Decision.CONFIRM):
        shop.later()
        shop.meetings.open(OFFICE)
        change = replace(CHANGE, change=f"Regel {decision}")
        _, proposal = shop.meetings.conclude(
            OFFICE, replace(RESULT, change=change, verdict="Gesehen."), (), EXAMINER
        )
        assert proposal
        shop.decide(proposal.number, decision)
    shop.decide(2, Decision.DROP)
    shop.meet(HELPED)
    assert shop.effects == (1, 0, 0)


# Was sie kosteten


def test_what_they_cost_together_and_never_nothing(shop: Rounds) -> None:
    for _ in range(3):
        shop.meet()
    assert not shop.found.is_measured
    shop.cost(100, None, 250)
    assert shop.found.is_measured
    assert (shop.found.spent, shop.found.unknown) == (350, 1)


def test_if_none_can_be_measured_the_sum_is_unknown(shop: Rounds) -> None:
    for _ in range(3):
        shop.meet()
    shop.cost(None, None, None)
    assert (shop.found.spent, shop.found.unknown) == (None, 3)


def test_what_it_cost_is_written_down_once_and_only_when_it_was_held(shop: Rounds) -> None:
    shop.meet()
    shop.cost(100)
    before = shop.tally().change
    shop.cost(999)
    shop.meetings.record(OFFICE, 7, 5)
    off = shop.meetings.open(OFFICE)
    shop.meetings.abandon(OFFICE, off.number)
    shop.meetings.record(OFFICE, off.number, 5)
    held, gone = shop.meetings.every(OFFICE)
    assert (held.measured, held.spent) == (True, 100)
    assert (gone.stage, gone.measured, gone.spent) == (Stage.BROKEN, False, None)
    assert shop.tally().change != before, "nur wegen des abgebrochenen"


class Watch:
    """Das Kassenbuch und was darin zweifelhaft ist."""

    def __init__(self, shop: Rounds) -> None:
        self.shop = shop
        self.reach = NOON - timedelta(days=30)
        self.unread: set[str] = set()
        self.owners = {"s-1": EXAMINER.id, "s-2": ART.id}
        self.doubts: dict[str, Doubt] = {}
        self.spent = 700
        self.missing = False
        self.asked: list[Stint] = []
        self.meter = RoundMeter(shop.meetings, lambda: self.doubts, lambda: shop.now)

    def measure(self) -> None:
        def spent(stints: Collection[Stint]) -> Consumption:
            self.asked += stints
            return Consumption(answers=1, weighted=self.spent)

        ledger = Ledger(
            self.reach,
            spent,
            lambda _: self.missing,
            lambda: (),
            lambda _: None,
            self.owners,
            self.unread,
        )
        self.meter.measure(HARBOUR, Counting(self.shop.store).tallies(), ledger)

    @property
    def result(self) -> tuple[bool, int | None]:
        last = self.shop.meetings.every(OFFICE)[-1]
        return last.measured, last.spent


@pytest.fixture
def watch(shop: Rounds) -> Watch:
    return Watch(shop)


def test_it_counts_who_led_it_from_the_call_to_the_result(shop: Rounds, watch: Watch) -> None:
    held = shop.meet()
    watch.measure()
    assert watch.result == (False, None), "die letzte Antwort steht vielleicht noch nicht da"
    shop.now += SETTLES
    watch.measure()
    assert watch.result == (True, 700)
    assert watch.asked == [Stint(EXAMINER.id, held.begun, held.ended)]
    # Einmal für immer: Später vergisst das Kassenbuch es.
    watch.spent = 0
    watch.measure()
    watch.measure()
    assert watch.result == (True, 700)
    assert len(watch.asked) == 1


def test_what_cannot_be_known_is_not_measurable(shop: Rounds, watch: Watch) -> None:
    held = shop.meet()
    shop.now += SETTLES
    watch.spent = 0
    watch.measure()
    assert watch.result == (True, None), "ohne eine Buchung ist es nicht 0"

    held = shop.meet()
    shop.now += SETTLES
    watch.spent, watch.reach = 700, held.begun + timedelta(seconds=1)
    watch.measure()
    assert watch.result == (True, None), "das Kassenbuch reicht nicht so weit zurück"

    watch.reach = NOON - timedelta(days=30)
    shop.meet()
    watch.doubts = {"s-1": Doubt(OFFICE, shop.now)}
    shop.now += SETTLES
    watch.measure()
    assert watch.result == (True, None), "in ihrem Protokoll fehlten Tokens"

    watch.doubts, watch.missing = {}, True
    shop.meet()
    shop.now += SETTLES
    watch.measure()
    assert watch.result == (True, None), "es antwortete jemand, den niemand kennt"


def test_doubts_about_somebody_else_or_long_ago_do_not_matter(shop: Rounds, watch: Watch) -> None:
    watch.doubts = {"s-1": Doubt(OFFICE, shop.now)}
    shop.meet()
    watch.doubts["s-2"] = Doubt(OFFICE, shop.now)
    watch.doubts["s-3"] = Doubt("werft", shop.now)
    shop.now += SETTLES
    watch.measure()
    assert watch.result == (True, 700)


def test_rounds_from_the_file_of_old_days_neither_count_nor_cost(
    shop: Rounds, watch: Watch
) -> None:
    """Auch wenn der Nutzer sie erst dazwischen aufs Board holt (ADR 0086)."""
    before = [FiledRound(each, NOON - timedelta(days=20 - each), "Lief gut.") for each in (1, 2, 3)]
    shop.numbers.take_over(OFFICE, [], before)
    assert len(shop.meetings.every(OFFICE)) == 3
    assert shop.meetings.worth(OFFICE) == (None, None)
    change = shop.tally().change
    watch.measure()
    shop.meetings.record(OFFICE, 3, 5)
    assert (shop.tally().change, watch.asked) == (change, []), "niemand schreibt etwas dazu"

    own = [shop.meet().number for _ in range(3)]
    shop.meetings.keep_pace(OFFICE, own[-1], USER)
    more = FiledRound(4, NOON - timedelta(days=10), "Lief auch gut.")
    shop.numbers.take_over(OFFICE, [], [*before, more])
    assert len(shop.meetings.every(OFFICE)) == 7
    assert [each.number for each in shop.found.rounds] == own
    assert shop.found.is_declined


def test_it_waits_until_somebody_knows_who_led_it(shop: Rounds, watch: Watch) -> None:
    """Nach dem Start steht das Board manchmal schon da und die Personen noch nicht."""
    shop.meet()
    shop.now += SETTLES
    owners, watch.owners = watch.owners, {}
    watch.measure()
    assert watch.result == (False, None), "nicht messbar stünde für immer da"
    watch.owners = owners
    watch.measure()
    assert watch.result == (True, 700)


def test_it_waits_for_the_log_of_who_led_it_and_for_no_other(shop: Rounds, watch: Watch) -> None:
    shop.meet()
    shop.now += SETTLES
    watch.unread = {"s-1", "s-2"}
    watch.measure()
    assert watch.result == (False, None), "die Summe wäre zu klein, und sie gälte für immer"
    watch.unread = {"s-2"}
    watch.measure()
    assert watch.result == (True, 700)


def test_it_does_not_wait_for_what_the_ledger_has_forgotten(shop: Rounds, watch: Watch) -> None:
    held = shop.meet()
    watch.owners, watch.unread = {}, {"s-1"}
    watch.reach = held.begun + timedelta(seconds=1)
    watch.measure()
    assert watch.result == (True, None)


def test_without_a_board_there_is_nothing_to_measure(watch: Watch) -> None:
    watch.measure()
    assert watch.asked == []


def test_if_the_board_cannot_be_written_it_tries_again(
    shop: Rounds, watch: Watch, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop.meet()
    shop.now += SETTLES
    with monkeypatch.context() as patch:

        def broken(*_: object) -> None:
            raise BoardError(sentence("cards.file_unusable", file=NAME))

        patch.setattr(Meetings, "record", broken)
        watch.measure()
    assert watch.result == (False, None)
    watch.measure()
    assert watch.result == (True, 700)


# Seltener tagen


@pytest.mark.parametrize(
    ("rhythm", "days", "proposed"),
    [
        (Rhythm.EVENING, 1, Rhythm.WEEK),
        (Rhythm.TASKS, 3, Rhythm.WEEK),
        (Rhythm.TASKS, 7, Rhythm.BUTTON),
        (Rhythm.WEEK, 2, Rhythm.BUTTON),
        (Rhythm.BUTTON, 1, None),
    ],
)
def test_the_next_rarer_rhythm(rhythm: Rhythm, days: float, proposed: Rhythm | None) -> None:
    """Wer ohnehin nur jede Woche tagt, tagte mit „einmal die Woche“ nicht seltener."""
    assert rarer(rhythm, timedelta(days=days)) is proposed


def test_how_far_apart_they_were(shop: Rounds) -> None:
    for days in (1, 4, 6):
        shop.meet(days=days)
    assert timedelta(days=5) <= shop.found.apart < timedelta(days=5, hours=1)


def test_a_no_holds_for_these_three_only(shop: Rounds) -> None:
    for _ in range(3):
        shop.meet()
    shop.meetings.keep_pace(OFFICE, 2, USER)
    assert not shop.found.is_declined, "nach dem zweiten schlug niemand etwas vor"
    shop.meetings.keep_pace(OFFICE, 3, USER)
    change = shop.tally().change
    shop.meetings.keep_pace(OFFICE, 3, USER)
    assert shop.tally().change == change, "ein zweites Mal ändert nichts"
    for _ in range(2):
        shop.meet()
        assert shop.found.is_declined
    shop.meet()
    assert not shop.found.is_declined
    # Ein Klick aus einem Fenster, das die drei neuen noch nicht kennt.
    shop.meetings.keep_pace(OFFICE, 3, USER)
    assert not shop.found.is_declined


def test_a_no_before_there_are_three_changes_nothing(shop: Rounds) -> None:
    held = shop.meet()
    shop.meetings.keep_pace(OFFICE, 1, USER)
    assert shop.meetings.every(OFFICE) == [held]


def test_no_and_the_cost_at_the_same_moment_both_stay(shop: Rounds) -> None:
    for _ in range(3):
        shop.meet()
    both = threading.Barrier(2)

    def together(step: object) -> None:
        both.wait()
        assert callable(step)
        step()

    steps = (
        lambda: shop.meetings.keep_pace(OFFICE, 3, USER),
        lambda: shop.meetings.record(OFFICE, 3, 40),
    )
    threads = [threading.Thread(target=together, args=(each,)) for each in steps]
    for each in threads:
        each.start()
    for each in threads:
        each.join(10)
    last = shop.meetings.every(OFFICE)[-1]
    assert (last.declined, last.measured, last.spent) == (True, True, 40)


# Auf der Platte


def test_a_backup_brings_all_of_it_back(tmp_path: Path) -> None:
    office = Keeping(tmp_path)
    shop = Rounds(office.home)
    for _ in range(3):
        shop.meet()
    shop.cost(100, None, 250)
    shop.meetings.keep_pace(OFFICE, 3, USER)
    kept = shop.meetings.every(OFFICE)
    office.attend()
    [name] = office.names()
    with closing(connect(office.home / NAME)) as file, file:
        file.execute("DELETE FROM meeting")
    assert shop.worth is None
    office.restore(name)
    assert shop.meetings.every(OFFICE) == kept


def test_meetings_from_before_are_kept_and_nobody_claims_they_were_free(tmp_path: Path) -> None:
    shop = Rounds(tmp_path)
    for _ in range(3):
        shop.meet()
    with closing(connect(tmp_path / NAME)) as file:
        file.executescript(
            "ALTER TABLE card DROP COLUMN evidence;"
            "ALTER TABLE meeting DROP COLUMN rhythm; ALTER TABLE meeting DROP COLUMN measured;"
            "ALTER TABLE meeting DROP COLUMN spent; ALTER TABLE meeting DROP COLUMN declined;"
            f"PRAGMA user_version = {len(STEPS) - 2};"
        )
    for _ in range(2):  # Auch beim zweiten Öffnen.
        meetings = Board(BoardFile(tmp_path), lambda: shop.now).meetings
        found = meetings.worth(OFFICE)[1]
        assert found
        assert [(each.rhythm, each.measured, each.spent) for each in found.rounds] == [
            ("", False, None)
        ] * 3


# Über HTTP


@pytest.fixture
def world() -> FakeWorld:
    return FakeWorld()


@pytest.fixture
def site(shop: Rounds, world: FakeWorld) -> Generator[Site]:
    sources = replace(
        world.sources(),
        boards=OfficeBoards(Counting(shop.store), lambda: NOON),
        board=Board(shop.store, lambda: shop.now),
    )
    with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
        yield Site(client)


def test_before_the_first_one_there_is_nothing(site: Site) -> None:
    assert site.get("meeting") == {"letztes": None, "bilanz": None}


def test_it_looks_like_the_example_in_the_spec(shop: Rounds, site: Site) -> None:
    for values in (FAILED, OPEN, None):
        shop.meet(values)
    shop.cost(400, None, 300)
    found = site.get("meeting")
    assert found == {
        "letztes": {"nummer": 3, "gemessen": True, "verbrauch": 300},
        "bilanz": {
            "meetings": [1, 2, 3],
            "gemessen": True,
            "verbrauch": 700,
            "nicht_messbar": 1,
            "geholfen": 0,
            "nicht_geholfen": 1,
            "offen": 1,
            "seltener": "woche",
        },
    }
    assert list(differences(example(ROUTE), found)) == []


@pytest.mark.parametrize(
    ("changes", "rhythm"),
    [
        ((HELPED, FAILED, None), Rhythm.EVENING),
        ((OPEN, OPEN, OPEN), Rhythm.EVENING),
        ((FAILED, None, None), ""),
        ((FAILED, None, None), Rhythm.TASKS),
    ],
)
def test_there_is_no_suggestion(
    shop: Rounds, site: Site, changes: tuple[tuple[float, ...] | None, ...], rhythm: str
) -> None:
    """Es half etwas, alles ist noch offen, oder sie waren in einem anderen Rhythmus als heute."""
    shop.rhythm = rhythm
    for each in changes:
        shop.meet(each)
    assert site.get("meeting")["bilanz"]["seltener"] is None


def test_a_no_is_kept_and_it_asks_again_after_three_more(shop: Rounds, site: Site) -> None:
    for _ in range(3):
        shop.meet()
    for _ in range(2):  # Ein Doppelklick
        answer = site.post("meeting/seltener/ablehnen", {"nach": 3})
        assert (answer.status_code, answer.json()["bilanz"]["seltener"]) == (200, None)
    seen: list[str | None] = []
    for _ in range(3):
        shop.meet()
        seen.append(site.get("meeting")["bilanz"]["seltener"])
    assert seen == [None, None, "woche"]
    assert site.post("meeting/seltener/ablehnen", {}).status_code == 422


def test_only_the_user_changes_the_rhythm_and_then_it_asks_no_more() -> None:
    """In der Vorführung, vom Vorschlag bis zur Einstellung des Büros."""
    sources, at = demo(clock=lambda: 62.0, standing_at=62, after_meetings=True)
    with running(Building(sources, at, Pace(publish=0.01))) as (client, _, _):
        site = Site(client, "mondhafen")

        def rhythm() -> str:
            [found] = [
                each["einstellungen"]
                for each in client.get("/api/einstellungen").json()["bueros"]
                if each["id"] == "mondhafen"
            ]
            return next(each["wert"] for each in found if each["schluessel"] == "meeting")

        for _ in range(2):
            assert site.get("meeting")["bilanz"]["seltener"] == "woche"
            assert rhythm() == "feierabend", "angesehen ist nicht umgestellt"
        for _ in range(2):  # Ein Doppelklick
            assert site.post("einstellungen/meeting", {"wert": "woche"}).status_code < 300
            assert rhythm() == "woche"
        deadline = time.monotonic() + 10
        while site.get("meeting")["bilanz"]["seltener"]:
            assert time.monotonic() < deadline
        found = site.get("meeting")
        assert found["letztes"]["verbrauch"], "am Rest ändert es nichts"
