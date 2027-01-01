"""Wohin die Antwort des Nutzers geht, und dass sie genau einmal ankommt (docs/spec.md, 8)."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.application.answers import letter
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Question
from officorama.board.domain.delivery import (
    Delivery,
    Stand,
    back,
    blocked,
    dropped,
    received,
    reserved,
    sent,
)
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.replies import wanted
from officorama.board.domain.rules import QuestionDraft
from officorama.buero.application.replying import LISTED, ON_THE_WAY, TRY_AGAIN, Replying
from officorama.buero.domain.readings import Condition, Relief, Terminal
from officorama.buero.domain.state import NoticeKind, assemble
from officorama.shared.language import Language, sentence, speaking
from officorama.steuerung.domain.background import Trouble
from officorama.steuerung.domain.post import NotSteerableError
from tests.unit.boards import Desk, moved_out, rename
from tests.unit.language import german, said
from tests.unit.offices import NOON
from tests.unit.test_dispatching import World

GONE: dict[str, Any] = {"condition": Condition.AWAY, "mailbox": None}
RELIEVED = Relief(NOON, "0", "Grafik", relieved=NOON)
HEAD = "Der Nutzer hat am Board selbst geantwortet."
AGAIN = "Der Nutzer hat seine Antwort am Board selbst geändert. Es gilt nur noch diese."


class Scene(World):
    """Spiel (`a`), Grafik (`g`) und die Leitung (`l`) sind da."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.comes("g", "Grafik")
        self.comes("l", "Leitung")

    def restart(self) -> None:
        super().restart()
        self.replying = Replying(self.board, self.commands, self.readings, self.clock)

    def ask(self, by: str, card: int | None = None, meant_for: str = "") -> int:
        draft = QuestionDraft("Rot?", ("Ja", "Nein"), "Ja", card=card, meant_for=meant_for)
        return self.board.ask("hafen", draft, self.actor(by))

    def notes(self, number: int, answer: str = "Ja") -> None:
        """Die Antwort steht am Board, zugestellt hat sie noch niemand."""
        version = self.board.question("hafen", number).version
        self.board.answer("hafen", number, answer, version, USER)

    def clicks(self, number: int, answer: str = "Ja") -> None:
        self.notes(number, answer)
        self.replying.deliver("hafen", number)

    def card(self, role: str = "Grafik", holder: str | None = "g") -> int:
        number = self.add("Kran", role)
        if holder:
            self.board.take("hafen", number, self.actor(holder))
        return number

    def texts(self, who: str) -> list[str]:
        return [each.text for each in self.post.boxes[f"k-{who}"].letters if not each.quiet]

    def hints(self, who: str) -> list[str]:
        return [each.text for each in self.post.boxes[f"k-{who}"].letters if each.quiet]

    def leaves(self, who: str) -> None:
        self.set(who, **GONE)
        self.post.boxes.pop(f"k-{who}", None)

    def rounds(self, times: int = 3) -> None:
        for _ in range(times):
            self.steering.look((), complete=False)
            self.replying.tend()

    def at(self, number: int) -> Delivery:
        delivery = self.board.question("hafen", number).delivery
        assert delivery
        return delivery

    def stands(self, number: int) -> tuple[Stand, str | None]:
        delivery = self.at(number)
        return delivery.stand, delivery.to and delivery.to.id


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path)


def asked(number: int, card: int | None = None, head: str = HEAD, answer: str = "Ja") -> str:
    about = f" zu Karte {card} „Kran“" if card else ""
    return f"{head}\nFrage {number}{about}: „Rot?“\nSeine Antwort: „{answer}“"


# Wer sie bekommt


def test_the_lead_asks_and_whoever_has_the_card_gets_the_answer(scene: Scene) -> None:
    card = scene.card()
    number = scene.ask("l", card)
    scene.clicks(number)
    assert scene.texts("g") == [asked(number, card)]
    assert (scene.texts("l"), scene.hints("l")) == ([], [])  # Er kommt mit der nächsten Runde.
    scene.rounds(1)
    assert scene.hints("l") == [
        f"Zur Kenntnis: Der Nutzer hat Frage {number} zu Karte {card} „Kran“ am Board beantwortet,"
        " „Rot?“ Seine Antwort: „Ja“\nGrafik hat die Antwort schon. Du musst nichts weitergeben."
    ]
    scene.rounds()
    assert (len(scene.texts("g")), len(scene.hints("l"))) == (1, 1)
    assert scene.stands(number) == (Stand.SENT, "g")


def test_who_asks_about_the_own_card_gets_one_message(scene: Scene) -> None:
    card = scene.card()
    number = scene.ask("g", card)
    scene.clicks(number)
    scene.rounds()
    assert (scene.texts("g"), scene.hints("g")) == ([asked(number, card)], [])


def test_without_a_card_whoever_asked_gets_it(scene: Scene) -> None:
    number = scene.ask("a")
    scene.clicks(number)
    scene.rounds()
    assert scene.texts("a") == [asked(number)]
    assert (scene.texts("l"), scene.hints("l"), scene.hints("a")) == ([], [], [])


def test_a_role_named_with_the_question_goes_first(scene: Scene) -> None:
    number = scene.ask("l", scene.card(), "Spiel")
    scene.clicks(number)
    assert (len(scene.texts("a")), scene.texts("g")) == (1, [])
    scene.rounds(1)
    assert "Spiel hat die Antwort schon." in scene.hints("l")[0]


def test_a_card_nobody_has_yet_means_its_role(scene: Scene) -> None:
    number = scene.ask("l", scene.card(holder=None))
    scene.clicks(number)
    assert (len(scene.texts("g")), scene.texts("l")) == (1, [])


def test_a_card_for_one_person_means_that_person(scene: Scene) -> None:
    scene.comes("h", "Grafik")
    for who in ("h", "x"):
        meant = Meant("Grafik", who)
        card = scene.add("Kran", None, meant_for=meant)
        scene.clicks(scene.ask("l", card))
    # Wer `x` war, weiß niemand mehr.
    assert (len(scene.texts("h")), len(scene.texts("g"))) == (1, 0)
    named = [Question(9, "Rot?", "", (), "", scene.actor("h"), NOON)]
    about = replace(scene.board.card("hafen", card).card, meant_for=Meant("h", "h"))
    assert wanted(named[0], about).first == (scene.actor("h"),)


def test_a_card_for_nobody_means_who_built_it_last(scene: Scene) -> None:
    card = scene.to_check("g")
    known = scene.board.card("hafen", card).card
    lost: Card = replace(known, meant_for=None, holder=None)
    question = Question(9, "Rot?", "", (), "", scene.actor("l"), NOON)
    assert wanted(question, lost).name == "Grafik"
    assert wanted(question, replace(lost, builders=())).name == "Leitung"
    # Was der Nutzer selbst mitbrachte, stand in der Datei bei der Leitung.
    assert wanted(replace(question, asked_by=USER), None).name == "Leitung"


def test_the_user_never_gets_the_own_answer(scene: Scene) -> None:
    """Er zieht eine Karte selbst nach „In Arbeit“: Die Antwort braucht, wer mit ihr rechnet."""
    for_nobody, for_a_role = scene.add("Kran", None), scene.add("Kran", "Grafik")
    first, second = scene.ask("l", for_nobody), scene.ask("l", for_a_role)
    for card in (for_nobody, for_a_role):
        scene.board.take("hafen", card, USER)
    scene.clicks(first)
    scene.clicks(second)
    assert scene.texts("l") == [asked(first, for_nobody)]
    assert scene.texts("g") == [asked(second, for_a_role)]
    # Er hat sie zuletzt gebaut, und davor Grafik oder niemand.
    built = scene.board.card("hafen", for_nobody).card
    assert built.builders == (USER,)
    left = replace(built, holder=None)
    question = Question(9, "Rot?", "", (), "", scene.actor("l"), NOON)
    assert wanted(question, left).first == (scene.actor("l"),)
    before = replace(left, builders=(scene.actor("g"), USER))
    assert wanted(question, before).first == (scene.actor("g"),)
    for_him = replace(left, meant_for=Meant(USER.name, USER.id))
    assert wanted(question, for_him).first == (scene.actor("l"),)


def test_a_card_for_someone_who_left_goes_to_the_role(scene: Scene) -> None:
    scene.comes("h", "Ton")
    number = scene.ask("l", scene.add("Kran", None, meant_for=Meant("Hans", "h")))
    scene.leaves("h")
    scene.clicks(number)
    assert scene.stands(number) == (Stand.WAITING, None)
    scene.comes("t", "Ton")
    scene.rounds()
    assert (len(scene.texts("t")), scene.texts("g")) == (1, [])


def test_the_card_changes_hands_before_the_answer(scene: Scene) -> None:
    scene.comes("h", "Grafik")
    card = scene.card()
    number = scene.ask("g", card)
    scene.board.give_back("hafen", card, scene.actor("g"), "Passt nicht.")
    scene.board.take("hafen", card, scene.actor("h"))
    scene.clicks(number)
    scene.rounds()
    assert (len(scene.texts("h")), scene.texts("g"), len(scene.hints("g"))) == (1, [], 1)


def test_two_of_the_same_role_get_it_once(scene: Scene) -> None:
    scene.comes("h", "Grafik")
    number = scene.ask("h")
    scene.clicks(number)
    assert (scene.texts("g"), len(scene.texts("h"))) == ([], 1)
    role = scene.ask("l", meant_for="Grafik")
    scene.set("g", mute=True)  # Wer nichts bekommen kann, ist zweite Wahl.
    scene.clicks(role)
    scene.rounds()
    assert (scene.texts("g"), len(scene.texts("h"))) == ([], 2)


def test_without_a_role_only_the_same_session_is_right(scene: Scene) -> None:
    scene.comes("n", None)
    number = scene.ask("n")
    scene.leaves("n")
    scene.comes("m", None)
    scene.clicks(number)
    assert scene.stands(number) == (Stand.WAITING, None)
    scene.comes("n", None)
    scene.rounds(1)
    assert len(scene.texts("n")) == 1


def test_a_renamed_role_still_gets_its_answer(scene: Scene) -> None:
    number = scene.ask("l", meant_for="grafik")
    own = scene.ask("g")
    rename(scene.board, "hafen", "Grafik", "Kunst")
    assert scene.board.question("hafen", number).meant_for == "Kunst"
    scene.set("g", role="Kunst")
    scene.leaves("g")
    scene.comes("h", "Kunst")
    scene.clicks(number)
    scene.clicks(own)
    # Auch, was sie noch unter dem alten Namen fragte.
    assert scene.texts("h") == [asked(number), asked(own)]


# Wenn niemand da ist


@pytest.mark.parametrize(
    "away",
    [
        GONE,
        {"relief": RELIEVED},
        {"terminal": Terminal("k-g", visible=True, since=NOON, trouble=Trouble.FAILED)},
    ],
)
def test_the_answer_waits_and_goes_to_the_next_of_the_role(
    scene: Scene, away: dict[str, Any]
) -> None:
    number = scene.ask("g")
    scene.set("g", **away)
    scene.clicks(number)
    scene.rounds()
    assert (scene.texts("g"), scene.stands(number)) == ([], (Stand.WAITING, None))
    scene.comes("h", "Grafik")
    scene.rounds()
    assert (scene.texts("h"), scene.texts("g")) == ([asked(number)], [])


def test_the_lead_hears_that_it_waits_and_nothing_more(scene: Scene) -> None:
    number = scene.ask("l", meant_for="Ton")
    scene.clicks(number)
    assert "Sie wartet am Board auf Ton. Du musst nichts weitergeben." in scene.hints("l")[0]
    scene.comes("t", "Ton")
    scene.rounds()
    assert (len(scene.texts("t")), len(scene.hints("l"))) == (1, 1)


def test_who_asked_and_is_gone_gets_no_hint(scene: Scene) -> None:
    number = scene.ask("l", meant_for="Grafik")
    scene.leaves("l")
    scene.clicks(number)
    scene.rounds()
    assert (len(scene.texts("g")), scene.at(number).told) == (1, True)


def test_a_hint_that_does_not_get_through_holds_nothing_up(scene: Scene) -> None:
    number = scene.ask("l", meant_for="Grafik")
    scene.post.broken = {"k-l"}
    scene.clicks(number)
    scene.rounds(1)
    scene.post.broken = set()
    scene.rounds()
    assert (len(scene.texts("g")), scene.hints("l")) == (1, [])


def test_whoever_is_on_hold_reads_it_afterwards(scene: Scene) -> None:
    number = scene.ask("g")
    scene.commands.hold("g")
    scene.clicks(number)
    scene.later(3600)
    scene.rounds()
    assert (len(scene.texts("g")), scene.at(number).read) == (1, False)
    scene.commands.release("g")
    scene.reads("g")
    scene.rounds()
    assert scene.at(number).read


def test_who_goes_without_reading_never_had_it(scene: Scene) -> None:
    number = scene.ask("g")
    scene.clicks(number)
    scene.rounds()
    # Sein Briefkasten ist noch da: Erst wird sie dort weggenommen.
    scene.set("g", condition=Condition.AWAY)
    scene.comes("h", "Grafik")
    scene.rounds()
    assert (scene.texts("g"), scene.texts("h")) == ([], [asked(number)])
    # Und hier ist er schon weg. Das Büro hatte sie dort aber ungelesen gesehen.
    scene.leaves("h")
    scene.comes("i", "Grafik")
    scene.rounds()
    assert scene.texts("i") == [asked(number)]
    scene.reads("i")
    scene.leaves("i")
    scene.comes("j", "Grafik")
    scene.rounds()
    assert scene.texts("j") == [asked(number)]


def test_who_read_it_in_the_last_moment_has_it(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = scene.ask("g")
    scene.clicks(number)
    scene.set("g", condition=Condition.AWAY)
    scene.comes("h", "Grafik")

    def not_yet(*_: object) -> bool:
        return False

    monkeypatch.setattr(scene.commands, "is_delivered", not_yet)
    scene.post.broken = {"k-g"}  # Eben sperrt jemand den Briefkasten.
    scene.rounds()
    assert not scene.at(number).read
    scene.post.broken = set()
    scene.reads("g")
    scene.rounds()
    assert (scene.at(number).read, scene.texts("h")) == (True, [])


def test_a_letter_no_longer_listed_was_read_long_ago(scene: Scene) -> None:
    number = scene.ask("g")
    scene.clicks(number)
    box = scene.post.boxes["k-g"]
    scene.post.boxes["k-g"] = replace(box, letters=())
    scene.rounds()
    assert not scene.at(number).read  # Der Stand ist vielleicht nur älter als die Nachricht.
    scene.later(LISTED.total_seconds())
    scene.rounds()
    assert scene.at(number).read


# Wem das Büro nicht schreiben kann


def notices(scene: Scene) -> list[tuple[str, str | None, str, str]]:
    state = assemble(scene.now, scene.readings(), ())
    return [
        (each.id, each.person, said(each.text), said(each.suggestion))
        for each in state.for_you
        if each.kind is NoticeKind.WARNING
    ]


def test_it_says_so_when_the_office_cannot_write_there(scene: Scene) -> None:
    number = scene.ask("l", meant_for="Grafik")
    scene.set("g", mailbox=None)
    scene.clicks(number)
    scene.rounds()
    assert scene.stands(number) == (Stand.BLOCKED, "g")
    [(key, person, words, suggestion)] = notices(scene)
    assert (person, suggestion) == ("g", asked(number))
    assert words == (
        f"Grafik bekommt deine Antwort auf Frage {number} nicht,"
        " das Büro kann dort nicht schreiben: „Rot?“"
    )
    assert "Grafik kann das Büro nicht schreiben, das weiß der Nutzer." in scene.hints("l")[0]
    assert (scene.replying.let_go("anderes"), scene.replying.let_go(key)) == (False, True)
    scene.set("g", mailbox="k-g")
    scene.rounds()
    assert (notices(scene), scene.texts("g")) == ([], [])
    assert scene.stands(number)[0] is Stand.DROPPED


def test_it_goes_out_as_soon_as_the_office_can_write_again(scene: Scene) -> None:
    number = scene.ask("g")
    scene.set("g", mute=True)
    scene.clicks(number)
    assert scene.stands(number) == (Stand.BLOCKED, "g")
    scene.set("g", mute=False)
    scene.rounds()
    assert (scene.texts("g"), notices(scene)) == ([asked(number)], [])


def test_who_cannot_be_written_to_finds_it_at_the_board(scene: Scene) -> None:
    number = scene.ask("g")
    scene.set("g", mailbox=None)
    scene.clicks(number)
    desk = ToolDesk(scene.board, "hafen", scene.actor("g"), german, scene.clock)
    assert asked(number) in desk.tasks()
    assert (scene.at(number).read, notices(scene)) == (True, [])
    # Danach steht sie dort nur noch kurz.
    assert HEAD not in desk.tasks()


def test_a_mailbox_that_vanishes_in_between(scene: Scene, monkeypatch: pytest.MonkeyPatch) -> None:
    number = scene.ask("g")

    def gone(*_: object) -> str:
        raise NotSteerableError

    monkeypatch.setattr(scene.commands, "write", gone)
    scene.clicks(number)
    assert scene.stands(number) == (Stand.BLOCKED, "g")


def test_after_a_failure_it_tries_again_a_little_later(scene: Scene) -> None:
    number = scene.ask("g")
    scene.post.broken = {"k-g"}
    scene.clicks(number)
    assert scene.stands(number) == (Stand.WAITING, None)
    scene.post.broken = set()
    scene.rounds()
    assert scene.texts("g") == []
    scene.later(TRY_AGAIN.total_seconds())
    scene.rounds()
    assert scene.texts("g") == [asked(number)]


# Wenn sich etwas ändert


def test_a_changed_answer_goes_the_same_way(scene: Scene) -> None:
    number = scene.ask("l", meant_for="Grafik")
    scene.clicks(number)
    scene.reads("g")
    scene.rounds()
    scene.clicks(number, "Nur im Winter")
    scene.rounds()
    assert scene.texts("g")[1:] == [
        f"{AGAIN}\nFrage {number}: „Rot?“\nSeine Antwort, in eigenen Worten: Nur im Winter"
    ]
    assert len(scene.hints("l")) == 2


def test_the_reason_the_user_kept_comes_along(scene: Scene) -> None:
    number = scene.ask("g")
    scene.board.answer("hafen", number, "Nein", 1, USER, reason="Zu grell.")
    scene.rounds()
    assert scene.texts("g") == [f"{asked(number, answer='Nein')}\nSein Grund: Zu grell."]


def test_what_the_user_takes_back_stays_at_the_board(scene: Scene) -> None:
    number = scene.ask("g")
    scene.clicks(number)
    [written] = scene.post.boxes["k-g"].letters
    scene.commands.withdraw("g", written.id)
    scene.replying.withdrawn("g", "eine andere")
    assert scene.stands(number)[0] is Stand.SENT
    scene.replying.withdrawn("g", written.id)
    scene.rounds()
    assert (scene.stands(number)[0], scene.texts("g")) == (Stand.DROPPED, [])


def test_a_hidden_question_goes_nowhere(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    [reply] = scene.board.replying.pending("hafen")
    scene.board.hide_question("hafen", number, USER)
    assert not scene.board.replying.move("hafen", reply, back)
    scene.rounds()
    assert scene.texts("g") == []


# Wenn das Programm dazwischen endet


def reservation(scene: Scene, number: int, who: str = "g") -> None:
    """Sie ist vergeben, und das Programm endet, bevor es weiterkam."""
    [reply] = scene.board.replying.pending("hafen")
    actor, now = scene.actor(who), scene.now
    assert scene.board.replying.move("hafen", reply, lambda it: reserved(it, actor, now))
    assert scene.stands(number) == (Stand.UNDERWAY, who)
    scene.restart()


def test_a_restart_between_answer_and_delivery(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    scene.restart()
    scene.rounds()
    assert scene.texts("g") == [asked(number)]


@pytest.mark.parametrize("language", list(Language))
def test_a_restart_right_after_the_message(scene: Scene, language: Language) -> None:
    number = scene.ask("g")
    scene.notes(number)
    [reply] = scene.board.replying.pending("hafen")
    scene.commands.hint("g", asked(number))  # Ein Hinweis mit demselben Text ist es nicht.
    scene.commands.write("g", "Etwas anderes")
    scene.commands.write("g", speaking(language)(letter(reply)))
    reservation(scene, number)
    scene.rounds()
    assert (len(scene.texts("g")), scene.stands(number)) == (2, (Stand.SENT, "g"))


def test_a_restart_right_before_the_message(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    reservation(scene, number)
    scene.rounds()
    assert scene.texts("g") == []  # Vielleicht zeigt der Stand sie nur noch nicht.
    scene.later(LISTED.total_seconds())
    scene.rounds()
    assert scene.texts("g") == [asked(number)]


def test_whoever_never_came_gives_it_back(scene: Scene) -> None:
    number = scene.ask("g")
    scene.leaves("g")
    scene.notes(number)
    reservation(scene, number)
    scene.rounds()
    assert scene.stands(number)[0] is Stand.UNDERWAY
    scene.later(ON_THE_WAY.total_seconds())
    scene.rounds()
    assert scene.stands(number) == (Stand.WAITING, None)


def starts_slowly(scene: Scene, who: str = "n", role: str = "Grafik") -> None:
    """Der Start legt ihr alles in den Briefkasten, dann fragt Claude Code den Nutzer etwas. So
    lange sieht das Büro sie nicht."""
    scene.post.reports(f"k-{who}")
    actor = Actor(who, who, role)
    with scene.board.replying.for_start("hafen", actor, german) as messages:
        for each in messages:
            scene.steering.write(f"k-{who}", each)


def waits_for_grafik(scene: Scene) -> int:
    number = scene.ask("g")
    scene.leaves("g")
    scene.notes(number)
    return number


def test_a_slow_start_gets_it_only_once(scene: Scene) -> None:
    number = waits_for_grafik(scene)
    starts_slowly(scene)
    assert scene.texts("n") == [asked(number)]
    scene.later(ON_THE_WAY.total_seconds())
    scene.rounds()
    assert (scene.texts("n"), scene.stands(number)) == ([], (Stand.WAITING, None))
    scene.comes("n", "Grafik")
    scene.rounds()
    assert (scene.texts("n"), scene.stands(number)) == ([asked(number)], (Stand.SENT, "n"))


def test_a_second_start_gets_it_instead_of_the_slow_one(scene: Scene) -> None:
    number = waits_for_grafik(scene)
    starts_slowly(scene)
    scene.later(ON_THE_WAY.total_seconds())
    scene.rounds()
    starts_slowly(scene, "m")
    scene.comes("m", "Grafik")
    scene.comes("n", "Grafik")
    scene.rounds()
    assert (scene.texts("n"), scene.texts("m")) == ([], [asked(number)])
    assert scene.stands(number) == (Stand.SENT, "m")


def test_a_slow_start_that_read_it_just_now_has_it(scene: Scene) -> None:
    number = waits_for_grafik(scene)
    starts_slowly(scene)
    scene.reads("n")
    scene.later(ON_THE_WAY.total_seconds())
    scene.rounds()
    assert (scene.stands(number), scene.at(number).read) == ((Stand.SENT, "n"), True)
    scene.comes("m", "Grafik")
    scene.rounds()
    assert scene.texts("m") == []


def test_it_stays_with_the_slow_start_until_the_letter_is_gone(scene: Scene) -> None:
    number = waits_for_grafik(scene)
    starts_slowly(scene)
    scene.later(ON_THE_WAY.total_seconds())
    scene.replying.tend()  # In die Briefkästen sah noch niemand.
    assert scene.stands(number)[0] is Stand.UNDERWAY
    scene.post.broken = {"k-n"}
    scene.rounds()
    assert scene.stands(number)[0] is Stand.UNDERWAY
    scene.post.broken = set()
    scene.rounds(1)
    assert scene.stands(number)[0] is Stand.WAITING


@pytest.mark.parametrize("read", [False, True])
def test_a_letter_left_behind_is_taken_away_before_the_next(scene: Scene, read: bool) -> None:
    """Der Blick in die Briefkästen war älter als der Start, also blieb der Brief dort liegen."""
    number = waits_for_grafik(scene)
    scene.steering.look((), complete=False)
    starts_slowly(scene)
    scene.later(ON_THE_WAY.total_seconds())
    scene.replying.tend()
    assert (scene.stands(number)[0], len(scene.texts("n"))) == (Stand.WAITING, 1)
    if read:
        scene.reads("n")
    scene.comes("m", "Grafik")
    scene.rounds()
    once = [asked(number)]
    assert (scene.texts("n"), scene.texts("m")) == ((once, []) if read else ([], once))
    assert scene.at(number).read is read


def test_a_mailbox_gone_since_the_last_look_holds_nothing_up(scene: Scene) -> None:
    number = waits_for_grafik(scene)
    starts_slowly(scene)
    scene.steering.look((), complete=False)
    scene.post.boxes.pop("k-n")
    scene.later(ON_THE_WAY.total_seconds())
    scene.replying.tend()
    assert scene.stands(number) == (Stand.WAITING, None)


def test_the_same_words_in_another_office_stay_there(scene: Scene) -> None:
    number = waits_for_grafik(scene)
    scene.comes("f", "Grafik", office="werft")
    scene.commands.write("f", asked(number))
    scene.comes("h", "Grafik")
    scene.rounds()
    assert (scene.texts("f"), scene.texts("h")) == ([asked(number)], [asked(number)])


def test_who_left_while_the_office_was_closed_probably_read_it(scene: Scene) -> None:
    """Wer nachfolgt, liest sie im Einstieg. Zweimal soll sie niemand bekommen."""
    number = scene.ask("g")
    scene.clicks(number)
    scene.leaves("g")
    scene.restart()
    scene.comes("h", "Grafik")
    scene.rounds()
    assert (scene.texts("h"), scene.at(number).read) == ([], True)


# Der Start


def start(scene: Scene, who: str = "g") -> list[str]:
    with scene.board.replying.for_start("hafen", scene.actor(who), german) as messages:
        return list(messages)


def test_the_next_of_the_role_starts_with_it(scene: Scene) -> None:
    first, second, other = scene.ask("g"), scene.ask("l", meant_for="Grafik"), scene.ask("a")
    for each in (first, second, other):
        scene.notes(each)
    assert start(scene) == [asked(first), asked(second)]
    assert start(scene) == []
    assert scene.stands(first) == (Stand.UNDERWAY, "g")


def test_a_failed_start_gives_everything_back(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    with (
        pytest.raises(OSError, match="voll"),
        scene.board.replying.for_start("hafen", scene.actor("g"), german),
    ):
        raise OSError("voll")
    assert start(scene) == [asked(number)]


def test_someone_else_is_faster(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    [reply] = scene.board.replying.pending("hafen")
    before = scene.readings()
    assert start(scene) == [asked(number)]
    assert not scene.board.replying.receive("hafen", reply, scene.actor("g"))
    # Die Runde liest noch einen Stand von vorher.
    scene.replying = Replying(scene.board, scene.commands, lambda: before, scene.clock)
    assert not scene.replying.tend()
    assert (scene.texts("g"), scene.hints("l")) == ([], [])


# Wer selbst nachsieht


def test_who_looks_at_the_board_takes_only_what_is_theirs(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    scene.comes("h", "Grafik")

    def looks(who: str, later: timedelta = timedelta()) -> bool:
        clock = scene.now + later
        return (
            HEAD in ToolDesk(scene.board, "hafen", scene.actor(who), german, lambda: clock).tasks()
        )

    # Vielleicht kommt sie gleich bei `g` an. Danach hätte das Büro ihn gefunden.
    assert (looks("a"), looks("h")) == (False, False)
    assert (looks("h", timedelta(minutes=2)), looks("g")) == (True, False)
    scene.rounds()
    assert (scene.texts("g"), scene.texts("h")) == ([], [])


def test_who_asks_for_someone_else_learns_who_gets_the_answer(scene: Scene) -> None:
    card = scene.card()

    def asks(who: str) -> str:
        desk = ToolDesk(scene.board, "hafen", scene.actor(who), german, scene.clock)
        return desk.ask(QuestionDraft("Blau?", ("Ja", "Nein"), "Ja", card=card))

    assert "Seine Antwort geht direkt an Grafik, du musst sie nicht weitergeben." in asks("l")
    assert "Die Antwort kommt als Nachricht aus dem Büro" in asks("g")


def test_someone_who_looks_too_late_gets_only_the_short_line(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = scene.ask("g")
    scene.notes(number)

    def too_late(*_: object) -> bool:
        return False

    monkeypatch.setattr(scene.board.replying, "receive", too_late)
    desk = ToolDesk(scene.board, "hafen", scene.actor("g"), german, scene.clock)
    assert HEAD not in desk.tasks()


def test_a_locked_board_still_shows_the_tasks(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = scene.ask("g")
    scene.notes(number)

    def locked(*_: object) -> bool:
        raise BoardError(sentence("cards.file_unusable", file=NAME))

    monkeypatch.setattr(scene.board.replying, "receive", locked)
    desk = ToolDesk(scene.board, "hafen", scene.actor("g"), german, scene.clock)
    assert "Rot?" in desk.tasks()


# Das Board selbst


def test_a_broken_board_stops_nothing(
    scene: Scene, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    number = scene.ask("g")
    scene.notes(number)
    readings = scene.readings()
    scene.replying = Replying(scene.board, scene.commands, lambda: readings, scene.clock)

    def locked(*_: object) -> bool:
        raise BoardError(sentence("cards.file_unusable", file=NAME))

    with monkeypatch.context() as patch:
        patch.setattr(scene.board.replying, "move", locked)
        assert not scene.replying.tend()
        assert "nicht zu beschreiben" in caplog.text
    moved_out(scene.folder)
    assert not scene.replying.tend()
    assert scene.board.replying.pending("hafen") == ()
    assert scene.texts("g") == []


def test_a_board_that_is_new_meanwhile_stops_nothing(scene: Scene) -> None:
    number = scene.ask("g")
    scene.notes(number)
    readings = scene.readings()
    for file in scene.folder.glob(f"{NAME}*"):
        file.unlink()
    scene.replying = Replying(scene.board, scene.commands, lambda: readings, scene.clock)
    assert not scene.replying.tend()


def test_an_unknown_office_gets_nothing(scene: Scene) -> None:
    scene.replying.deliver("nirgends", 1)
    assert not scene.replying.tend()


def test_old_answers_are_never_sent(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.answer(desk.ask())
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        file.execute("UPDATE question SET delivery = NULL")
        file.commit()
    assert Counting(BoardFile(tmp_path)).tallies()["hafen"].replies == ()


def test_steps_that_no_longer_fit_change_nothing() -> None:
    me = Actor("g", "Grafik")
    waiting = Delivery()
    there = received(waiting, me, NOON)
    assert there.read
    assert sent(waiting, "k-g", "1") == waiting
    assert (reserved(there, me, NOON), received(there, me, NOON), back(there)) == (there,) * 3
    assert (blocked(there, me), dropped(there)) == (there, there)


def test_the_board_of_before_is_the_board_of_now(tmp_path: Path) -> None:
    assert Board(BoardFile(tmp_path), lambda: NOON).replying.pending("hafen") == ()
