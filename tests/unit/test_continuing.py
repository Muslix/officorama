"""Nach dem Start macht jeder von selbst dort weiter, wo seine Rolle aufhörte (ADR 0070)."""

from dataclasses import replace
from datetime import datetime
from pathlib import Path

import pytest

from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column
from officorama.board.domain.handing_over import NO_CARD
from officorama.board.domain.refusals import BoardError
from officorama.buero.application.continuing import Continuing
from officorama.buero.application.mustering import Mustering
from officorama.buero.application.starting import ON_THE_WAY, Starting
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.readings import Condition
from officorama.buero.domain.roles import GUESTS
from officorama.buero.domain.squads import Squad, SquadMember
from officorama.buero.domain.starting import RoleStartingError, first_task
from officorama.shared.language import Language, sentence
from officorama.steuerung.domain.background import Terminal, Trouble
from tests.unit.boards import ART, GAME, LEAD, SECOND_GAME, Desk
from tests.unit.offices import person
from tests.unit.test_starting import Scene, talk

EXAMINER = Actor("p-pruefer", "Prüfer", "Prüfer")
TESTER = Actor("p-tester", "Tester", "Tester")
SEVEN = ("Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester", "Prüfer")


class Morning(Scene):
    """Ein Büro am Board, in dem niemand mehr da ist."""

    def __init__(self, folder: Path) -> None:
        super().__init__()
        self.office = replace(
            self.office, squads=(Squad("Alle", tuple(SquadMember(role) for role in SEVEN)),)
        )
        self.desk = Desk(folder)
        self.continuing = Continuing(self.desk.board, lambda: self.people)
        self.reopen()

    def reopen(self) -> None:
        """Das Büro startet neu. Was es im Speicher hatte, ist weg."""
        self.starting = Starting(
            self.starts,
            lambda: (self.office,),
            lambda: self.people,
            dict,
            lambda: self.now,
            continuing=self.continuing,
        )
        self.mustering = Mustering(self.starting, lambda: (self.office,), dict, lambda: self.now)

    def hands_over(self, who: Actor, number: int | None = None) -> datetime:
        if not self.desk.board.look("hafen").change:
            self.desk.add("Kai")  # An ein leeres Board übergibt noch niemand.
        self.desk.board.hand_over("hafen", number, "Der Greifer hält. Als Nächstes die Kiste.", who)
        return self.desk.clock.now

    def card_of(self, who: Actor) -> int:
        number = self.desk.add(meant_for=Meant(who.name, who.id))
        self.desk.board.take("hafen", number, who)
        return number

    def musters(self, *members: SquadMember) -> None:
        self.office = replace(self.office, squads=(Squad("Alle", members),))
        self.mustering.begin("hafen", "Alle", [member.role for member in members])
        for member in members:
            self.mustering.step()
            self.people = (*self.people, person(f"neu-{member.role}", role=member.role))
        self.mustering.step()

    @property
    def tasks(self) -> dict[str | None, str | None]:
        roles = [role for _, role in self.starts.places]
        return dict(zip(roles, self.starts.tasks, strict=True))


@pytest.fixture
def morning(tmp_path: Path) -> Morning:
    return Morning(tmp_path)


def test_whoever_handed_over_goes_on_with_their_card(morning: Morning) -> None:
    number = morning.card_of(GAME)
    morning.hands_over(GAME, number)
    morning.starting.start("hafen", "Spiel")
    assert morning.starts.tasks == [first_task("Spiel")]
    assert morning.starts.assignments == [""]
    assert morning.starts.relieved == [(GAME,)]  # Ihre Karten kommen mit.


def test_without_a_handover_nobody_goes_on_by_themselves(morning: Morning) -> None:
    morning.card_of(GAME)  # Sie hatte eine Karte, aber sie hat nichts dazu hinterlassen.
    morning.hands_over(ART)
    assert morning.continuing.left(morning.office, ["Spiel"])["Spiel"].at is None
    morning.starting.start("hafen", "Spiel")
    # Womit sie beginnt, sagt der Nutzer. Ihre Karte hat sie trotzdem.
    assert (morning.starts.tasks, morning.starts.relieved) == ([None], [(GAME,)])


def test_an_own_task_comes_first(morning: Morning) -> None:
    morning.hands_over(GAME)
    morning.starting.start("hafen", "Spiel", assignment="Bau den Kran")
    assert morning.starts.assignments == ["Bau den Kran"]
    assert (morning.starts.tasks, morning.starts.relieved) == ([None], [(GAME,)])


@pytest.mark.parametrize("role", ["Prüfer", GUESTS[0]])
def test_the_examiner_and_guests_wait_for_the_user(morning: Morning, role: str) -> None:
    morning.hands_over(Actor("p-x", "Wer war das", role))
    morning.starting.start("hafen", role)
    assert morning.starts.tasks == [None]


def test_the_user_can_switch_it_off_for_an_office(morning: Morning) -> None:
    morning.hands_over(GAME)
    morning.office = replace(morning.office, carries_on=False)
    morning.starting.start("hafen", "Spiel")
    assert morning.starts.tasks == [None]


def test_an_office_without_a_board_stays_as_it_was(morning: Morning) -> None:
    morning.starting.start("hafen", "Spiel")
    assert morning.starts.tasks == [None]
    assert morning.continuing.left(morning.office, ["Spiel"]) == {}


def test_a_board_that_cannot_be_read_keeps_nobody_from_starting(
    morning: Morning, monkeypatch: pytest.MonkeyPatch
) -> None:
    morning.hands_over(GAME)

    def broken(_: str) -> None:
        raise BoardError(sentence("cards.empty_board"))

    monkeypatch.setattr(morning.desk.board, "look", broken)
    morning.starting.start("hafen", "Spiel")
    assert morning.starts.tasks == [None]


def test_the_task_is_in_the_language_of_the_office(morning: Morning) -> None:
    morning.hands_over(GAME)
    morning.office = replace(morning.office, language=Language.ENGLISH)
    morning.starting.start("hafen", "Spiel")
    assert morning.starts.tasks == [first_task("Spiel", Language.ENGLISH)]


def test_whoever_picks_a_conversation_goes_on_there_themselves(morning: Morning) -> None:
    morning.hands_over(GAME)
    morning.starts.talks = (talk("s-1"),)
    morning.starting.start("hafen", "Spiel", "s-1")
    assert morning.starts.tasks == [None]


def test_beside_someone_who_is_here_a_second_one_waits(morning: Morning) -> None:
    morning.hands_over(GAME, morning.card_of(GAME))
    morning.people = (person(GAME.id, role="Spiel"),)
    morning.starting.start("hafen", "Spiel", anyway=True)
    assert (morning.starts.tasks, morning.starts.relieved) == ([None], [()])


def test_the_newest_handover_counts_and_present_people_keep_their_cards(morning: Morning) -> None:
    held, handed = morning.card_of(GAME), morning.card_of(SECOND_GAME)
    morning.hands_over(GAME, held)
    newest = morning.hands_over(SECOND_GAME, handed)

    def left() -> tuple[datetime | None, tuple[Actor, ...]]:
        found = morning.continuing.left(morning.office, ["Spiel"])["Spiel"]
        return found.at, found.by

    assert left() == (newest, (GAME, SECOND_GAME))
    # Sie ist noch da, nur unter einer anderen Rolle. Ihre Karte bleibt bei ihr.
    morning.people = (person(SECOND_GAME.id, role="Grafik"),)
    assert left()[1] == (GAME,)
    morning.people = (replace(morning.people[0], condition=Condition.AWAY),)
    assert left()[1] == (GAME, SECOND_GAME)


def test_without_a_card_the_handover_of_the_role_counts(morning: Morning) -> None:
    latest = morning.hands_over(GAME)

    def left() -> tuple[datetime | None, tuple[Actor, ...]]:
        found = morning.continuing.left(morning.office, ["Spiel"])["Spiel"]
        return found.at, found.by

    assert left() == (latest, (GAME,))
    # Sie sitzt noch da, nur ohne ihre Rolle.
    morning.people = (person(GAME.id, role=None),)
    assert left() == (latest, ())
    # Ihr Fenster zeigt nur noch einen Fehler. Dann ist sie nicht mehr da.
    lost = Terminal("k-1", visible=True, since=morning.now, trouble=Trouble.FAILED)
    morning.people = (replace(morning.people[0], terminal=lost),)
    assert left() == (latest, (GAME,))


def test_a_card_that_is_done_or_hidden_holds_nobody_up(morning: Morning) -> None:
    done, hidden = morning.card_of(GAME), morning.card_of(SECOND_GAME)
    morning.hands_over(GAME, done)
    morning.desk.board.submit("hafen", done, GAME)
    morning.desk.board.move("hafen", done, Column.DONE, USER)
    morning.hands_over(SECOND_GAME, hidden)
    morning.desk.board.hide_card("hafen", hidden, USER)
    assert morning.continuing.left(morning.office, ["Spiel"]) == {}


def test_a_handover_the_role_has_long_moved_on_from_starts_nobody(morning: Morning) -> None:
    morning.hands_over(GAME)
    done = morning.card_of(SECOND_GAME)
    morning.hands_over(ART, morning.card_of(ART))  # Was eine andere Rolle schreibt, ändert nichts.
    assert morning.continuing.left(morning.office, ["Spiel"])
    morning.hands_over(SECOND_GAME, done)
    morning.desk.board.submit("hafen", done, SECOND_GAME)
    morning.desk.board.move("hafen", done, Column.DONE, USER)
    morning.starting.start("hafen", "Spiel")
    assert (morning.starts.tasks, morning.starts.relieved) == ([None], [()])
    # Übergibt sie danach wieder ohne Karte, gilt das.
    newest = morning.hands_over(SECOND_GAME)
    assert morning.continuing.left(morning.office, ["Spiel"])["Spiel"].at == newest


def test_correcting_a_card_does_not_outdate_the_handover_of_the_role(morning: Morning) -> None:
    """Als sie für die Rolle schrieb, hatte sie die Karte schon: Danach kam keine neue Arbeit."""
    done = morning.card_of(GAME)
    morning.hands_over(GAME, done)
    general = morning.hands_over(GAME, NO_CARD)
    morning.desk.board.submit("hafen", done, GAME)
    morning.hands_over(GAME, done)
    left = morning.continuing.left(morning.office, ["Spiel"])["Spiel"]
    assert (left.at, left.cards) == (general, ())
    # Mit der nächsten Karte beginnt neue Arbeit.
    following = morning.card_of(GAME)
    morning.hands_over(GAME, following)
    morning.desk.board.submit("hafen", following, GAME)
    assert morning.continuing.left(morning.office, ["Spiel"]) == {}


def test_correcting_a_card_does_not_bring_back_an_old_handover(morning: Morning) -> None:
    morning.hands_over(GAME)
    done = morning.card_of(GAME)
    morning.hands_over(GAME, done)
    morning.desk.board.submit("hafen", done, GAME)
    morning.hands_over(GAME, done)
    assert morning.continuing.left(morning.office, ["Spiel"]) == {}


def test_a_card_passed_on_counts_from_then_on(morning: Morning) -> None:
    """Wem der Nutzer sie gab, der nahm sie nie selbst."""
    passed = morning.card_of(ART)
    morning.desk.board.pass_on("hafen", ART.id, GAME)
    general = morning.hands_over(GAME, NO_CARD)
    morning.desk.board.submit("hafen", passed, GAME)
    morning.hands_over(GAME, passed)
    assert morning.continuing.left(morning.office, ["Spiel"])["Spiel"].at == general
    # Kommt danach noch eine, beginnt mit ihr neue Arbeit.
    following = morning.card_of(ART)
    morning.desk.board.pass_on("hafen", ART.id, GAME)
    morning.hands_over(GAME, following)
    morning.desk.board.submit("hafen", following, GAME)
    assert morning.continuing.left(morning.office, ["Spiel"]) == {}


def test_whoever_gets_a_card_back_begins_anew(morning: Morning) -> None:
    passed = morning.card_of(ART)
    morning.desk.board.pass_on("hafen", ART.id, GAME)
    morning.hands_over(GAME, NO_CARD)
    morning.desk.board.give_back("hafen", passed, GAME)
    morning.desk.board.take("hafen", passed, GAME)
    morning.hands_over(GAME, passed)
    morning.desk.board.submit("hafen", passed, GAME)
    assert morning.continuing.left(morning.office, ["Spiel"]) == {}


def test_of_several_with_one_name_the_id_says_who_had_the_card(morning: Morning) -> None:
    """Die Ablösung heißt meist wie die Sitzung davor."""
    second, third = Actor("p-zwei", GAME.name, "Spiel"), Actor("p-drei", GAME.name, "Spiel")
    card = morning.card_of(GAME)
    morning.desk.board.pass_on("hafen", GAME.id, second)
    general = morning.hands_over(second, NO_CARD)
    morning.hands_over(second, card)
    morning.desk.board.pass_on("hafen", second.id, third)
    morning.desk.board.submit("hafen", card, third)
    assert morning.continuing.left(morning.office, ["Spiel"])["Spiel"].at == general


def test_in_a_squad_of_seven_everyone_with_a_handover_goes_on(morning: Morning) -> None:
    for who in (LEAD, GAME, ART, TESTER, EXAMINER):
        morning.hands_over(who)
    own = SquadMember("Tester", task="Prüf den Kran")
    morning.musters(*(own if role == "Tester" else SquadMember(role) for role in SEVEN))
    going_on = {role: first_task(role) for role in ("Leitung", "Spiel", "Grafik")}
    assert morning.tasks == dict.fromkeys(SEVEN) | going_on
    assert morning.starts.assignments.count("Prüf den Kran") == 1
    assert len(morning.starts.started) == len(SEVEN)


def test_in_a_squad_an_old_conversation_goes_on_too(morning: Morning) -> None:
    morning.hands_over(GAME)
    morning.starts.talks = (talk("s-1"),)
    morning.musters(SquadMember("Spiel", resume=True))
    assert morning.starts.started[0][2] == "s-1"
    assert morning.tasks == {"Spiel": first_task("Spiel")}


def test_a_restart_in_the_middle_sends_nothing_twice(morning: Morning) -> None:
    """Wer schon auf dem Weg war, kommt mit seinem Auftrag. Die anderen startet niemand von selbst,
    und ein zweiter Klick schickt dem Ersten nichts noch einmal."""
    for who in (LEAD, GAME):
        morning.hands_over(who)
    squad = Squad("Alle", (SquadMember("Leitung"), SquadMember("Spiel")))
    morning.office = replace(morning.office, squads=(squad,), roles=OfficeRoles())
    morning.mustering.begin("hafen", "Alle", ["Leitung", "Spiel"])
    morning.mustering.step()
    morning.starts.earlier_starts = {"Leitung": morning.now}
    morning.reopen()
    morning.mustering.step()
    assert morning.tasks == {"Leitung": first_task("Leitung")}
    with pytest.raises(RoleStartingError):
        morning.starting.start("hafen", "Leitung")
    morning.now += ON_THE_WAY
    morning.people = (person("neu", role="Leitung"),)
    morning.mustering.begin("hafen", "Alle", ["Leitung", "Spiel"])
    morning.mustering.step()
    assert morning.starts.tasks == [first_task("Leitung"), first_task("Spiel")]


def test_whoever_comes_back_as_themselves_keeps_their_cards(morning: Morning) -> None:
    number = morning.card_of(GAME)
    before = morning.desk.history(number)
    morning.desk.board.pass_on("hafen", GAME.id, GAME)
    assert morning.desk.history(number) == before
    morning.desk.board.pass_on("hafen", GAME.id, ART)
    assert morning.desk.card(number).holder == ART
