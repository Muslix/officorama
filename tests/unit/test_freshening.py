"""Nach der Karte frisch weitermachen: jede Bedingung, jeder Knopf und jede Absage."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.dispatch import Dispatch, Out
from officorama.board.domain.finishing import Coming, Finished
from officorama.board.domain.handing_over import Handed, Held
from officorama.board.domain.tally import OpenQuestion, Tally
from officorama.buero.application.commands import Commands
from officorama.buero.application.freshening import Cards, Freshening
from officorama.buero.domain.events import USER, Message
from officorama.buero.domain.freshening import PATIENCE, Freshness, NotFreshableError, Stage
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.helpers import Helper, Helpers
from officorama.buero.domain.readings import Checkout, Condition, Fresh, Office
from officorama.buero.domain.signals import Signals
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.repository import Repository, Worktree
from officorama.shared.roles import LEAD
from officorama.sitzungen.domain.helper import Stage as HelperStage
from officorama.sitzungen.domain.journal import Context, Heard
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.domain.clearing import Cleared, Outcome
from officorama.steuerung.domain.post import Letter
from officorama.team.domain.team import Role, Team
from tests.unit.language import german
from tests.unit.offices import NOON, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_helpers import helper

CRANE = "D:\\Hafen\\.claude\\worktrees\\kran"
MAIN_TREE = Worktree("D:/Hafen", main=True)
CRANE_TREE = Worktree("D:/Hafen/.claude/worktrees/kran")
SUBMITTED = NOON - timedelta(minutes=5)
SECOND = "zweite"
EMPTY = Tally(0, {}, 0, 1)


def tokens(count: int) -> Context:
    return Context(count, None, NOON)


def ends(identifier: str) -> Terminal:
    return Terminal(identifier, False, NOON, clears=True)


class Scene(FreshNotes, Cards):
    """Ein Büro, in dem Spiel seine Karte 14 abgab und Karte 18 bereitliegt."""

    def __init__(self) -> None:
        self.now = NOON
        self.office = Office("hafen", "Hafen", "D:\\Hafen")
        self.trees: tuple[Worktree, ...] = (MAIN_TREE, CRANE_TREE)
        self.git: datetime | None = NOON
        self.with_git = True
        self.members = {
            "spiel": person(
                "spiel",
                name="Spiel (Hafen)",
                role="Spiel",
                condition=Condition.FREE,
                since=NOON - timedelta(minutes=2),
                folder=CRANE,
                steerable=True,
                mailbox="spiel",
                sessions=("s-1",),
                context=tokens(210_000),
                terminal=ends("spiel"),
            )
        }
        self.done = Finished(14, "spiel", SUBMITTED, True, ("game/kran.gd",))
        self.board: Tally | None = replace(
            EMPTY, finished=(self.done,), coming=(Coming(18, Meant("Spiel"), ("game/moewe.gd",)),)
        )
        self.helpers: tuple[Helper, ...] = ()
        self.post = FakeMailboxes()
        self.post.reports("spiel", session="s-1")
        self.full = False
        """Auf der Platte ist kein Platz mehr."""
        self.late: State | None = None
        """Diesen Stand sieht das Büro, obwohl er schon alt ist."""
        self.steering = Steering(self.post, FakeEnclosures(), lambda: self.now, self._secret)
        self.commands = Commands(
            self.steering, lambda: (self.office,), lambda: tuple(self.members.values())
        )
        self.secrets = 0
        self.open()

    def open(self) -> None:
        """Startet das Büro, auch noch einmal."""
        self.freshening = Freshening(
            self,
            None,  # pyright: ignore[reportArgumentType] (die Wahl prüft der Test der Seite)
            self.commands,
            self,
            lambda: self.late or self.state(),
            lambda: self.now,
            lambda: None,
        )

    def _secret(self) -> str:
        self.secrets += 1
        return f"b-{self.secrets}"

    def fresh(self, person: str) -> Fresh | None:
        return self.members[person].fresh

    def note_fresh(self, person: str, fresh: Fresh | None) -> None:
        if self.full:
            raise PermissionError
        self.is_(person, fresh=fresh)

    def reserve(self, person: str, number: int, *, alone: bool) -> bool:
        """Wie am Board: Eine Karte ist nur zu einem unterwegs."""
        out = self.board.dispatch.out if self.board else ()
        if any(each.number == number for each in out):
            return False
        who = self.members[person]
        there = Out(number, Actor(person, who.name, who.role), self.now)
        self.at_board(dispatch=Dispatch(out=(*out, there)))
        return True

    def sent(self, person: str, number: int, letter: str) -> None:
        """Das merkt sich nur das echte Zustellen."""

    def release(self, person: str, number: int) -> None:
        out = self.board.dispatch.out if self.board else ()
        self.at_board(dispatch=Dispatch(out=tuple(each for each in out if each.number != number)))

    def is_(self, who: str = "spiel", **values: object) -> None:
        self.members[who] = replace(self.members[who], **values)  # pyright: ignore[reportArgumentType]

    def joins(self, who: str, **values: object) -> None:
        """Noch jemand mit derselben Rolle, im selben Zustand."""
        self.post.reports(who, session=f"s-{who}")
        base: dict[str, object] = {"id": who, "mailbox": who, "sessions": (f"s-{who}",)}
        self.members[who] = replace(self.members["spiel"], **(base | values))  # pyright: ignore[reportArgumentType]

    def at_board(self, **values: object) -> None:
        self.board = replace(self.board or EMPTY, **values)  # pyright: ignore[reportArgumentType]

    def chooses(self, mode: Mode, small: int = 80_000) -> None:
        self.office = replace(self.office, freshness=OfficeFreshness(mode, small))

    def leads(self) -> None:
        """Aus Spiel wird die Leitung, mit einer Übergabe von eben."""
        self.is_(role=LEAD)
        handed = Handed(Actor("spiel", "Leitung", LEAD), SUBMITTED)
        self.board = replace(EMPTY, handed=(handed,))

    def state(self) -> State:
        checkout = Checkout(Repository(self.git, self.trees)) if self.git else None
        checkouts = {"hafen": checkout if self.with_git else None}
        readings = Readings(
            offices=(self.office,),
            people=tuple(self.members.values()),
            teams={"hafen": Team(roles=(Role("Spiel", "spiel"), Role("Grafik", "grafik")))},
            checkouts=checkouts if checkout or not self.with_git else {},
            boards={"hafen": self.board} if self.board else {},
            helpers=Helpers(self.helpers),
        )
        return assemble(self.now, readings, ())

    def of(self, who: str) -> Freshness | None:
        [found] = [
            each.freshness for each in self.state().offices[0].members if each.person.id == who
        ]
        return found

    @property
    def found(self) -> Freshness:
        found = self.of("spiel")
        assert found
        return found

    @property
    def missing(self) -> list[str]:
        assert self.found.stage is Stage.WAITING
        return [german(each) for each in self.found.missing]

    @property
    def keep(self) -> str:
        assert self.found.keep
        return german(self.found.keep)

    def words(self, who: str = "spiel") -> list[str]:
        """Was das Büro ihr in dieses Gespräch schrieb."""
        return [letter.text for letter in self.post.boxes[who].letters]

    def cleared(self, outcome: Outcome = Outcome.DONE) -> None:
        """Das Startskript hat geantwortet."""
        self.is_(cleared=Cleared(self.post.clearings["spiel"].id, outcome))

    def refuses(self, words: str, *, fresh: bool = True, who: str = "spiel") -> None:
        before = self.members[who]
        with pytest.raises(NotFreshableError) as caught:
            self.freshening.go_on(who, fresh=fresh)
        assert words in german(caught.value.why)
        assert self.members[who] == before
        assert who not in self.post.clearings
        assert self.words(who) == []


@pytest.fixture
def scene() -> Scene:
    return Scene()


# Wann es geht und was sonst fehlt


def test_whoever_handed_everything_over_can_start_afresh(scene: Scene) -> None:
    found = scene.found
    assert (found.stage, found.card, found.next) == (Stage.READY, 14, 18)
    assert (found.missing, found.keep) == ((), None)


def lacks_handover(scene: Scene) -> None:
    scene.at_board(finished=(replace(scene.done, handed=False),))


def works(scene: Scene) -> None:
    scene.is_(condition=Condition.WORKING)


def has_a_helper(scene: Scene) -> None:
    """Codex läuft losgelöst weiter, ihre eigene Sitzung ist frei."""
    scene.helpers = (helper(1, session="s-1"),)


def is_on_hold(scene: Scene) -> None:
    scene.is_(condition=Condition.ON_HOLD)


def waits_for_answer(scene: Scene) -> None:
    scene.is_(condition=Condition.WAITING_FOR_USER)


def asked_at_board(scene: Scene) -> None:
    others = OpenQuestion(10, "Rot?", NOON, "grafik")
    scene.at_board(asked=(others, OpenQuestion(11, "Bei Sturm?", NOON, "spiel")))


def has_mail(scene: Scene) -> None:
    scene.post.write("spiel", "Noch etwas", NOON)
    scene.is_(letters=scene.post.boxes["spiel"].letters)


def just_got_mail(scene: Scene) -> None:
    """Zugestellt, aber der Stand zeigt sie noch als frei."""
    letter = Letter("n-1", "Noch etwas", NOON, delivered=scene.members["spiel"].since)
    scene.is_(letters=(letter,))


def left_changes(scene: Scene) -> None:
    scene.trees = (MAIN_TREE, replace(CRANE_TREE, changed=1))


def was_not_looked_at(scene: Scene) -> None:
    scene.git = NOON - timedelta(minutes=3)


def git_never_answered(scene: Scene) -> None:
    scene.git = None


def has_unknown_context(scene: Scene) -> None:
    scene.is_(context=None)


@pytest.mark.parametrize(
    ("happens", "words"),
    [
        (lacks_handover, "An Karte 14 steht keine Übergabe von ihr."),
        (works, "arbeitet noch."),
        (has_a_helper, "Für sie arbeitet noch ein Helfer."),
        (is_on_hold, "steht auf Hold."),
        (just_got_mail, "hat mit deiner Nachricht noch nicht begonnen."),
        (waits_for_answer, "wartet auf deine Antwort."),
        (asked_at_board, "Ihre Frage 11 an dich ist noch offen."),
        (has_mail, "Eine Nachricht an sie ist noch nicht angekommen."),
        (left_changes, "noch nicht committet."),
        (was_not_looked_at, "Spiel (Hafen)"),
        (git_never_answered, "Hafen"),
        (has_unknown_context, "Wie voll ihr Kontext ist"),
    ],
)
def test_as_long_as_something_is_missing_it_says_what(
    scene: Scene, happens: Callable[[Scene], None], words: str
) -> None:
    happens(scene)
    [missing] = scene.missing
    assert words in missing
    letters = scene.words()
    with pytest.raises(NotFreshableError) as caught:
        scene.freshening.go_on("spiel", fresh=True)
    assert german(caught.value.why) == missing
    assert (scene.post.clearings, scene.words()) == ({}, letters)
    scene.chooses(Mode.ALONE)
    scene.freshening.tend()
    assert (scene.post.clearings, scene.words()) == ({}, letters)


def test_only_her_own_helper_who_still_works_holds_her_up(scene: Scene) -> None:
    done = helper(1, session="s-1", stage=HelperStage.DONE, ended=NOON)
    scene.helpers = (done, helper(2, session="s-grafik"), helper(3, session=None))
    assert scene.found.stage is Stage.READY


def test_an_office_without_git_has_nothing_to_commit(scene: Scene) -> None:
    scene.with_git = False
    assert scene.found.stage is Stage.READY


def test_there_is_nothing_to_say_without_a_finished_card(scene: Scene) -> None:
    held = Held(20, Actor("spiel", "Spiel", "Spiel"), None)
    for board in (None, EMPTY, replace(scene.board or EMPTY, held=(held,))):
        scene.board = board
        assert scene.of("spiel") is None


def test_switched_off_without_a_role_or_away_there_is_nothing_to_say(scene: Scene) -> None:
    scene.chooses(Mode.OFF)
    assert scene.of("spiel") is None
    scene.chooses(Mode.ASK)
    scene.is_(role=None)
    assert scene.of("spiel") is None
    scene.is_(role="Spiel", condition=Condition.AWAY)
    assert scene.of("spiel") is None


def test_in_another_window_only_the_user_can_type(scene: Scene) -> None:
    scene.is_(terminal=None)
    assert (scene.found.stage, scene.found.missing) == (Stage.BY_HAND, ())
    scene.refuses("Das geht gerade nicht.")
    lacks_handover(scene)
    assert scene.of("spiel") is None
    scene.at_board(finished=(scene.done,))
    scene.is_(terminal=replace(ends("spiel"), clears=False), context=tokens(20_000))
    assert scene.of("spiel") is None  # `/clear` brächte hier nichts.


# Uncommittetes, das von ihr sein kann


def shares_changes(scene: Scene) -> None:
    """Noch jemand arbeitet in ihrem Ordner, und dort ist Code nicht committet."""
    scene.joins(SECOND, condition=Condition.WORKING)
    left_changes(scene)


UNCLEAR = (
    "In ihrem Ordner ist noch eine Änderung nicht committet, die auch von jemand anderem sein kann."
)


def test_alone_nothing_is_emptied_while_changes_may_be_hers(scene: Scene) -> None:
    shares_changes(scene)
    scene.chooses(Mode.ALONE)
    scene.freshening.tend()
    assert (scene.post.clearings, scene.words()) == ({}, [])
    scene.trees = (MAIN_TREE, CRANE_TREE)  # Jetzt ist alles committet.
    scene.freshening.tend()
    assert "spiel" in scene.post.clearings


def test_when_asked_the_office_names_the_changes_and_the_user_decides(scene: Scene) -> None:
    shares_changes(scene)
    found = scene.found
    assert (found.stage, found.missing) == (Stage.READY, ())
    assert found.unclear
    assert german(found.unclear) == UNCLEAR
    scene.freshening.go_on("spiel", fresh=True)
    scene.cleared(Outcome.TEXT)
    assert (scene.found.stage, scene.found.unclear) == (Stage.FAILED, found.unclear)


def test_in_another_window_the_changes_are_named_too(scene: Scene) -> None:
    shares_changes(scene)
    scene.is_(terminal=None)
    assert scene.found.stage is Stage.BY_HAND
    assert scene.found.unclear


# Ohne Neustart


def test_a_card_that_came_back_needs_what_she_knows(scene: Scene) -> None:
    urgent = Coming(18, Meant("Spiel"))
    scene.at_board(coming=(urgent, Coming(14, Meant("Spiel"))))
    assert scene.found.next == 14
    assert "Karte 14 kam zurück" in scene.keep


def test_the_same_files_or_a_small_context_are_reasons_to_go_on(scene: Scene) -> None:
    scene.at_board(coming=(Coming(18, Meant("Spiel"), ("game/",)),))
    assert "Karte 18 berührt dieselben Dateien" in scene.keep
    scene.at_board(coming=())
    assert (scene.found.keep, scene.found.next) == (None, None)
    scene.is_(context=tokens(79_999))
    assert "79.000 Tokens" in scene.keep
    scene.chooses(Mode.ASK, 50_000)
    assert scene.found.keep is None


def test_in_the_same_conversation_only_a_message_wakes_her(scene: Scene) -> None:
    scene.freshening.go_on("spiel", fresh=False)
    [words] = scene.words()
    assert words == "Karte 14 ist abgegeben. Nimm jetzt Karte 18 am Board und arbeite daran."
    assert scene.post.clearings == {}
    assert (scene.found.stage, scene.found.next, scene.found.earlier) == (Stage.WENT_ON, 18, None)
    scene.now += timedelta(hours=1)
    assert scene.found.stage is Stage.WENT_ON


def test_without_a_next_card_there_is_nothing_to_go_on_with(scene: Scene) -> None:
    scene.at_board(coming=(Coming(18, Meant("Grafik")),))
    scene.refuses("Für sie liegt gerade keine Karte bereit.", fresh=False)
    scene.freshening.go_on("spiel", fresh=True)
    assert scene.post.clearings["spiel"].afterwards is None


def test_the_examiner_goes_on_with_no_card_even_if_one_is_meant_for_them(scene: Scene) -> None:
    scene.is_(role="Prüfer")
    scene.at_board(coming=(Coming(18, Meant("Prüfer")),))
    assert scene.found.next is None
    scene.refuses("Für sie liegt gerade keine Karte bereit.", fresh=False)


# Mit leerem Kontext


def test_her_context_is_emptied_and_then_a_message_wakes_her(scene: Scene) -> None:
    looked = NOON - timedelta(seconds=1)
    scene.is_(signals=Signals(looked, Heard(looked, looked), in_turn=False))
    scene.freshening.go_on("spiel", fresh=True)
    asked = scene.post.clearings["spiel"]
    assert (asked.session, asked.looked) == ("s-1", looked)
    assert asked.afterwards
    assert "Nimm jetzt Karte 18" in asked.afterwards
    assert scene.words() == []  # Die Nachricht gilt erst im leeren Gespräch.
    assert (scene.found.stage, scene.found.tokens) == (Stage.RUNNING, 210_000)
    scene.cleared()  # Die Sitzungsliste weiß es noch nicht.
    assert scene.found.stage is Stage.RUNNING
    scene.is_(sessions=("s-1", "s-2"), context=tokens(20_000))
    found = scene.found
    assert (found.stage, found.card, found.next, found.earlier) == (Stage.FRESH, 14, 18, "s-1")
    with pytest.raises(NotFreshableError):
        scene.freshening.go_on("spiel", fresh=True)


def test_the_words_for_a_card_that_came_back_say_so(scene: Scene) -> None:
    scene.at_board(coming=(Coming(14, Meant("Spiel")),))
    scene.freshening.go_on("spiel", fresh=True)
    assert "Karte 14 ist wieder offen." in (scene.post.clearings["spiel"].afterwards or "")


@pytest.mark.parametrize("outcome", [each for each in Outcome if each is not Outcome.DONE])
def test_if_it_fails_the_card_says_why_and_it_can_be_tried_again(
    scene: Scene, outcome: Outcome
) -> None:
    scene.freshening.go_on("spiel", fresh=True)
    scene.cleared(outcome)
    found = scene.found
    assert (found.stage, found.next, found.missing) == (Stage.FAILED, 18, ())
    assert found.why
    assert german(found.why).endswith(".")
    scene.release("spiel", 18)  # Das macht die nächste Runde von `Dispatching`.
    scene.freshening.go_on("spiel", fresh=True)
    assert scene.post.clearings["spiel"].id == "b-2"
    assert scene.found.stage is Stage.RUNNING  # Die Antwort von eben zählt nicht mehr.


def test_without_an_answer_it_failed_after_a_minute(scene: Scene) -> None:
    """Das Büro war zu, das Startskript ist abgestürzt, oder `/clear` blieb ohne Wirkung."""
    scene.freshening.go_on("spiel", fresh=True)
    scene.open()
    scene.now += PATIENCE - timedelta(seconds=1)
    assert scene.found.stage is Stage.RUNNING
    scene.now += timedelta(seconds=1)
    assert scene.found.stage is Stage.FAILED
    works(scene)
    assert [german(each) for each in scene.found.missing] == ["Spiel (Hafen) arbeitet noch."]


def test_after_the_next_card_it_begins_anew(scene: Scene) -> None:
    scene.freshening.go_on("spiel", fresh=True)
    scene.is_(sessions=("s-1", "s-2"))
    done = Finished(18, "spiel", NOON + timedelta(minutes=9), True)
    scene.at_board(finished=(done,), coming=())
    assert (scene.found.stage, scene.found.card) == (Stage.READY, 18)


def test_whoever_left_can_have_the_old_conversation_back(scene: Scene) -> None:
    scene.freshening.go_on("spiel", fresh=True)
    scene.is_(sessions=("s-1", "s-2"), condition=Condition.AWAY)
    assert (scene.found.stage, scene.found.earlier) == (Stage.FRESH, "s-1")
    scene.is_(sessions=("s-2",))  # Das alte hat inzwischen jemand anderes.
    assert scene.of("spiel") is None


# Zwei zugleich, Abbruch in der Mitte


def test_two_never_get_the_same_card(scene: Scene) -> None:
    scene.joins(SECOND)
    scene.at_board(finished=(scene.done, replace(scene.done, number=15, by=SECOND)))
    scene.late = scene.state()  # Beide Klicks sehen denselben Stand.
    scene.freshening.go_on("spiel", fresh=True)
    scene.refuses("Karte 18 ist eben schon hinausgegangen.", who=SECOND)
    scene.late = None
    second = scene.of(SECOND)
    assert second
    assert second.next is None


def test_a_second_click_does_nothing_even_if_the_state_is_old(scene: Scene) -> None:
    scene.late = scene.state()
    scene.freshening.go_on("spiel", fresh=True)
    with pytest.raises(NotFreshableError):
        scene.freshening.go_on("spiel", fresh=True)
    assert scene.post.clearings["spiel"].id == "b-1"


def test_what_cannot_be_kept_does_not_happen(scene: Scene) -> None:
    scene.full = True
    with pytest.raises(PermissionError):
        scene.freshening.go_on("spiel", fresh=True)
    assert scene.post.clearings == {}


def test_if_the_mailbox_is_broken_nothing_is_remembered(scene: Scene) -> None:
    scene.post.broken.add("spiel")
    for fresh in (True, False):
        with pytest.raises(PermissionError):
            scene.freshening.go_on("spiel", fresh=fresh)
        assert scene.found.stage is Stage.READY


def test_nobody_is_nobody(scene: Scene) -> None:
    with pytest.raises(UnknownPersonError):
        scene.freshening.go_on("niemand", fresh=True)


# Von selbst


def test_alone_it_goes_on_with_whoever_is_ready(scene: Scene) -> None:
    scene.freshening.tend()
    assert scene.post.clearings == {}  # Voreingestellt fragt das Büro.
    scene.chooses(Mode.ALONE)
    scene.freshening.tend()
    scene.freshening.tend()
    assert scene.post.clearings["spiel"].id == "b-1"


def test_alone_it_heeds_a_reason_to_go_on_in_the_same_conversation(scene: Scene) -> None:
    scene.chooses(Mode.ALONE, 300_000)
    scene.freshening.tend()
    scene.freshening.tend()
    assert (scene.post.clearings, len(scene.words())) == ({}, 1)


def test_alone_nothing_happens_without_a_next_card_or_after_a_failure(scene: Scene) -> None:
    scene.chooses(Mode.ALONE)
    coming = scene.board.coming if scene.board else ()
    scene.at_board(coming=())
    scene.freshening.tend()
    assert scene.post.clearings == {}
    scene.at_board(coming=coming)
    scene.freshening.tend()
    scene.cleared(Outcome.TEXT)
    scene.freshening.tend()
    assert (scene.found.stage, scene.post.clearings["spiel"].id) == (Stage.FAILED, "b-1")


def test_alone_one_that_fails_does_not_stop_the_others(scene: Scene) -> None:
    scene.joins(SECOND)
    scene.at_board(
        finished=(scene.done, replace(scene.done, number=15, by=SECOND)),
        coming=(Coming(18, Meant("Spiel")), Coming(19, Meant("Spiel"))),
    )
    scene.chooses(Mode.ALONE)
    scene.post.broken.add("spiel")
    scene.freshening.tend()
    assert list(scene.post.clearings) == [SECOND]  # Karte 18 ist gleich wieder frei.
    scene.post.broken.clear()
    scene.freshening.tend()
    assert "spiel" in scene.post.clearings


# Die Leitung


def test_the_lead_starts_afresh_only_at_the_press_of_a_button(scene: Scene) -> None:
    scene.leads()
    found = scene.found
    assert (found.stage, found.card, found.next, found.keep) == (Stage.READY, None, None, None)
    scene.chooses(Mode.ALONE)
    scene.at_board(coming=(Coming(18, Meant(LEAD)),))
    scene.freshening.tend()
    assert scene.post.clearings == {}
    scene.freshening.go_on("spiel", fresh=True)
    assert scene.found.stage is Stage.RUNNING


def test_the_lead_needs_a_handover_nobody_talked_about_since(scene: Scene) -> None:
    scene.leads()
    said = Message("hafen", SUBMITTED + timedelta(minutes=1), USER, "spiel", "Und die Möwen?")
    scene.is_(messages=(replace(said, sender="grafik"),))
    assert scene.found.stage is Stage.READY
    scene.is_(messages=(said,))
    assert scene.missing == ["Seit ihrer Übergabe hast du ihr noch geschrieben."]
    scene.board = None
    assert scene.missing == ["Sie hat am Board noch keine Übergabe geschrieben."]


def test_the_lead_is_not_asked_while_the_context_is_small(scene: Scene) -> None:
    scene.leads()
    scene.freshening.go_on("spiel", fresh=True)
    scene.is_(sessions=("s-1", "s-2"), context=tokens(20_000))
    assert scene.found.stage is Stage.FRESH
    scene.is_(context=tokens(90_000))  # Sie ist wieder voll.
    assert scene.found.stage is Stage.READY
    scene.is_(fresh=None, context=tokens(20_000))
    assert scene.of("spiel") is None
