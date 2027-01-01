"""Plätze für schwere Programme: wer einen bekommt, wer wartet und wann einer wieder frei ist."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.plaetze.adapters.line_file import NAME, LineFile
from officorama.plaetze.application.granting import Granting
from officorama.plaetze.domain.limits import (
    MOST,
    UnfitLimitError,
    called,
    limits_of,
    most_of,
    written,
)
from officorama.plaetze.domain.line import (
    LAPSES,
    Line,
    Request,
    Run,
    Scene,
    Someone,
    Stand,
    Waiting,
    lines,
    settle,
)
from officorama.plaetze.ports.line_store import LineError
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.slots import Pc, asked


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path, blender=2)


# Die Grenzen


def test_the_user_writes_a_limit_as_he_likes() -> None:
    limits = limits_of(["blender.exe = 2", " Godot_v4.6-stable_win64.exe:3 ", "Substance 3D: 1"])
    assert limits == {"Blender": 2, "Godot": 3, "Substance 3D": 1}
    assert written(limits) == ("Blender: 2", "Godot: 3", "Substance 3D: 1")
    assert (called(" BLENDER "), most_of(limits, "godot"), most_of(limits, "Krita")) == (
        "Blender", 3, None,
    )  # fmt: skip


@pytest.mark.parametrize(
    ("rows", "words"),
    [
        (["Blender"], "„Blender“ ist keine Grenze."),
        (["Blender: viele"], "ist keine Grenze."),
        (["bash: 2"], "startet nur andere Programme"),
        (["Blender: 0"], f"Für Blender gehen 1 bis {MOST} Plätze."),
        ([f"Blender: {MOST + 1}"], "Für Blender gehen"),
        (["Blender: 2", "blender.exe: 3"], "Blender steht zweimal da."),
    ],
)
def test_a_limit_nobody_can_understand_is_refused(rows: list[str], words: str) -> None:
    with pytest.raises(UnfitLimitError) as refused:
        limits_of(rows)
    assert words in german(refused.value.why)


# Gezählt wird, was läuft


def test_a_slot_is_free_again_when_its_program_ends_or_crashes(pc: Pc) -> None:
    """Das Büro sieht nur, dass es nicht mehr läuft: Wie es endete, ist gleich."""
    assert pc.asks("spiel").startswith("Frei:")
    run = pc.starts("spiel")
    pc.passes(600)
    assert pc.taken() == 1
    pc.ends(run)
    pc.passes()
    assert (pc.taken(), pc.requests()) == (0, {})


def test_what_runs_without_a_slot_counts_too(pc: Pc) -> None:
    alone = [pc.starts("grafik"), pc.starts("")]
    assert pc.asks("spiel").startswith("Alle Plätze")
    assert (pc.taken(), pc.waiting()) == (2, ["spiel"])
    pc.starts("leitung")
    pc.passes()
    assert pc.taken() == 3  # Mehr als erlaubt, und trotzdem beendet es niemand.
    pc.runs.clear()
    del alone
    pc.passes()
    assert [name for name, _ in pc.woken] == ["spiel"]


def test_a_slot_nobody_uses_lapses_after_two_minutes(pc: Pc) -> None:
    pc.limits = {"Blender": 1}
    pc.asks("spiel")
    pc.asks("grafik")
    pc.passes(LAPSES.total_seconds() - 30)
    assert (pc.taken(), pc.waiting()) == (1, ["grafik"])
    pc.passes(40)
    assert (pc.taken(), pc.waiting(), list(pc.requests())) == (1, [], ["grafik"])


def test_when_the_session_goes_its_slot_and_its_turn_are_free(pc: Pc) -> None:
    pc.limits = {"Blender": 1}
    for name in ("spiel", "grafik", "tester"):
        pc.asks(name)
    del pc.people["spiel"], pc.people["grafik"]
    pc.passes()
    assert [name for name, _ in pc.woken] == ["tester"]
    assert list(pc.requests()) == ["tester"]


def test_a_program_that_outlives_its_session_still_counts(pc: Pc) -> None:
    pc.asks("spiel")
    pc.starts("spiel")
    pc.passes()
    del pc.people["spiel"]
    pc.passes()
    assert pc.taken() == 1


def test_somebody_elses_program_does_not_use_up_my_slot(pc: Pc) -> None:
    pc.asks("spiel")
    pc.starts("grafik")
    pc.passes()
    assert pc.taken() == 2


# Ein Paar


def test_a_pair_gets_both_or_none_and_nobody_new_begins_before(pc: Pc) -> None:
    first = pc.starts("grafik")
    assert "keine 2 Plätze zugleich frei" in pc.asks("tester", many=2)
    assert "Nummer 2" in pc.asks("spiel")  # Einer ist frei, aber das Paar ist vor ihr.
    assert pc.taken() == 1
    pc.ends(first)
    pc.passes()
    assert [name for name, _ in pc.woken] == ["tester"]
    assert (pc.taken(), pc.waiting()) == (2, ["spiel"])
    pair = [pc.starts("tester"), pc.starts("tester")]
    pc.passes()
    pc.ends(pair[0])
    pc.passes()
    assert (pc.taken(), pc.waiting()) == (2, ["spiel"])  # Erst zusammen sind sie wieder frei.
    pc.ends(pair[1])
    pc.passes()
    assert [name for name, _ in pc.woken] == ["tester", "spiel"]


def test_two_pairs_at_once_do_not_hold_each_other_up(pc: Pc) -> None:
    assert pc.asks("tester", many=2).startswith("Frei:")
    assert "Nummer 1" in pc.asks("spiel", many=2)
    pc.desk("tester").give_back("blender")
    pc.passes()
    assert [name for name, _ in pc.woken] == ["spiel"]
    assert pc.taken() == 2


def test_a_waiting_pair_that_gives_up_lets_the_others_in(pc: Pc) -> None:
    pc.starts("grafik")
    pc.asks("tester", many=2)
    pc.asks("spiel")
    assert pc.desk("tester").give_back("blender") == (
        "Der Platz für Blender ist zurückgegeben."
    )
    pc.passes()
    assert [name for name, _ in pc.woken] == ["spiel"]


# Der Reihe nach


def test_an_urgent_card_goes_first_but_nobody_starves() -> None:
    urgent = Someone(ahead=timedelta(minutes=30))
    scene = Scene(
        (Run("Blender", NOON),), {"Blender": 1}, {"spiel": Someone(), "grafik": urgent}
    )
    patient = asked(0, "spiel")

    def first(after: timedelta) -> str:
        late = replace(asked(1, "grafik"), asked=NOON + after)
        [line] = lines(settle((patient, late), scene, NOON + after), scene)
        return line.waiting[0].person

    assert first(timedelta(minutes=29)) == "grafik"
    assert first(timedelta(minutes=31)) == "spiel"


def test_whoever_is_on_hold_keeps_her_place_but_holds_nobody_up(pc: Pc) -> None:
    pc.limits = {"Blender": 1}
    run = pc.starts("")
    pc.asks("spiel")
    pc.asks("grafik")
    pc.people["spiel"] = Someone(on_hold=True)
    pc.ends(run)
    pc.passes()
    assert ([name for name, _ in pc.woken], pc.waiting()) == (["grafik"], ["spiel"])


def test_while_everyone_is_on_hold_no_slot_is_given_out(pc: Pc) -> None:
    pc.hold = True
    assert "Nummer 1" in pc.asks("spiel")
    assert pc.taken() == 0
    pc.hold = False
    pc.passes()
    assert [name for name, _ in pc.woken] == ["spiel"]


def test_without_a_limit_everyone_may_start(pc: Pc) -> None:
    assert pc.asks("spiel", "krita") == "Frei: Für krita ist keine Grenze eingestellt."
    assert pc.requests() == {}
    pc.passes()
    assert pc.office.lines() == (Line("Blender", 2),)


def test_changing_the_limit_changes_the_line(pc: Pc) -> None:
    pc.limits = {"Blender": 1}
    pc.starts("")
    pc.asks("spiel")
    pc.asks("grafik", many=1)
    pc.limits = {"Blender": 2}
    pc.passes()
    assert [name for name, _ in pc.woken] == ["spiel"]
    pc.limits = {}
    pc.passes()
    assert pc.woken[-1] == ("grafik", "Frei: Für Blender ist keine Grenze eingestellt.")
    pc.passes()
    assert "grafik" not in pc.requests()


def test_a_pair_for_which_the_user_leaves_no_room_hears_so(pc: Pc) -> None:
    pc.starts("")
    pc.asks("tester", many=2)
    pc.limits = {"Blender": 1}
    pc.passes()
    [(name, words)] = pc.woken
    assert name == "tester"
    assert "1 Platz" in words
    pc.passes()
    assert pc.requests() == {}


PEOPLE = ("a", "b", "c", "d")
_ASKING = st.tuples(
    st.sampled_from(PEOPLE),
    st.integers(1, 2),
    st.integers(0, 300),
    st.integers(1, 40),
)


@given(st.lists(_ASKING, min_size=1, max_size=12), st.integers(2, 3))
def test_never_too_many_at_once_and_everybody_gets_a_turn(
    wishes: list[tuple[str, int, int, int]], most: int
) -> None:
    """Mit Befehlen gespielt: Jeder läuft so lange, wie er will, und gibt dann zurück."""
    ahead = dict(zip(PEOPLE, (30, 10, 0, -10), strict=True))
    people = {name: Someone(ahead=timedelta(minutes=each)) for name, each in ahead.items()}
    scene = Scene((), {"Blender": most}, people)
    requests: tuple[Request, ...] = ()
    served: set[str] = set()
    for second in range(0, 1000, 5):
        now = NOON + timedelta(seconds=second)
        requests = tuple(replace(each, alive=now) for each in requests if not _done(each, now))
        requests += tuple(
            Request(f"{number}-{lasts}", "Blender", many, now, person=who, alive=now)
            for number, (who, many, begins, lasts) in enumerate(wishes)
            if begins // 5 * 5 == second
        )
        requests = settle(requests, scene, now)
        granted = [each for each in requests if each.granted]
        served |= {each.id for each in granted}
        assert sum(each.count for each in granted) <= most
        ranks = sorted(each.rank for each in requests if each.stand is Stand.WAITING)
        assert ranks == list(range(1, len(ranks) + 1))
    assert len(served) == len(wishes)


def _done(request: Request, now: datetime) -> bool:
    lasts = int(request.id.partition("-")[2])
    return bool(request.granted) and now - (request.granted or now) >= timedelta(seconds=lasts)


@given(st.permutations([asked(number, who) for number, who in enumerate("abcd")]))
def test_the_order_in_the_file_does_not_matter(requests: Sequence[Request]) -> None:
    scene = Scene((), {"Blender": 2}, dict.fromkeys("abcd", Someone()))
    [line] = lines(settle(requests, scene, NOON), scene)
    assert line == Line("Blender", 2, 2, (Waiting("Blender", "c", 1), Waiting("Blender", "d", 2)))


# Die Datei


def test_after_a_restart_everyone_still_has_what_she_had(pc: Pc, tmp_path: Path) -> None:
    pc.limits = {"Blender": 1}
    pc.asks("spiel")
    pc.starts("spiel")
    pc.asks("grafik")
    pc.passes()
    before = pc.requests()
    pc.office = Granting(LineFile(tmp_path))
    pc.passes()
    assert (pc.requests(), pc.taken(), pc.waiting()) == (before, 1, ["grafik"])


def test_two_offices_at_once_give_a_slot_only_to_one(pc: Pc, tmp_path: Path) -> None:
    """Zwei Büros laufen nur einen Augenblick nebeneinander, etwa bei einem Update."""
    pc.limits = {"Blender": 1}
    other = Granting(LineFile(tmp_path))
    with pc.store.changing() as sheet:
        sheet.put(asked(1, "spiel"))
        sheet.put(asked(2, "grafik"))
    pc.office.tend(pc.scene, pc.now)
    other.tend(pc.scene, pc.now)
    pc.office.tend(pc.scene, pc.now)
    stands = {name: each.stand for name, each in pc.requests().items()}
    assert stands == {"spiel": Stand.GRANTED, "grafik": Stand.WAITING}


def test_a_damaged_file_costs_the_line_but_nothing_else(pc: Pc, tmp_path: Path) -> None:
    pc.asks("spiel")
    (tmp_path / NAME).write_bytes(b"kaputt" * 1000)
    with pytest.raises(LineError):
        pc.looks()
    pc.passes()
    assert pc.taken() == 0


def test_while_nobody_asks_the_file_is_left_alone(pc: Pc, tmp_path: Path) -> None:
    pc.passes()
    assert not (tmp_path / NAME).exists()
    pc.asks("spiel", "krita")
    pc.passes()
    pc.passes()
    before = (tmp_path / NAME).stat().st_mtime_ns
    for _ in range(20):
        pc.passes()
    assert (tmp_path / NAME).stat().st_mtime_ns == before


def test_whoever_left_meanwhile_needs_no_telling(pc: Pc) -> None:
    pc.office.told(asked(1, "spiel"))
    assert pc.requests() == {}
