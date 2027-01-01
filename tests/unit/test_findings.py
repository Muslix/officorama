"""Was am Board nicht zusammenpasst (ADR 0090): jeder Fund mit und ohne, je Fund eine Zeile und ein
Knopf, der es richtet. Immer gilt: Von selbst ändert das Büro am Board dabei nichts."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.application.board import Arrangement
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column, OnlyIf
from officorama.board.domain.delivery import reserved, sent
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.refusals import Reason
from officorama.board.domain.rules import QuestionDraft
from officorama.buero.application.mending import Mending
from officorama.buero.application.rehoming import Rehoming
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.findings import ASKED, IDLE, SOON, Kind
from officorama.buero.domain.helpers import Helpers
from officorama.buero.domain.readings import Checkout, Condition
from officorama.buero.domain.state import Notice, NoticeKind
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.git.domain.repository import Branch, Commit, Repository, Taken, Worktree
from officorama.steuerung.domain.post import NotSteerableError
from tests.unit.boards import refused
from tests.unit.offices import NOON
from tests.unit.test_patrolling import World

LATER = NOON + timedelta(minutes=5)
CRANE = "D:\\Hafen\\.claude\\worktrees\\kran"


class Findings(World):
    """Anstupsen ist hier aus: Funde gibt es auch ohne."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.office = replace(self.office, nudges=False)

    def restart(self) -> None:
        super().restart()
        rehoming = Rehoming(self.board, self.commands, self.readings)
        self.mending = Mending(
            self.board, rehoming, self.commands, self.patrolling, self.readings, self.clock
        )
        self.patrolling.tend()

    def found(self) -> list[Notice]:
        return self.notices(NoticeKind.FINDING)

    def kinds(self) -> list[Kind | None]:
        return [each.finding for each in self.found()]

    def fix(self) -> None:
        [notice] = self.found()
        self.mending.fix(notice.id)

    def git(self, *branches: Branch, commits: tuple[Commit, ...] = ()) -> None:
        self.checkout = Checkout(
            Repository(self.now, branches=branches, commits=commits),
            {each.id: ("a",) for each in commits},
        )

    def column(self, number: int) -> Column:
        return self.board.card("hafen", number).card.column


@pytest.fixture
def world(tmp_path: Path) -> Findings:
    return Findings(tmp_path)


def commit(title: str = "Kran", at: datetime = LATER, worktree: str | None = CRANE) -> Commit:
    return Commit("c1", at, title, worktree=worktree)


def branch(number: int, taken: Taken | None = Taken.MERGED, **values: Any) -> Branch:
    return Branch(f"karte-{number}", "c1", taken=taken, **values)


# Der Branch ist auf dem Hauptbranch, die Karte noch offen


def test_a_card_whose_branch_is_in_main_can_be_finished_with_one_click(world: Findings) -> None:
    number = world.at_work()
    world.git(branch(number), commits=(commit(),))
    assert world.texts(NoticeKind.FINDING) == [
        f"Karte {number} „Kran“ ist noch offen, ihr Branch ist aber schon im Hauptbranch."
    ]
    [notice] = world.found()
    assert (notice.can_be_fixed, notice.parts) == (True, ())
    world.patrol(times=3)
    assert world.column(number) is Column.RUNNING, "von selbst ändert sich nichts"
    world.fix()
    assert world.column(number) is Column.DONE
    assert world.found() == []


def test_a_card_nobody_took_can_be_finished_too(world: Findings) -> None:
    number = world.add()
    world.git(branch(number), commits=(commit(),))
    world.fix()
    assert world.column(number) is Column.DONE


@pytest.mark.parametrize("taken", [None, Taken.MERGED, Taken.BY_CONTENT])
def test_only_work_of_its_own_counts_as_arrived(world: Findings, taken: Taken | None) -> None:
    """Ein frischer Branch ohne Commits steht auch auf dem Hauptbranch."""
    number = world.add()
    world.git(branch(number, taken), commits=(commit("Etwas anderes", worktree=None),))
    assert world.kinds() == ([Kind.MERGED] if taken is Taken.BY_CONTENT else [])


def test_a_commit_that_names_the_card_is_its_work(world: Findings) -> None:
    number = world.add()
    world.git(branch(number), commits=(commit(f"Kran (Karte {number})", worktree=None),))
    assert world.kinds() == [Kind.MERGED]


@pytest.mark.parametrize("taken", list(Taken))
def test_a_branch_whose_last_commit_is_long_ago(world: Findings, taken: Taken) -> None:
    """Git nennt nur die Commits seit gestern."""
    number = world.add()
    world.git(branch(number, taken))
    assert world.kinds() == ([Kind.MERGED] if taken is Taken.BY_CONTENT else [])


def test_other_branches_do_not_matter(world: Findings) -> None:
    world.add()
    world.git(branch(99), Branch(None, "c1", taken=Taken.MERGED), commits=(commit(),))
    assert world.found() == []


@pytest.mark.parametrize("known", [True, False])
def test_what_came_back_is_open_again(world: Findings, known: bool) -> None:
    """Was vorher im Hauptbranch lag, zählt nicht mehr. Neue Arbeit schon."""
    number = world.to_check()
    world.later(600)
    world.board.reopen("hafen", number, USER, "Der Haken fehlt.")
    world.is_free()
    commits = (commit(),) if known else ()
    world.git(branch(number, Taken.BY_CONTENT), commits=commits)
    assert world.found() == []
    world.git(branch(number), commits=(commit(at=world.now + timedelta(seconds=1)),))
    assert world.kinds() == [Kind.MERGED]


def test_whoever_works_on_it_is_not_disturbed(world: Findings) -> None:
    number = world.at_work()
    world.git(branch(number), commits=(commit(),))
    world.works()
    assert world.found() == []


def hand_in(world: Findings, number: int, reach: Reach, branch_name: str = "kran") -> None:
    handed = HandedIn(Tip("c1", branch_name), Whereabouts(reach))
    with world.store.changing("hafen") as sheet:
        sheet.save_cards((replace(sheet.contents().cards[number], handed_in=handed),))


@pytest.mark.parametrize(
    ("reach", "name", "found"),
    [
        (Reach.THERE, "kran", True),
        (Reach.WAITING, "kran", False),
        (Reach.THERE, "", False),
        (Reach.THERE, "main", False),
    ],
)
def test_what_was_handed_in_and_is_in_main(
    world: Findings, reach: Reach, name: str, found: bool
) -> None:
    """Wer gleich auf dem Hauptbranch baut, für den ist dort alles immer schon da."""
    number = world.to_check()
    hand_in(world, number, reach, name)
    world.git(Branch("kran", "c1", taken=Taken.MERGED))
    assert world.kinds() == ([Kind.MERGED] if found else [])


def test_what_was_built_in_a_folder_of_its_own_counts_without_its_branch(world: Findings) -> None:
    number = world.to_check()
    hand_in(world, number, Reach.THERE)
    world.git(commits=(commit(),))
    world.fix()
    assert world.column(number) is Column.DONE


def test_what_was_handed_in_without_git_is_no_finding(world: Findings) -> None:
    world.to_check()
    world.git()
    assert world.found() == []


def test_only_the_user_finishes_a_card(world: Findings) -> None:
    number = world.at_work()
    with refused(Reason.USER_DECIDES):
        world.board.finish("hafen", number, world.actor("a"))
    assert world.column(number) is Column.RUNNING, "alles oder nichts"


# In Arbeit, aber wer sie hat, ist weg


def test_a_card_of_somebody_who_left_goes_to_the_next_with_this_role(world: Findings) -> None:
    number = world.at_work()
    world.comes("b")
    world.set("a", condition=Condition.AWAY, since=world.now)
    world.later(SOON.total_seconds() - 1)
    assert world.found() == [], "sie kommt vielleicht gleich wieder"
    world.later(1)
    assert world.texts(NoticeKind.FINDING) == [
        f"Karte {number} „Kran“ ist in Arbeit, aber a ist nicht mehr da. b hat dieselbe Rolle und "
        "kann sie übernehmen."
    ]
    world.fix()
    holder = world.board.card("hafen", number).card.holder
    assert holder
    assert holder.id == "b"
    assert len(world.letters("b")) == 1
    assert world.found() == []


def test_without_an_heir_the_card_goes_back(world: Findings) -> None:
    number = world.at_work()
    world.comes("g", "Grafik")
    del world.staff["a"]
    assert world.found() == [], "morgens kommen die anderen vielleicht gleich"
    world.later(SOON.total_seconds())
    assert "niemand hier hat diese Rolle" in world.texts(NoticeKind.FINDING)[0]
    world.fix()
    assert world.column(number) is Column.NEXT


def test_the_ten_minutes_begin_anew_each_morning(world: Findings) -> None:
    world.at_work()
    world.later(3600)
    world.set("a", condition=Condition.AWAY, since=world.now)
    world.patrol()
    world.later(3600)
    world.comes("g", "Grafik")
    world.patrol()
    assert world.found() == []
    world.later(SOON.total_seconds())
    world.patrol()
    assert world.kinds() == [Kind.GONE]


def test_while_somebody_comes_for_the_role_nothing_is_missing(world: Findings) -> None:
    world.at_work()
    world.comes("g", "Grafik")
    del world.staff["a"]
    world.extra["coming"] = {"hafen": ("spiel",)}
    world.later(SOON.total_seconds())
    assert world.found() == []


@pytest.mark.parametrize("evening", [True, False])
def test_at_the_end_of_the_day_nothing_is_wrong(world: Findings, evening: bool) -> None:
    world.at_work()
    if evening:
        world.comes("g", "Grafik")
        world.office = replace(world.office, evening=Evening(NOON, home=True, told={}))
    world.set("a", condition=Condition.AWAY, since=NOON - timedelta(hours=3))
    assert world.found() == []


# In Arbeit, aber seit einer Stunde frei


def test_who_has_a_card_and_does_nothing_for_an_hour_is_asked(world: Findings) -> None:
    number = world.at_work()
    world.is_free()
    world.later(IDLE.total_seconds() - 1)
    assert world.found() == []
    world.later(1)
    assert world.texts(NoticeKind.FINDING) == [
        f"Karte {number} „Kran“ ist in Arbeit, aber a tut seit 12:00 Uhr nichts mehr."
    ]
    [notice] = world.found()
    world.mending.fix(notice.id)
    [letter] = world.sent()
    assert letter.startswith(f"Karte {number} „Kran“ hast du noch in Arbeit, seit 12:00 Uhr")
    assert world.found() == []
    with pytest.raises(UnknownAlertError):
        world.mending.fix(notice.id)
    assert len(world.sent()) == 1, "ein zweiter Klick schreibt nicht noch einmal"
    world.later(ASKED.total_seconds())
    assert world.kinds() == [Kind.IDLE]


def test_who_has_a_helper_out_or_a_question_open_is_not_idle(world: Findings) -> None:
    number = world.at_work()
    world.later(3600)
    world.helpers = Helpers((world.helper(),))
    assert world.found() == []
    world.helpers = Helpers()
    draft = QuestionDraft("Rot?", ("Ja", "Nein"), "Ja", card=number)
    world.board.ask("hafen", draft, world.actor("a"))
    assert world.found() == []


def test_who_cannot_be_written_to_leaves_only_the_line(world: Findings) -> None:
    world.at_work()
    world.set("a", mute=True)
    world.later(3600)
    [notice] = world.found()
    assert not notice.can_be_fixed
    with pytest.raises(NotSteerableError):
        world.mending.fix(notice.id)


def test_a_letter_that_did_not_go_out_can_be_sent_again(
    world: Findings, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.at_work()
    world.later(3600)

    def refuses(*_: object) -> str:
        raise NotSteerableError

    with monkeypatch.context() as patched:
        patched.setattr(world.commands, "write", refuses)
        with pytest.raises(NotSteerableError):
            world.fix()
    world.fix()
    assert len(world.sent()) == 1


def test_two_clicks_at_the_same_moment_write_once(
    world: Findings, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.at_work()
    world.later(3600)
    [notice] = world.found()
    asks = world.patrolling.asks

    def second_click(key: str) -> bool:
        assert asks(key)
        return asks(key)

    monkeypatch.setattr(world.patrolling, "asks", second_click)
    with pytest.raises(NotSteerableError):
        world.mending.fix(notice.id)
    assert world.sent() == []


# Eine Antwort des Nutzers ist bei niemandem


def answered(world: Findings) -> int:
    number = world.at_work()
    draft = QuestionDraft("Rot?", ("Ja", "Nein"), "Ja", card=number)
    question = world.board.ask("hafen", draft, world.actor("a"))
    world.board.answer("hafen", question, "Ja", 1, USER)
    return question


def test_an_answer_that_reached_nobody_goes_to_the_lead(world: Findings) -> None:
    question = answered(world)
    world.comes("l", "Leitung")
    world.set("a", condition=Condition.WAITING_FOR_USER)
    world.later(SOON.total_seconds() - 1)
    assert world.found() == []
    world.later(1)
    assert world.texts(NoticeKind.FINDING) == [
        f"Deine Antwort auf Frage {question} „Rot?“ ist noch bei niemandem angekommen. "
        "Sie ist für Spiel."
    ]
    world.fix()
    [letter] = world.sent("l")
    assert letter.startswith(
        "Diese Antwort des Nutzers ist für Spiel und dort noch nicht angekommen."
    )
    assert "Ja" in letter
    assert world.found() == []


@pytest.mark.parametrize(
    ("condition", "found"), [(Condition.FREE, True), (Condition.WORKING, False)]
)
def test_an_answer_in_the_mailbox_waits_only_for_who_works(
    world: Findings, condition: Condition, found: bool
) -> None:
    answered(world)
    [reply] = world.board.replying.pending("hafen")
    actor = world.actor("a")
    world.board.replying.move("hafen", reply, lambda it: reserved(it, actor, NOON))
    world.board.replying.move("hafen", reply, lambda it: sent(it, "k-a", "b-1"))
    world.set("a", condition=condition, since=NOON)
    world.later(SOON.total_seconds())
    assert world.kinds() == ([Kind.UNDELIVERED] if found else [])
    assert all(not each.can_be_fixed for each in world.found()), "ohne Leitung"


# Wartet auf etwas Ausgeblendetes


def test_a_card_that_waits_for_something_hidden_can_stop_waiting(world: Findings) -> None:
    other = world.add("Steg")
    draft = QuestionDraft("Rot?", ("Ja", "Nein"), "Ja")
    question = world.board.ask("hafen", draft, world.actor("a"))
    number = world.add()
    world.board.arrange(
        "hafen",
        number,
        Arrangement(needs=(question, other), only_if=(OnlyIf(question, ("Ja",)),)),
        USER,
    )
    assert world.found() == []
    world.board.hide_question("hafen", question, USER)
    assert world.texts(NoticeKind.FINDING) == [
        f"Karte {number} „Kran“ wartet auf {question}, und das ist ausgeblendet. "
        "So kommt sie nie dran."
    ]
    world.fix()
    assert world.board.card("hafen", number).card.texts.needs == (other,)
    assert world.found() == []


# Die Übergabe ist älter als der letzte Commit


def test_a_handover_older_than_the_last_commit_is_asked_for_anew(world: Findings) -> None:
    number = world.at_work()
    world.board.hand_over("hafen", number, "Der Haken fehlt noch.", world.actor("a"))
    world.checkout = Checkout(Repository(NOON))
    world.later(SOON.total_seconds())
    world.is_free()
    world.later(SOON.total_seconds())
    assert world.found() == []
    world.git(commits=(commit(at=NOON - timedelta(minutes=1)),))
    assert world.found() == [], "davor"
    world.git(commits=(commit(),))
    assert (
        "hat a nach der letzten Übergabe noch etwas committet"
        in (world.texts(NoticeKind.FINDING)[0])
    )
    world.fix()
    [letter] = world.sent()
    assert letter.startswith(f"Deine Übergabe an Karte {number} „Kran“ ist älter")
    world.later(1)
    world.board.hand_over("hafen", number, "Jetzt mit Haken.", world.actor("a"))
    world.later(ASKED.total_seconds() / 2)
    assert world.found() == []


# Ein Fund, eine Zeile


def test_a_card_in_main_is_not_also_said_to_lie_around(world: Findings) -> None:
    number = world.at_work()
    world.git(branch(number), commits=(commit(),))
    world.later(3600)
    assert world.kinds() == [Kind.MERGED]
    [notice] = world.found()
    assert world.patrolling.let_go(notice.id)
    assert world.kinds() == [Kind.IDLE]


def test_ten_cards_are_one_line_and_one_click(world: Findings) -> None:
    numbers = [world.add(f"Kran {each}") for each in range(10)]
    world.git(*(branch(each) for each in numbers), commits=(commit(),))
    [notice] = world.found()
    assert world.texts(NoticeKind.FINDING) == [
        "10 Karten sind noch offen, ihre Branches sind aber schon im Hauptbranch."
    ]
    assert len(notice.parts) == 10
    world.fix()
    assert {world.column(each) for each in numbers} == {Column.DONE}


def test_what_changed_meanwhile_does_not_stop_the_others(
    world: Findings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Jede Karte für sich: Die erste hat der Nutzer eben selbst abgeschlossen."""
    first, second = world.add("Kran"), world.add("Steg")
    world.git(branch(first), branch(second), commits=(commit(),))
    finish = world.board.finish

    def meanwhile(office: str, number: int, actor: Any) -> None:
        finish(office, number, actor)
        if number == first:
            finish(office, number, actor)

    monkeypatch.setattr(world.board, "finish", meanwhile)
    world.fix()
    assert (world.column(first), world.column(second)) == (Column.DONE, Column.DONE)


def test_what_is_fine_stays_away_and_only_something_new_comes(world: Findings) -> None:
    first = world.add("Kran")
    world.git(branch(first), commits=(commit(),))
    [notice] = world.found()
    assert world.patrolling.let_go(notice.id)
    assert world.found() == []
    world.restart()
    assert world.found() == [], "auch nach einem Neustart"
    second = world.add("Steg")
    world.git(branch(first), branch(second), commits=(commit(),))
    [notice] = world.found()
    assert f"Karte {second} „Steg“" in world.texts(NoticeKind.FINDING)[0]
    assert notice.parts == ()


def test_what_settled_itself_is_gone(world: Findings) -> None:
    number = world.at_work()
    world.later(3600)
    assert world.kinds() == [Kind.IDLE]
    world.board.submit("hafen", number, world.actor("a"))
    assert world.found() == []


def test_hidden_and_finished_cards_are_nobodys_business(world: Findings) -> None:
    hidden, done = world.add("Kran"), world.add("Steg")
    world.git(branch(hidden), branch(done), commits=(commit(),))
    world.board.finish("hafen", done, USER)
    world.board.hide_card("hafen", hidden, USER)
    assert world.found() == []


def test_as_long_as_nobody_knows_what_is_fine_there_is_no_finding(world: Findings) -> None:
    world.git(branch(world.add()), commits=(commit(),))
    world.extra["patrol"] = None
    assert world.found() == []


def test_a_worktree_alone_says_nothing(world: Findings) -> None:
    world.add()
    world.checkout = Checkout(Repository(NOON, worktrees=(Worktree(CRANE),)))
    assert world.found() == []


def test_dispatched_cards_are_left_alone(world: Findings) -> None:
    """Die Karte ist gerade unterwegs zu jemandem."""
    number = world.add()
    world.tend()
    world.git(branch(number), commits=(commit(),))
    assert world.found() == []
