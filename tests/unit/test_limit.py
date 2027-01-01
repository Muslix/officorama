"""Das Limit: was die Statuszeile hinterlässt, und ob es bei diesem Tempo reicht."""

import json
import os
from collections.abc import Sequence
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.adapters.account_limits import AccountLimits
from officorama.buero.domain.readings import Limit, Limits
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.ports.sources import Reading, SourceError
from officorama.verbrauch.adapters.ledger_file import NAME, LedgerFile
from officorama.verbrauch.adapters.usage_file import UsageFile
from officorama.verbrauch.application.limit_watch import LimitWatch, Look
from officorama.verbrauch.domain.limit import Pace, Point, Window, pace
from tests.unit.language import said

NOW = datetime.fromisoformat("2026-12-28T14:00:00+01:00")
HOUR = timedelta(hours=1)
RESET = NOW + 60 * HOUR


def points(*stands: tuple[float, float], resets_at: datetime = RESET) -> list[Point]:
    """Stände als (Stunden vor jetzt, Prozent)."""
    return [Point(NOW - hours * HOUR, percent, resets_at) for hours, percent in stands]


def week(stands: Sequence[Point]) -> Pace | None:
    return pace(Window.WEEK, stands, NOW)


def test_the_pace_of_the_last_day_says_when_it_is_used_up() -> None:
    # 24 Punkte in 24 Stunden, 40 fehlen noch.
    found = week(points((30, 30), (24, 36), (10, 55), (0, 60)))
    assert found == Pace(1, NOW + 40 * HOUR)


def test_when_it_resets_earlier_it_is_enough() -> None:
    assert week(points((24, 10), (12, 11), (0, 22))) == Pace(0.5, None)


def test_a_pause_until_now_counts() -> None:
    """Seit der letzten Antwort ist eine halbe Stunde vergangen, ohne dass etwas dazukam."""
    found = week(points((4.5, 10), (2, 20), (0.5, 28)))
    assert found
    assert found.per_hour == pytest.approx(4)
    assert found.used_up_at == NOW + 18 * HOUR


def test_after_a_quiet_weekend_the_stand_from_friday_counts() -> None:
    found = week(points((70, 20), (1, 27), (0, 27)))
    assert found
    assert (found.per_hour, found.used_up_at) == (pytest.approx(0.1), None)


def test_without_consumption_it_is_enough() -> None:
    assert week(points((24, 40), (12, 40), (0, 40))) == Pace(0, None)


def test_used_up_is_used_up() -> None:
    assert week(points((0, 100))) == Pace(0, NOW)


@pytest.mark.parametrize(
    "stands",
    [
        [],
        points((0, 3)),
        points((24, 10), (0, 20)),  # zu wenige
        points((1, 10), (0.5, 12), (0, 15)),  # zu kurz
        points((24, 10), (12, 20), (1.1, 30)),  # zu alt
        # Eben zurückgesetzt: Was davor war, sagt nichts über die neue Woche.
        [*points((24, 80), (2, 95), resets_at=NOW - HOUR), *points((0.5, 0), (0, 1))],
        points((24, 80), (2, 95), (0.5, 0), (0, 1)),
        points((24, 80), (2, 95), (0, 96), resets_at=NOW),
    ],
)
def test_sometimes_nothing_can_be_said(stands: list[Point]) -> None:
    assert week(stands) is None


def test_an_old_value_in_between_is_no_reset() -> None:
    found = week(points((24, 36), (10, 55), (9, 52), (0, 60)))
    assert found == Pace(1, NOW + 40 * HOUR)


def test_five_hours_need_less_time() -> None:
    stands = points((0.5, 10), (0.25, 12), (0, 20), resets_at=NOW + 4 * HOUR)
    assert week(stands) is None
    assert pace(Window.FIVE_HOURS, stands, NOW) == Pace(20, None)


@given(
    st.lists(
        st.tuples(st.floats(0, 200), st.floats(0, 120), st.integers(0, 3)), min_size=1, max_size=20
    )
)
def test_a_prediction_is_always_between_now_and_the_reset(
    stands: list[tuple[float, float, int]],
) -> None:
    rows = [Point(NOW - h * HOUR, percent, NOW + r * 60 * HOUR) for h, percent, r in stands]
    found = week(rows)
    if found and found.per_hour:
        latest = max(rows, key=lambda point: point.at)
        assert found.per_hour > 0
        assert found.used_up_at is None or NOW <= found.used_up_at < latest.resets_at


class World:
    def __init__(self, home: Path) -> None:
        self.own, self.deck = home / "eigenes", home / "deck"
        self.deck.mkdir()
        self.now = NOW
        self.restart()

    def restart(self) -> None:
        usage = UsageFile(self.deck, lambda path: path.open("rb"))
        self.source = AccountLimits(LimitWatch(usage, LedgerFile(self.own), lambda: self.now))

    def writes(self, percent: float, five: float | None = None, **more: object) -> None:
        """Die Statuszeile schreibt nach einer Antwort."""
        row: dict[str, object] = {
            "ts": self.now.timestamp() * 1000,
            "seven_day": {"used_percentage": percent, "resets_at": RESET.timestamp()},
        }
        if five is not None:
            reset = (NOW + 3 * HOUR).timestamp()
            row["five_hour"] = {"used_percentage": five, "resets_at": reset}
        (self.deck / "usage.json").write_text(json.dumps(row | more), encoding="utf-8")

    def look(self) -> Limits:
        limits = self.source.read().value
        assert limits
        return limits


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_the_prediction_survives_a_restart(world: World) -> None:
    for hour in range(5):
        world.now = NOW - (4 - hour) * HOUR
        world.writes(50 + hour, five=10 if hour == 4 else None)
        world.look()
        world.look()
    world.restart()
    limits = world.look()
    assert limits.week == Limit(54, RESET, per_hour=1, used_up_at=NOW + 46 * HOUR)
    assert limits.five_hours == Limit(10, NOW + 3 * HOUR)
    assert limits.measured == NOW


def test_the_warnings_know_the_last_stand_until_there_is_a_new_one(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sie sehen aus einem anderen Thread nach, auch während gerade gelesen wird."""
    assert world.source.latest() is None
    world.writes(50)
    limits = world.look()
    seen: list[Limits | None] = []
    look = LimitWatch.look

    def watched(watch: LimitWatch) -> Look:
        seen.append(world.source.latest())
        return look(watch)

    monkeypatch.setattr(LimitWatch, "look", watched)
    world.look()
    assert seen == [limits]
    (world.deck / "usage.json").write_text("kaputt", encoding="utf-8")
    with pytest.raises(SourceError):
        world.source.read()
    assert world.source.latest() is None


def test_the_same_stand_is_kept_only_now_and_then(world: World) -> None:
    for minute in range(25):
        world.now = NOW + timedelta(minutes=minute)
        world.writes(50)
        world.look()
    stands = LedgerFile(world.own).points(Window.WEEK)
    assert [(point.at - NOW).seconds // 60 for point in stands] == [0, 10, 20]
    world.now = NOW + timedelta(days=9)
    world.writes(3)
    world.look()
    assert len(LedgerFile(world.own).points(Window.WEEK)) == 1


def test_after_the_reset_the_stand_is_unknown(world: World) -> None:
    world.writes(90, five=80)
    limits = world.look()
    state = assemble(NOW + 4 * HOUR, Readings(limits=limits), ())
    assert state.limits
    assert (state.limits.week, state.limits.five_hours) == (limits.week, None)
    world.now = RESET
    assert (world.look().week, world.look().five_hours) == (None, None)


@pytest.mark.parametrize(
    ("content", "hint"),
    [
        ("{", "ist nicht verständlich"),
        ('{"seven_day": null}', "ist nicht verständlich"),
        ('{"ts": 1, "seven_day": {"used_percentage": "viel"}}', "ist nicht verständlich"),
        ('{"ts": 1e300}', "ist nicht verständlich"),
    ],
)
def test_without_a_stand_it_says_what_is_missing(world: World, content: str, hint: str) -> None:
    (world.deck / "usage.json").write_text(content, encoding="utf-8")
    with pytest.raises(SourceError, match=rf"^usage\.json der Statuszeile {hint}$"):
        world.source.read()


def test_a_pc_where_nobody_writes_the_limit_down_has_no_outage(world: World) -> None:
    """Keine eigene Statuszeile oder ein API-Schlüssel statt eines Abos."""
    assert world.source.read() == Reading(None)
    assert world.source.latest() is None


def test_a_stand_that_disappears_is_an_outage(world: World) -> None:
    world.writes(50)
    world.look()
    (world.deck / "usage.json").unlink()
    with pytest.raises(SourceError, match=r"^usage\.json der Statuszeile fehlt$"):
        world.source.read()


def test_a_stand_that_cannot_be_opened(world: World) -> None:
    (world.deck / "usage.json").mkdir()
    with pytest.raises(SourceError, match="ist nicht lesbar"):
        world.source.read()


def test_without_the_ledger_the_stand_is_still_shown(world: World) -> None:
    world.writes(50)
    world.own.write_text("Hier sollte ein Ordner sein.")
    reading = world.source.read()
    assert reading.value
    assert reading.value.week == Limit(50, RESET)
    assert said(reading.hint) == f"Vorhersage ungenau, {NAME} lässt sich nicht schreiben"
    os.unlink(world.own)
    world.now += timedelta(seconds=10)
    world.writes(51)
    assert world.source.read().hint is None
