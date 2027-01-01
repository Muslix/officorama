"""Feierabend: wer Bescheid bekommt, was wem noch fehlt und wer nach Hause geht (docs/adr/0049)."""

from collections.abc import Callable, Collection
from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import Handed, Held
from officorama.board.domain.tally import EMPTY, OpenQuestion, Tally
from officorama.buero.application.commands import Commands
from officorama.buero.application.evening import Choice, Evenings, NotNowError, Plan
from officorama.buero.domain.closing import in_doubt
from officorama.buero.domain.evening import EXPIRES, MORE, Told
from officorama.buero.domain.events import USER, Message
from officorama.buero.domain.freshening import goes_alone
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.helpers import Helper, Helpers
from officorama.buero.domain.homeward import PATIENCE, Homeward, Stage
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Checkout, Condition, Office
from officorama.buero.domain.signals import Broken, Signals
from officorama.buero.domain.state import Notice, NoticeKind, Readings, State, assemble
from officorama.buero.ports.roles import UnknownPersonError
from officorama.git.domain.repository import Commit, Repository, Worktree
from officorama.shared.language import Language, Sentence, sentence, speaking
from officorama.shared.roles import LEAD
from officorama.sitzungen.domain.fit import Finding, Fit, Part
from officorama.sitzungen.domain.journal import Heard, UsedModel
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.background import Terminal
from officorama.steuerung.domain.clearing import Cleared, Outcome
from officorama.steuerung.domain.post import DeliveredError
from officorama.team.domain.team import Role, Team
from tests.unit.language import german
from tests.unit.offices import NOON, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_helpers import helper

ALL, LEADS = "Für heute ist Feierabend.", "Verteil nichts Neues mehr."
MINUTE = timedelta(minutes=1)
MAIN_TREE = Worktree("D:/Hafen", main=True)


def tree(who: str) -> Worktree:
    return Worktree(f"D:/Hafen/.claude/worktrees/{who}")


class Post(FakeMailboxes):
    """Zugestelltes lässt sich nicht zurückziehen."""

    def withdraw(self, mailbox: str, letter: str) -> tuple[str, ...]:
        if any(each.id == letter and each.delivered for each in self.boxes[mailbox].letters):
            raise DeliveredError
        return super().withdraw(mailbox, letter)


class Scene:
    """Spiel und Grafik arbeiten an einer Karte, die Leitung ist frei. Alle haben ein Terminal des
    Büros und einen eigenen Worktree."""

    def __init__(self) -> None:
        self.now: datetime = NOON
        self.office = Office("hafen", "Hafen", "D:\\Hafen")
        self.post = Post()
        self.members = {
            who: person(
                who,
                name=role,
                role=role,
                condition=Condition.WORKING,
                since=NOON - 10 * MINUTE,
                folder=f"D:\\Hafen\\.claude\\worktrees\\{who}",
                steerable=True,
                mailbox=who,
                sessions=(f"s-{who}",),
                model=UsedModel("claude-opus-5-6", None, NOON),
                terminal=Terminal(who, False, NOON, clears=True, leaves=True),
            )
            for who, role in (("leitung", LEAD), ("spiel", "Spiel"), ("grafik", "Grafik"))
        }
        for who in self.members:
            self.post.reports(who, session=f"s-{who}")
        self.is_("leitung", condition=Condition.FREE)
        self.main = MAIN_TREE
        self.trees = {who: tree(who) for who in self.members}
        self.commits: tuple[Commit, ...] = ()
        self.makers: dict[str, tuple[str, ...]] = {}
        """Je Commit, wer in seinem Worktree arbeitete."""
        self.held = {"spiel": 14, "grafik": 15}
        self.handed: dict[str, datetime] = {}
        self.board: Tally | None = EMPTY
        self.board_known = True
        self.git: datetime | None = None
        self.checked = True
        self.helpers: tuple[Helper, ...] = ()
        self.in_doubt = False
        self.not_understood: dict[str, Part] = {}
        """Bei wem Claude Code zu neu ist, und welcher Teil darum nicht stimmt."""
        roles = (Role("Spiel", "spiel"), Role("Grafik", "grafik"), Role(LEAD, "leitung"))
        self.team = Team(roles=roles)
        self.full = False
        """Auf der Platte ist kein Platz mehr."""
        self.late: State | None = None
        """Diesen Stand sieht das Büro, obwohl er schon alt ist."""
        self.secrets = 0
        self.steering = Steering(self.post, FakeEnclosures(), lambda: self.now, self._secret)
        self.commands = Commands(
            self.steering,
            lambda: (self.office,),
            lambda: tuple(self.members.values()),
            mute=lambda: [who for who, part in self.not_understood.items() if part is Part.HOOKS],
        )
        self.open()

    def open(self) -> None:
        """Startet das Büro, auch noch einmal."""
        self.evenings = Evenings(
            self,  # pyright: ignore[reportArgumentType] (mehr als `change` braucht es nicht)
            self.commands,
            lambda: self.late or self.state(),
            lambda: self.now,
            german,
            lambda: None,
        )

    def _secret(self) -> str:
        self.secrets += 1
        return f"b-{self.secrets}"

    def change(self, office: str, change: Callable[[Office], Office]) -> None:
        if self.full:
            raise PermissionError
        assert office == "hafen"
        self.office = change(self.office)

    def is_(self, who: str, **values: object) -> None:
        self.members[who] = replace(self.members[who], **values)  # pyright: ignore[reportArgumentType]

    # Was die Leute tun

    def reads(self, who: str) -> None:
        """Alles in ihrem Briefkasten ist zugestellt."""
        letters = tuple(
            each if each.delivered else replace(each, delivered=self.now)
            for each in self.post.boxes[who].letters
        )
        self.post.reports(who, letters=letters)

    def hands_over(self, who: str) -> None:
        self.handed[who] = self.now

    def is_free(self, who: str) -> None:
        self.is_(who, condition=Condition.FREE, since=self.now)

    def finishes(self, *people: str) -> None:
        """Liest, übergibt und ist frei."""
        for who in people:
            self.reads(who)
            self.now += MINUTE
            self.hands_over(who)
            self.now += MINUTE
            self.is_free(who)

    def goes(self, who: str) -> None:
        self.is_(who, condition=Condition.AWAY, since=self.now, mailbox=None, terminal=None)

    def goes_if_asked(self) -> list[str]:
        """Wen das Büro bat, dessen Sitzung endet."""
        gone = [
            who for who in self.post.leavings if self.members[who].condition is not Condition.AWAY
        ]
        for who in gone:
            self.goes(who)
        return gone

    def says(self, who: str, outcome: Outcome) -> None:
        """Das Startskript hat geantwortet."""
        self.is_(who, left=Cleared(self.post.leavings[who].id, outcome))

    # Was das Büro sieht

    def state(self) -> State:
        actors = {who: Actor(who, each.name, each.role) for who, each in self.members.items()}
        board = replace(
            self.board or EMPTY,
            held=tuple(
                Held(number, actors[who], self.handed.get(who)) for who, number in self.held.items()
            ),
            handed=tuple(Handed(actors[who], at) for who, at in self.handed.items()),
        )
        people = tuple(
            replace(each, letters=self.post.boxes[who].letters)
            for who, each in self.members.items()
        )
        trees = (self.main, *self.trees.values())
        checkout = Checkout(Repository(self.git or self.now, trees, self.commits), self.makers)
        findings = tuple(
            Finding(part, sentence("fit.hooks_silent"), frozenset({f"s-{who}"}))
            for who, part in self.not_understood.items()
        )
        readings = Readings(
            offices=(self.office,),
            people=people,
            teams={"hafen": self.team},
            checkouts={"hafen": checkout} if self.checked else {},
            boards={"hafen": board} if self.board_known else None,
            helpers=Helpers(self.helpers),
            leavings=self.evenings.leavings(),
            fit=Fit(findings=findings),
        )
        state = assemble(self.now, readings, ())
        return replace(state, closing=in_doubt(state.closing)) if self.in_doubt else state

    def way(self, who: str) -> Homeward:
        [found] = [
            each.homeward for each in self.state().offices[0].members if each.person.id == who
        ]
        assert found
        return found

    def stages(self) -> dict[str, str | None]:
        return {
            each.person.id: each.homeward.stage and each.homeward.stage.value
            for each in self.state().offices[0].members
            if each.homeward
        }

    def missing(self, who: str) -> list[str]:
        return [german(each) for each in self.way(who).missing]

    def words(self, who: str) -> list[str]:
        return [letter.text for letter in self.post.boxes[who].letters]

    def told(self, who: str) -> Told:
        assert self.office.evening
        return self.office.evening.told[who]

    # Was der Nutzer tut

    def begin(self, people: Collection[str] = (), minutes: int = 30, *, home: bool = True) -> None:
        plan = Plan(people or tuple(self.members), ALL, LEADS, minutes, home)
        self.evenings.begin("hafen", plan)

    def refuses(self, words: str, what: Callable[[], None]) -> None:
        with pytest.raises(NotNowError) as caught:
            what()
        assert words in german(caught.value.why)


@pytest.fixture
def scene() -> Scene:
    return Scene()


# Bescheid geben


def test_everyone_hears_it_directly_and_the_lead_hears_something_else(scene: Scene) -> None:
    scene.begin()
    assert {who: scene.words(who) for who in scene.members} == {
        "leitung": [LEADS],
        "spiel": [ALL],
        "grafik": [ALL],
    }
    assert scene.told("spiel").until == NOON + 30 * MINUTE


def test_only_whoever_is_ticked_hears_it(scene: Scene) -> None:
    scene.begin(["spiel"])
    assert (scene.words("spiel"), scene.words("grafik"), scene.words("leitung")) == ([ALL], [], [])
    assert scene.stages() == {"leitung": None, "spiel": "macht_fertig", "grafik": None}


def test_a_second_click_tells_nobody_twice(scene: Scene) -> None:
    scene.begin()
    scene.now += MINUTE
    scene.begin(minutes=60)
    assert scene.words("spiel") == [ALL]
    assert scene.told("spiel").until == NOON + 30 * MINUTE


def test_whoever_is_free_and_handed_over_is_not_woken(scene: Scene) -> None:
    scene.hands_over("grafik")
    scene.is_("grafik", condition=Condition.FREE)
    scene.begin(home=False)
    assert (scene.words("grafik"), scene.words("spiel")) == ([], [ALL])
    assert scene.stages()["grafik"] == "fertig"


def test_whoever_has_something_unclear_in_the_folder_hears_it_too(scene: Scene) -> None:
    for who in ("spiel", "grafik"):
        scene.hands_over(who)
        scene.is_(who, condition=Condition.FREE)
    main_and_unpushed(scene)
    scene.begin()
    assert (scene.words("spiel"), scene.words("grafik")) == ([ALL], [ALL])


def test_the_lead_hears_it_as_long_as_somebody_still_works(scene: Scene) -> None:
    scene.hands_over("leitung")
    scene.begin()
    assert scene.words("leitung") == [LEADS]


def test_if_everyone_is_done_nobody_is_woken(scene: Scene) -> None:
    for who in scene.members:
        scene.hands_over(who)
        scene.is_(who, condition=Condition.FREE)
    scene.begin()
    assert [scene.words(who) for who in scene.members] == [[], [], []]
    assert set(scene.stages().values()) == {"fertig", "macht_fertig"}  # Die Leitung geht zuletzt.
    assert scene.missing("leitung") == ["Wartet auf die anderen."]


def test_whoever_was_never_asked_anything_owes_no_handover(scene: Scene) -> None:
    scene.held = {}
    scene.is_("grafik", condition=Condition.FREE, model=None)
    assert (scene.missing("grafik"), scene.way("grafik").handed) == ([], True)


def test_without_a_lead_it_works_the_same(scene: Scene) -> None:
    del scene.members["leitung"]
    scene.begin()
    scene.finishes("spiel", "grafik")
    scene.evenings.tend()
    assert sorted(scene.goes_if_asked()) == ["grafik", "spiel"]
    scene.evenings.tend()
    assert scene.office.evening
    assert scene.office.evening.over == scene.now


def test_in_the_terminal_only_the_user_can_tell_her(scene: Scene) -> None:
    scene.is_("grafik", mailbox=None, terminal=None, steerable=False)
    scene.begin()
    assert scene.words("grafik") == []
    assert (scene.way("grafik").stage, scene.way("grafik").by_hand) == (None, True)
    scene.refuses("Tipp in ihrem Terminal /exit", lambda: _alone(scene, "grafik"))


def test_whose_hooks_are_silent_is_told_by_the_user_too(scene: Scene) -> None:
    scene.not_understood = {"grafik": Part.HOOKS}
    scene.begin()
    assert (scene.words("grafik"), scene.words("spiel")) == ([], [ALL])
    assert (scene.way("grafik").stage, scene.way("grafik").by_hand) == (None, True)
    scene.refuses("Tipp in ihrem Terminal /exit", lambda: _alone(scene, "grafik"))


def test_whoever_the_office_no_longer_understands_does_not_go(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel", "grafik")
    scene.not_understood = {"spiel": Part.STATES, "grafik": Part.HOOKS}
    scene.evenings.tend()
    assert scene.post.leavings == {}
    assert (scene.way("spiel").stage, scene.way("grafik").holds) == (
        Stage.FINISHING,
        sentence("evening.by_hand"),
    )
    scene.not_understood = {}
    scene.evenings.tend()
    assert list(scene.post.leavings) == ["spiel", "grafik"]


def _alone(scene: Scene, who: str) -> None:
    scene.hands_over(who)
    scene.is_free(who)
    scene.evenings.leave(who)


def test_nobody_to_tell_or_no_such_office_is_a_refusal(scene: Scene) -> None:
    scene.refuses("Niemand davon ist hier zu erreichen", lambda: scene.begin(["niemand"]))
    assert scene.office.evening is None
    with pytest.raises(UnknownOfficeError):
        scene.evenings.begin("werft", Plan(["spiel"], ALL, LEADS, 30, home=True))
    with pytest.raises(UnknownPersonError):
        scene.evenings.leave("niemand")


def test_what_cannot_be_kept_is_told_to_nobody(scene: Scene) -> None:
    scene.full = True
    with pytest.raises(PermissionError):
        scene.begin()
    assert scene.words("spiel") == []
    assert scene.office.evening is None


def test_whoever_cannot_be_reached_right_now_hears_it_later(scene: Scene) -> None:
    scene.post.broken = {"spiel"}
    scene.begin()
    assert "Eine Nachricht an sie ist noch nicht angekommen." in scene.missing("spiel")
    scene.post.broken = set()
    scene.evenings.tend()
    scene.evenings.tend()
    assert (scene.words("spiel"), scene.words("grafik")) == ([ALL], [ALL])


def test_after_a_restart_nobody_hears_it_twice(scene: Scene) -> None:
    """Das Büro ging zu, nachdem es geschrieben hatte und bevor es sich das merken konnte."""
    scene.begin()
    assert scene.office.evening
    spiel = replace(scene.told("spiel"), letter=None)
    scene.office = replace(scene.office, evening=scene.office.evening.telling("spiel", spiel))
    scene.open()
    scene.evenings.tend()
    assert scene.words("spiel") == [ALL]
    assert scene.told("spiel").letter == "1"


def test_whoever_died_before_hearing_it_is_not_written_to(scene: Scene) -> None:
    scene.post.broken = {"spiel"}
    scene.begin()
    scene.post.broken = set()
    scene.goes("spiel")
    scene.evenings.tend()
    assert scene.words("spiel") == []


# Fertig werden


def test_the_stages_follow_what_is_still_missing(scene: Scene) -> None:
    scene.trees["spiel"] = replace(tree("spiel"), changed=2)
    scene.begin()
    scene.reads("spiel")
    scene.is_("spiel", since=NOON + MINUTE)
    scene.now += 2 * MINUTE
    assert scene.way("spiel").stage is Stage.FINISHING
    scene.trees["spiel"] = tree("spiel")
    assert scene.way("spiel").stage is Stage.HANDING_OVER
    scene.hands_over("spiel")
    assert scene.way("spiel").stage is Stage.FINISHING  # Ihr Zug läuft noch.
    scene.is_free("spiel")
    assert (scene.way("spiel").stage, scene.missing("spiel")) == (Stage.READY, [])


def test_an_old_handover_does_not_count_after_the_message(scene: Scene) -> None:
    scene.hands_over("spiel")
    scene.hands_over("leitung")
    scene.now += MINUTE
    scene.begin()
    for who in ("spiel", "leitung"):
        scene.reads(who)
        scene.now += MINUTE
        scene.is_free(who)
    assert scene.missing("spiel") == ["Die Übergabe an Karte 14 ist älter als der Feierabend."]
    assert scene.missing("leitung") == ["Die Übergabe fehlt noch."]
    assert scene.way("spiel").stage is Stage.HANDING_OVER


def uncommitted(scene: Scene) -> None:
    scene.trees["spiel"] = replace(tree("spiel"), changed=1)


def unpushed(scene: Scene) -> None:
    scene.trees["spiel"] = replace(tree("spiel"), unpushed=1)


def no_handover(scene: Scene) -> None:
    scene.handed = {}


def works_again(scene: Scene) -> None:
    scene.is_("spiel", condition=Condition.WORKING)


def has_a_helper(scene: Scene) -> None:
    scene.helpers = (helper(1, session="s-spiel"),)


def has_mail(scene: Scene) -> None:
    scene.post.write("spiel", "Noch etwas", scene.now)


def just_got_mail(scene: Scene) -> None:
    has_mail(scene)
    scene.reads("spiel")


def signals_of(scene: Scene, broken: Broken | None = None) -> Signals:
    return Signals(scene.now, Heard(scene.now, scene.now), in_turn=False, broken=broken)


def was_torn(scene: Scene) -> None:
    signals = signals_of(scene, Broken(scene.now, "Overloaded", "server_error"))
    scene.is_("spiel", signals=signals)


def git_is_older(scene: Scene) -> None:
    scene.git = NOON


def git_never_answered(scene: Scene) -> None:
    scene.checked = False


def board_never_read(scene: Scene) -> None:
    scene.board_known = False


@pytest.mark.parametrize(
    ("happens", "words"),
    [
        (uncommitted, "eine Änderung noch nicht committet."),
        (unpushed, "noch nicht gepusht."),
        (no_handover, "an Karte 14 noch keine Übergabe"),
        (works_again, "arbeitet noch."),
        (has_a_helper, "Für sie arbeitet noch ein Helfer."),
        (has_mail, "Eine Nachricht an sie ist noch nicht angekommen."),
        (just_got_mail, "noch nicht begonnen."),
        (was_torn, "Schreib ihr, dann macht sie weiter."),
        (git_is_older, "wird noch geprüft."),
        (git_never_answered, "wird noch geprüft."),
        (board_never_read, "lässt sich gerade nicht prüfen."),
    ],
)
def test_whatever_could_get_lost_keeps_her_here(
    scene: Scene, happens: Callable[[Scene], None], words: str
) -> None:
    scene.begin()
    scene.finishes("spiel")
    assert scene.way("spiel").stage is Stage.READY
    happens(scene)
    assert any(words in each for each in scene.missing("spiel"))
    scene.evenings.tend()
    with pytest.raises(NotNowError):
        scene.evenings.leave("spiel")
    assert scene.post.leavings == {}


def test_as_long_as_the_light_is_in_doubt_nobody_goes(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    scene.in_doubt = True
    scene.evenings.tend()
    scene.refuses("lässt sich gerade nicht prüfen", lambda: scene.evenings.leave("spiel"))
    assert scene.post.leavings == {}


def test_an_open_question_at_the_board_waits_for_tomorrow(scene: Scene) -> None:
    """Die Antwort geht nicht verloren: Sie steht am Board, wenn die nächste Sitzung beginnt."""
    scene.board = replace(EMPTY, asked=(OpenQuestion(9, "Rot?", NOON, "spiel"),))
    scene.begin()
    scene.finishes("spiel")
    assert scene.way("spiel").stage is Stage.READY


def test_where_the_file_with_the_tasks_counts_the_handover_is_still_at_the_board(
    scene: Scene,
) -> None:
    scene.board = None
    scene.begin()
    scene.is_free("spiel")
    scene.reads("spiel")
    # Die alte Datei hilft niemandem mehr.
    scene.commits = (Commit("c0", scene.now, "Übergabe", ("spiel/UEBERGABE.md",)),)
    assert "Spiel hat seit dem letzten Commit keine Übergabe geschrieben." in scene.missing("spiel")
    scene.finishes("spiel")
    assert scene.missing("spiel") == []
    # Was danach kam, steht nicht darin. Das sagt schon die Ampel, einmal reicht.
    later = Commit("c2", scene.now + MINUTE, "Noch etwas", ("spiel/NOTIZ.md",))
    scene.commits = (later, *scene.commits)
    scene.now += MINUTE
    [missing] = scene.missing("spiel")
    assert "seit dem letzten Commit keine Übergabe" in missing


def test_without_a_role_nobody_asks_for_a_handover(scene: Scene) -> None:
    scene.board = None
    scene.is_("spiel", role=None, name="Aushilfe")
    scene.begin()
    scene.finishes("spiel")
    assert scene.missing("spiel") == []


def test_the_lead_needs_a_new_handover_if_the_user_wrote_since(scene: Scene) -> None:
    scene.hands_over("leitung")
    scene.now += MINUTE
    wrote = Message("hafen", scene.now, USER, "leitung", "Und der Kai?")
    scene.is_("leitung", messages=(wrote,))
    assert scene.missing("leitung") == ["Seit ihrer Übergabe hast du ihr noch geschrieben."]


def test_what_lies_in_the_main_folder_is_hers_if_nobody_else_works_there(scene: Scene) -> None:
    """Die Ampel nennt dafür die Leitung. Gehen darf trotzdem nicht, wer es liegen ließ."""
    scene.is_("spiel", folder="D:\\Hafen")
    del scene.trees["spiel"]
    scene.begin()
    scene.finishes("spiel")
    scene.main = replace(MAIN_TREE, changed=2)
    assert any("2 Änderungen noch nicht committet" in each for each in scene.missing("spiel"))


def test_the_last_one_in_the_main_folder_has_to_push(scene: Scene) -> None:
    """Die Leitung führt dort zusammen. In der Ampel gehört Ungepushtes im Hauptordner dem Team."""
    scene.is_("leitung", folder="D:\\Hafen")
    del scene.trees["leitung"]
    scene.begin()
    scene.finishes("spiel", "grafik", "leitung")
    scene.evenings.tend()
    assert sorted(scene.goes_if_asked()) == ["grafik", "spiel"]
    scene.now += PATIENCE
    scene.main = replace(MAIN_TREE, unpushed=1)
    assert scene.missing("leitung") == [
        "Leitung hat im Hauptordner einen Commit noch nicht gepusht."
    ]
    scene.evenings.tend()
    scene.refuses("noch nicht gepusht", lambda: scene.evenings.leave("leitung"))
    assert scene.goes_if_asked() == []
    scene.main = MAIN_TREE
    scene.evenings.tend()
    assert scene.goes_if_asked() == ["leitung"]


def shared_folder(scene: Scene) -> None:
    """Spiel und Grafik arbeiten im selben Ordner, und dort liegt etwas Uncommittetes."""
    scene.is_("grafik", folder=scene.members["spiel"].folder)
    del scene.trees["grafik"]
    scene.trees["spiel"] = replace(tree("spiel"), changed=1)


def shared_and_unpushed(scene: Scene) -> None:
    shared_folder(scene)
    scene.trees["spiel"] = replace(tree("spiel"), unpushed=2)


def main_and_unpushed(scene: Scene) -> None:
    for who in ("spiel", "grafik"):
        scene.is_(who, folder="D:\\Hafen")
        del scene.trees[who]
    scene.main = replace(MAIN_TREE, unpushed=2)


@pytest.mark.parametrize(
    ("happens", "words"),
    [
        (shared_folder, "eine Änderung nicht committet"),
        (shared_and_unpushed, "2 Commits nicht gepusht, die auch von anderen sein können"),
        (main_and_unpushed, "2 Commits nicht gepusht, die auch von anderen sein können"),
    ],
)
def test_what_may_be_from_others_is_for_the_user_to_decide(
    scene: Scene, happens: Callable[[Scene], None], words: str
) -> None:
    scene.begin()
    happens(scene)
    scene.finishes("spiel")
    way = scene.way("spiel")
    [unclear] = way.unclear
    assert (way.stage, way.holds) == (Stage.READY, unclear)
    assert words in german(unclear)
    scene.evenings.tend()
    assert scene.post.leavings == {}
    scene.evenings.leave("spiel")
    assert list(scene.post.leavings) == ["spiel"]


# Wer den Abend aufhält


@pytest.mark.parametrize(
    ("values", "words"),
    [
        ({"condition": Condition.WAITING_FOR_USER}, "wartet auf deine Antwort."),
        (
            {"condition": Condition.WAITING_FOR_USER, "needs_approval": True},
            "wartet auf deine Freigabe.",
        ),
        ({"condition": Condition.ON_HOLD}, "steht auf Hold."),
    ],
)
def test_whoever_waits_for_the_user_holds_the_evening_up(
    scene: Scene, values: dict[str, object], words: str
) -> None:
    scene.begin()
    scene.is_("spiel", **values)
    way = scene.way("spiel")
    assert way.stage is Stage.FINISHING
    assert way.holds
    assert words in german(way.holds)
    scene.evenings.tend()
    assert scene.post.leavings == {}


def test_a_session_that_broke_off_holds_the_evening_up(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    was_torn(scene)
    holds = scene.way("spiel").holds
    assert holds
    assert "Abgerissen" in german(holds)


def test_whoever_needs_longer_is_late_and_gets_more_time(scene: Scene) -> None:
    scene.begin()
    scene.now += 30 * MINUTE
    assert not scene.way("spiel").late
    scene.now += MINUTE
    assert scene.way("spiel").late
    scene.evenings.choose("spiel", Choice.MORE_TIME)
    assert (scene.way("spiel").late, scene.told("spiel").until) == (False, scene.now + MORE)
    scene.evenings.choose("spiel", Choice.MORE_TIME)
    assert scene.told("spiel").until == scene.now + 2 * MORE


def test_save_and_stop_is_said_once_and_takes_the_first_message_back(scene: Scene) -> None:
    scene.begin()
    scene.reads("grafik")
    for who in ("spiel", "grafik"):
        scene.now += 31 * MINUTE
        scene.evenings.choose(who, Choice.WRAP_UP)
        scene.evenings.choose(who, Choice.WRAP_UP)
    [only] = scene.words("spiel")  # Die erste lag noch da, also braucht sie niemand mehr.
    assert "Zwischenstand" in only
    assert scene.words("grafik") == [ALL, only]
    assert scene.told("spiel").asked == NOON
    scene.reads("grafik")
    scene.now += MORE + MINUTE
    scene.evenings.choose("grafik", Choice.WRAP_UP)  # Sie braucht immer noch.
    assert scene.words("grafik") == [ALL, only, only]


def test_in_an_english_office_everyone_hears_it_in_english(scene: Scene) -> None:
    """Auch, wenn der Nutzer das Büro auf Deutsch bedient."""
    scene.office = replace(scene.office, language=Language.ENGLISH)
    scene.is_("leitung", role="Lead")
    scene.begin()
    assert scene.words("leitung") == [LEADS]  # Auch „Lead“ ist die Leitung.
    scene.reads("spiel")
    scene.reads("grafik")
    scene.evenings.choose("grafik", Choice.WRAP_UP)
    say = speaking(Language.ENGLISH)
    assert scene.words("grafik") == [ALL, say(sentence("evening.wrap_up"))]
    scene.evenings.call_off("hafen")
    assert scene.words("spiel") == [ALL, say(sentence("evening.go_on"))]


def test_whoever_was_not_woken_can_still_be_asked_to_stop(scene: Scene) -> None:
    scene.hands_over("grafik")
    scene.is_("grafik", condition=Condition.FREE)
    scene.begin()
    works_again(scene)
    scene.evenings.choose("grafik", Choice.WRAP_UP)
    assert len(scene.words("grafik")) == 1


def test_without_her_nobody_waits_and_she_stays(scene: Scene) -> None:
    scene.begin()
    scene.is_("spiel", condition=Condition.WAITING_FOR_USER)
    scene.evenings.choose("spiel", Choice.WITHOUT)
    assert (scene.way("spiel").stage, scene.way("spiel").holds) == (Stage.WITHOUT, None)
    scene.finishes("grafik", "leitung")
    scene.evenings.tend()
    assert scene.goes_if_asked() == ["grafik"]
    scene.now += PATIENCE
    scene.evenings.tend()
    assert scene.goes_if_asked() == ["leitung"]
    scene.evenings.tend()
    assert scene.office.evening
    assert (scene.office.evening.over, scene.office.evening.stays) == (scene.now, ("spiel",))
    scene.evenings.tend()
    assert scene.office.evening  # Sie war schon da.


def test_the_user_can_wait_for_her_after_all(scene: Scene) -> None:
    scene.begin()
    scene.evenings.choose("spiel", Choice.WITHOUT)
    scene.evenings.choose("spiel", Choice.MORE_TIME)
    assert scene.way("spiel").stage is Stage.FINISHING


def test_there_is_nothing_to_choose_without_an_evening(scene: Scene) -> None:
    def longer() -> None:
        scene.evenings.choose("spiel", Choice.MORE_TIME)

    scene.refuses("läuft gerade kein Feierabend", longer)
    scene.begin(["grafik"])
    scene.refuses("läuft gerade kein Feierabend", longer)


# Nach Hause


def test_the_whole_evening_the_lead_goes_last(scene: Scene) -> None:
    scene.begin()
    scene.finishes("leitung", "spiel")
    assert scene.missing("leitung") == ["Wartet auf die anderen."]
    scene.now += 60 * MINUTE
    assert not scene.way("leitung").late  # An ihr liegt es nicht.
    scene.evenings.tend()
    assert scene.way("spiel").stage is Stage.LEAVING
    assert scene.goes_if_asked() == ["spiel"]
    scene.finishes("grafik")
    scene.evenings.tend()
    assert scene.goes_if_asked() == ["grafik"]
    scene.evenings.tend()
    assert scene.goes_if_asked() == []  # Vielleicht schrieb Grafik ihr eben noch.
    scene.now += PATIENCE
    scene.evenings.tend()
    assert scene.goes_if_asked() == ["leitung"]
    assert set(scene.stages().values()) == {"zu_hause"}
    scene.evenings.tend()
    assert scene.office.evening
    assert scene.office.evening.over == scene.now
    assert scene.state().closing.ready


def test_a_request_is_for_the_conversation_the_office_saw(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    scene.is_("spiel", signals=signals_of(scene))
    scene.evenings.tend()
    scene.evenings.tend()
    asked = scene.post.leavings["spiel"]
    assert (asked.session, asked.looked) == ("s-spiel", scene.now)
    assert asked.id == "b-1"  # Zweimal gebeten wird niemand.


def test_if_the_user_wanted_nobody_leaves(scene: Scene) -> None:
    scene.begin(home=False)
    scene.finishes("spiel", "grafik", "leitung")
    scene.evenings.tend()
    assert set(scene.stages().values()) == {"fertig"}
    assert scene.post.leavings == {}
    scene.evenings.leave("spiel")
    assert list(scene.post.leavings) == ["spiel"]


@pytest.mark.parametrize("read", [False, True])
def test_a_quiet_hint_keeps_nobody_from_going_home(scene: Scene, read: bool) -> None:
    """Er weckt sie nicht: Weder liest sie ihn noch, noch fängt sie seinetwegen etwas an."""
    scene.begin()
    scene.finishes("spiel", "grafik", "leitung")
    scene.commands.hint("grafik", "Der Kran klemmt.")
    if read:
        scene.reads("grafik")
    assert scene.missing("grafik") == []


def test_one_can_go_home_without_an_evening(scene: Scene) -> None:
    scene.refuses("arbeitet noch", lambda: scene.evenings.leave("spiel"))
    scene.hands_over("spiel")
    scene.is_("spiel", condition=Condition.FREE)
    scene.evenings.leave("spiel")
    scene.evenings.leave("spiel")  # Der zweite Klick kommt zu spät.
    assert scene.way("spiel").leaving
    assert scene.post.leavings["spiel"].id == "b-1"
    scene.goes("spiel")
    assert "spiel" not in scene.stages()
    with pytest.raises(UnknownPersonError):
        scene.evenings.leave("spiel")
    scene.now += PATIENCE
    scene.evenings.tend()
    assert scene.evenings.leavings() == {}


def test_what_the_script_refused_is_tried_three_times(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    for number in range(1, 4):
        scene.evenings.tend()
        assert scene.post.leavings["spiel"].id == f"b-{number}"
        scene.says("spiel", Outcome.TEXT)
    way = scene.way("spiel")
    assert way.failed
    assert (german(way.failed), way.holds) == (
        "In ihrer Eingabezeile steht ein angefangener Text.",
        way.failed,
    )
    scene.evenings.tend()
    assert scene.post.leavings["spiel"].id == "b-3"
    scene.evenings.leave("spiel")  # Der Nutzer hat nachgesehen.
    assert scene.way("spiel").leaving


def refuses_to_go(scene: Scene, *people: str, outcome: Outcome = Outcome.DIALOG) -> None:
    """Dreimal gebeten, dreimal abgelehnt."""
    scene.finishes(*people)
    for _ in range(3):
        scene.evenings.tend()
        for who in people:
            scene.says(who, outcome)


def warnings(scene: Scene) -> list[Notice]:
    return [each for each in scene.state().for_you if each.kind is NoticeKind.WARNING]


def test_if_several_stay_for_the_same_reason_the_user_hears_how_to_do_it(scene: Scene) -> None:
    scene.begin()
    refuses_to_go(scene, "spiel", "grafik")
    [notice] = warnings(scene)
    assert isinstance(notice.text, Sentence)
    words = german(notice.text)
    assert words.startswith("Spiel und Grafik gehen nicht nach Hause, alle aus demselben Grund: In")
    assert "keine freie Eingabezeile" in words
    assert "tipp dort /exit und drück die Eingabetaste" in words
    assert (notice.office, notice.person) == ("hafen", None)
    scene.now += MINUTE
    scene.evenings.tend()
    assert [each.id for each in warnings(scene)] == [notice.id]
    assert not scene.evenings.let_go("geht_nicht:anderes")
    assert scene.evenings.let_go(notice.id)
    assert warnings(scene) == []
    scene.evenings.tend()
    assert warnings(scene) == []


def test_one_alone_or_different_reasons_are_no_news_for_everyone(scene: Scene) -> None:
    """Das steht bei der Person und oben im Feierabend."""
    scene.begin()
    refuses_to_go(scene, "spiel")
    assert warnings(scene) == []
    refuses_to_go(scene, "grafik", outcome=Outcome.TEXT)
    assert scene.way("grafik").holds
    assert warnings(scene) == []


def test_as_long_as_the_office_still_tries_nobody_is_told(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel", "grafik")
    scene.evenings.tend()
    for who in ("spiel", "grafik"):
        scene.says(who, Outcome.DIALOG)
    assert warnings(scene) == []


def test_once_they_are_gone_or_it_is_called_off_there_is_nothing_to_tell(scene: Scene) -> None:
    scene.begin()
    refuses_to_go(scene, "spiel", "grafik")
    scene.goes("spiel")
    assert warnings(scene) == []
    scene.evenings.call_off("hafen")
    assert warnings(scene) == []


def test_a_session_that_stays_although_it_was_asked_says_so(scene: Scene) -> None:
    """Etwa weil Claude nach dem Worktree fragt."""
    scene.begin()
    scene.finishes("spiel")
    scene.evenings.tend()
    scene.says("spiel", Outcome.DONE)
    assert scene.way("spiel").leaving
    scene.now += PATIENCE
    failed = scene.way("spiel").failed
    assert failed
    assert "Die Session läuft noch." in german(failed)


def test_whoever_worked_again_begins_anew(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    scene.evenings.tend()
    scene.now += PATIENCE
    works_again(scene)
    scene.is_("spiel", since=scene.now)
    scene.evenings.tend()
    assert scene.evenings.leavings() == {}
    assert scene.way("spiel").failed is None


def comes_back(scene: Scene, who: str) -> None:
    """Der Nutzer setzt sie im Büro fort, in einem neuen Fenster."""
    scene.now += MINUTE
    scene.post.leavings.pop(who, None)
    scene.reads(who)
    terminal = Terminal(who, False, scene.now, clears=True, leaves=True)
    scene.is_(who, condition=Condition.FREE, since=scene.now, mailbox=who, terminal=terminal)


@pytest.mark.parametrize("seen", [True, False])
def test_whoever_the_user_brings_back_stays(scene: Scene, seen: bool) -> None:
    scene.begin()
    scene.finishes("grafik")
    scene.evenings.tend()
    assert scene.goes_if_asked() == ["grafik"]
    if seen:  # Sonst war sie so kurz weg, dass es das Büro nicht merkte.
        scene.evenings.tend()
        scene.open()
    comes_back(scene, "grafik")
    for _ in range(3):
        scene.evenings.tend()
        assert scene.post.leavings == {}
        scene.now += PATIENCE
    assert (scene.way("grafik").stage, scene.way("grafik").leaving) == (Stage.WITHOUT, False)
    scene.evenings.choose("grafik", Choice.MORE_TIME)
    scene.evenings.tend()
    assert list(scene.post.leavings) == ["grafik"]


def test_whoever_died_and_comes_back_hears_nothing_until_the_user_waits_again(
    scene: Scene,
) -> None:
    scene.post.broken = {"spiel"}
    scene.begin()
    scene.goes("spiel")
    scene.evenings.tend()
    scene.post.broken = set()
    comes_back(scene, "spiel")
    scene.evenings.tend()
    assert scene.words("spiel") == []
    assert "Eine Nachricht an sie ist noch nicht angekommen." not in scene.missing("spiel")
    scene.evenings.choose("spiel", Choice.MORE_TIME)
    assert scene.words("spiel") == [ALL]


def test_shortly_after_the_start_nobody_counts_as_gone(scene: Scene) -> None:
    scene.held = {}
    scene.begin()
    spiel = scene.members.pop("spiel")
    scene.in_doubt = True
    scene.evenings.tend()
    assert not scene.told("spiel").gone
    scene.members["spiel"] = spiel
    scene.evenings.tend()
    assert scene.way("spiel").stage is Stage.FINISHING


def test_an_old_script_cannot_end_her_and_that_holds_nobody_else(scene: Scene) -> None:
    scene.is_("spiel", terminal=Terminal("spiel", False, NOON, clears=True))
    scene.begin()
    scene.finishes("spiel", "grafik", "leitung")
    holds = scene.way("spiel").holds
    assert holds
    assert "Tipp in ihrem Terminal /exit" in german(holds)
    scene.evenings.tend()
    assert list(scene.post.leavings) == ["grafik"]


def test_if_one_cannot_be_asked_the_others_still_go(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel", "grafik")
    scene.post.broken = {"spiel"}
    scene.evenings.tend()
    assert list(scene.post.leavings) == ["grafik"]


def test_whoever_died_without_a_handover_says_so(scene: Scene) -> None:
    scene.begin()
    scene.reads("spiel")
    uncommitted(scene)
    scene.goes("spiel")
    assert scene.way("spiel").stage is Stage.HOME
    said = scene.missing("spiel")
    assert said == [
        "Spiel hat im Worktree spiel eine Änderung noch nicht committet.",
        "Die Übergabe fehlt noch.",
    ]
    assert not scene.state().closing.ready


# Doch weitermachen, Neustart und der nächste Tag


def test_carrying_on_is_told_to_everyone_who_heard_of_it(scene: Scene) -> None:
    scene.hands_over("grafik")
    scene.is_("grafik", condition=Condition.FREE)
    scene.begin()
    scene.reads("spiel")
    scene.evenings.call_off("hafen")
    scene.evenings.call_off("hafen")
    assert scene.office.evening is None
    [_, on] = scene.words("spiel")
    assert "Doch kein Feierabend" in on
    assert (scene.words("leitung"), scene.words("grafik")) == ([], [])  # Sie hörten nie davon.


@pytest.mark.parametrize("arrives", [True, False])
def test_carrying_on_reaches_whoever_read_only_the_first_message(
    scene: Scene, arrives: bool
) -> None:
    """Etwa auf Hold: Die zweite liegt noch da oder kam nie an."""
    scene.begin()
    scene.reads("grafik")
    scene.post.broken = set() if arrives else {"grafik"}
    scene.evenings.choose("grafik", Choice.WRAP_UP)
    scene.post.broken = set()
    scene.open()
    scene.evenings.call_off("hafen")
    [first, on] = scene.words("grafik")
    assert first == ALL
    assert "Doch kein Feierabend" in on


def test_carrying_on_is_no_news_for_whoever_read_neither_message(scene: Scene) -> None:
    scene.begin()
    scene.evenings.choose("grafik", Choice.WRAP_UP)
    scene.evenings.call_off("hafen")
    assert scene.words("grafik") == []


def test_carrying_on_is_no_news_for_whoever_was_not_ticked(scene: Scene) -> None:
    scene.begin(["spiel"])
    scene.reads("spiel")
    scene.evenings.call_off("hafen")
    assert (len(scene.words("spiel")), scene.words("grafik")) == (2, [])


def test_carrying_on_keeps_whoever_was_about_to_leave(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel", "grafik")
    scene.evenings.tend()
    scene.goes("grafik")
    scene.evenings.call_off("hafen")
    assert scene.evenings.leavings() == {}
    # Die Nachricht liegt vor dem Startskript da, dann tippt es nichts mehr (`clearing.py`).
    assert len(scene.words("spiel")) == 2
    assert len(scene.words("grafik")) == 1


def test_carrying_on_keeps_whoever_was_done_and_never_heard_of_it(scene: Scene) -> None:
    """Für sie gibt es keine Nachricht, die das Startskript aufhielte."""
    scene.hands_over("grafik")
    scene.is_("grafik", condition=Condition.FREE)
    scene.begin()
    scene.evenings.tend()
    assert list(scene.post.leavings) == ["grafik"]
    scene.open()  # Auch ein neues Büro weiß von der Bitte.
    scene.evenings.call_off("hafen")
    assert (scene.post.leavings, scene.words("grafik")) == ({}, [])


def test_if_a_request_cannot_be_taken_back_the_evening_goes_on(scene: Scene) -> None:
    scene.begin()
    scene.reads("spiel")
    scene.post.broken = {"grafik"}
    with pytest.raises(PermissionError):
        scene.evenings.call_off("hafen")
    assert scene.office.evening
    assert scene.words("spiel") == [ALL]


def test_carrying_on_reaches_whom_the_office_forgot_about(scene: Scene) -> None:
    scene.begin()
    scene.reads("spiel")
    assert scene.office.evening
    spiel = replace(scene.told("spiel"), letter=None)
    scene.office = replace(scene.office, evening=scene.office.evening.telling("spiel", spiel))
    scene.open()
    scene.evenings.call_off("hafen")
    assert len(scene.words("spiel")) == 2


def test_a_new_office_goes_on_where_the_old_one_stopped(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    scene.open()
    scene.evenings.tend()
    assert list(scene.post.leavings) == ["spiel"]
    assert scene.told("spiel").asked == NOON


def test_after_it_is_over_the_first_newcomer_begins_a_new_day(scene: Scene) -> None:
    scene.begin()
    for who in scene.members:
        scene.goes(who)
    scene.evenings.tend()
    assert scene.office.evening
    assert scene.office.evening.over
    scene.refuses("kein Feierabend", lambda: scene.evenings.choose("spiel", Choice.MORE_TIME))
    scene.is_("spiel", condition=Condition.WORKING, mailbox="spiel")
    scene.evenings.tend()
    assert scene.office.evening is None


def test_after_it_is_over_it_can_be_closed_or_begun_again(scene: Scene) -> None:
    scene.begin()
    for who in scene.members:
        scene.goes(who)
    scene.evenings.tend()
    letters = scene.words("spiel")
    scene.now += MINUTE
    scene.is_("spiel", condition=Condition.WORKING, mailbox="spiel")
    scene.begin(["spiel"])
    assert scene.words("spiel") == [*letters, ALL]
    scene.goes("spiel")
    scene.evenings.tend()
    scene.evenings.call_off("hafen")
    assert (scene.office.evening, scene.words("spiel")) == (None, [*letters, ALL])


def test_an_office_closed_meanwhile_opens_again_without_its_evening(scene: Scene) -> None:
    scene.begin()
    letters = scene.words("spiel")
    scene.office = Office("hafen", "Hafen", "D:\\Hafen")  # Geschlossen und wieder eröffnet.
    scene.evenings.closed("hafen")
    scene.now += MINUTE
    scene.begin()
    assert scene.words("spiel") == [*letters, ALL]
    assert scene.office.evening
    assert scene.office.evening.begun == scene.now


def test_a_forgotten_evening_sends_nobody_home_the_next_day(scene: Scene) -> None:
    scene.begin()
    scene.finishes("spiel")
    scene.now = NOON + EXPIRES + MINUTE
    scene.evenings.tend()
    assert (scene.office.evening, scene.post.leavings) == (None, {})


def test_an_old_state_decides_nothing(scene: Scene) -> None:
    before = scene.state()
    scene.begin()
    scene.late = before
    scene.evenings.tend()
    assert scene.words("spiel") == [ALL]
    assert scene.office.evening


def test_if_nothing_can_be_kept_the_next_round_tries_again(scene: Scene) -> None:
    scene.begin()
    for who in scene.members:
        scene.goes(who)
    scene.full = True
    scene.evenings.tend()
    scene.full = False
    scene.evenings.tend()
    assert scene.office.evening
    assert scene.office.evening.over


def test_without_an_evening_there_is_nothing_to_tend(scene: Scene) -> None:
    scene.evenings.tend()
    assert scene.post.leavings == {}


def test_a_message_the_user_takes_back_takes_her_out(scene: Scene) -> None:
    scene.evenings.withdrawn("spiel", "1")
    scene.begin(["spiel", "grafik"])
    scene.evenings.withdrawn("spiel", "9")
    assert scene.told("spiel")
    for who in ("spiel", "grafik"):
        letter = scene.told(who).letter
        assert letter
        scene.evenings.withdrawn(who, letter)
        assert scene.way(who).stage is None
    assert scene.office.evening is None


def test_taking_back_the_second_message_leaves_the_first(scene: Scene) -> None:
    scene.begin()
    scene.reads("grafik")
    scene.evenings.choose("grafik", Choice.WRAP_UP)
    letter = scene.told("grafik").letter
    assert letter
    scene.post.withdraw("grafik", letter)
    scene.evenings.withdrawn("grafik", letter)
    scene.evenings.tend()
    assert (scene.way("grafik").stage, scene.words("grafik")) == (Stage.HANDING_OVER, [ALL])
    scene.evenings.choose("grafik", Choice.WRAP_UP)  # Er überlegt es sich noch einmal.
    assert len(scene.words("grafik")) == 2
    scene.evenings.call_off("hafen")
    [_, on] = scene.words("grafik")
    assert "Doch kein Feierabend" in on


def test_nobody_starts_the_next_card_on_their_own_in_the_evening(scene: Scene) -> None:
    from tests.unit.test_freshening import Scene as Card

    card = Card()
    office = replace(card.office, freshness=OfficeFreshness(Mode.ALONE))
    assert goes_alone(card.members["spiel"], office, card.found)
    scene.begin()
    during = replace(office, evening=scene.office.evening)
    assert not goes_alone(card.members["spiel"], during, card.found)
