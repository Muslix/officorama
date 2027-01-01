from collections.abc import Mapping

from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.domain.places import Guest, SeatPlan, arranged
from officorama.buero.domain.readings import Desk
from officorama.buero.domain.seating import seat
from tests.unit.offices import HOMES

FREE_DESKS = (Desk.FREE_1, Desk.FREE_2, Desk.FREE_3)
GAME = SeatPlan(HOMES)


def seated(guest: Guest, desk: Desk) -> Guest:
    return Guest(guest.id, guest.role, desk, guest.role)


def test_a_role_has_its_own_desk_and_everybody_else_a_free_one() -> None:
    guests = [Guest("a", "Grafik"), Guest("b", None), Guest("c", "Prüfer")]
    assert seat(guests, [], GAME) == {"a": Desk.ART, "b": Desk.FREE_1, "c": Desk.FREE_2}


def test_the_second_with_the_same_role_gets_a_free_desk() -> None:
    first, second = Guest("a", "Spiel"), Guest("b", "Spiel")
    assert seat([first, second], [], GAME) == {"a": Desk.GAME, "b": Desk.FREE_1}
    # Geht der erste, bleibt der zweite trotzdem sitzen.
    assert seat([seated(second, Desk.FREE_1)], [seated(first, Desk.GAME)], GAME) == {
        "a": Desk.GAME,
        "b": Desk.FREE_1,
    }


def test_when_every_free_desk_is_taken_nobody_gets_one_until_somebody_leaves() -> None:
    sitting = [Guest(str(desk), None, desk) for desk in FREE_DESKS]
    late = Guest("d", None)
    assert "d" not in seat([*sitting, late], [], GAME)
    assert seat([*sitting[1:], late], [], GAME)["d"] is Desk.FREE_1


def test_a_small_team_leaves_more_room_but_never_the_desk_of_the_lead() -> None:
    guests = [Guest(str(number), None) for number in range(12)]
    desks = seat(guests, [], SeatPlan())
    assert list(desks.values()) == [
        *FREE_DESKS, Desk.TESTER, Desk.PERFORMANCE, Desk.INDUSTRY, Desk.ART, Desk.GAME,
    ]  # fmt: skip
    assert seat([Guest("chef", "Leitung")], [], SeatPlan()) == {"chef": Desk.LEAD}


def test_a_new_role_means_a_new_desk() -> None:
    moving = Guest("a", "Spiel", Desk.FREE_2, None)
    assert seat([moving], [], GAME) == {"a": Desk.GAME}
    taken = Guest("b", "Spiel", Desk.GAME, "Spiel")
    assert seat([moving, taken], [], GAME) == {"a": Desk.FREE_2, "b": Desk.GAME}
    demoted = Guest("a", None, Desk.ART, "Grafik")
    assert seat([demoted], [], GAME) == {"a": Desk.FREE_1}


def test_whoever_works_stays_even_if_the_desk_now_belongs_to_a_role() -> None:
    plan = SeatPlan({"Ton": Desk.FREE_1})
    working = Guest("a", None, Desk.FREE_1, None)
    assert seat([working, Guest("b", "Ton")], [], plan) == {"a": Desk.FREE_1, "b": Desk.FREE_2}


def test_whoever_is_away_keeps_the_desk_until_somebody_needs_it() -> None:
    game = Guest("alt", "Spiel", Desk.GAME, "Spiel")
    assert seat([Guest("neu", "Spiel")], [game], GAME) == {"neu": Desk.GAME}
    away = [Guest(name, None, desk) for name, desk in zip("abc", FREE_DESKS, strict=True)]
    assert seat([Guest("neu", None)], away, GAME) == {
        "neu": Desk.FREE_1,  # Wer am längsten weg ist, verliert seinen Tisch zuerst.
        "b": Desk.FREE_2,
        "c": Desk.FREE_3,
    }
    assert seat([Guest("neu", None)], away[:1], GAME)["neu"] is Desk.FREE_2


_ROLES = st.sampled_from([None, "Prüfer", "Ton", "Programmierung", *HOMES])
_GUESTS = st.builds(
    Guest,
    id=st.uuids().map(str),
    role=_ROLES,
    desk=st.sampled_from([None, *Desk]),
    seated_as=_ROLES,
)


@given(st.lists(_GUESTS, max_size=12), st.lists(_GUESTS, max_size=6), st.sets(_ROLES))
def test_no_desk_is_given_twice_and_nobody_moves_without_a_reason(
    present: list[Guest], away: list[Guest], team: set[str | None]
) -> None:
    nothing: Mapping[str, Desk] = {}
    plan = arranged(sorted(filter(None, team)), nothing)
    desks = seat(present, away, plan)
    assert len(set(desks.values())) == len(desks)
    after = [Guest(g.id, g.role, desks.get(g.id), g.role) for g in present]
    gone = [Guest(g.id, g.role, desks.get(g.id), g.role) for g in away]
    assert seat(after, gone, plan) == desks
    for guest in present:
        assert desks.get(guest.id) in {guest.desk, None, plan.of(guest.role), *plan.open}
