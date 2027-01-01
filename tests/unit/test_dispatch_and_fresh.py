"""„Nächste Aufgabe von selbst“ und „Nach jeder Karte frisch weitermachen“ vergeben beide Karten:
Trotzdem geht jede genau einmal hinaus (docs/adr/0050). Das Board ist das echte."""

from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.board.domain.actors import USER
from officorama.board.domain.card import Texts
from officorama.board.domain.history import What
from officorama.board.domain.refusals import BoardError
from officorama.buero.application.freshening import Freshening
from officorama.buero.application.trailing import Trailing
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.dispatching import NotFreeError, NothingNextError
from officorama.buero.domain.freshening import NotFreshableError, Stage
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.readings import Condition, Fresh
from officorama.buero.domain.state import Readings, assemble
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import sentence
from officorama.sitzungen.domain.journal import Context
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.domain.clearing import Cleared, Outcome
from tests.unit.language import german
from tests.unit.main_branch import FakeGit, Notes
from tests.unit.offices import NOON
from tests.unit.test_dispatching import World


class Both(World, FreshNotes):
    """Spiel (`a`) ist mit einer Karte fertig, hat sie übergeben, und ihr Kontext ist voll."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.finishes("a")
        self.freshening = Freshening(
            self,
            self,  # pyright: ignore[reportArgumentType]
            self.commands,
            self.dispatching,
            lambda: assemble(self.now, self.readings(), ()),
            self.clock,
            lambda: None,
        )

    def readings(self) -> Readings:
        return replace(super().readings(), checkouts={"hafen": None})  # Ohne Git.

    def fresh(self, person: str) -> Fresh | None:
        return self.staff[person].fresh

    def note_fresh(self, person: str, fresh: Fresh | None) -> None:
        self.set(person, fresh=fresh)

    def finishes(self, who: str, *, hands_over: bool = True) -> None:
        number = self.add("Fertig")
        self.board.take("hafen", number, self.actor(who))
        if hands_over:
            self.board.hand_over("hafen", number, "Alles steht.", self.actor(who))
        self.board.submit("hafen", number, self.actor(who))
        self.board.approve("hafen", number, USER)
        self.set(
            who,
            sessions=(f"s-{who}",),
            context=Context(210_000, None, NOON),
            terminal=Terminal(f"k-{who}", False, NOON, clears=True),
        )

    def had_it_before(self, who: str) -> int:
        """Eine Karte, die das Büro `who` schon einmal gab. Sie ist gebaut und wieder offen."""
        number = self.add()
        self.dispatching.give(who)
        self.reads(who)
        self.later(5)
        self.works(who)
        self.board.take("hafen", number, self.actor(who))
        self.board.hand_over("hafen", number, "Steht.", self.actor(who))
        self.board.submit("hafen", number, self.actor(who))
        self.is_free(who)
        self.board.reopen("hafen", number, USER, "Es wackelt noch.")
        self.later(300)
        return number

    def modes(self, *, dispatch: bool, fresh: Mode, at_once: int = 4, week: int = 90) -> None:
        self.office = replace(
            self.office,
            dispatch=OfficeDispatch(dispatch, at_once, week),
            freshness=OfficeFreshness(fresh),
        )

    def answers(self, outcome: Outcome, who: str = "a") -> None:
        """Das Startskript sagt, was aus dem Leeren wurde."""
        self.set(who, cleared=Cleared(self.post.clearings[f"k-{who}"].id, outcome))

    def next_afresh(self) -> int | None:
        """Womit `a` nach dem Leeren weitermachte."""
        fresh = self.member().freshness
        assert fresh
        return fresh.next

    @property
    def emptied(self) -> list[str]:
        """Bei wem das Büro darum bat, den Kontext zu leeren."""
        return sorted(self.post.clearings)


@pytest.fixture
def both(tmp_path: Path) -> Both:
    return Both(tmp_path)


def test_whom_it_wakes_afresh_gets_the_card_at_the_board(both: Both) -> None:
    both.comes("b")
    number = both.add()
    both.freshening.go_on("a", fresh=True)
    assert both.history(number) == [What.DELIVERED]
    both.tend(times=2)
    assert (both.letters("b"), both.emptied) == ((), ["k-a"])
    other = both.add("Möwen")
    both.tend()
    [letter] = both.letters("b")
    assert f" {other} " in letter.text
    assert both.letters("a") == ()


def test_the_card_after_the_first_begins_away_from_the_old_branch(both: Both) -> None:
    """In einem eigenen Ordner (ADR 0083): Nachricht und Einstieg sagen dasselbe, auch wenn der
    alte Branch weit zurückliegt."""
    git, notes = FakeGit(), Notes()
    branch = "karte-1-kran"
    git.branch(branch, "game/kran.gd")
    git.places[branch] = branch
    both.set("a", folder=f"D:\\Hafen\\.claude\\worktrees\\{branch}")
    for number in range(40):
        git.lands(f"Nr. {number}", "a")
    trailing = Trailing(
        git, lambda: replace(both.readings(), checkouts={"hafen": git.checkout()}), notes
    )
    both.freshening._before = trailing.before  # pyright: ignore[reportPrivateUsage]
    trailing.look()
    assert notes.steps == {"a": None}
    number = both.add()
    both.freshening.go_on("a", fresh=True)
    trailing.look()
    said = both.post.clearings["k-a"].afterwards or ""
    assert f"Bevor du für Karte {number} etwas änderst" in said
    assert "Dein erster Schritt" not in said
    assert notes.steps == {"a": None}


def test_a_card_that_just_went_out_wakes_nobody_else(both: Both) -> None:
    both.comes("b", since=NOON - timedelta(hours=2))
    both.modes(dispatch=True, fresh=Mode.ASK)
    number = both.add()
    old = assemble(both.now, both.readings(), ())
    both.tend()
    assert len(both.letters("b")) == 1
    both.freshening._state = lambda: old  # pyright: ignore[reportPrivateUsage]
    with pytest.raises(NotFreshableError) as caught:
        both.freshening.go_on("a", fresh=True)
    assert german(caught.value.why) == f"Karte {number} ist eben schon hinausgegangen."
    assert (both.emptied, both.fresh("a")) == ([], None)


def test_when_emptying_fails_the_card_is_free_at_once(both: Both) -> None:
    both.comes("b", since=NOON - timedelta(seconds=5))
    number = both.add()
    both.freshening.go_on("a", fresh=True)
    both.answers(Outcome.TEXT)
    both.later(10)
    both.tend(times=2)
    assert both.history(number) == [What.DELIVERED, What.WITHDRAWN, What.DELIVERED]
    assert (both.letters("a"), len(both.letters("b"))) == ((), 1)


def test_emptied_but_the_list_of_sessions_lags_she_keeps_it(both: Both) -> None:
    number = both.add()
    both.freshening.go_on("a", fresh=True)
    both.answers(Outcome.DONE)
    both.later(70)
    both.tend()
    assert both.history(number) == [What.DELIVERED]


def test_without_an_answer_the_card_comes_back_after_a_minute(both: Both) -> None:
    number = both.add()
    both.freshening.go_on("a", fresh=True)
    both.later(50)
    both.tend()
    assert both.history(number) == [What.DELIVERED]
    both.later(15)
    both.tend()
    assert both.history(number) == [What.DELIVERED, What.WITHDRAWN]


def test_both_by_themselves_first_afresh_and_only_once(both: Both) -> None:
    both.modes(dispatch=True, fresh=Mode.ALONE)
    number = both.add()
    both.tend(times=2)
    assert both.history(number) == []  # Sonst bliebe ihr Kontext voll.
    both.freshening.tend()
    both.freshening.tend()
    both.tend(times=2)
    assert both.history(number) == [What.DELIVERED]
    assert (both.letters("a"), both.emptied) == ((), ["k-a"])


def test_who_finished_nothing_does_not_wait_for_it(both: Both) -> None:
    both.comes("b", since=NOON - timedelta(hours=2))
    both.modes(dispatch=True, fresh=Mode.ALONE)
    both.add()
    both.tend()
    assert len(both.letters("b")) == 1


def test_what_is_missing_holds_the_card_for_two_minutes(both: Both) -> None:
    both.comes("b")
    both.finishes("b", hands_over=False)
    both.set("b", since=both.now)
    del both.staff["a"]
    both.modes(dispatch=True, fresh=Mode.ALONE)
    number = both.add()
    both.later(110)
    both.tend()
    assert both.history(number) == []
    both.later(20)
    both.freshening.tend()
    both.tend()
    assert (len(both.letters("b")), both.emptied) == (1, [])


@pytest.mark.parametrize(
    ("limit", "goes"), [({"at_once": 1}, False), ({"week": 30}, False), ({}, True)]
)
def test_the_limits_hold_for_both_but_not_for_the_button(
    both: Both, limit: dict[str, int], goes: bool
) -> None:
    both.comes("b")
    both.works("b")
    both.modes(dispatch=True, fresh=Mode.ALONE, **limit)
    both.add()
    both.freshening.tend()
    assert bool(both.emptied) is goes
    if not goes:
        both.freshening.go_on("a", fresh=True)
        assert both.emptied == ["k-a"]


def test_after_hours_nobody_starts_afresh_by_themselves(both: Both) -> None:
    both.modes(dispatch=True, fresh=Mode.ALONE)
    both.add()
    both.dispatching.rest("hafen")
    both.freshening.tend()
    assert both.emptied == []


def test_switched_off_the_limits_do_not_count(both: Both) -> None:
    both.modes(dispatch=False, fresh=Mode.ALONE, week=30)
    both.add()
    both.freshening.tend()
    assert both.emptied == ["k-a"]


def test_while_her_context_is_emptied_she_is_not_free(both: Both) -> None:
    both.freshening.go_on("a", fresh=True)  # Noch liegt nichts für sie bereit.
    both.add()
    assert both.member().freshness
    with pytest.raises(NotFreeError):
        both.dispatching.give("a")
    both.tend()
    assert both.letters("a") == ()


def test_what_cannot_be_written_leaves_the_card_free(both: Both) -> None:
    number = both.add()
    both.post.broken.add("k-a")
    with pytest.raises(PermissionError):
        both.freshening.go_on("a", fresh=True)
    assert both.history(number) == [What.DELIVERED, What.WITHDRAWN]
    found = both.member().freshness
    assert found
    assert (found.stage, found.next) == (Stage.READY, number)


def test_a_silent_board_wakes_nobody(both: Both, monkeypatch: pytest.MonkeyPatch) -> None:
    both.add()

    def silent(*_: object) -> None:
        raise BoardError(sentence("source.silent"))

    monkeypatch.setattr("officorama.board.application.delivering.Delivering.deliver", silent)
    with pytest.raises(NotFreshableError) as caught:
        both.freshening.go_on("a", fresh=True)
    assert german(caught.value.why) == "Das Board lässt sich gerade nicht beschreiben."
    assert both.emptied == []


def test_whoever_just_left_gets_nothing(both: Both) -> None:
    number = both.add()
    both.set("a", condition=Condition.AWAY)
    assert not both.dispatching.reserve("a", number, alone=False)
    with pytest.raises(UnknownPersonError):
        both.dispatching.reserve("niemand", number, alone=False)
    both.dispatching.sent("niemand", number, "1")
    both.dispatching.release("niemand", number)
    assert both.history(number) == []


# Eine Karte, die das Büro schon einmal zustellte


@pytest.mark.parametrize("fresh", [True, False])
def test_the_old_letter_does_not_count_for_the_card_that_goes_out_again(
    both: Both, fresh: bool
) -> None:
    number = both.had_it_before("a")
    both.comes("b")
    both.freshening.go_on("a", fresh=fresh)
    both.tend(times=2)
    assert both.history(number)[-1] is What.DELIVERED
    assert both.history(number).count(What.DELIVERED) == 2
    with pytest.raises(NothingNextError):
        both.dispatching.give("b")
    assert both.letters("b") == ()


@pytest.mark.parametrize("before", ["a", "b"])
def test_switched_off_before_she_reads_it_the_new_letter_is_gone(both: Both, before: str) -> None:
    both.comes("b")
    both.commands.write("a", "Guten Morgen")  # Sonst hießen beide Nachrichten gleich.
    both.reads()
    both.later(1)
    both.is_free("a")
    both.later(130)
    number = both.had_it_before(before)
    if before == "b":
        both.set("b", condition=Condition.AWAY)
    old = both.letters("a")
    both.freshening.go_on("a", fresh=False)
    assert len(both.letters("a")) == len(old) + 1
    both.dispatching.choose("hafen", lambda each: replace(each, on=False))
    assert both.letters("a") == old
    assert both.history(number)[-2:] == [What.DELIVERED, What.WITHDRAWN]
    found = both.member().freshness
    assert found
    assert found.next == number


def test_switched_off_before_the_list_of_letters_knows_it(both: Both) -> None:
    number = both.add()
    old = both.readings()
    both.freshening.go_on("a", fresh=False)
    both.dispatching._readings = lambda: old  # pyright: ignore[reportPrivateUsage]
    both.dispatching.choose("hafen", lambda each: replace(each, on=False))
    assert (both.letters("a"), both.history(number)) == ((), [What.DELIVERED, What.WITHDRAWN])


def test_the_user_takes_back_the_letter_that_was_to_wake_her(both: Both) -> None:
    number = both.add()
    both.freshening.go_on("a", fresh=False)
    [letter] = both.letters("a")
    both.commands.withdraw("a", letter.id)
    both.dispatching.withdrawn("a", letter.id)
    assert both.history(number) == [What.DELIVERED, What.WITHDRAWN]


def test_afresh_she_gets_nothing_others_are_changing(both: Both) -> None:
    """Von selbst die nächste, die passt. Ist es die einzige, geht es erst danach weiter."""
    both.comes("b", condition=Condition.WORKING)
    crane = Texts("Kran", files=("game/kran.gd",))
    first, second = (both.add(texts=crane) for _ in range(2))
    both.board.take("hafen", first, both.actor("b"))
    assert both.next_afresh() is None
    third = both.add("Steg")
    assert both.next_afresh() == third
    assert not both.dispatching.reserve("a", second, alone=True)
    assert both.dispatching.reserve("a", second, alone=False)
