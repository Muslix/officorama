"""Die Vorführung: ein erfundener Tag, der für jede Sekunde ausrechnet, was die Quellen liefern."""

import math
import time
from collections.abc import Callable, Collection, Iterable, Iterator, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from functools import partial
from pathlib import Path, PureWindowsPath

from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Column
from officorama.board.domain.dispatch import Out
from officorama.board.domain.meetings import last_held
from officorama.board.domain.refusals import RefusedError
from officorama.buero.adapters.board_safety import BoardSafety
from officorama.buero.adapters.demo_board import (
    DemoBoard,
    ScriptedBoards,
    conclude,
    decide_as_lead,
    filled_board,
    hand_over,
    has_read_the_rules,
    hold_earlier_meetings,
    take_card,
)
from officorama.buero.adapters.demo_branches import (
    MAIN,
    DemoBranches,
    DemoRepository,
    commit_id,
)
from officorama.buero.adapters.demo_catching_up import CaughtUp, DemoCatchingUp
from officorama.buero.adapters.demo_days import DemoDays
from officorama.buero.adapters.demo_desks import demo_desks
from officorama.buero.adapters.demo_diagnosis import (
    UPDATED,
    DemoFit,
    demo_crash,
    demo_diagnostics,
)
from officorama.buero.adapters.demo_first_start import DemoFirstStart, Lacks
from officorama.buero.adapters.demo_founding import DemoProjects
from officorama.buero.adapters.demo_fresh import DemoFresh, Emptied
from officorama.buero.adapters.demo_grounds import DemoGrounds
from officorama.buero.adapters.demo_helpers import demo_helpers
from officorama.buero.adapters.demo_merging import DemoMerger
from officorama.buero.adapters.demo_offices import DemoOffices
from officorama.buero.adapters.demo_post import STEP, DemoPost, Order
from officorama.buero.adapters.demo_safety import demo_guard
from officorama.buero.adapters.demo_script import (
    Script,
    ScriptAlert,
    ScriptChoice,
    ScriptLimit,
    ScriptLoad,
    ScriptOffice,
    ScriptOfficeAlert,
    ScriptOverlap,
    ScriptPast,
    ScriptPerson,
    ScriptReview,
    ScriptSpent,
    ScriptTeam,
    Step,
    What,
    load_script,
    without_board,
)
from officorama.buero.adapters.demo_settings import DemoAutostart, DemoLanguage, DemoSettings
from officorama.buero.adapters.demo_sheet import DemoSheets
from officorama.buero.adapters.demo_slim import demo_slimmer
from officorama.buero.adapters.demo_starts import FRESH_CONTEXT, DemoStarts
from officorama.buero.adapters.demo_talk import DemoTalks, Talk, minutes, talk_of
from officorama.buero.adapters.demo_terminals import DemoTerminals, DemoWindows
from officorama.buero.adapters.demo_versions import demo_updating
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.domain.alarms import (
    all_colliding,
    broken_main,
    crashed,
    left_behind,
    nobody_here,
    outlived,
    outlived_rule_files,
    too_large,
)
from officorama.buero.domain.beginnings import Grown, Start, StartFile
from officorama.buero.domain.bringing import WHOLE, Outlived, outlived_rules
from officorama.buero.domain.connection import Contacts, heard
from officorama.buero.domain.day_end import DayEnds
from officorama.buero.domain.doing import ON_HOLD, THINKS, stopping
from officorama.buero.domain.events import (
    USER,
    Arrival,
    Departure,
    Event,
    MeetingBegins,
    Message,
    TaskDone,
)
from officorama.buero.domain.load_hour import KEPT
from officorama.buero.domain.offers import Crew, crews_of
from officorama.buero.domain.offices import UnknownOfficeError, office_of
from officorama.buero.domain.overlaps import clashes
from officorama.buero.domain.patrol import Patrol
from officorama.buero.domain.places import Guest, SeatPlan, arranged, brought, carried
from officorama.buero.domain.readings import (
    Activity,
    Alert,
    Alerts,
    Boards,
    Checkout,
    Checkouts,
    Condition,
    Desk,
    Fresh,
    GodotPlaces,
    Limit,
    Limits,
    Load,
    Machine,
    NamedLoad,
    Offices,
    Pause,
    People,
    Person,
    Places,
    Program,
    Relief,
    Teams,
    Usage,
)
from officorama.buero.domain.roles import known_role, role_by_name
from officorama.buero.domain.seating import seat
from officorama.buero.domain.spending import (
    Baseline,
    CardSpending,
    Consumption,
    Former,
    OfficeSpending,
    Span,
    Spending,
    newest,
)
from officorama.buero.domain.starting import Earlier
from officorama.buero.domain.taking_along import LeftInFile, OldFiles
from officorama.buero.ports.alerts import Acknowledgements, UnknownAlertError
from officorama.buero.ports.controls import Controls
from officorama.buero.ports.day_ends import DayEndMemory
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.patrol import PatrolMemory
from officorama.buero.ports.places import Floor
from officorama.buero.ports.reliefs import Reliefs
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import Reading, Sources
from officorama.buero.ports.starts import Starts
from officorama.diagnose.domain.trouble import Crash
from officorama.git.domain.repository import Commit, Overlap, Repository, Strand, Touched, Worktree
from officorama.last.domain.programs import CODEX, HELPERS
from officorama.shared.language import Language, Sentence, catalogues, sentence, speaking
from officorama.shared.roles import as_here
from officorama.sitzungen.domain.journal import Context, UsedModel
from officorama.steuerung.domain.inquiry import (
    AnsweredError,
    Inquiry,
    Option,
    Reply,
    answers,
)
from officorama.steuerung.domain.inquiry import Question as Asked
from officorama.steuerung.domain.launch import NoWindowError, StillRunningError, board_command
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.post import (
    DeliveredError,
    Letter,
    NotSteerableError,
    Post,
    lies_too_long,
)
from officorama.steuerung.domain.slim import Extra
from officorama.team.domain.old_handovers import NAME as OLD_NAME
from officorama.team.domain.team import (
    Check,
    Job,
    Leftover,
    Note,
    Review,
    Role,
    Speech,
    Team,
)
from officorama.team.domain.team import Former as FormerRounds

SCRIPT = Path(__file__).parents[4] / "vorfuehrung" / "arbeitstag.json"
AFTER_COMPACTION = 45_000
"""So viele Tokens bleiben nach einer Zusammenfassung im Kontext."""
CACHE_WARM = timedelta(hours=1)
READING = 0.5
"""Sekunden zwischen zwei Lesungen einer Quelle."""

_VERSIONS = {
    "opus": "claude-opus-5-6",
    "sonnet": "claude-sonnet-5-6",
    "haiku": "claude-haiku-5-5",
    "fable": "claude-fable-5-2",
}
"""Was Claude Code an diesem Tag hinter den Namen fände."""

_ACTIVITIES = {activity.value: activity for activity in Activity}
_CONDITIONS = {
    What.ASKS: Condition.WAITING_FOR_USER,
    What.NEEDS_APPROVAL: Condition.WAITING_FOR_USER,
    What.STAYS_SILENT: Condition.WAITING_FOR_USER,
    What.HOLDS: Condition.ON_HOLD,
    What.RESTS: Condition.FREE,
    What.ARRIVES: Condition.FREE,
    What.LEAVES: Condition.AWAY,
}


_NEWS = {What.WRITES_TO, What.MEETING_BEGINS, What.FINISHES, What.COMMITS}
"""Davon steht jedes im Verlauf, am Zustand ändert es nichts."""
_ASIDE = {
    What.BLENDER_STARTS,
    What.BLENDER_ENDS,
    What.CODEX_STARTS,
    What.CODEX_ENDS,
    What.PUSHES,
    What.CLICKS_INTO,
}
"""Davon weiß der Verlauf nichts."""

type _Seating = tuple[SeatPlan, dict[str, Guest]]


@dataclass(slots=True)
class _Actor:
    """Eine Person an einer Stelle des Tages."""

    script: ScriptPerson
    compactions: int
    context: float
    full_at: int | None
    condition: Condition = Condition.AWAY
    activity: Activity = Activity.NOTHING
    sentence: str | Sentence = ""
    since: float = 0.0
    needs_approval: bool = False
    silent: bool = False
    """Ihr Terminal ist offen, aber eine Sitzung ist sie noch nicht."""
    marked: float | None = None
    """Seit wann in ihrem Terminal etwas markiert ist."""
    asks: tuple[Asked, ...] = ()
    """Was sich davon im Büro beantworten lässt."""
    seen: bool = False
    blender: bool = False
    codex: bool = False
    tidied: float | None = None
    """Wann sie heute zuletzt etwas löschte."""
    worked: float = 0.0
    """Sekunden Arbeit heute, je Sekunde eine Antwort."""
    came: float = 0.0
    pause: Pause | None = None
    order: Order | None = None
    """Was der Nutzer zuletzt gedrückt hat."""

    @property
    def steerable(self) -> bool:
        return self.script.steerable and self.condition is not Condition.AWAY and not self.silent

    @property
    def answered(self) -> bool:
        """Wer eben erst gestartet ist, hat heute noch nichts geantwortet."""
        return self.worked > 0 or self.script.spent.today > 0

    @property
    def takes(self) -> float | None:
        """Nach wie vielen Sekunden eine Nachricht ankommt; `None`, solange sie warten muss."""
        if self.pause or self.condition is Condition.WAITING_FOR_USER:
            return None
        return 0 if self.condition is Condition.FREE else STEP


@dataclass(slots=True)
class _Tree:
    """Was in einem Worktree liegt. Der ohne Namen ist der Hauptordner."""

    changed: list[Step] = field(default_factory=list[Step])
    unpushed: int = 0


@dataclass(slots=True)
class _Scene:
    actors: dict[str, _Actor]
    godot: list[str | None]
    trees: dict[str | None, _Tree]
    commits: list[tuple[Step, tuple[str, ...]]] = field(
        default_factory=list[tuple[Step, tuple[str, ...]]]
    )
    """Mit dem, was sich darin unter `docs` ändert."""
    handed: list[Step] = field(default_factory=list[Step])
    """Womit jemand seine Übergabe ans Board schrieb."""


class Day:
    def __init__(self, script: Script, lacks: Lacks | None = None) -> None:
        """`lacks`: Es ist der erste Start, und das fehlt noch."""
        self._script = script
        self._roles: dict[str, str] = {}
        """Vom Nutzer gegeben. Gilt bis zum Ende des Programms."""
        self._places: dict[str, Mapping[str, Desk]] = {}
        """Je Büro, was zuletzt galt, wie in `plaetze.json`."""
        self._reliefs: dict[tuple[int, str], Relief] = {}
        """Je Tag und Person. Am nächsten Tag beginnt alles von vorn."""
        self._fresh = DemoFresh()
        self._post = DemoPost(self.time)
        self._understood: set[str] = set()
        """Zu diesen Warnungen hat der Nutzer „Verstanden“ gesagt."""
        self.crash: Crash | None = None
        """So endete das Büro in der Vorführung beim vorigen Mal."""
        self._starts = DemoStarts(script)
        self.on_handover: Callable[[str, Actor, str], None] = lambda _, __, ___: None
        """Diese Person in diesem Büro schreibt diese Übergabe ans Board."""
        self._due: dict[tuple[str, str], tuple[float, str]] = {}
        """Je Person und Nachricht, nach der sie übergibt, wann welche Übergabe am Board steht."""
        self.on_meeting: Callable[[str, Actor], None] = lambda _, __: None
        """Diese Person in diesem Büro trägt ein, was beim Meeting herauskam."""
        self._concluding: dict[tuple[str, str], float] = {}
        """Je Person und Nachricht, mit der sie das Meeting übernahm, wann sie damit fertig ist."""
        self._handed: set[tuple[str, str]] = set()
        """Nach diesen Nachrichten steht ihre Übergabe schon bevor oder da."""
        self.on_next: Callable[[str, Actor, int], None] = lambda _, __, ___: None
        """Diese Person in diesem Büro nimmt diese Karte."""
        self.contacts: Callable[[], Contacts] = dict
        """Was das erfundene Forgejo sagt."""
        self.outlived: Callable[[str, float], Outlived | None] = lambda _, __: None
        """Welche Dateien dieses Büros niemand mehr braucht, weil ihre Regeln am Board stehen."""
        self.rules_taken: Callable[[str], bool] = lambda _: False
        """Ob die Arbeitsregeln dieses Büros schon am Board stehen."""
        self.projects = DemoProjects(
            {row.folder: row.files for row in (*script.recent, *script.offices)}
        )
        self.attached = DemoOffices(
            script,
            self.projects.proposed,
            opened=lacks is None,
            recent=lacks is not Lacks.FOLDERS,
        )
        self.first_start = DemoFirstStart(self.attached, lacks)
        self.settings = DemoSettings(self.attached)
        self.windows = DemoWindows(self.settings)
        self.scripted_boards = ScriptedBoards(script, self.time)
        self.merged: dict[str, dict[str, Commit]] = {}
        """Je Büro und Branch, was der Nutzer zusammenführen ließ."""
        self._catching = DemoCatchingUp()

    @property
    def duration(self) -> int:
        return self._script.duration

    @property
    def past(self) -> tuple[ScriptPast, ...]:
        return self._script.past

    def time(self, elapsed: float) -> datetime:
        """Jeder Durchlauf ist der nächste Tag, damit die Uhr nie zurückspringt."""
        day, second = divmod(elapsed, self.duration)
        return self._script.begin + timedelta(days=day, seconds=second * self._script.time_lapse)

    def events(self, after: float, until: float) -> tuple[Event, ...]:
        """Alles, was nach `after` und bis einschließlich `until` geschieht."""
        found: list[Event] = []
        for day in range(int(after // self.duration), int(until // self.duration) + 1):
            for office in self._staffed(day):
                for step in office.steps:
                    moment = day * self.duration + step.second
                    if after < moment <= until:
                        found.extend(self._event(office, step, self.time(moment)))
        return tuple(found)

    def changes(self, day: int) -> frozenset[int]:
        """In diesen Sekunden des Tages ändert sich etwas, das im Verlauf steht. In jeder anderen
        sähe er dasselbe wie in der davor."""
        offices, start = self._staffed(day), day * self.duration
        alerts = [
            *self._script.alerts,
            *(row for each in offices for row in (*each.alerts, *each.grown, *each.overlaps)),
            *(row for each in offices for row in (*each.left_in_files, *each.old_files)),
        ]
        return frozenset(
            (
                UPDATED,
                *(second for office in offices for second in _turns(office.steps)),
                *(second for row in alerts for second in (row.since, row.until)),
                *(row.since for each in offices if each.board for row in each.board.moves),
                *(math.ceil(stands - start) for stands in self._post.stands()),
            )
        )

    def _staffed(self, day: int) -> Sequence[ScriptOffice]:
        """Die Büros mit allen, die an diesem Tag kommen, auch den vom Nutzer gestarteten."""
        return self._starts.offices(self.attached.offices(), day)

    def arrived(self, elapsed: float) -> tuple[Event, ...]:
        """Was der Nutzer aus dem Büro schrieb und seit dem letzten Mal ankam."""
        arrived = self._post.arrived()
        return tuple(
            _heard(office, person, letter)
            for person, letter in arrived
            for office in self._staffed(int(elapsed // self.duration))
            if person in {_id(office, key) for key in office.people}
        )

    def _event(self, office: ScriptOffice, step: Step, at: datetime) -> Iterable[Event]:
        person = _id(office, step.who)
        match step.what:
            case What.ARRIVES | What.STAYS_SILENT:
                yield Arrival(office.id, at, person)
            case What.LEAVES:
                yield Departure(office.id, at, person)
            case What.WRITES_TO:
                yield Message(office.id, at, person, _id(office, step.to), step.sentence)
            case What.FINISHES:
                for card in office.board.cards if office.board else ():
                    if card.number == int(step.task):
                        yield TaskDone(office.id, at, person, card.title)
            case What.MEETING_BEGINS:
                yield MeetingBegins(office.id, at)
            case _:
                pass

    def offices(self, _elapsed: float) -> Offices:
        return self.attached.offices()

    def give_role(self, person: str, role: str | None) -> None:
        self._look_for(person)
        self._roles = {key: given for key, given in self._roles.items() if key != person}
        if role:
            self._roles[person] = known_role(role)
        self._reliefs = {
            key: each
            for key, each in self._reliefs.items()
            if key[1] != person or (each.relieved and not role)
        }

    def relief(self, person: str, elapsed: float) -> Relief | None:
        self._look_for(person)
        return self._reliefs.get((int(elapsed // self.duration), person))

    def note_relief(self, person: str, relief: Relief | None, elapsed: float) -> None:
        self._look_for(person)
        key = int(elapsed // self.duration), person
        others = {known: each for known, each in self._reliefs.items() if known != key}
        self._reliefs = others | ({key: relief} if relief else {})

    def fresh(self, person: str, elapsed: float) -> Fresh | None:
        self._look_for(person)
        return self._fresh.note(int(elapsed // self.duration), person)

    def note_fresh(self, person: str, fresh: Fresh | None, elapsed: float) -> None:
        self._look_for(person)
        self._fresh.remember(int(elapsed // self.duration), person, fresh)

    def _look_for(self, person: str) -> None:
        scripted = {_id(office, key) for office in self._script.offices for key in office.people}
        if person not in scripted | {f"{office}-{key}" for office, key in self._starts.everybody()}:
            raise UnknownPersonError

    def last_held(self) -> Mapping[str, Mapping[str, date]]:
        """Nach den Sitzungen, die sich fortsetzen lassen."""
        begin = self._script.begin
        return {
            office.id: {
                row.role: (begin - timedelta(hours=row.hours_ago)).date()
                for row in reversed(office.earlier.values())  # Das Neueste zuletzt, das bleibt.
            }
            for office in self._script.offices
        }

    def steerable(self, elapsed: float) -> tuple[str, ...]:
        return tuple(
            _id(office, key)
            for office, scene in self._scenes(elapsed)
            for key, actor in scene.actors.items()
            if actor.steerable
        )

    def running(self, elapsed: float) -> frozenset[str]:
        """Eine Sitzung heißt hier wie ihre Person."""
        return frozenset(
            person.id for person in self.people(elapsed) if person.condition is not Condition.AWAY
        )

    def earlier(self, folder: str, elapsed: float) -> tuple[Earlier, ...]:
        """Wer heute schon hier war und ging, dann die aus dem Drehbuch."""
        start = self.time(elapsed - elapsed % self.duration)
        gone = [
            Earlier(
                person.id,
                person.folder,
                person.since,
                person.title,
                person.own_role,
                person.model.name if person.model else "",
            )
            for person in self.people(elapsed)
            if person.condition is Condition.AWAY and _inside(person.folder, folder)
        ]
        before = [
            Earlier(
                _id(office, key),
                office.folder,
                start - timedelta(hours=row.hours_ago),
                row.title,
                row.role,
                _version(row.model),
            )
            for office in self._script.offices
            if office.folder == folder
            for key, row in office.earlier.items()
        ]
        known = {each.id for each in gone} | self.running(elapsed)
        gone.sort(key=lambda each: each.last, reverse=True)
        return (*gone, *(each for each in before if each.id not in known))

    def start(
        self,
        folder: str,
        model: ModelChoice,
        name: str | None,
        resume: str | None,
        task: str | None,
        elapsed: float,
        assignment: str = "",
    ) -> str:
        """Liefert, wer da kommt."""
        if resume in self.running(elapsed):
            raise StillRunningError
        office = office_of(folder, self.attached.offices())
        if office is None:
            raise UnknownOfficeError
        key = resume.removeprefix(f"{office.id}-") if resume else None
        crew = self._crews(elapsed)[office.id]
        role = role_by_name(name or "", crew.names)
        runs = ScriptChoice(modell=model.model, aufwand=model.effort)
        person = ScriptPerson(
            name=name or "",
            rolle=role,
            titel="",
            zusammenfassungen=0,
            kontext=FRESH_CONTEXT,
            steuerbar=True,
            verbrauch=ScriptSpent(),
            laeuft_mit=runs,
            worktree=_worktree(folder, office.folder),
        )
        for scripted in self._staffed(int(elapsed // self.duration)):
            if scripted.id == office.id and key in scripted.people:
                known = scripted.people[key]
                more = {"steerable": True, "name": name or known.name, "runs": runs}
                person = known.model_copy(update=more)
            elif scripted.id == office.id and key in scripted.earlier:
                person = person.model_copy(update={"title": scripted.earlier[key].title})
        started = self._starts.start(office.id, key, person, elapsed, takes_over=task is not None)
        self.windows.started(f"{office.id}-{started}")
        if assignment:
            self._post.write(f"{office.id}-{started}", assignment, (), math.ceil(elapsed))
        if resume:  # Ihr altes Fenster ist zu, die Rolle hat sie wieder.
            self.note_relief(resume, None, elapsed)
            self.note_fresh(resume, None, elapsed)
        return f"{office.id}-{started}"

    def show(self, session: str, elapsed: float) -> bool:
        """Was der Nutzer selbst gestartet hat, liegt als Reiter in einem einzigen Fenster."""
        people = {
            person.id: person
            for person in self.people(elapsed)
            if person.condition is not Condition.AWAY
        }
        if session not in people:
            raise NoWindowError
        by_hand = [each.id for each in people.values() if not (each.steerable or each.terminal)]
        return session in by_hand and len(by_hand) > 1

    def enclose(self, file: str, data: bytes, elapsed: float) -> str:
        return self._post.enclose(file, data, elapsed)

    def write(self, person: str, text: str, elapsed: float, enclosures: Sequence[str] = ()) -> str:
        self._steered(person, elapsed)
        return self._post.write(person, text, enclosures, elapsed)

    def hint(self, person: str, text: str, elapsed: float) -> str:
        self._steered(person, elapsed)
        return self._post.write(person, text, (), elapsed, quiet=True)

    def is_delivered(self, person: str, letter: str) -> bool:
        return self._post.is_delivered(person, letter)

    def withdraw(self, person: str, letter: str, elapsed: float) -> None:
        self._steered(person, elapsed)
        if any(letter == each.id for each in _letters(person, self._today(elapsed))):
            raise DeliveredError
        self._post.withdraw(person, letter)

    def answer(self, person: str, inquiry: str, replies: Sequence[Reply], elapsed: float) -> None:
        actor = self._steered(person, elapsed)
        open_ = _inquiry_id(elapsed - elapsed % self.duration, actor)
        if not actor.asks or inquiry != open_:
            raise AnsweredError
        answers(actor.asks, replies)
        self._post.answer(person, inquiry, elapsed)

    def hold(self, person: str, elapsed: float) -> None:
        """Das Drehbuch läuft darunter weiter: Nachrichten und fertige Aufgaben kommen trotzdem."""
        actor = self._steered(person, elapsed)
        if actor.order is None or not actor.order.hold:
            rests = actor.condition in {Condition.FREE, Condition.ON_HOLD}
            stands = elapsed if rests else elapsed + STEP
            self._post.press(person, Order(hold=True, at=elapsed, stands=stands))

    def release(self, person: str, elapsed: float) -> None:
        self._steered(person, elapsed)
        self._post.press(person, Order(hold=False, at=elapsed, stands=elapsed))

    def clear(self, person: str, afterwards: str | None, elapsed: float) -> str:
        self._steered(person, elapsed)
        return self._fresh.empty(person, afterwards, elapsed)

    def leave(self, person: str, elapsed: float) -> str:
        self._starts.leave(*self._place(person, elapsed), elapsed)
        return f"gehen-{elapsed}"

    def stay(self, person: str, elapsed: float) -> None:
        self._starts.stay(*self._place(person, elapsed), elapsed)

    def unmark(self, person: str, marking: str, elapsed: float) -> None:
        self._steered(person, elapsed)
        self.windows.unmark(person, marking)

    def _place(self, person: str, elapsed: float) -> tuple[str, str]:
        """Ihr Büro und ihr Schlüssel dort."""
        office, key, _ = self._found(person, elapsed)
        return office, key

    def _steered(self, person: str, elapsed: float) -> _Actor:
        return self._found(person, elapsed)[2]

    def _found(self, person: str, elapsed: float) -> tuple[str, str, _Actor]:
        for office, scene in self._scenes(elapsed):
            for key, actor in scene.actors.items():
                if _id(office, key) == person and actor.steerable:
                    return office.id, key, actor
        raise NotSteerableError

    def people(self, elapsed: float) -> People:
        people = self._scripted(elapsed)
        roles: dict[str, str | None] = {}
        desks: dict[str, Desk] = {}
        for office, (plan, guests) in self._arranged(elapsed, people).items():
            here = [row for row in people if row.office == office]
            away = [guests[row.id] for row in here if row.condition is Condition.AWAY]
            desks |= seat([row for row in guests.values() if row not in away], away, plan)
            roles |= {guest.id: guest.role for guest in guests.values()}
        return tuple(
            replace(person, role=roles.get(person.id), desk=desks.get(person.id))
            for person in people
        )

    def _guest(self, person: Person, crew: Crew) -> Guest:
        """Eine umbenannte Rolle behält ihren Tisch, eine abgegebene nicht."""
        before = person.role and crew.called(person.role)
        given = self._roles.get(person.id)
        role = None if person.relieved else crew.called(given) if given else before
        return Guest(person.id, role, person.desk, before)

    def places(self, elapsed: float) -> Places:
        plans = self._arranged(elapsed, self._scripted(elapsed))
        return {office: plan.here for office, (plan, _) in plans.items()}

    def places_for(self, office: str, roles: Iterable[str]) -> Mapping[str, Desk]:
        return arranged(roles, self._places.get(office, {})).here

    def _arranged(
        self, elapsed: float, people: People
    ) -> dict[str, tuple[SeatPlan, dict[str, Guest]]]:
        plans: dict[str, _Seating] = {}
        for office, crew in self._crews(elapsed).items():
            guests = {row.id: self._guest(row, crew) for row in people if row.office == office}
            here = [guest.role for guest in guests.values() if guest.role]
            gone = {row.id for row in people if row.condition is Condition.AWAY}
            taken = [each.role for each in guests.values() if each.role and each.id not in gone]
            busy = {guest.desk for guest in guests.values() if guest.desk}
            team, kept = crew.seated(taken), carried(self._places.get(office, {}), crew.names)
            roles = team or brought(here, kept, (row.role for row in crew.rows))
            plan = arranged(roles, kept, (*guests.values(),), busy, held=not team)
            if team:
                self._places[office] = plan.kept
            plans[office] = plan, guests
        return plans

    def _scripted(self, elapsed: float) -> People:
        today = self._today(elapsed)
        return tuple(
            self._person(office, key, actor, elapsed, today)
            for office, scene in self._scenes(elapsed)
            for key, actor in scene.actors.items()
            if actor.seen
        )

    def _person(
        self,
        office: ScriptOffice,
        key: str,
        actor: _Actor,
        elapsed: float,
        today: tuple[Event, ...],
    ) -> Person:
        person, start = _id(office, key), elapsed - elapsed % self.duration
        since = self.time(start + actor.since)
        written: tuple[Letter, ...] = ()
        emptied = self._fresh.look(person, actor.context, start + actor.came, elapsed)
        if actor.steerable:
            if emptied.wakes:
                self._post.write(person, emptied.wakes, (), elapsed)
            working = actor.condition is Condition.WORKING
            came = start + actor.came
            written = self._post.letters(person, came, elapsed, actor.takes, working)
        relief = self.relief(person, elapsed)
        for letter in written:
            if (
                relief
                and letter.id == relief.letter
                and letter.delivered
                and self._starts.hand_over(office.id, key, letter.id, elapsed)
            ):
                at = elapsed + self._script.handing_over[-1].second - 1
                self._due[person, letter.id] = at, self._script.handed_over
        self._hold_meeting(office, key, written, elapsed)
        self._finish_for_today(office, key, actor, written, elapsed)
        self._hand_in(office, person, actor.script, elapsed)
        fresh = self.fresh(person, elapsed)
        woken = fresh and any(each.delivered and each.written >= fresh.at for each in written)
        if (
            fresh
            and woken
            and fresh.next
            and self._starts.go_on(office.id, key, fresh.at.isoformat(), elapsed)
        ):
            who = Actor(person, actor.script.name, actor.script.role)
            self.on_next(office.id, who, fresh.next)
        letters = (*_letters(person, today), *written) if actor.steerable else ()
        marked = self._marked(person, actor, start)
        lying = self._lying(person, actor, letters, start)
        talk = self._talk(office, key, [each for each in letters if each not in lying], elapsed)
        heard = (_heard(office, person, letter) for letter in written if _is_heard(letter))
        return Person(
            id=person,
            office=office.id,
            name=actor.script.name,
            role=actor.script.role,
            desk=actor.script.desk,
            condition=actor.condition,
            activity=actor.activity,
            sentence=sentence("terminal.silent") if actor.silent else actor.sentence,
            since=since,
            title=actor.script.title,
            compactions=actor.compactions,
            sessions=emptied.sessions,
            cleared=emptied.cleared,
            fresh=fresh,
            context=self._context(actor, emptied, start, elapsed),
            model=self._model(actor, talk, start, elapsed),
            steerable=actor.steerable,
            mailbox=person if actor.steerable else None,
            needs_approval=actor.needs_approval,
            inquiry=Inquiry(_inquiry_id(start, actor), actor.asks, since)
            if actor.steerable and actor.asks
            else None,
            folder=_folder(office, actor.script.worktree),
            terminal=self.windows.of(
                person, since, steerable=actor.steerable, silent=actor.silent, marked=marked
            ),
            pause=actor.pause,
            letters=tuple(sorted(letters, key=lambda each: each.written)),
            untouched=tuple(letter.id for letter in lying),
            stuck=tuple(letter.id for letter in lying if lies_too_long(letter, self.time(elapsed))),
            relief=relief,
            answered=talk.answered,
            tidied=None if actor.tidied is None else self.time(start + actor.tidied),
        ).after(sorted((*today, *heard), key=_at))

    def _finish_for_today(
        self,
        office: ScriptOffice,
        key: str,
        actor: _Actor,
        written: Iterable[Letter],
        elapsed: float,
    ) -> None:
        """Wer vom Feierabend hört, macht fertig und schreibt seine Übergabe."""
        person, role = _id(office, key), actor.script.role
        attached = next((each for each in self.attached.offices() if each.id == office.id), None)
        evening = attached.evening if attached else None
        told = evening.told.get(person) if evening else None
        for letter in written:
            if evening is None or told is None or letter.delivered is None:
                continue
            leads = _is_assignment(letter)
            # Wer eigens dafür kam, hat den Text als ersten Auftrag und nicht vom Feierabend.
            if letter.id != told.letter and not (leads and told.text == ""):
                continue
            plan = self._script.measuring if leads else self._script.finishing
            if not leads and not self._starts.finish(office.id, key, letter.id, elapsed, plan):
                continue
            if (person, letter.id) not in self._handed:
                self._handed.add((person, letter.id))
                at = elapsed + plan[-1].second - 1
                self._due[person, letter.id] = at, self._evening_handover(role)

    def _hold_meeting(
        self, office: ScriptOffice, key: str, written: Iterable[Letter], elapsed: float
    ) -> None:
        """Wer den Auftrag dazu liest, leitet das Meeting."""
        plan = self._script.measuring
        for letter in written:
            if (
                letter.delivered
                and _is_assignment(letter)
                and self._starts.finish(office.id, key, letter.id, elapsed, plan)
            ):
                self._concluding[_id(office, key), letter.id] = elapsed + plan[-2].second

    def _hand_in(
        self, office: ScriptOffice, person: str, script: ScriptPerson, elapsed: float
    ) -> None:
        """Was inzwischen fertig geschrieben ist, kommt ans Board."""
        ripe = [
            known
            for known, (at, _) in tuple(self._due.items())
            if known[0] == person and at <= elapsed
        ]
        over = [
            known
            for known, at in tuple(self._concluding.items())
            if known[0] == person and at <= elapsed
        ]
        # Zwei Lesungen zugleich: Nur eine schreibt sie.
        if [known for known in over if self._concluding.pop(known, None) is not None]:
            self.on_meeting(office.id, Actor(person, script.name, script.role))
        for _, text in filter(None, [self._due.pop(known, None) for known in ripe]):
            self.on_handover(office.id, Actor(person, script.name, script.role), text)

    def leads(self, office: str, elapsed: float) -> Iterable[Actor]:
        """Wer in diesem Büro gerade die Leitung hat."""
        for place, scene in self._scenes(elapsed):
            for key, each in scene.actors.items():
                actor = Actor(_id(place, key), each.script.name, each.script.role)
                if place.id == office and actor.leads:
                    yield actor

    def handed_over(self, after: float, until: float) -> Iterable[tuple[str, Actor, datetime, str]]:
        """Was dazwischen laut Drehbuch an diesem Tag übergeben wurde."""
        start = until - until % self.duration
        for office, scene in self._scenes(until):
            for step in scene.handed:
                if after < start + step.second <= until:
                    person = office.people[step.who]
                    by = Actor(_id(office, step.who), person.name, person.role)
                    yield office.id, by, self.time(start + step.second), step.handover

    def _evening_handover(self, role: str | None) -> str:
        known = self._script.evening_handovers
        return known.get(as_here(role or "", known) or "", self._script.handed_over)

    def talk(self, person: str, elapsed: float) -> Talk:
        """Leer, wenn die Person an diesem Tag noch nicht da war."""
        start, today = elapsed - elapsed % self.duration, self._today(elapsed)
        for office, scene in self._scenes(elapsed):
            for key, actor in scene.actors.items():
                if _id(office, key) == person:
                    written = self._post.letters(person, start + actor.came, elapsed, None)
                    letters = (*_letters(person, today), *written)
                    lying = self._lying(person, actor, letters, start)
                    heard = [each for each in letters if each not in lying]
                    return self._talk(office, key, heard, elapsed)
        return Talk(int(elapsed // self.duration))

    def _marked(self, person: str, actor: _Actor, start: float) -> str | None:
        return None if actor.marked is None else self.windows.marked(person, start + actor.marked)

    def _lying(
        self, person: str, actor: _Actor, letters: Iterable[Letter], start: float
    ) -> tuple[Letter, ...]:
        """Was bei ihr ankam, während sie frei war und still stand."""
        if (
            actor.marked is None
            or self._marked(person, actor, start) is None
            or actor.condition is not Condition.FREE
            or actor.pause
        ):
            return ()
        since = self.time(start + actor.marked)
        return tuple(each for each in letters if _is_heard(each) and _came(each) > since)

    def _talk(
        self,
        office: ScriptOffice,
        key: str,
        letters: Iterable[Letter],
        elapsed: float,
    ) -> Talk:
        day = int(elapsed // self.duration)
        time = minutes(self.time(day * self.duration), self._script.time_lapse)
        rows = office.talks.get(key, ())
        return talk_of(day, rows, letters, self._script.reply, time, self.time(elapsed))

    def _last_answer(self, actor: _Actor, start: float, elapsed: float) -> datetime:
        busy = actor.condition is Condition.WORKING
        return self.time(elapsed if busy else start + actor.since)

    def _context(self, actor: _Actor, emptied: Emptied, start: float, elapsed: float) -> Context:
        warm_until = self._last_answer(actor, start, elapsed) + CACHE_WARM
        # Fasst sie danach zusammen, steht schon weniger da, als damals wegfiel.
        tokens = (
            max(actor.context - (emptied.dropped or 0), FRESH_CONTEXT)
            if emptied.dropped
            else actor.context
        )
        return Context(int(tokens), actor.full_at, warm_until)

    def _model(self, actor: _Actor, talk: Talk, start: float, elapsed: float) -> UsedModel | None:
        # Auch wer nur auf eine Nachricht geantwortet hat, hat ein Modell benutzt.
        if not actor.answered and talk.answered is None:
            return None
        runs = actor.script.runs
        return UsedModel(
            _version(runs.model), runs.effort, self._last_answer(actor, start, elapsed)
        )

    def _today(self, elapsed: float) -> tuple[Event, ...]:
        return self.events(elapsed - elapsed % self.duration, elapsed)

    def usage(self, elapsed: float) -> Usage:
        machine = self._script.machine
        rows: list[NamedLoad] = []
        godot: dict[str, GodotPlaces] = {}
        second = elapsed % self.duration
        for office, scene in self._scenes(elapsed):
            if office.godot_places:
                waiting = [row for row in office.godot_queue if row.since <= second < row.until]
                godot[office.id] = GodotPlaces(
                    tuple(_id(office, person) if person else None for person in scene.godot),
                    waiting[0].waits_for if waiting else None,
                )
            for key, actor in scene.actors.items():
                if actor.condition is not Condition.AWAY:
                    load = self._load(actor, key in scene.godot, elapsed + len(rows))
                    rows.append(NamedLoad(actor.script.name, load, _id(office, key)))
        for other in machine.others:
            programs = [_wobbling(row.name, row, elapsed + len(rows)) for row in other.programs]
            rows.append(NamedLoad(other.name, _total(programs), other.session))
        return Usage(
            machine=Machine(
                cpu=sum(row.load.cpu for row in rows),
                ram_mb=sum(row.load.ram_mb for row in rows),
                ram_total_mb=machine.ram_total_mb,
                gpu=sum(row.load.gpu for row in rows),
                vram_mb=sum(row.load.vram_mb for row in rows),
                vram_total_mb=machine.vram_total_mb,
            ),
            rows=tuple(rows),
            godot=godot,
            blender=frozenset(
                office.id
                for office, _ in self._scenes(elapsed)
                if any(step.what is What.BLENDER_STARTS for step in office.steps)
            ),
        )

    def earlier_usage(self, elapsed: float) -> tuple[tuple[datetime, Usage], ...]:
        """Was das Büro bis dahin gemessen hätte, höchstens die letzte Stunde dieses Tages."""
        steps = int(KEPT.total_seconds() / self._script.time_lapse / READING)
        seconds = (elapsed - step * READING for step in range(steps, 0, -1))
        start = elapsed - elapsed % self.duration
        return tuple((self.time(each), self.usage(each)) for each in seconds if each >= start)

    def _load(self, actor: _Actor, uses_godot: bool, phase: float) -> Load:
        machine = self._script.machine
        busy = actor.condition is Condition.WORKING
        programs = [_wobbling("Claude", machine.claude, phase, 1.0 if busy else 0.1)]
        if uses_godot:
            programs.append(_wobbling("Godot", machine.godot, phase))
            # Eine Shell hat es gestartet und wartet darauf.
            programs.append(_wobbling(HELPERS, machine.helpers, phase))
        if actor.blender:
            programs.append(_wobbling("Blender", machine.blender, phase))
        if actor.codex:
            programs.append(_wobbling(CODEX, machine.codex, phase))
        return _total(programs)

    def teams(self, elapsed: float) -> Teams:
        second = elapsed % self.duration
        start = elapsed - second
        return {office.id: Team() for office in self.offices(elapsed)} | {
            office.id: _team(office.team, second, lambda each: self.time(start + each))
            for office in self._staffed(int(elapsed // self.duration))
            if office.team
        }

    def _crews(self, elapsed: float) -> Mapping[str, Crew]:
        """Nur, wer zum Team gehört. Das steht den ganzen Tag fest und braucht das Drehbuch nicht:
        Der Tagesverlauf fragt für hunderte Zeitpunkte nacheinander."""
        teams = {
            office.id: Team(jobs=_jobs(office.team))
            for office in self._staffed(int(elapsed // self.duration))
            if office.team
        }
        return crews_of(self.offices(elapsed), teams)

    def boards(self, elapsed: float) -> Boards:
        return self.scripted_boards.at(elapsed)

    def spending(self, elapsed: float) -> Spending:
        midnight = self.time(elapsed).replace(hour=0, minute=0, second=0)
        week = midnight - timedelta(days=6)
        # In einem eben eröffneten Büro hat noch niemand geantwortet.
        offices = {
            office.id: OfficeSpending(Span(midnight), Span(week))
            for office in self.offices(elapsed)
        }
        known: dict[str, Former] = {}
        for office, scene in self._scenes(elapsed):
            rows = {
                _id(office, key): (actor.script.spent, actor.worked)
                for key, actor in scene.actors.items()
            }
            for number, former in enumerate(office.former):
                key = f"{office.id}-frueher-{number}"
                rows[key] = former.spent, 0
                if former.name:
                    known[key] = Former(key, former.name, former.role)
            offices[office.id] = OfficeSpending(
                today=self._span(
                    midnight, {key: (spent, spent.today + n) for key, (spent, n) in rows.items()}
                ),
                week=self._span(
                    week,
                    {
                        key: (spent, spent.week + spent.today + n)
                        for key, (spent, n) in rows.items()
                    },
                ),
                review=self._since_review(office, elapsed, rows),
                starts=_starts(office, scene),
                models=tuple(
                    dict.fromkeys(
                        _version(actor.script.runs.model)
                        for actor in scene.actors.values()
                        if actor.answered
                    )
                ),
                baselines=tuple(
                    Baseline(
                        _id(office, each.who),
                        self._script.begin - timedelta(hours=each.hours_ago),
                        each.tokens,
                    )
                    for each in office.beginnings
                ),
                cards=newest(tuple(self._cards(office, elapsed))),
            )
        return Spending(offices, known)

    def _cards(self, office: ScriptOffice, elapsed: float) -> Iterator[CardSpending]:
        start, second = elapsed - elapsed % self.duration, elapsed % self.duration
        ended = {
            int(step.task): self.time(start + step.second)
            for step in office.steps
            if step.what is What.FINISHES and step.second <= second
        }
        for card in office.board.cards if office.board else ():
            if not (card.builder and card.answers):
                continue
            hours_ago = card.measured.submitted if card.measured else card.ended_hours_ago
            if hours_ago is not None:
                ended[card.number] = self._script.begin - timedelta(hours=hours_ago)
            yield CardSpending(
                card.number,
                card.title,
                _id(office, card.builder),
                ended.get(card.number),
                self._consumption(card.answers, office.people[card.builder].spent.reread),
                ((_id(office, card.builder), self._script.begin),),
            )

    def _since_review(
        self, office: ScriptOffice, elapsed: float, rows: dict[str, tuple[ScriptSpent, float]]
    ) -> Span | None:
        if office.team is None:
            return None
        second = elapsed % self.duration
        review = _latest(office.team, second)
        if review.held:
            earlier = {key: (spent, spent.review + spent.today) for key, (spent, _) in rows.items()}
            return self._span(
                review.held,
                {key: (spent, count + rows[key][1]) for key, (spent, count) in earlier.items()},
            )
        actors = self._scene(office, review.since).actors
        before = {_id(office, key): actor.worked for key, actor in actors.items()}
        return self._span(
            self.time(elapsed - second + review.since),
            {key: (spent, n - before.get(key, 0)) for key, (spent, n) in rows.items()},
        )

    def _span(self, since: datetime, rows: dict[str, tuple[ScriptSpent, float]]) -> Span:
        """Wer in der Zeit keine Antwort bekam, fehlt, wie im Kassenbuch."""
        return Span(
            since,
            {
                key: self._consumption(int(answers), spent.reread)
                for key, (spent, answers) in rows.items()
                if answers >= 1
            },
        )

    def _consumption(self, answers: int, reread: float) -> Consumption:
        one = self._script.answer
        return Consumption(
            weighted=answers * one.weighted,
            answers=answers,
            input=answers * one.input,
            cache_write=answers * one.cache_write,
            cache_read=answers * one.cache_read,
            output=answers * one.output,
            reread=round(answers * one.weighted * reread),
        )

    def limits(self, elapsed: float) -> Limits:
        second = elapsed % self.duration
        start = self.time(elapsed - second)
        hours = second * self._script.time_lapse / 3600

        def limit(script: ScriptLimit) -> Limit:
            percent = script.percent + script.per_hour * hours
            resets_at = start + timedelta(hours=script.resets_in_hours)
            used_up_at = self.time(elapsed) + timedelta(hours=(100 - percent) / script.per_hour)
            return Limit(
                percent,
                resets_at,
                per_hour=script.per_hour,
                used_up_at=used_up_at if used_up_at < resets_at else None,
            )

        limits = self._script.limits
        return Limits(limit(limits.week), limit(limits.five_hours), self.time(elapsed))

    def alerts(self, elapsed: float) -> Alerts:
        return tuple(row for row in self._now_alerts(elapsed) if row.id not in self._understood)

    def understand(self, alert: str, elapsed: float) -> None:
        if alert not in self._understood | {row.id for row in self._now_alerts(elapsed)}:
            raise UnknownAlertError
        self._understood.add(alert)

    def _now_alerts(self, elapsed: float) -> Iterable[Alert]:
        """Mit dem, was das erfundene Forgejo sagt. Im Verlauf der Tage davor steht das nicht."""
        connections = {office.id: office.connection for office in self.offices(elapsed)}
        yield from self.all_alerts(elapsed)
        yield from broken_main(heard(connections, self.contacts()), self.time(elapsed))
        found = (self.outlived(office, elapsed) for office in connections)
        yield from outlived_rule_files(filter(None, found), self.time(elapsed))

    def all_alerts(self, elapsed: float) -> Iterable[Alert]:
        """Auch verstandene: Gegeben hat es sie trotzdem."""
        second = elapsed % self.duration
        start = elapsed - second

        def alert(row: ScriptAlert, office: str | None = None, person: str | None = None) -> Alert:
            since = self.time(start + row.since)
            key = f"{person or 'pc'}:{since:%Y%m%dT%H%M%S}"
            suggestion = row.suggestion.spoken() if isinstance(row, ScriptOfficeAlert) else None
            nudge = suggestion is not None
            return Alert(key, office, person, row.text.spoken(), since, suggestion, can_nudge=nudge)

        for row in self._script.alerts:
            if row.since <= second < row.until:
                yield alert(row)
        for office in self._script.offices:
            for row in office.alerts:
                if row.since <= second < row.until:
                    yield alert(row, office.id, _id(office, row.person))
            gone = WHOLE if office.grown and self.rules_taken(office.id) else ()
            grown = [row for row in office.grown if row.name not in gone]
            if large := [row for row in grown if row.since <= second < row.until]:
                files = [Grown(row.name, row.kilobytes * 1024) for row in large]
                yield too_large(office.id, files, self.time(start + large[-1].since))
            yield from self._from_before(office, second, elapsed)
        yield from self._colliding(elapsed)
        yield from crashed(self.crash, self.time(elapsed))

    def _from_before(self, office: ScriptOffice, second: float, elapsed: float) -> Iterable[Alert]:
        start, roles = elapsed - second, office.team.roles if office.team else ()
        files = {role.name: f"docs/{role.folder}/{OLD_NAME}" for role in roles}
        for row in office.left_in_files:
            if row.since <= second < row.until:
                at = self.time(start + row.since)
                here = (each for each in self.people(elapsed) if _has(each, office, row.role))
                left = LeftInFile(office.id, row.role, files[row.role], next(here, None))
                if left.person:
                    yield from left_behind([left], at)
                else:
                    yield nobody_here(office.id, [left], at)
        for row in office.old_files:
            if row.since <= second < row.until:
                old = OldFiles(office.id, tuple(files.values()))
                yield from outlived([old], self.time(start + row.since))

    def _colliding(self, elapsed: float) -> Iterable[Alert]:
        second = elapsed % self.duration
        shown = {office.id: office for office in self.offices(elapsed)}
        rows = {
            office.id: [row for row in office.overlaps if row.since <= second < row.until]
            for office in self._script.offices
            if office.id in shown
        }
        if not any(rows.values()):
            return  # Meistens. Dann muss auch niemand die Leute und Szenen ausrechnen.
        people = self.people(elapsed)
        for office, scene in self._scenes(elapsed):
            repository = self._checkout(office, scene, elapsed).repository
            found = [
                (clash, self.time(elapsed - second + row.since))
                for row in rows.get(office.id, ())
                for alone in (Checkout(replace(repository, overlaps=(_overlap(office, row),))),)
                for clash in clashes(shown[office.id], alone, people)
                if clash.files
            ]
            yield from all_colliding(office.id, found)

    def checkouts(self, elapsed: float) -> Checkouts:
        self._catch_up(elapsed)
        # Ein eben eröffnetes Büro hat kein Git, sonst bliebe die Ampel für immer im Zweifel.
        return {office.id: None for office in self.offices(elapsed)} | {
            office.id: self._checkout(office, scene, elapsed) if office.git else None
            for office, scene in self._scenes(elapsed)
        }

    def _catch_up(self, elapsed: float) -> None:
        """Wen das Büro darum bat, der holt den Hauptbranch in den alten Branch."""
        branches = {
            office.id: [branch.name for branch in office.branches]
            for office in self._script.offices
        }
        now = self.time(elapsed)
        for person in self.people(elapsed):
            asked = self._catching.through(person, branches.get(person.office, ()), now)
            for branch in asked:
                repository = self._repository(person.office, elapsed)
                main = repository.main if repository else ""
                title = f"Merge branch '{MAIN}' into {branch}"
                key = commit_id(f"{person.office}-{branch}-{main}")
                caught = CaughtUp(Commit(key, now, title), main)
                self._catching.note(person.office, branch, caught)

    def _checkout(self, office: ScriptOffice, scene: _Scene, elapsed: float) -> Checkout:
        day, start = elapsed // self.duration, elapsed - elapsed % self.duration
        worktrees = [
            Worktree(
                _folder(office, name),
                main=name is None,
                changed=len(tree.changed),
                docs=tuple(path for change in tree.changed for path in change.docs),
                unpushed=tree.unpushed,
            )
            for name, tree in scene.trees.items()
        ]
        commits: list[Commit] = []
        makers: dict[str, tuple[str, ...]] = {}
        for step, docs in reversed(scene.commits):
            key = commit_id(f"{office.id}-{day:.0f}-{step.second}-{step.who}")
            worktree = office.people[step.who].worktree
            place = _folder(office, worktree) if worktree else None
            commits.append(Commit(key, self.time(start + step.second), step.sentence, docs, place))
            if worktree:
                makers[key] = (_id(office, step.who),)
        for number, row in enumerate(office.yesterday):
            at = self.time(start) - timedelta(hours=row.hours_ago)
            key = commit_id(f"{office.id}-{day:.0f}-gestern-{number}")
            commits.append(Commit(key, at, row.title, row.docs))
        second = elapsed - start
        overlaps = tuple(
            _overlap(office, row) for row in office.overlaps if row.since <= second < row.until
        )
        repository = Repository(
            self.time(elapsed),
            tuple(worktrees),
            tuple(commits),
            overlaps,
            tuple(_touched(office, self.merged.get(office.id, {}))),
        )
        if not office.git:  # Nur für die Überschneidungen gefragt.
            return Checkout(repository, makers)
        branches = DemoRepository(
            _by_now(office, second),
            self.time(start),
            repository,
            self.merged.get(office.id, {}),
            self._catching.of(office.id),
        )
        return Checkout(
            replace(repository, branches=branches.branches(), sign=branches.sign), makers
        )

    def repository(self, office: str, elapsed: float) -> DemoRepository | None:
        """`None`, wenn das Büro kein Git hat."""
        self._catch_up(elapsed)
        return self._repository(office, elapsed)

    def _repository(self, office: str, elapsed: float) -> DemoRepository | None:
        start = self.time(elapsed - elapsed % self.duration)
        for script, scene in self._scenes(elapsed):
            if script.id == office and script.git:
                found = self._checkout(script, scene, elapsed).repository
                merged, caught = self.merged.get(script.id, {}), self._catching.of(script.id)
                known = _by_now(script, elapsed % self.duration)
                return DemoRepository(known, start, found, merged, caught)
        return None

    def _scenes(self, elapsed: float) -> Iterable[tuple[ScriptOffice, _Scene]]:
        second = elapsed % self.duration
        start = elapsed - second
        for office in self._staffed(int(elapsed // self.duration)):
            scene = self._scene(office, second)
            for key, actor in scene.actors.items():
                if actor.steerable:
                    self._hear(_id(office, key), actor, start)
                    actor.order = self._post.order(_id(office, key), start + actor.came)
                    _obey(scene, key, start, second)
            yield office, scene

    def _hear(self, person: str, actor: _Actor, start: float) -> None:
        """Mit der Antwort aus dem Büro geht es weiter, bis das Drehbuch wieder etwas vorsieht."""
        answered = self._post.answered(person, _inquiry_id(start, actor))
        if actor.asks and answered is not None:
            actor.condition, actor.activity = Condition.WORKING, Activity.THINKING
            actor.sentence, actor.since, actor.asks = THINKS, answered - start, ()

    def _scene(self, office: ScriptOffice, second: float) -> _Scene:
        scene = _Scene(
            actors={
                key: _Actor(person, person.compactions, person.context, person.full_at)
                for key, person in office.people.items()
            },
            godot=[None] * office.godot_places,
            trees={None: _Tree()} | {row.worktree: _Tree() for row in office.people.values()},
        )
        before = 0.0
        for step in office.steps:
            if step.second > second:
                break
            self._work(scene, step.second - before)
            before = step.second
            if step.who in scene.actors:
                _apply(scene, step)
        self._work(scene, second - before)
        return scene

    def _work(self, scene: _Scene, seconds: float) -> None:
        for actor in scene.actors.values():
            if actor.condition is Condition.WORKING:
                actor.worked += seconds
                actor.context += seconds * self._script.answer.context


def _letters(person: str, today: Iterable[Event]) -> tuple[Letter, ...]:
    """Was der Nutzer einer steuerbaren Person sagt, schreibt er ihr aus dem Büro."""
    from_user = [
        event
        for event in today
        if isinstance(event, Message) and (event.sender, event.recipient) == (USER, person)
    ]
    return tuple(
        Letter(f"{number:06d}-0", event.text, event.at, delivered=event.at)
        for number, event in enumerate(from_user, 1)
    )


def _came(letter: Letter) -> datetime:
    return letter.delivered or letter.written


def _inquiry_id(start: float, actor: _Actor) -> str:
    """Seit wann sie fragt, in Sekunden der Vorführung."""
    return f"{start + actor.since:.0f}"


def _at(event: Event) -> datetime:
    return event.at


def _is_heard(letter: Letter) -> bool:
    return letter.delivered is not None and not letter.quiet


def _heard(office: ScriptOffice, person: str, letter: Letter) -> Message:
    at = letter.delivered or letter.written
    return Message(office.id, at, USER, person, letter.text, letter.enclosures, letter.id)


def _is_assignment(letter: Letter) -> bool:
    """Ob sie damit ein Meeting leiten soll."""
    said = sentence("evening.text_examiner")
    return letter.text in {speaking(language)(said) for language in Language}


def _id(office: ScriptOffice, person: str) -> str:
    return USER if person == USER else f"{office.id}-{person}"


def _folder(office: ScriptOffice, worktree: str | None) -> str:
    return f"{office.folder}\\.claude\\worktrees\\{worktree}" if worktree else office.folder


def _worktree(folder: str, home: str) -> str | None:
    """Wie der Worktree heißt; `None` im Hauptordner."""
    return PureWindowsPath(folder).name if folder != home else None


def _starts(office: ScriptOffice, scene: _Scene) -> tuple[Start, ...]:
    return tuple(
        Start(
            _id(office, key),
            begun.base,
            begun.read,
            tuple(StartFile(file.name, file.tokens) for file in begun.files),
            begun.done,
        )
        for key, actor in scene.actors.items()
        if (begun := actor.script.start) and actor.answered
    )


def _has(person: Person, office: ScriptOffice, role: str) -> bool:
    return (person.office, person.role) == (office.id, role)


def _by_now(office: ScriptOffice, second: float) -> ScriptOffice:
    branches = tuple(each for each in office.branches if each.since <= second)
    return office.model_copy(update={"branches": branches})


def _overlap(office: ScriptOffice, row: ScriptOverlap) -> Overlap:
    if row.who is None:
        one, other = (Strand(branch) for branch in row.branches)
        return Overlap(one, other, conflicts=row.files)
    worktrees = (office.people[who].worktree for who in row.who)
    one, other = (Strand(worktree, _folder(office, worktree)) for worktree in worktrees)
    return Overlap(one, other, uncommitted=row.files)


def _touched(office: ScriptOffice, merged: Collection[str]) -> Iterator[Touched]:
    """Was an den Branches anders ist als im Hauptbranch. `merged`: heute zusammengeführt."""
    for person in office.people.values():
        if person.worktree and person.files and person.worktree not in merged:
            strand = Strand(person.worktree, _folder(office, person.worktree))
            yield Touched(strand, frozenset(person.files))
    for branch in office.branches:
        if branch.files and not branch.taken and branch.name not in merged:
            yield Touched(Strand(branch.name), frozenset(branch.files))


def _turns(steps: Iterable[Step]) -> Iterator[int]:
    """Alle Schritte bis auf die, mit denen jemand nur etwas anderes arbeitet als davor."""
    working: dict[str, bool] = {}
    for step in steps:
        if step.what in _NEWS:
            yield step.second
        elif step.what not in _ASIDE:
            works = step.what not in _CONDITIONS
            if not (works and working.get(step.who)) or step.what is What.COMPACTS:
                yield step.second
            working[step.who] = works


def _version(model: str) -> str:
    return _VERSIONS.get(model, model.removesuffix("[1m]"))


def _inside(folder: str, place: str) -> bool:
    return PureWindowsPath(folder).is_relative_to(PureWindowsPath(place))


def _apply(scene: _Scene, step: Step) -> None:
    actor = scene.actors[step.who]
    if step.handover:
        scene.handed.append(step)
    match step.what:
        case What.WRITES_TO | What.MEETING_BEGINS:
            pass
        case What.BLENDER_STARTS | What.BLENDER_ENDS:
            actor.blender = step.what is What.BLENDER_STARTS
        case What.CODEX_STARTS | What.CODEX_ENDS:
            actor.codex = step.what is What.CODEX_STARTS
        case What.CLICKS_INTO:
            actor.marked = step.second
        case What.COMMITS | What.PUSHES:
            _save(scene, scene.trees[actor.script.worktree], step)
        case _:
            _change(scene, actor, step)


def _save(scene: _Scene, tree: _Tree, step: Step) -> None:
    if step.what is What.PUSHES:
        tree.unpushed = 0
        return
    mine = [change for change in tree.changed if change.who == step.who]
    tree.changed = [change for change in tree.changed if change.who != step.who]
    tree.unpushed += 1
    docs = [path for change in (*mine, step) for path in change.docs]
    scene.commits.append((step, tuple(dict.fromkeys(docs))))


def _obey(scene: _Scene, who: str, start: float, second: float) -> None:
    """Hält an oder lässt weiterlaufen, wie der Nutzer es zuletzt wollte."""
    actor = scene.actors[who]
    order = actor.order
    if actor.condition is Condition.ON_HOLD:  # So steht es im Drehbuch.
        if order and not order.hold and order.at >= start + actor.since:
            actor.condition, actor.activity = Condition.WORKING, Activity.THINKING
            actor.sentence, actor.since = THINKS, order.at - start
        else:
            actor.pause = Pause.STOPPED
    elif order and order.hold:
        if start + second < order.stands or actor.condition is Condition.WAITING_FOR_USER:
            actor.pause = Pause.STOPPING
            if actor.condition is Condition.WORKING:
                actor.sentence = stopping(actor.sentence)
            return
        _close_programs(scene, actor, who)
        actor.pause, actor.condition = Pause.STOPPED, Condition.ON_HOLD
        actor.activity, actor.sentence = Activity.NOTHING, ON_HOLD
        actor.since = order.stands - start


def _close_programs(scene: _Scene, actor: _Actor, who: str) -> None:
    if actor.activity is Activity.TESTING:
        scene.godot[scene.godot.index(who)] = None
    if actor.activity is Activity.RENDERING:
        actor.blender = False


def _change(scene: _Scene, actor: _Actor, step: Step) -> None:
    """Zustand und Tätigkeit wechseln, mit allem, was daran hängt."""
    _close_programs(scene, actor, step.who)
    if step.what is What.ARRIVES:
        actor.came = step.second
    actor.seen = True
    actor.condition = _CONDITIONS.get(step.what, Condition.WORKING)
    actor.activity = _ACTIVITIES.get(step.what.value, Activity.NOTHING)
    actor.sentence, actor.since = step.sentence, step.second
    if step.tidies:
        actor.tidied = step.second
    actor.asks = tuple(
        Asked(
            each.text,
            tuple(Option(option.label, option.description) for option in each.options),
            each.multiple,
        )
        for each in step.questions
    )
    actor.needs_approval = step.what is What.NEEDS_APPROVAL
    actor.silent = step.what is What.STAYS_SILENT
    actor.marked = None
    if actor.activity is Activity.TESTING:
        scene.godot[scene.godot.index(None)] = step.who
    if actor.activity is Activity.RENDERING:
        actor.blender = True
    if actor.activity is Activity.COMPACTING:
        actor.compactions += 1
        actor.full_at, actor.context = int(actor.context), AFTER_COMPACTION
    if actor.activity is Activity.WRITING:
        scene.trees[actor.script.worktree].changed.append(step)


def _wobbling(name: str, load: ScriptLoad, phase: float, share: float = 1.0) -> Program:
    """Leicht schwankend wie echt, aber zur selben Sekunde immer gleich."""
    factor = share * (1 + 0.1 * math.sin(0.9 * phase))
    return Program(
        name=name,
        count=load.count,
        cpu=round(load.cpu * factor, 1),
        ram_mb=load.ram_mb,
        gpu=round(load.gpu * factor, 1),
        vram_mb=load.vram_mb,
    )


def _total(programs: list[Program]) -> Load:
    return Load(
        cpu=sum(program.cpu for program in programs),
        ram_mb=sum(program.ram_mb for program in programs),
        gpu=sum(program.gpu for program in programs),
        vram_mb=sum(program.vram_mb for program in programs),
        programs=tuple(programs),
    )


def _latest(script: ScriptTeam, second: float) -> ScriptReview:
    return [row for row in script.reviews if row.since <= second][-1]


def _jobs(script: ScriptTeam) -> tuple[Job, ...]:
    return tuple(Job(row.name, row.does) for row in script.roles)


def _team(script: ScriptTeam, second: float, time: Callable[[float], datetime]) -> Team:
    """`time` sagt, wie spät es in welcher Sekunde dieses Tages ist."""
    review = _latest(script, second)
    return Team(
        leftover=Leftover(
            decisions=script.decisions,
            notes=tuple(
                Note(row.date, row.author, row.technique, row.evidence, row.audience)
                for row in script.board
                if row.since <= second
            ),
        ),
        review=Review(
            number=review.number,
            date=review.date,
            change=review.change,
            held=review.held or time(review.since),
            speeches=tuple(Speech(row.role, row.kind, row.text) for row in review.speeches),
        ),
        roles=tuple(Role(row.name, row.folder) for row in script.roles),
        jobs=_jobs(script),
        former=FormerRounds(
            checks=tuple(
                Check(row.round, row.change, row.measure, row.before, row.after, row.verdict)
                for row in script.checks
            )
        ),
    )


class _DemoSource[T]:
    interval = READING

    def __init__(
        self,
        name: str,
        elapsed: Callable[[], float],
        view: Callable[[float], T],
        events: Callable[[float, float], tuple[Event, ...]] = lambda _after, _until: (),
    ) -> None:
        self.name = name
        self._elapsed = elapsed
        self._view = view
        self._events = events
        self._read_until = elapsed()

    def read(self) -> Reading[T]:
        now = self._elapsed()
        # Dabei kommt an, was der Nutzer schrieb. Darum vor den Ereignissen.
        value = self._view(now)
        events = self._events(self._read_until, now)
        self._read_until = now
        return Reading(value, events)


class _DemoControls(Controls):
    """Der Briefkasten heißt hier wie die Person."""

    def __init__(self, day: Day, elapsed: Callable[[], float]) -> None:
        self._day = day
        self._elapsed = elapsed

    def everyone(self) -> tuple[str, ...]:
        return self._day.steerable(self._elapsed())

    def post(self) -> Post:
        people = self._day.people(self._elapsed())
        return {person.mailbox: person.letters for person in people if person.mailbox}

    def enclose(self, file: str, data: bytes) -> str:
        return self._day.enclose(file, data, self._elapsed())

    def write(self, mailbox: str, text: str, enclosures: Sequence[str] = ()) -> str:
        return self._day.write(mailbox, text, self._elapsed(), enclosures)

    def hint(self, mailbox: str, text: str) -> str:
        return self._day.hint(mailbox, text, self._elapsed())

    def is_delivered(self, mailbox: str, letter: str) -> bool:
        return self._day.is_delivered(mailbox, letter)

    def withdraw(self, mailbox: str, letter: str) -> None:
        self._day.withdraw(mailbox, letter, self._elapsed())

    def answer(self, mailbox: str, inquiry: str, replies: Sequence[Reply]) -> None:
        self._day.answer(mailbox, inquiry, replies, self._elapsed())

    def clear(
        self, mailbox: str, session: str, looked: datetime, afterwards: str | None = None
    ) -> str:
        return self._day.clear(mailbox, afterwards, self._elapsed())

    def leave(self, mailbox: str, session: str, looked: datetime) -> str:
        return self._day.leave(mailbox, self._elapsed())

    def stay(self, mailbox: str) -> None:
        self._day.stay(mailbox, self._elapsed())

    def unmark(self, mailbox: str, marking: str) -> None:
        self._day.unmark(mailbox, marking, self._elapsed())

    def hold(self, mailbox: str) -> None:
        self._day.hold(mailbox, self._elapsed())

    def release(self, mailbox: str) -> None:
        self._day.release(mailbox, self._elapsed())


class _DemoFreshNotes(FreshNotes):
    """Gilt bis zum Ende des Tages."""

    def __init__(self, day: Day, elapsed: Callable[[], float]) -> None:
        self._day = day
        self._elapsed = elapsed

    def fresh(self, person: str) -> Fresh | None:
        return self._day.fresh(person, self._elapsed())

    def note_fresh(self, person: str, fresh: Fresh | None) -> None:
        self._day.note_fresh(person, fresh, self._elapsed())


class _DemoAcknowledgements(Acknowledgements):
    def __init__(self, day: Day, elapsed: Callable[[], float]) -> None:
        self._day = day
        self._elapsed = elapsed

    def acknowledge(self, alert: str) -> None:
        self._day.understand(alert, self._elapsed())


class _DemoStarts(Starts):
    def __init__(self, day: Day, board: Board, elapsed: Callable[[], float]) -> None:
        self._day = day
        self._board = board
        self._elapsed = elapsed

    def running(self) -> Collection[str]:
        return self._day.running(self._elapsed())

    def earlier(self, folder: str, team: Collection[str] = ()) -> Iterable[Earlier]:
        return self._day.earlier(folder, self._elapsed())

    def start(
        self,
        office: str,
        folder: str,
        model: ModelChoice,
        name: str | None = None,
        resume: str | None = None,
        role: str | None = None,
        task: str | None = None,
        assignment: str = "",
        relieves: Sequence[Actor] = (),
        kept: Collection[Extra] | None = None,
        foresee: Callable[[str], None] = lambda _: None,
    ) -> None:
        fresh = self._day.start(folder, model, name, resume, task, self._elapsed(), assignment)
        foresee(fresh)
        actor = Actor(fresh, name or "", role)
        has_read_the_rules(self._board, office, actor)
        for each in relieves:
            self._board.pass_on(office, each.id, actor)

    def expected(self, office: str, role: str) -> datetime | None:
        """Wer hier startet, ist gleich da, und die Vorführung merkt sich nichts."""
        return None

    def waiting(self, before: datetime) -> Mapping[str, str]:
        return {}

    def board_command(self, office: str, person: str, session: str, role: str | None) -> str:
        """Erfunden wie alles hier: Diese Datei gibt es nicht."""
        return board_command(session, PureWindowsPath("C:/Officorama/board") / f"{person}.json")

    def show(self, session: str) -> bool:
        return self._day.show(session, self._elapsed())


_BEGINS_AFTER = timedelta(seconds=90)
"""So lange liest jemand die Karte, die ihm das Büro zustellte, im Zeitraffer anderthalb Sekunden.
Nach `PATIENCE` gälte sie als liegen geblieben."""


class _DemoFloor(Floor):
    def __init__(self, day: Day, elapsed: Callable[[], float]) -> None:
        self._day = day
        self._elapsed = elapsed

    def places(self) -> Places:
        return self._day.places(self._elapsed())

    def rendered(self) -> Collection[str]:
        return ()  # Gerendert wird nur im Mondhafen, und der hat schon Godot.

    def places_for(self, office: str, roles: Iterable[str]) -> Mapping[str, Desk]:
        return self._day.places_for(office, roles)


class _DemoBoards(OfficeBoards):
    """Bevor es zählt, geschieht am Board, was laut Drehbuch seit dem letzten Mal geschah."""

    def __init__(self, day: Day, store: DemoBoard, elapsed: Callable[[], float]) -> None:
        super().__init__(Counting(store), lambda: day.time(elapsed()))
        self._day = day
        self._store = store
        self._elapsed = elapsed
        self._board = Board(store, lambda: day.time(elapsed()))
        self._until = -1.0

    def read(self) -> Reading[Boards]:
        after, self._until = self._until, self._elapsed()
        self._day.scripted_boards.play(self._store, after, self._until)
        for office, actor, at, text in self._day.handed_over(after, self._until):
            hand_over(Board(self._store, partial(_same, at)), office, actor, text)
        reading = super().read()
        for office, tally in reading.value.items():
            for out in tally.dispatch.out:
                if self._day.time(self._until) - out.since >= _BEGINS_AFTER:
                    self._begin(office, out)
            if tally.lead_decides and tally.proposal:
                for lead in self._day.leads(office, self._until):
                    decide_as_lead(self._board, office, lead, self._day.time(self._until))
        return reading

    def _begin(self, office: str, out: Out) -> None:
        """Wer eine Karte zugestellt bekam, nimmt sie, und was zu prüfen ist, findet er gut."""
        checking = self._board.card(office, out.number).card.column is Column.CHECKING
        step = self._board.approve if checking else self._board.take
        with suppress(RefusedError):  # Geweckt nach dem Leeren nahm er sie gerade selbst.
            step(office, out.number, out.to)


def _same(at: datetime) -> datetime:
    return at


class _DemoReliefs(Reliefs):
    """Gilt bis zum Ende des Tages."""

    def __init__(self, day: Day, elapsed: Callable[[], float]) -> None:
        self._day = day
        self._elapsed = elapsed

    def relief(self, person: str) -> Relief | None:
        return self._day.relief(person, self._elapsed())

    def note_relief(self, person: str, relief: Relief | None) -> None:
        self._day.note_relief(person, relief, self._elapsed())


class _DemoDayEnds(DayEndMemory):
    """Zum Nachlesen, bis das Programm endet."""

    def load(self) -> DayEnds:
        return {}

    def save(self, ends: DayEnds) -> None:
        pass


class _DemoPatrol(PatrolMemory):
    """Was die Wachrunde tat, gilt, bis das Programm endet."""

    def load(self) -> Patrol:
        return Patrol()

    def save(self, patrol: Patrol) -> None:
        pass


def demo(
    standing_at: float | None = None,
    clock: Callable[[], float] = time.monotonic,
    language: Language = Language.GERMAN,
    with_board: bool = True,
    newer_claude: bool = False,
    after_crash: bool = False,
    new_release: bool = False,
    lacks: Lacks | None = None,
    after_meetings: bool = False,
) -> tuple[Sources, Callable[[], datetime]]:
    """Die Quellen der Vorführung und ihre Uhr. Mit `standing_at` bleibt der Tag dort stehen.
    Ohne `with_board` stehen die Aufgaben noch in `AUFGABEN.md`, am Board nur Übergaben. `language`
    gilt für die Oberfläche und für das, was die erfundenen Leute sagen; wechselt der Nutzer sie,
    bleibt, was sie sagten.
    `newer_claude`: Es läuft eine Version, die noch niemand geprüft hat. `after_crash`: Das Büro
    endete beim vorigen Mal nicht von selbst. `new_release`: Von Officorama gibt es eine neue
    Version. `lacks`: Es ist der erste Start, noch ohne Büro, und das fehlt dafür.
    `after_meetings`: Am Board gab es schon drei Meetings."""
    script = load_script(SCRIPT, language)
    if not with_board:
        script = without_board(script)
    day, boards = Day(script, lacks), filled_board(script)
    if after_meetings:
        hold_earlier_meetings(boards, script)
    if after_crash:
        day.crash = demo_crash(day.time(0))
    begin, spoken = clock(), DemoLanguage(day.settings, language)

    def elapsed() -> float:
        return clock() - begin if standing_at is None else standing_at

    fit = DemoFit(day, elapsed, newer_claude)

    def of_people(after: float, until: float) -> tuple[Event, ...]:
        kinds = (Message, Arrival, Departure)
        scripted = (event for event in day.events(after, until) if isinstance(event, kinds))
        return (*scripted, *day.arrived(until))

    def of_teams(after: float, until: float) -> tuple[Event, ...]:
        # Was fertig wird, sagt schon das Board.
        # Und seit einem Meeting am Board gilt das aus dem Drehbuch nicht mehr.
        return tuple(
            each
            for each in day.events(after, until)
            if isinstance(each, MeetingBegins) and not last_held(board.meetings.every(each.office))
        )

    def teams(elapsed: float) -> Teams:
        offices = day.offices(elapsed)
        return book.settle(offices, sheets.beside(day.teams(elapsed), offices))

    def outlived_in(office: str, elapsed: float) -> Outlived | None:
        team = teams(elapsed).get(office)
        return team and outlived_rules(office, team)

    def say(wanted: Sentence) -> str:
        return catalogues().say(wanted, spoken.language())

    board = Board(boards, lambda: day.time(elapsed()))
    book = RoleBook(board.roles, day.attached)
    day.on_handover = lambda office, actor, text: hand_over(board, office, actor, text)
    day.outlived = outlived_in
    day.rules_taken = book.rules_taken
    day.on_meeting = lambda office, actor: conclude(board, script, office, actor)
    guard = demo_guard(boards, script, day.attached, day.settings, lambda: day.time(elapsed()))
    sheets = DemoSheets(script, lambda: day.time(elapsed()), language)
    day.on_next = lambda office, actor, number: take_card(board, office, actor, number)
    desks = demo_desks(script, lambda: day.time(elapsed()))
    day.contacts = desks.latest
    controls = _DemoControls(day, elapsed)
    sources = Sources(
        offices=_DemoSource("Büros", elapsed, day.offices),  # kein Text: So heißt die Quelle.
        people=_DemoSource(
            "Personen",  # kein Text: So heißt die Quelle.
            elapsed,
            day.people,
            of_people,
        ),
        usage=_DemoSource("Last", elapsed, day.usage),
        teams=_DemoSource("Team", elapsed, teams, of_teams),
        boards=_DemoBoards(day, boards, elapsed),
        board=board,
        delivering=Delivering(boards, lambda: day.time(elapsed())),
        spending=_DemoSource("Verbrauch", elapsed, day.spending),  # kein Text: So heißt die Quelle.
        limits=_DemoSource[Limits | None]("Limit", elapsed, day.limits),
        alerts=_DemoSource("Warnungen", elapsed, day.alerts),
        checkouts=_DemoSource("Git", elapsed, day.checkouts),
        helpers=_DemoSource("Helfer", elapsed, partial(demo_helpers, script, day.time)),
        git=DemoBranches(lambda office: day.repository(office, elapsed())),
        grounds=DemoGrounds(),
        merger=DemoMerger(
            day.merged,
            lambda office: day.repository(office, elapsed()),
            lambda: day.time(elapsed()),
            say,
        ),
        desks=desks,
        safety=BoardSafety(guard, lambda: day.offices(elapsed())),
        guard=guard,
        sheets=sheets,
        rule_files=sheets.rule_files,
        day_ends=_DemoDayEnds(),
        fit=fit,
        version=lambda: say(sentence("demo.version")),
        updating=demo_updating(lambda: day.time(elapsed()), new_release, say),
        diagnostics=demo_diagnostics(day.time(0), day.crash),
        roles=day,
        floor=_DemoFloor(day, elapsed),
        reliefs=_DemoReliefs(day, elapsed),
        fresh_notes=_DemoFreshNotes(day, elapsed),
        controls=controls,
        starts=_DemoStarts(day, board, elapsed),
        terminals=DemoTerminals(day.windows, lambda: day.people(elapsed())),
        attachments=day.attached,
        founder=day.projects.founder,
        slimmer=demo_slimmer(script, lambda: day.time(elapsed())),
        language=spoken,
        settings=day.settings,
        autostart=DemoAutostart(),
        first_start=day.first_start,
        acknowledgements=_DemoAcknowledgements(day, elapsed),
        patrol=_DemoPatrol(),
        talks=DemoTalks(lambda person: day.talk(person, elapsed())),
        daybook=DemoDays(day, elapsed, say, fit.at),
        earlier=() if standing_at is None else day.earlier_usage(standing_at),
    )
    return sources, lambda: day.time(elapsed())
