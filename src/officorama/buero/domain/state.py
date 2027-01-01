"""Der Stand: alles, was die Seite zu einem Zeitpunkt zeigt, aus den Quellen zusammengesetzt."""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, datetime
from enum import StrEnum

from officorama.board.application.answers import letter
from officorama.board.domain.dispatch import Out, Ready
from officorama.board.domain.handing_over import Handed
from officorama.board.domain.same_files import Obstacles
from officorama.board.domain.tally import EMPTY, CardInBrief, Tally
from officorama.buero.domain.branches import GitInBrief, in_brief
from officorama.buero.domain.catching_up import Turn
from officorama.buero.domain.checking import Check, checks_of
from officorama.buero.domain.closing import closing, own_work
from officorama.buero.domain.commits import credited, of_today
from officorama.buero.domain.connection import Contact, Contacts, heard
from officorama.buero.domain.day_end import DayEnd
from officorama.buero.domain.dispatching import (
    Halt,
    busy_in,
    comes_alone,
    crew_in,
    halt,
    is_free,
    next_for,
    stopping,
)
from officorama.buero.domain.findings import Finding, findings_in, still_open
from officorama.buero.domain.findings import Kind as FindingKind
from officorama.buero.domain.freshening import Freshness, freshness_of
from officorama.buero.domain.handovers import Handover, by_role, handover_of
from officorama.buero.domain.held_meeting import with_last_meeting
from officorama.buero.domain.helpers import CodexUse, Helper, Helpers, guests, helpers_of
from officorama.buero.domain.homeward import Homeward, Leaving, Surroundings, homeward
from officorama.buero.domain.meeting_notices import Proposal, guidelines_in, is_due, proposal_in
from officorama.buero.domain.models import as_it_runs
from officorama.buero.domain.muster import Muster
from officorama.buero.domain.offers import Crew, Offer, crew_of
from officorama.buero.domain.orphans import Orphan, holding_up, orphans_of
from officorama.buero.domain.outfits import Outfit, outfit_of
from officorama.buero.domain.overlaps import SharedWork, clashes, shared_work
from officorama.buero.domain.patrol import (
    Patrol,
    Stand,
    Standstill,
    about,
    is_reachable,
    stand_of,
    stand_of_standstill,
    standstill_in,
    standstill_nudge,
)
from officorama.buero.domain.queue import Queue
from officorama.buero.domain.readings import (
    Addressee,
    Alerts,
    Boards,
    Checkout,
    Checkouts,
    Closing,
    Condition,
    Desk,
    GodotPlaces,
    Limits,
    Load,
    Machine,
    NamedLoad,
    Office,
    Offices,
    People,
    Person,
    Places,
    Program,
    Safety,
    Teams,
    Usage,
    handed_in,
)
from officorama.buero.domain.relieving import Progress, progress_of
from officorama.buero.domain.replying import undeliverable
from officorama.buero.domain.returning import done_since
from officorama.buero.domain.roles import only_names_role
from officorama.buero.domain.same_files import FileWait, waits_in, work_in
from officorama.buero.domain.spending import (
    Consumption,
    Former,
    Spending,
    SpendingState,
    by_person,
    total,
)
from officorama.buero.domain.squads import Squads, with_names
from officorama.buero.domain.starting import taken
from officorama.buero.domain.staying import staying
from officorama.buero.domain.strays import NONE, Drift, drift
from officorama.buero.domain.templates import Templates, with_role_names
from officorama.buero.domain.unknown import masked, trusted
from officorama.git.domain.repository import Commit
from officorama.git.domain.requests import PullRequest
from officorama.mediathek.domain.verdicts import Waiting
from officorama.shared.language import Sentence, sentence, together
from officorama.sitzungen.domain.fit import Doubt, Fit
from officorama.sitzungen.domain.helper import Stage as HelperStage
from officorama.team.domain.team import Team


@dataclass(frozen=True, slots=True)
class SourceStatus:
    name: str
    hint: str | Sentence | None = None
    """Was fehlt, in Worten; `None`, wenn alles lesbar ist."""
    last_good: datetime | None = None
    """Von wann die gezeigten Angaben sind; nur gesetzt, wenn etwas fehlt."""

    @property
    def ok(self) -> bool:
        return self.hint is None


@dataclass(frozen=True, slots=True)
class Pulse:
    """Wie es einer Quelle geht."""

    status: SourceStatus
    read: datetime | None = None
    """Wann die letzte Lesung fertig war, ob gut oder nicht."""
    seconds: float | None = None
    """So lange dauerte sie."""


@dataclass(frozen=True, slots=True)
class Assignment:
    number: str | None
    title: str


@dataclass(frozen=True, slots=True)
class Member:
    person: Person
    assignment: Assignment | None
    load: Load | None
    """`None`, solange nichts gemessen ist: „unbekannt“ ist nicht 0 %."""
    consumption: Consumption | None
    """Heute; `None`, solange nichts gelesen ist."""
    commits: tuple[Commit, ...] | None
    """Heute, das Neueste zuerst; `None`, wenn das Büro kein Git hat oder es noch nicht las."""
    done: tuple[Assignment, ...] = ()
    """Ihre fertigen Karten am Board."""
    handover: Handover | None = None
    """`None`, wenn das Büro keine Rollen mit Übergabe kennt."""
    relief: Progress | None = None
    """`None`, solange niemand sie ablösen soll."""
    freshness: Freshness | None = None
    """Ob sie nach ihrer Karte mit leerem Kontext weitermacht; `None`, wenn das nicht ansteht."""
    homeward: Homeward | None = None
    """Ob sie nach Hause gehen kann und was vorher fehlt; `None`, wenn sie schon weg ist und kein
    Feierabend für sie gilt."""
    shared_work: tuple[SharedWork, ...] = ()
    """Wer gerade dieselben Dateien ändert wie sie."""
    helpers: tuple[Helper, ...] = ()
    """Wer für sie arbeitet, und wer eben noch für sie arbeitete."""
    next_card: Ready | None = None
    """Die könnte sie jetzt bekommen; `None`, solange sie etwas zu tun hat."""
    comes_alone: bool = False
    """Ob das Büro ihr `next_card` von selbst zustellt, wenn nichts es anhält."""
    held_up_by: int | None = None
    """Die verwaiste Karte ihrer Rolle, wegen der `next_card` nicht von selbst kommt."""
    next_collides: Obstacles = ()
    """Wer gerade dieselben Dateien ändert wie `next_card`. Auch deshalb kommt sie nicht von
    selbst."""
    delivered: Out | None = None
    """Die hat ihr das Büro zugestellt, und sie hat noch nichts damit getan."""


@dataclass(frozen=True, slots=True)
class RoleState:
    offer: Offer
    desk: Desk | None
    """Ihr Platz; `None`: Sie sitzt, wo etwas frei ist."""
    outfit: Outfit | None
    """Was auf ihrem Tisch steht; `None` ist ein neutraler."""


@dataclass(frozen=True, slots=True)
class OfficeState:
    office: Office
    members: tuple[Member, ...]
    godot: GodotPlaces
    team: Team | None
    """Was das Büro darüber weiß; `None`, solange es noch nicht nachgesehen hat. Ob es eines hat,
    sagt `founded`."""
    renders: bool
    """Ob hier ein Renderplatz steht: in Projekten mit Godot oder Blender."""
    roles: tuple[RoleState, ...]
    """Mit diesen Rollen startet es jemanden."""
    squads: Squads
    """Feste Teams mit den Namen, die ihre Rollen heute haben."""
    templates: Templates
    """Eigene Vorlagen, ebenso."""
    muster: Muster | None
    """`None`, solange kein Team startet."""
    hidden: tuple[RoleState, ...]
    """Vom Nutzer ausgeblendet, und niemand hat sie gerade."""
    board: Tally | None
    """`None`, solange es nie gelesen wurde."""
    spending: SpendingState | None
    """`None`, solange nichts gelesen ist."""
    load: Load | None
    team_commits: tuple[Commit, ...] | None
    """Die von heute, die niemandem eindeutig gehören."""
    guests: tuple[Helper, ...] = ()
    """Helfer, von denen niemand weiß, wer sie geschickt hat."""
    codex: CodexUse | None = None
    """Heute; `None`, wenn hier heute niemand Codex etwas auftrug."""
    git: GitInBrief | None = None
    """`None`, wenn das Büro kein Git hat oder es noch nicht gelesen ist."""
    catching_up: tuple[Turn, ...] = ()
    """Welche Branches gerade der Reihe nach aufholen."""
    halt: Halt | None = None
    """Warum gerade keine Karte von selbst hinausgeht; `None`, wenn es geht."""
    day_end: DayEnd | None = None
    """Der neueste Tagesabschluss."""
    drift: Drift = NONE
    """Was in `AUFGABEN.md` steht und nicht am Board."""
    queue: Queue | None = None
    """`None`, wo nichts von selbst zusammengeführt wird und auch gerade nichts läuft."""
    checks: tuple[Check, ...] = ()
    """Zu jeder Karte unter „Prüfen“, wer sie prüft oder auf wen sie wartet."""
    orphans: tuple[Orphan, ...] = ()
    """Karten in Arbeit bei jemandem, der nicht mehr da ist."""
    file_waits: tuple[FileWait, ...] = ()
    """Karten, deren Dateien gerade jemand ändert."""

    @property
    def founded(self) -> bool:
        """Ob es hier ein Team gibt: wenn seine Rollen am Board stehen."""
        return self.team is not None and self.office.roles.adopted


class NoticeKind(StrEnum):
    QUESTION = "frage"
    APPROVAL = "freigabe"
    TERMINAL = "terminal"
    """Warum sich jemand nicht meldet, steht nur dort."""
    TASK = "aufgabe"
    """Eine Frage vom Board."""
    IDEAS = "ideen"
    """Eine Zeile für alle, über die der Nutzer noch nicht entschieden hat. Sie eilt nicht."""
    PULL_REQUESTS = "pull_requests"
    """Eine Zeile für alle in einem Büro, denen nur noch der Nutzer fehlt. Auch sie eilt nicht."""
    MEDIA = "mediathek"
    """Eine Zeile für alles, was in der Mediathek eines Büros neu ist. Auch sie eilt nicht."""
    RULE = "regel"
    """Eine Änderung aus einem Meeting. Sie gilt erst mit seinem Ja oder, wo er es ihr
    überlässt, dem der Leitung."""
    GUIDELINE = "arbeitsregel"
    """Eine Arbeitsregel, die die Leitung vorschlägt. Auch sie gilt erst mit seinem Ja."""
    MEETING = "meeting"
    """Es ist wieder eines fällig."""
    WARNING = "warnung"
    FINDING = "fund"
    """Eine Zeile für alles in einem Büro, was am Board auf dieselbe Art nicht zusammenpasst. Auch
    sie eilt nicht."""


_NOT_URGENT = (
    NoticeKind.PULL_REQUESTS,
    NoticeKind.RULE,
    NoticeKind.GUIDELINE,
    NoticeKind.MEETING,
    NoticeKind.IDEAS,
    NoticeKind.MEDIA,
    NoticeKind.WARNING,
    NoticeKind.FINDING,
)


@dataclass(frozen=True, slots=True)
class Notice:
    """Ein Eintrag in „Für dich“."""

    id: str
    """Bleibt gleich, solange es dieselbe Sache ist."""
    kind: NoticeKind
    office: str | None
    """`None`, wenn es den ganzen PC betrifft."""
    person: str | None
    text: str | Sentence
    since: datetime
    suggestion: str | Sentence | None = None
    """Bei einer Warnung: Vorschlag für eine Nachricht."""
    addressee: Addressee = Addressee.PERSON
    """An wen der Vorschlag geht."""
    parts: tuple[str | Sentence, ...] = ()
    """Steht die Warnung für mehrere, was jede davon sagt."""
    number: int | None = None
    """Nur bei einer Frage vom Board und einer Änderung: ihre Nummer dort."""
    proposal: Proposal | None = None
    finding: FindingKind | None = None
    """Was nicht zusammenpasst."""
    can_be_fixed: bool = False
    """Ob es dafür einen Knopf gibt."""
    keys: tuple[str, ...] = ()
    """Was sich das Büro merkt, wenn der Nutzer es so in Ordnung findet; leer, wenn das nicht die
    Wachrunde tut."""


@dataclass(frozen=True, slots=True)
class State:
    at: datetime
    offices: tuple[OfficeState, ...]
    machine: Machine | None
    other_loads: tuple[NamedLoad, ...]
    limits: Limits | None
    for_you: tuple[Notice, ...]
    closing: Closing
    sources: tuple[SourceStatus, ...]
    codex_limits: Limits | None = None
    """Ein anderes Abo als `limits`."""


@dataclass(frozen=True, slots=True)
class Readings:
    offices: Offices = ()
    people: People = ()
    usage: Usage = field(default_factory=Usage)
    teams: Teams = field(default_factory=dict[str, Team])
    places: Places = field(default_factory=dict[str, dict[str, Desk]])
    rendered: Collection[str] = ()
    """Büros, in denen jemand gerendert hat, seit das Programm läuft."""
    boards: Boards | None = field(default_factory=dict[str, Tally])
    """`None`, solange das Board nie gelesen wurde: Dann ist nicht bekannt, was daran hängt."""
    spending: Spending = field(default_factory=Spending)
    limits: Limits | None = None
    alerts: Alerts = ()
    checkouts: Checkouts = field(default_factory=dict[str, Checkout | None])
    held: Mapping[str, Mapping[str, date]] = field(default_factory=dict[str, Mapping[str, date]])
    """Je Büro und Rolle der letzte Tag, an dem sie jemand hatte."""
    musters: Mapping[str, Muster] = field(default_factory=dict[str, Muster])
    """Je Büro das feste Team, das gerade kommt."""
    safety: Safety = field(default_factory=Safety)
    fit: Fit = field(default_factory=Fit)
    """Ob wir noch verstehen, was Claude Code schreibt."""
    helpers: Helpers = field(default_factory=Helpers)
    leavings: Mapping[str, Leaving] = field(default_factory=dict[str, Leaving])
    """Je Person, wen das Büro gerade nach Hause schickt."""
    media: Mapping[str, Waiting] = field(default_factory=dict[str, Waiting])
    """Je Büro, was in seiner Mediathek neu ist."""
    passed: Mapping[str, datetime] = field(default_factory=dict[str, datetime])
    """Je Person, wann eine zugestellte Karte sie zuletzt nicht erreichte."""
    day_ends: Mapping[str, DayEnd] = field(default_factory=dict[str, DayEnd])
    """Je Büro der neueste Tagesabschluss."""
    queues: Mapping[str, Queue] = field(default_factory=dict[str, Queue])
    """Je Büro, was zusammengeführt wird und was darauf wartet."""
    contacts: Contacts = field(default_factory=dict[str, Contact])
    """Was GitHub und Forgejo zuletzt sagten."""
    catching_up: Mapping[str, tuple[Turn, ...]] = field(default_factory=dict[str, tuple[Turn, ...]])
    """Je Büro, welche Branches der Reihe nach aufholen."""
    coming: Mapping[str, Collection[str]] = field(default_factory=dict[str, Collection[str]])
    """Je Büro die Rollen, mit denen eben jemand startete."""
    patrol: Patrol | None = None
    """Wen das Büro schon anstupste. `None`, solange das niemand weiß: Dann steht jede Warnung da,
    und von Funden ist keine Rede."""

    def standstill(self, office: Office) -> Standstill | None:
        board = self.at_board.get(office.id)
        if board is None or not office.nudges or office.id in self.musters:
            return None
        return standstill_in(office, board, self.people, self.helpers)

    def findings(self, office: Office, now: datetime) -> tuple[Finding, ...]:
        """Nur, was der Nutzer noch wissen muss."""
        board = self.at_board.get(office.id)
        if board is None or self.patrol is None:
            return ()
        found = findings_in(
            office,
            board,
            self.people,
            self.checkouts.get(office.id),
            self.orphans(office.id),
            self.coming.get(office.id, ()),
            self.helpers,
            self.patrol.opened.get(office.id),
            now,
        )
        return tuple(still_open(found, self.patrol.fine, self.patrol.asked, now))

    def orphans(self, office: str) -> tuple[Orphan, ...]:
        board = self.at_board.get(office)
        return orphans_of(office, board, self.people, self.coming.get(office, ())) if board else ()

    @property
    def at_board(self) -> Boards:
        """Jedes Büro hat ein Board, auch wenn noch nichts daran hängt. Leer, solange es nie gelesen
        wurde."""
        if self.boards is None:
            return {}
        return {office.id: self.boards.get(office.id, EMPTY) for office in self.offices}


def without_doubtful(readings: Readings) -> Readings:
    people = masked(readings.people, readings.fit)
    if people == readings.people:
        return readings
    alerts = trusted(readings.alerts, readings.people, people)
    return replace(readings, people=people, alerts=alerts)


def assemble(at: datetime, readings: Readings, sources: tuple[SourceStatus, ...]) -> State:
    readings = without_doubtful(readings)
    boards = readings.at_board
    handed = None if readings.boards is None else handed_in(readings.boards)
    known = {office.id for office in readings.offices}
    shown = owners_of(person for person in readings.people if person.office in known)
    light = closing(
        readings.offices,
        readings.people,
        readings.usage,
        readings.teams,
        readings.checkouts,
        readings.safety.copied,
        boards,
        handed,
    )
    places = tuple(
        _office(
            office,
            readings,
            boards,
            None if handed is None else handed.get(office.id, ()),
            light,
            at,
        )
        for office in readings.offices
    )
    return State(
        at=at,
        offices=places,
        machine=readings.usage.machine,
        # Auch die Last einer Sitzung ohne Büro muss irgendwo stehen, sonst fehlt sie der Summe.
        other_loads=tuple(row for row in readings.usage.rows if row.session not in shown),
        limits=readings.limits.at(at) if readings.limits else None,
        for_you=tuple(
            sorted(
                (
                    notice
                    for notice in (
                        *_notices(readings, boards),
                        *_warnings(readings, at),
                        *notices_of(readings, at),
                        *_media_notices(readings.media),
                        *_due_meetings(places, at),
                        *_staying(places, readings.leavings),
                    )
                    if notice.office is None or notice.office in known
                ),
                # Was der Nutzer beantworten muss, geht nie unter anderem unter.
                key=lambda notice: (
                    _NOT_URGENT.index(notice.kind) + 1 if notice.kind in _NOT_URGENT else 0,
                    notice.since,
                ),
            )
        ),
        closing=light,
        sources=sources,
        codex_limits=readings.helpers.limits.at(at) if readings.helpers.limits else None,
    )


def same_news(one: State, other: State) -> bool:
    """Ob beide dasselbe zeigen. Uhrzeiten, die mit jeder Lesung weiterlaufen, sind nichts Neues."""
    hints, other_hints = (
        [(source.name, source.hint) for source in state.sources] for state in (one, other)
    )
    return hints == other_hints and replace(one, at=other.at, sources=other.sources) == other


def owners_of(people: Iterable[Person]) -> dict[str | None, str]:
    """Zu jeder Kennung einer Sitzung die Person.

    Last, Plätze und Verbrauch stehen unter der Kennung einer Sitzung. Eine Person kann heute
    mehrere gehabt haben, und jede Quelle erfährt zu einer anderen Zeit von `/clear`.
    """
    return {session: person.id for person in people for session in person.all_sessions}


def loads_by_person(rows: Iterable[NamedLoad], owners: Mapping[str | None, str]) -> dict[str, Load]:
    loads: dict[str, Load] = {}
    for row in rows:
        if owner := owners.get(row.session):
            # Verdrängte bei mehreren Zeilen eine die andere, fehlte sie der Summe.
            loads[owner] = _together(loads[owner], row.load) if owner in loads else row.load
    return loads


def _office(
    office: Office,
    readings: Readings,
    boards: Boards,
    handed: Sequence[Handed] | None,
    light: Closing,
    at: datetime,
) -> OfficeState:
    team, board = readings.teams.get(office.id), boards.get(office.id)
    if team:
        team = with_last_meeting(team, board)
        done = done_since(board.completed, team.review) if board else 0
        team = replace(team, done_since_review=done)
    owners = owners_of(readings.people)
    loads = loads_by_person(readings.usage.rows, owners)
    here = [person for person in readings.people if person.office == office.id]
    roles = team.roles if team else ()
    checkout = readings.checkouts.get(office.id)
    found = credited(checkout, here, roles) if checkout else []
    handovers = None if handed is None else by_role(found, roles, here, handed)
    together = clashes(office, checkout, here) if checkout else ()
    own = own_work(checkout) if office.id in readings.safety.copied else checkout
    saved: Checkouts = {office.id: own} if office.id in readings.checkouts else {}
    commits: dict[str | None, list[Commit]] | None = None
    if checkout:
        commits = {person.id: [] for person in here} | {None: []}
        for credit in of_today(found, at):
            commits[credit.person.id if credit.person else None].append(credit.commit)
    team_here = crew_in(office.id, here)
    free = {each.id for each in here if board and is_free(each, board, readings.helpers, at)}
    orphans = readings.orphans(office.id)
    work = work_in(office, checkout, here)
    ready = board.dispatch.ready if board else ()

    def collides(person: Person, card: Ready) -> Obstacles:
        return stopping(card, person.id, board.dispatch, work) if board else ()

    members = tuple(
        Member(
            person,
            _assignment(person, _task(person, board)),
            loads.get(person.id),
            _spent(person, readings.spending, readings.fit.doubts),
            tuple(commits[person.id]) if commits else None,
            done=_done(person, board),
            handover=(
                handover := handover_of(person, office, handovers, readings.checkouts, roles)
            ),
            relief=progress_of(
                person,
                here,
                handover,
                own,
                roles,
                as_it_runs(person.model, office.models.of(person.own_role)),
                board,
            ),
            freshness=freshness_of(
                person,
                here,
                office,
                saved,
                roles,
                board,
                at,
                helpers := helpers_of(person, readings.helpers),
                [card.number for card in ready if collides(person, card)],
            ),
            shared_work=shared_work(person, together),
            helpers=helpers,
            next_card=(
                following := next_for(person, board, team_here, office.dispatch.spared, work)
                if board and person.id in free
                else None
            ),
            next_collides=(stopped := collides(person, following) if following else ()),
            comes_alone=following is not None
            and not stopped
            and comes_alone(following, person, readings.passed.get(person.id))
            and holding_up(person.role, orphans) is None,
            held_up_by=holding_up(person.role, orphans) if following else None,
            delivered=_delivered(person, board),
        )
        for person in here
    )
    around = Surroundings(office, here, saved, roles, board, handed, readings.limits, at)
    members = _with_way_home(members, around, light, readings.leavings)
    crew = _with_days(crew_of(office, team), readings.held.get(office.id, {}))
    offers = crew.offers(taken(readings.people, office.id))
    godot = readings.usage.godot.get(office.id, GodotPlaces(()))
    places = readings.places.get(office.id, {})

    def as_it_sits(offer: Offer) -> RoleState:
        return RoleState(offer, places.get(offer.role), outfit_of(offer.role, office.outfits))

    return OfficeState(
        office=office,
        members=members,
        godot=replace(godot, seats=tuple(owners.get(seat, seat) for seat in godot.seats)),
        team=team,
        renders=bool(godot.seats)
        or office.id in readings.usage.blender
        or office.id in readings.rendered,
        roles=tuple(map(as_it_sits, offers)),
        hidden=tuple(as_it_sits(row) for row in crew.rows if row.hidden and row not in offers),
        squads=with_names(office.squads, crew.called),
        templates=with_role_names(office.templates, crew.called),
        muster=readings.musters.get(office.id),
        board=board,
        spending=_spending(office, readings),
        load=None
        if readings.usage.machine is None
        else _sum(member.load for member in members if member.load),
        team_commits=tuple(commits[None]) if commits else None,
        guests=guests(office.id, set(owners), readings.helpers),
        codex=readings.helpers.codex.get(office.id),
        catching_up=readings.catching_up.get(office.id, ()),
        git=replace(in_brief(own, here), connected=office.connection.server is not None)
        if own
        else None,
        queue=readings.queues.get(office.id),
        halt=halt(
            office.dispatch,
            readings.limits.at(at) if readings.limits else None,
            len(busy_in(office.id, readings.people, board.dispatch)) if board else 0,
        ),
        day_end=readings.day_ends.get(office.id),
        drift=drift(board, team.leftover.sheet) if team and board else NONE,
        checks=checks_of(board.dispatch, team_here, office.dispatch.spared, free) if board else (),
        orphans=orphans,
        file_waits=waits_in(board.dispatch, team_here, work, office.dispatch.spared)
        if board
        else (),
    )


def _with_way_home(
    members: Iterable[Member],
    around: Surroundings,
    light: Closing,
    leavings: Mapping[str, Leaving],
) -> tuple[Member, ...]:
    each = tuple(members)
    obstacles: dict[str, list[Sentence]] = {}
    for obstacle in light.obstacles:
        if obstacle.person:
            obstacles.setdefault(obstacle.person, []).append(obstacle.reason)
    ways = homeward(
        around,
        obstacles,
        {member.person.id: member.handover for member in each},
        {
            member.person.id
            for member in each
            if any(helper.stage is HelperStage.WORKING for helper in member.helpers)
        },
        leavings,
    )
    return tuple(replace(member, homeward=ways.get(member.person.id)) for member in each)


def _delivered(person: Person, board: Tally | None) -> Out | None:
    out = board.dispatch.out if board else ()
    return next((each for each in out if each.to.id == person.id), None)


def _with_days(crew: Crew, held: Mapping[str, date]) -> Crew:
    days: dict[str, date] = {}
    for name, day in held.items():
        role = crew.called(name)
        days[role] = max(days.get(role, day), day)
    return replace(crew, rows=tuple(replace(row, held=days.get(row.role)) for row in crew.rows))


def _spent(
    person: Person, spending: Spending, doubts: Mapping[str, Doubt] | None
) -> Consumption | None:
    """Heute, zusammengezählt: Eine Person kann mehrere Sitzungen gehabt haben, auch in einem
    anderen Büro."""
    here = spending.offices.get(person.office)
    if here is None or doubts is None:
        return None
    own = [doubts[session] for session in person.all_sessions if session in doubts]
    if any(doubt.spoils(here.today.since) for doubt in own):
        return None
    return total(
        consumption
        for office in spending.offices.values()
        for session, consumption in office.today.sessions.items()
        if session in person.all_sessions
    )


def _spending(office: Office, readings: Readings) -> SpendingState | None:
    spending = readings.spending.offices.get(office.id)
    doubts = readings.fit.doubts
    if spending is None or doubts is None:
        return None
    # Wer im Stand steht, heißt dort vielleicht schon anders als bei der letzten Lesung.
    present = {
        session: Former(person.id, person.name, person.role)
        for person in readings.people
        for session in person.all_sessions
    }
    return by_person(office.id, spending, {**readings.spending.known, **present}, doubts)


def _together(one: Load, other: Load) -> Load:
    programs = {program.name: program for program in one.programs}
    for program in other.programs:
        same = programs.get(program.name, Program(program.name, 0, 0, 0, 0))
        programs[program.name] = Program(
            name=program.name,
            count=same.count + program.count,
            cpu=same.cpu + program.cpu,
            ram_mb=same.ram_mb + program.ram_mb,
            gpu=same.gpu + program.gpu,
            vram_mb=same.vram_mb + program.vram_mb,
        )
    return replace(_sum((one, other)), programs=tuple(programs.values()))


def _sum(loads: Iterable[Load]) -> Load:
    rows = tuple(loads)
    return Load(
        cpu=sum(row.cpu for row in rows),
        ram_mb=sum(row.ram_mb for row in rows),
        gpu=sum(row.gpu for row in rows),
        vram_mb=sum(row.vram_mb for row in rows),
    )


def _task(person: Person, board: Tally | None) -> Assignment | None:
    mine = (card for card in (board.running if board else ()) if card.person == person.id)
    return next(map(_assigned, mine), None)


def _assigned(card: CardInBrief) -> Assignment:
    return Assignment(str(card.number), card.title)


def _assignment(person: Person, task: Assignment | None) -> Assignment | None:
    """Ihre Aufgabe „In Arbeit“, sonst der Titel der Sitzung (docs/spec.md, Abschnitt 4)."""
    if task:
        return task
    if not person.title or only_names_role(person.title, person.role):
        return None
    return Assignment(None, person.title)


def _done(person: Person, board: Tally | None) -> tuple[Assignment, ...]:
    done = board.done if board else ()
    return tuple(_assigned(card) for card in done if card.person == person.id)


def _kind(person: Person) -> NoticeKind:
    if person.terminal and person.terminal.trouble:
        return NoticeKind.TERMINAL
    return NoticeKind.APPROVAL if person.needs_approval else NoticeKind.QUESTION


def _hash(request: PullRequest) -> str:
    return f"#{request.number}"


def _pull_requests(readings: Readings) -> Iterable[Notice]:
    """Je Büro eine Zeile. Kommt einer dazu, ist es etwas Neues."""
    connections = {office.id: office.connection for office in readings.offices}
    for office, contact in heard(connections, readings.contacts).items():
        waiting = contact.seen.desk.waiting if contact.seen.desk else ()
        if not waiting:
            continue
        newest = max(waiting, key=lambda request: request.number)
        titles = tuple(f"{_hash(each)} {each.title}" for each in waiting)
        yield Notice(
            f"{NoticeKind.PULL_REQUESTS.value}:{office}:{newest.number}",
            NoticeKind.PULL_REQUESTS,
            office,
            None,
            sentence("forge.waiting", count=len(waiting), title=titles[0]),
            newest.created,
            parts=titles if len(waiting) > 1 else (),
        )


def _media_notices(media: Mapping[str, Waiting]) -> Iterable[Notice]:
    for office, new in media.items():
        key = f"{NoticeKind.MEDIA.value}:{office}"
        yield Notice(key, NoticeKind.MEDIA, office, None, _news_words(new), new.since)


def _news_words(new: Waiting) -> Sentence:
    if not (new.sounds or new.films):
        return sentence("media.new_pictures", count=new.pictures)
    if not (new.pictures or new.films):
        return sentence("media.new_sounds", count=new.sounds)
    if not (new.pictures or new.sounds):
        return sentence("media.new_films", count=new.films)
    return sentence("media.new_things", count=new.pictures + new.sounds + new.films)


def _due_meetings(offices: Iterable[OfficeState], at: datetime) -> Iterable[Notice]:
    for place in offices:
        office, team, board = place.office, place.team, place.board
        if board is None or office.evening or not is_due(office, team, board, at):
            continue
        last = team.review if team else None
        key = f"{NoticeKind.MEETING.value}:{office.id}:{last.number if last else 0}"
        words = sentence("meeting.is_due", count=team.done_since_review if team else 0)
        since = max(board.completed)  # Fällig ist es erst, wenn etwas fertig ist.
        yield Notice(key, NoticeKind.MEETING, office.id, None, words, since)


def _staying(offices: Iterable[OfficeState], leavings: Mapping[str, Leaving]) -> Iterable[Notice]:
    for place in offices:
        ways = ((member.person, member.homeward) for member in place.members)
        for each in staying(place.office, ways, leavings):
            kind = NoticeKind.WARNING
            yield Notice(each.id, kind, place.office.id, None, each.words, each.since)


def _undeliverable(office: str, board: Tally) -> Iterable[Notice]:
    """Antworten, die das Büro nicht zustellen kann, mit dem Text zum Einfügen."""
    for reply in board.replies:
        key, question, to = undeliverable(office, reply), reply.question, reply.delivery.to
        if key is None or to is None or question.answered_at is None:
            continue
        words = sentence(
            "answers.undeliverable",
            who=to.role or to.name,
            number=str(reply.number),
            question=question.text,
        )
        kind, since = NoticeKind.WARNING, question.answered_at
        yield Notice(key, kind, office, to.id, words, since, suggestion=letter(reply))


def _to_decide(kind: NoticeKind, office: str, proposal: Proposal) -> Notice:
    return Notice(
        f"{kind.value}:{office}:{proposal.number}",
        kind,
        office,
        None,
        proposal.change,
        proposal.since,
        number=proposal.number,
        proposal=proposal,
    )


def _stuck(person: Person) -> Notice:
    """Eine Zeile je Person. Kommt noch eine Nachricht dazu, bleibt es dieselbe."""
    first = next(each for each in person.letters if each.id == person.stuck[0])
    marked = person.terminal is not None and person.terminal.marked is not None
    kind = NoticeKind.TERMINAL
    return Notice(
        f"{kind.value}:{person.id}:{first.id}",
        kind,
        person.office,
        person.id,
        sentence("terminal.stuck_marked" if marked else "terminal.stuck"),
        first.delivered or first.written,
    )


def _notices(readings: Readings, boards: Boards) -> Iterable[Notice]:
    for person in readings.people:
        if person.condition is Condition.WAITING_FOR_USER:
            kind = _kind(person)
            key = f"{kind.value}:{person.id}:{person.since.isoformat()}"
            yield Notice(key, kind, person.office, person.id, person.sentence, person.since)
        if person.stuck:
            yield _stuck(person)
    for office, board in boards.items():
        for asked in board.asked:
            key = f"{NoticeKind.TASK.value}:{office}:{asked.number}"
            yield Notice(
                key, NoticeKind.TASK, office, None, asked.text, asked.since, number=asked.number
            )
        yield from _undeliverable(office, board)
        if board.ideas:
            words = sentence("ideas.new", count=board.ideas.count)
            key = f"{NoticeKind.IDEAS.value}:{office}"
            yield Notice(key, NoticeKind.IDEAS, office, None, words, board.ideas.since)
        if proposal := proposal_in(board):
            yield _to_decide(NoticeKind.RULE, office, proposal)
        for wanted in guidelines_in(board):
            yield _to_decide(NoticeKind.GUIDELINE, office, wanted)
    yield from _pull_requests(readings)


def _warnings(readings: Readings, now: datetime) -> Iterable[Notice]:
    """Ohne die, um die sich das Büro gerade selbst kümmert. Half sein Anstupsen nicht, steht dabei,
    was es schon versucht hat."""
    offices = {each.id: each for each in readings.offices}
    people = {each.id: each for each in readings.people}
    for alert in readings.alerts:
        office, text, patrol = offices.get(alert.office or ""), alert.text, readings.patrol
        if office and patrol:
            person = people.get(alert.person or "")
            stand = stand_of(alert, office, person, patrol, readings.limits, now)
            if stand in (Stand.DUE, Stand.QUIET):
                continue
            if stand is Stand.TRIED and (nudge := about(alert, patrol)):
                time = _clock(nudge.at, now)
                text = sentence("patrol.tried", text=alert.text, time=time)
        yield Notice(
            id=alert.id,
            kind=NoticeKind.WARNING,
            office=alert.office,
            person=alert.person,
            text=text,
            since=alert.since,
            suggestion=alert.suggestion,
            addressee=alert.addressee,
            parts=tuple(part.text for part in alert.parts),
        )


def notices_of(readings: Readings, now: datetime) -> Iterable[Notice]:
    """Was die Wachrunde selbst findet: dass alle aufeinander warten und was nicht zusammenpasst.
    „In Ordnung so“ merkt sie sich unter `keys`."""
    for office in readings.offices:
        found = readings.standstill(office)
        if found and readings.patrol:
            yield from _standing(found, office, readings.patrol, readings.limits, now)
        for each in readings.findings(office, now):
            yield Notice(
                id=each.id,
                kind=NoticeKind.FINDING,
                office=office.id,
                person=None,
                text=each.text,
                since=each.since,
                parts=tuple(part.text for part in each.parts) if len(each.parts) > 1 else (),
                finding=each.kind,
                can_be_fixed=each.can_be_fixed,
                keys=each.keys,
            )


def _standing(
    found: Standstill, office: Office, patrol: Patrol, limits: Limits | None, now: datetime
) -> Iterable[Notice]:
    stand = stand_of_standstill(found, office, patrol, limits, now)
    if stand not in (Stand.OPEN, Stand.TRIED):
        return
    known = standstill_nudge(office.id, patrol)
    key, since = (known[0], min(found.since, known[1].at)) if known else (found.id, found.since)
    cards = together(
        (
            sentence("patrol.card", number=str(each.number), title=each.title)
            for each in found.cards
        ),
        "cards.need_and",
    )
    text = sentence(
        "patrol.standstill", count=len(found.cards), time=_clock(since, now), cards=cards or ""
    )
    if stand is Stand.TRIED and known:
        text = sentence("patrol.tried", text=text, time=_clock(known[1].at, now))
    yield Notice(
        id=key,
        kind=NoticeKind.WARNING,
        office=office.id,
        person=found.person.id,
        text=text,
        since=since,
        suggestion=sentence("patrol.carry_on") if is_reachable(found.person) else None,
        keys=(key,),
    )


def _clock(moment: datetime, now: datetime) -> str:
    return f"{moment.astimezone(now.tzinfo):%H:%M}"
