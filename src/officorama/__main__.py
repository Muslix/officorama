"""Kommandozeile: `start` zeigt das Büro, `weiter` löst jedes „Hold“, `fenster` zeigt jedes
versteckte Terminal, `platz` wartet auf einen Platz für ein schweres Programm, `messen` misst die
Last, `pruefen` zählt über Zeiträume."""

import argparse
import contextlib
import logging
import os
import platform
import secrets
import socket
import sys
import uuid
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace
from datetime import date, datetime
from functools import cache, partial
from pathlib import Path
from threading import Thread
from typing import BinaryIO, Literal, Never

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from officorama.board.adapters.access_files import AccessFiles
from officorama.board.adapters.backup_folders import BackupFolders
from officorama.board.adapters.board_file import STEPS, BoardFile
from officorama.board.adapters.board_paper import PLACE as COPY
from officorama.board.adapters.board_paper import BoardPaper
from officorama.board.adapters.folder_file import FolderFiles
from officorama.board.adapters.step_file import StepFiles
from officorama.board.application.board import Board
from officorama.board.application.copying import Copying
from officorama.board.application.counting import Counting
from officorama.board.application.delivering import Delivering
from officorama.board.application.safekeeping import Safekeeping
from officorama.buero.adapters.account_limits import AccountLimits
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.board_safety import BoardSafety
from officorama.buero.adapters.card_meter import CardMeter
from officorama.buero.adapters.claude_fit import ClaudeFit
from officorama.buero.adapters.counted_calls import CountedCalls
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_first_start import Lacks
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.measured_usage import MeasuredUsage
from officorama.buero.adapters.not_connected import NotConnected, not_connected
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.adapters.office_desks import OfficeDesks
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import LAYOUT as SETTINGS_LAYOUT
from officorama.buero.adapters.own_files import (
    AlertsFile,
    DayEndsFile,
    PeopleFile,
    PlacesFile,
    Settings,
)
from officorama.buero.adapters.own_first_start import OwnFirstStart
from officorama.buero.adapters.own_language import OwnLanguage
from officorama.buero.adapters.own_safety import OwnSafety
from officorama.buero.adapters.own_terminals import OwnTerminals
from officorama.buero.adapters.own_version import REPOSITORY, own_version
from officorama.buero.adapters.project_git import ProjectGit
from officorama.buero.adapters.project_merging import ProjectMerging
from officorama.buero.adapters.project_spending import ProjectSpending
from officorama.buero.adapters.project_teams import ProjectTeams
from officorama.buero.adapters.proposed_roles import ProposedRoles
from officorama.buero.adapters.recalled_messages import RecalledMessages
from officorama.buero.adapters.recorded_days import RecordedDays
from officorama.buero.adapters.recorded_history import RecordedHistory
from officorama.buero.adapters.round_meter import RoundMeter
from officorama.buero.adapters.session_people import Seen, SessionPeople
from officorama.buero.adapters.session_starts import SessionStarts
from officorama.buero.adapters.session_talks import SessionTalks
from officorama.buero.adapters.watched_alerts import WatchedAlerts
from officorama.buero.adapters.watched_helpers import WatchedHelpers
from officorama.buero.adapters.windows_autostart import WindowsAutostart
from officorama.buero.adapters.windows_folder_dialog import WindowsFolderDialog
from officorama.buero.adapters.windows_language import windows_language
from officorama.buero.application.allotting import load_bounds, slot_limits
from officorama.buero.application.building import Building
from officorama.buero.application.lookout import Lookout
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.application.staff import Staff
from officorama.buero.domain.held_meeting import with_last_meetings
from officorama.buero.domain.offers import crews_of, duty
from officorama.buero.domain.offices import spoken_in
from officorama.buero.domain.readings import Offices, Usage
from officorama.buero.domain.recasting import names_in, rosters_of
from officorama.buero.domain.taking_along import from_before
from officorama.buero.ports.first_start import Surroundings, System
from officorama.buero.ports.safety import Guard
from officorama.buero.ports.slimming import Slimmer
from officorama.buero.ports.sources import Sources
from officorama.codex.adapters.rollout_files import RolloutFiles
from officorama.codex.application.following import CodexFollower
from officorama.codex.domain.runs import Run
from officorama.diagnose.adapters.log_watch import LogWatch, fault_of
from officorama.diagnose.adapters.own_process import ThisProcess
from officorama.diagnose.adapters.run_file import RunFile
from officorama.diagnose.application.diagnostics import Diagnostics
from officorama.diagnose.application.notebook import Notebook
from officorama.diagnose.domain.trouble import Crash
from officorama.diagnose.ports.runs import RunMemory
from officorama.fassung.adapters.github import GitHub as Releases
from officorama.fassung.adapters.installations import Here, Installations
from officorama.fassung.application.updating import Updating
from officorama.git.adapters.forgejo import Forgejo
from officorama.git.adapters.git_bench import GitBench
from officorama.git.adapters.git_grounds import GitGrounds
from officorama.git.adapters.git_project import GitProject
from officorama.git.adapters.github import GitHub
from officorama.git.adapters.windows_keyring import WindowsKeyring
from officorama.git.application.desks import Desks
from officorama.git.application.following import RepositoryFollower
from officorama.git.application.merging import Merging
from officorama.git.application.passing_keyring import PassingKeyring
from officorama.git.domain.remote import Service
from officorama.last.adapters.windows import WindowsLoadSource
from officorama.last.application.meter import Meter
from officorama.last.application.table import table
from officorama.last.domain.godot import PLACES
from officorama.last.domain.programs import GODOT
from officorama.main import create_app
from officorama.mediathek.adapters.appraisal_files import AppraisalFiles
from officorama.mediathek.adapters.demo_appraisals import DemoAppraisals
from officorama.mediathek.adapters.demo_media import DemoMedia
from officorama.mediathek.adapters.demo_versions import DemoVersions
from officorama.mediathek.adapters.git_versions import GitVersions
from officorama.mediathek.adapters.measures import measure
from officorama.mediathek.adapters.pillow_previews import PillowPreviews
from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.adapters.windows_explorer import WindowsExplorer
from officorama.mediathek.application.appraising import Appraisals
from officorama.mediathek.application.browsing import Browsing
from officorama.plaetze.adapters.line_file import LineFile
from officorama.plaetze.adapters.platz import carry_out as wait_for_slot
from officorama.plaetze.adapters.platz import describe as describe_slots
from officorama.plaetze.application.granting import Granting
from officorama.plaetze.domain.limits import most_of
from officorama.programm.adapters.local_port import claim, is_open
from officorama.programm.adapters.log_file import NAME as LOG
from officorama.programm.adapters.log_file import keep_log
from officorama.programm.adapters.side_stage import Play, SideStage
from officorama.programm.adapters.windows_desktop import WindowsDesktop
from officorama.programm.application.window import Window
from officorama.programm.ports.desktop import Desktop
from officorama.shared.language import Language, Say, in_words, sentence, speaking
from officorama.shared.office import office_id
from officorama.shared.protection import new_token
from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_archive import TranscriptArchive
from officorama.sitzungen.adapters.transcript_beginning import TranscriptBeginnings
from officorama.sitzungen.adapters.transcript_earlier import TranscriptEarlier
from officorama.sitzungen.adapters.transcript_files import TranscriptFiles
from officorama.sitzungen.adapters.transcript_helpers import TranscriptHelpers
from officorama.sitzungen.adapters.transcript_moments import TranscriptMoments
from officorama.sitzungen.adapters.transcript_places import TranscriptPlaces
from officorama.sitzungen.adapters.transcript_probe import TranscriptProbe
from officorama.sitzungen.adapters.transcript_spending import TranscriptSpending
from officorama.sitzungen.adapters.transcript_talk import TranscriptTalk
from officorama.sitzungen.adapters.windows_files import open_shared
from officorama.sitzungen.adapters.windows_processes import WindowsProcesses
from officorama.sitzungen.application.fitting import Fitting
from officorama.sitzungen.application.following import Follower
from officorama.sitzungen.application.helping import HelperFollower
from officorama.sitzungen.application.recalling import Recalling
from officorama.sitzungen.application.recent import RecentPlaces
from officorama.sitzungen.application.running import RunningSessions
from officorama.sitzungen.application.talking import Talking
from officorama.steuerung.adapters.claude_setup import ClaudeSetup
from officorama.steuerung.adapters.claude_shelf import ClaudeShelf
from officorama.steuerung.adapters.enclosure_folder import EnclosureFolder
from officorama.steuerung.adapters.hook_file import python
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.adapters.order_files import OrderFiles
from officorama.steuerung.adapters.windows_terminals import WindowsTerminals
from officorama.steuerung.application.backstage import Backstage
from officorama.steuerung.application.launching import Launcher
from officorama.steuerung.application.steering import Released, Steering, release_all
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.adapters.project_ground import ProjectGround
from officorama.team.adapters.project_texts import texts_of
from officorama.team.application.following import TeamFollower
from officorama.team.application.founding import Founder
from officorama.team.application.rule_files import RuleFiles
from officorama.team.application.sheet import TaskSheets
from officorama.team.domain.tongue import tongue_of
from officorama.verbrauch.adapters.ledger_file import LedgerFile
from officorama.verbrauch.adapters.usage_file import UsageFile
from officorama.verbrauch.application.bookkeeping import Bookkeeper
from officorama.verbrauch.application.limit_watch import LimitWatch
from officorama.verlauf.adapters.git_repository import GitRepository, main_folder
from officorama.verlauf.adapters.history_file import LAYOUT as HISTORY_LAYOUT
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.as_json import (
    comparison_as_json,
    report_as_json,
    rounds_as_json,
)
from officorama.verlauf.application.examine import Examiner
from officorama.verlauf.application.looking_back import LookingBack
from officorama.verlauf.application.markdown import (
    comparison_as_markdown,
    report_as_markdown,
    rounds_as_markdown,
)
from officorama.verlauf.application.recorder import Recorder
from officorama.verlauf.application.rounds import RoundKeeper
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import HistoryError

logger = logging.getLogger(__name__)

HOST = "127.0.0.1"
PORT = 8787


MOVED = "CLAUDE_CONFIG_DIR"
"""Damit legt Claude Code alles woanders ab als in `~/.claude`."""


def claude_folder() -> Path:
    moved = os.environ.get(MOVED)
    return Path(moved) if moved else Path.home() / ".claude"


def codex_folder() -> Path:
    moved = os.environ.get("CODEX_HOME")
    return Path(moved) if moved else Path.home() / ".codex"


def open_meter(limited: Callable[[], Collection[str]] = frozenset) -> Meter:
    """Misst diesen PC. Geht nur unter Windows."""
    return Meter(
        WindowsLoadSource(),
        RegistryFiles(claude_folder() / "sessions"),
        limited=limited,
    )


def open_file(path: Path) -> BinaryIO:
    """Nur zum Lesen und so, dass die Sitzungen die Datei dabei ersetzen können."""
    return open_shared(path) if sys.platform == "win32" else path.open("rb")


def now() -> datetime:
    return datetime.now().astimezone()


def midnight(day: date) -> datetime:
    return at_this_pc(day.isoformat())


def own_folder() -> Path:
    """Alles, was das Programm selbst schreibt. Außerhalb von Windows nur zum Entwickeln. Denselben
    Ordner nennt `start_officorama.bat`."""
    local = os.environ.get("LOCALAPPDATA")
    return (Path(local) if local else Path.home() / ".local" / "share") / "Officorama"


def examiner(project: Path) -> Examiner:
    claude = claude_folder()
    return Examiner(
        TranscriptArchive(claude / "projects", open_file),
        RegistryFiles(claude / "sessions"),
        GitRepository(project),
        HistoryFile(own_folder()),
        now,
    )


def system_language() -> str:
    """Etwa `de_DE`; leer, wenn sie unbekannt ist."""
    return windows_language() if sys.platform == "win32" else ""


def own_language(settings: Settings) -> OwnLanguage:
    return OwnLanguage(settings, system_language)


def aside(action: Callable[[], None]) -> None:
    """Nebenher. Schließt das Büro, bricht es ab, statt das Beenden aufzuhalten."""
    Thread(target=action, name="runde", daemon=True).start()


def witness() -> RecordedHistory:
    """Schreibt den Verlauf mit und zählt bei jedem Meeting nebenher die Runde aus."""
    history = HistoryFile(own_folder())
    return RecordedHistory(
        Recorder(history),
        RoundKeeper(
            history,
            lambda project, period: examiner(Path(project)).report(project, period),
            aside,
        ),
    )


def open_days(history: RecordedHistory, staff: Staff) -> RecordedDays:
    folder = own_folder()
    ledger = LedgerFile(folder)
    files = TranscriptMoments(claude_folder() / "projects", open_file)
    return RecordedDays(
        LookingBack(HistoryFile(folder)),
        history.flush,
        ledger.sums,
        ledger.doubts,
        now=now,
        midnight=midnight,
        recall=RecalledMessages(partial(Recalling, files), staff.known).whole,
        known=staff.known,
    )


def mailboxes() -> MailboxFolders:
    return MailboxFolders(own_folder() / "post")


def open_steering() -> Steering:
    enclosures = EnclosureFolder(own_folder() / "anhang")
    return Steering(mailboxes(), enclosures, now, new_secret=lambda: secrets.token_hex(8))


def order_files(say: Say) -> OrderFiles:
    return OrderFiles(own_folder() / "post", own_folder() / "start", say)


def open_backstage(say: Say) -> Backstage:
    """Geht nur unter Windows."""
    return Backstage(order_files(say), WindowsTerminals(), now)


def running_sessions() -> RunningSessions:
    """Geht nur unter Windows."""
    return RunningSessions(RegistryFiles(claude_folder() / "sessions"), WindowsProcesses())


def open_people(
    running: RunningSessions,
    offices: AttachedOffices,
    staff: Staff,
    steering: Steering,
    teams: ProjectTeams,
    backstage: Backstage,
) -> SessionPeople:
    """Die Sitzungen dieses PCs."""
    claude = claude_folder()
    return SessionPeople(
        running,
        Follower(TranscriptFiles(claude / "projects", open_shared), now),
        staff,
        offices.current,
        steering,
        teams.teams,
        backstage,
    )


def open_starts(
    running: RunningSessions,
    staff: Staff,
    steering: Steering,
    folders: Folders,
    board: Board,
    settings: Settings,
    language: OwnLanguage,
    does: Callable[[str, str], str],
    speaks: Callable[[str], Language],
) -> SessionStarts:
    """Startet Sitzungen auf diesem PC. Geht nur unter Windows."""
    claude, own = claude_folder(), own_folder()
    launcher = Launcher(steering, WindowsTerminals(), order_files(language.say), running.read, now)

    def farewell() -> str | None:
        return language.say(sentence("terminal.farewell")) if settings.in_background() else None

    earlier = TranscriptEarlier(claude / "projects", open_file)
    return SessionStarts(
        launcher,
        earlier.of,
        staff,
        folders,
        AccessFiles(own, python()),
        new_session=lambda: str(uuid.uuid4()),
        answers=lambda office, person: board.replying.for_start(
            office, person, speaking(speaks(office))
        ),
        shelf=ClaudeShelf(Path.home(), open_file, os.environ.get(MOVED)),
        farewell=farewell,
        does=does,
        pass_on=board.pass_on,
        speaks=speaks,
    )


def open_helpers(
    offices: AttachedOffices,
    staff: Staff,
    runs: Callable[[], Sequence[Run] | None] = lambda: None,
    began: Callable[[], Mapping[str, datetime | None]] = dict[str, datetime | None],
) -> WatchedHelpers:
    projects = claude_folder() / "projects"
    return WatchedHelpers(
        CodexFollower(RolloutFiles(codex_folder() / "sessions", open_shared), now),
        HelperFollower(TranscriptHelpers(projects, open_shared), now),
        offices.current,
        staff.people,
        runs,
        began,
    )


def open_talks() -> SessionTalks:
    files = TranscriptTalk(claude_folder() / "projects", open_file)
    return SessionTalks(partial(Talking, files), now)


def open_spending(
    offices: AttachedOffices,
    staff: Staff,
    teams: ProjectTeams,
    boards: OfficeBoards,
    board: Board,
) -> ProjectSpending:
    projects = claude_folder() / "projects"
    transcripts = TranscriptSpending(projects, open_file)
    ledger = LedgerFile(own_folder())
    return ProjectSpending(
        Bookkeeper(transcripts, ledger),
        offices=offices.current,
        people=staff.people,
        known=staff.known,
        teams=lambda: with_last_meetings(teams.teams(), boards.latest()),
        now=now,
        midnight=midnight,
        beginning=TranscriptBeginnings(projects, open_file).of,
        boards=boards.latest,
        meter=CardMeter(board.numbers, LookingBack(HistoryFile(own_folder())), ledger.doubts, now),
        rounds=RoundMeter(board.meetings, ledger.doubts, now),
        watched=staff.watched,
    )


def open_limits() -> AccountLimits:
    usage = UsageFile(own_folder().parent / "ClaudeDeck", open_file)
    return AccountLimits(LimitWatch(usage, LedgerFile(own_folder()), now))


def open_guard(
    settings: Settings, folders: Folders, boards: BoardFile, offices: Callable[[], Offices]
) -> Guard:
    """Sichert das Board und legt auf Wunsch eine Kopie davon ins Projekt."""
    safety = OwnSafety(settings, folders)
    vault = BackupFolders(
        own_folder(), safety.folder, lambda folder: folder in folders.there([folder]), now
    )
    copying = Copying(boards, BoardPaper())
    keeping = Safekeeping(
        boards, vault, now, settings.retention, rosters=lambda: rosters_of(offices())
    )
    return Guard(keeping, copying, safety)


def open_media(folders: Folders) -> Browsing:
    return Browsing(
        lambda place: ProjectMedia(Path(place), open_file, folders.there),
        PillowPreviews(own_folder() / "vorschau"),
        measure,
        explorer=WindowsExplorer() if sys.platform == "win32" else None,
        versions=lambda place: GitVersions(Path(place), own_folder() / "frueher"),
    )


def open_appraisals() -> Appraisals:
    return Appraisals(AppraisalFiles(own_folder() / "ansehen"), now)


def with_demo_media(
    sources: Sources, now: Callable[[], datetime], language: Language = Language.GERMAN
) -> Sources:
    media = open_demo_media(now, language)
    seen = DemoAppraisals(media, now, language=language)
    return replace(sources, media=media, appraisals=Appraisals(seen, now))


def open_demo_media(now: Callable[[], datetime], language: Language = Language.GERMAN) -> Browsing:
    """Auf die Platte schreibt die Vorführung nichts, auch keine Vorschaubilder."""
    return Browsing(
        lambda place: DemoMedia(place, now, language=language),
        PillowPreviews(None),
        measure,
        versions=lambda place: DemoVersions(place, now, language=language),
    )


def first_start(settings: Settings) -> OwnFirstStart:
    system = System.WINDOWS if sys.platform == "win32" else System.LINUX
    there = Surroundings(system, reads=str(claude_folder()), keeps=str(own_folder()))
    return OwnFirstStart(settings, there, ClaudeSetup(Path.home(), open_file).look)


def recent_places() -> RecentPlaces:
    claude = claude_folder()
    return RecentPlaces(
        RegistryFiles(claude / "sessions"), TranscriptPlaces(claude / "projects", open_file)
    )


def open_diagnostics(crash: Crash | None = None) -> Diagnostics:
    """Ab jetzt steht jede Warnung des Programms auch im Heft."""
    notebook = Notebook(now)
    logging.getLogger().addHandler(LogWatch(notebook))
    system = f"{platform.platform()}, Python {platform.python_version()}"
    return Diagnostics(notebook, ThisProcess(), system, user=Path.home().name, crash=crash)


def open_fit(seen: Callable[[], Seen]) -> ClaudeFit:
    probe = TranscriptProbe(claude_folder() / "projects", open_file)
    return ClaudeFit(Fitting(probe), seen, now, LedgerFile(own_folder()))


def open_desks(checkouts: ProjectGit) -> OfficeDesks:
    """Fragt GitHub und Forgejo, wenn der Nutzer ein Büro verbunden hat. Ein Token merkt sich nur
    Windows; anderswo gilt es, bis das Programm endet."""
    keyring = WindowsKeyring("Officorama") if sys.platform == "win32" else PassingKeyring()
    forges = {Service.GITHUB: GitHub(now), Service.FORGEJO: Forgejo(now, keyring.read)}
    return OfficeDesks(Desks(forges, keyring, now), checkouts.origin)


def open_installations(port: int) -> Installations:
    own = own_folder()
    layouts = {
        "board.db": len(STEPS),
        "verlauf.db": HISTORY_LAYOUT,
        "einstellungen.json": SETTINGS_LAYOUT,
    }
    here = Here(cache(own_version), REPOSITORY, port, layouts)
    return Installations(own, here, Releases(), python(), BoardFile(own).changes_since, now)


def connected(
    history: RecordedHistory | None = None,
    diagnostics: Diagnostics | None = None,
    port: int = PORT,
) -> Sources:
    """Die echten Quellen. Zurückblicken lässt sich nur mit `history`, die den Verlauf schreibt."""
    installations = open_installations(port)
    settings, folders = Settings(own_folder()), Folders()
    founder = Founder(lambda project: ProjectGround(Path(project)))
    proposed = ProposedRoles(founder.propose)
    offices = AttachedOffices(settings, folders, proposed)
    language = own_language(settings)
    # Gesagt wird er erst beim Öffnen, in der Sprache, die dann gilt.
    title = partial(language.say, sentence("terminal.folder_dialog"))
    dialog = WindowsFolderDialog(title) if sys.platform == "win32" else None

    def spoken(folder: str) -> Language:
        return tongue_of(texts_of(Path(folder), open_file)) or language.language()

    attachments = OfficeFolders(settings, folders, proposed, recent_places().read, dialog, spoken)
    staff = Staff(
        PeopleFile(own_folder()),
        PlacesFile(own_folder()),
        now,
        new_id=lambda: uuid.uuid4().hex,
    )
    boards = BoardFile(own_folder())
    guard = open_guard(settings, folders, boards, offices.current)
    teams = ProjectTeams(
        lambda folder: TeamFollower(
            ProjectFiles(folder, open_file),
            now,
            lambda: names_in(offices.current(), office_id(str(folder))),
        ),
        offices=offices.current,
        settle=RoleBook(Board(boards, now).roles, attachments, guard.keeping.lost).settle,
        arrange=lambda read: staff.arrange(crews_of(offices.current(), read)),
    )
    checkouts = ProjectGit(
        lambda folder: RepositoryFollower(GitProject(folder, now)),
        offices=offices.current,
        people=staff.people,
        now=now,
    )
    desks = open_desks(checkouts)
    steering = open_steering()
    tallies = OfficeBoards(Counting(boards), now)
    safety = BoardSafety(guard, offices.current)
    spending = open_spending(offices, staff, teams, tallies, Board(boards, now))
    limits = open_limits()
    lookout = Lookout(AlertsFile(own_folder()), now, partial(load_bounds, settings))
    slots = Granting(LineFile(own_folder()))

    def alerts(usage: Callable[[], Usage | None]) -> WatchedAlerts:
        return WatchedAlerts(
            lookout,
            staff.people,
            usage,
            limits.latest,
            offices.current,
            checkouts.latest,
            safety.latest,
            spending.grown,
            diagnostics.crash if diagnostics else None,
            desks.latest,
            lambda: from_before(teams.teams(), tallies.handed(), staff.people()),
            waiting=lambda: {each.person for line in slots.lines() for each in line.waiting},
        )

    sources = replace(
        not_connected(),
        offices=offices,
        roles=staff,
        floor=staff,
        reliefs=staff,
        fresh_notes=staff,
        teams=teams,
        boards=tallies,
        board=Board(boards, now),
        delivering=Delivering(boards, now),
        spending=spending,
        limits=limits,
        alerts=alerts(lambda: None),
        acknowledgements=lookout,
        day_ends=DayEndsFile(own_folder()),
        checkouts=checkouts,
        helpers=open_helpers(offices, staff),
        git=checkouts,
        steps=StepFiles(own_folder()),
        folders=FolderFiles(own_folder()),
        grounds=GitGrounds(),
        merger=ProjectMerging(Merging(GitBench(own_folder() / "zusammenfuehren", (COPY,)))),
        desks=desks,
        attachments=attachments,
        rule_files=RuleFiles(lambda project: ProjectFiles(Path(project), open_file)),
        sheets=TaskSheets(lambda project: ProjectFiles(Path(project), open_file)),
        founder=founder,
        slimmer=Slimmer(
            ClaudeShelf(Path.home(), open_file, os.environ.get(MOVED)),
            CountedCalls(LedgerFile(own_folder()).used, staff.known),
        ),
        language=language,
        settings=settings,
        slots=slots,
        first_start=first_start(settings),
        demonstration=open_demonstration(port),
        safety=safety,
        guard=guard,
        media=open_media(folders),
        appraisals=open_appraisals(),
        talks=open_talks(),
        fit=open_fit(Seen),
        version=lambda: installations.running,
        updating=Updating(Releases(), installations, now, by_itself=sys.platform == "win32"),
        diagnostics=diagnostics,
        daybook=open_days(history, staff) if history else None,
    )
    if sys.platform != "win32":
        only_windows = sentence("source.people_only_windows")
        return replace(
            sources,
            people=NotConnected("Personen", only_windows),  # kein Text: So heißt die Quelle.
            usage=NotConnected("Last", sentence("source.load_only_windows")),
        )
    running, backstage = running_sessions(), open_backstage(language.say)
    limited = partial(slot_limits, settings)
    usage = MeasuredUsage(
        partial(open_meter, limited),
        offices.current,
        lambda: most_of(limited(), GODOT) or PLACES,
    )
    people = open_people(running, offices, staff, steering, teams, backstage)
    return replace(
        sources,
        people=people,
        fit=open_fit(people.seen),
        helpers=open_helpers(offices, staff, usage.codex_runs, people.began),
        controls=steering,
        starts=open_starts(
            running,
            staff,
            steering,
            folders,
            Board(boards, now),
            settings,
            language,
            does=lambda office, role: duty(offices.current(), teams.teams(), office, role),
            speaks=lambda office: spoken_in(offices.current(), office),
        ),
        terminals=OwnTerminals(settings, backstage),
        autostart=WindowsAutostart(home=installations.home),
        usage=usage,
        alerts=alerts(usage.latest),
    )


def open_demonstration(port: int) -> SideStage:
    """Die Vorführung neben dem Büro auf diesem Port."""

    def play(language: str, own: int) -> Play:
        sources, clock = demo(language=Language(language))
        building = Building(with_demo_media(sources, clock, Language(language)), clock)
        back = f"http://{HOST}:{port}/"
        return Play(server(building, own, console=False, back=back), lambda: building.watched)

    return SideStage(HOST, play)


def chosen_building(arguments: argparse.Namespace, crash: Crash | None = None) -> Building:
    if arguments.vorfuehrung:
        language = arguments.sprache or Language.GERMAN
        sources, clock = demo(
            standing_at=arguments.zeit,
            language=language,
            with_board=not arguments.ohne_board,
            newer_claude=arguments.neuere_version,
            after_crash=arguments.nach_absturz,
            new_release=arguments.neue_fassung,
            lacks=arguments.erster_start,
            after_meetings=arguments.nach_meetings,
        )
        sources = replace(sources, demonstration=open_demonstration(arguments.port))
        return Building(with_demo_media(sources, clock, language), clock)
    history = witness()
    return Building(
        connected(history, open_diagnostics(crash), arguments.port), now, witness=history
    )


class Server(uvicorn.Server):
    """Sagt Bescheid, sobald es antwortet. Beim Herunterfahren enden zuerst die offenen Ströme."""

    def __init__(
        self, config: uvicorn.Config, building: Building, opened: Callable[[], None]
    ) -> None:
        super().__init__(config)
        self._building = building
        self._opened = opened

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        self._opened()

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        self._building.dismiss()
        await super().shutdown(sockets)


def server(
    building: Building,
    port: int,
    opened: Callable[[], None] = lambda: None,
    console: bool = True,
    back: str = "",
) -> Server:
    def quit_program() -> None:
        running.should_exit = True

    config = uvicorn.Config(
        create_app(building, port, new_token(), quit_program, back),
        host=HOST,
        port=port,
        ws="none",
        timeout_graceful_shutdown=1,
        # Ohne Konsole gibt es kein `sys.stdout`, daran scheitert die Vorgabe von uvicorn.
        log_config=LOGGING_CONFIG if console else None,
        access_log=console,
    )
    running = Server(config, building, opened)
    return running


def serve(building: Building, port: int) -> int:
    running = server(building, port)
    with contextlib.suppress(KeyboardInterrupt):
        running.run()
    return 0 if running.started else 1


def serve_in_window(
    arguments: argparse.Namespace, desktop: Desktop, say: Say, runs: RunMemory | None = None
) -> int:
    """Zuerst der Port, dann die Quellen: Ein zweiter Start liest und schreibt nichts."""
    port: int = arguments.port
    window = Window(desktop, f"http://{HOST}:{port}/")
    claimed = claim(HOST, port)
    if claimed is None:
        if window.visit(lambda: is_open(HOST, port)):
            return 0
        logger.error("Port %s ist belegt, und dort antwortet kein Officorama", port)
        taken = say(sentence("command.port_taken", port=str(port)))
        helps = say(sentence("command.port_help"))
        desktop.complain(f"{taken}\n\n{helps}")
        return 1
    with claimed:
        crash = runs.begin(now()) if runs else None
        opened = window.back_again if arguments.nach_update else window.open
        running = server(chosen_building(arguments, crash), port, opened, console=False)
        running.run(sockets=[claimed])
        if runs:
            runs.end()
    logger.info("Büro geschlossen")
    return 0


def start_in_window(arguments: argparse.Namespace, say: Say) -> int:
    """Ohne Konsole: Was schiefgeht, steht im Protokoll, und eine Meldung sagt, wo."""
    desktop = WindowsDesktop()
    # Die Vorführung schreibt nichts.
    runs = None if arguments.vorfuehrung else RunFile(own_folder())
    try:
        keep_log(own_folder())
        return serve_in_window(arguments, desktop, say, runs)
    except (Exception, SystemExit) as error:  # uvicorn beendet sich mit `SystemExit`.
        logger.exception("Das Büro ist abgestürzt")
        if runs:
            runs.crashed(now(), fault_of(error))
        why = say(sentence("command.crash_log", log=str(own_folder() / LOG)))
        crashed = say(sentence("command.crashed"))
        desktop.complain(f"{crashed}\n\n{why}")
        return 1


def at_this_pc(text: str) -> datetime:
    """Ein Tag heißt 0 Uhr an diesem Tag; ohne Zeitzone gilt die dieses PCs."""
    return datetime.fromisoformat(text).astimezone()


def moment(say: Say, text: str) -> datetime:
    try:
        return at_this_pc(text)
    except ValueError:
        raise argparse.ArgumentTypeError(say(sentence("command.no_time", text=text))) from None


def examine(arguments: argparse.Namespace, fail: Callable[[str], Never], language: Language) -> str:
    say = speaking(language)
    folder: Path = arguments.ordner or main_folder(Path.cwd())
    if not folder.is_dir():
        fail(say(sentence("command.no_folder", folder=str(folder))))
    project = os.path.abspath(folder)  # `resolve` machte aus einem Netzlaufwerk seinen Server.
    if arguments.runden:
        try:
            rounds = HistoryFile(own_folder()).rounds(project)
        except HistoryError as error:
            fail(in_words(error.why, say))
        show = rounds_as_json if arguments.json else rounds_as_markdown
        return show(rounds, language)
    if arguments.von is None:
        fail(say(sentence("command.from_missing")))
    if arguments.von >= arguments.bis:
        fail(say(sentence("command.from_before_to")))
    period = Period(arguments.von, arguments.bis)
    if arguments.vergleich is None:
        report = examiner(folder).report(project, period, arguments.wort)
        show = report_as_json if arguments.json else report_as_markdown
        return show(report, language)
    chosen: datetime | Literal[True] = arguments.vergleich
    before = period.before() if chosen is True else Period(chosen, chosen + period.length)
    if before.overlaps(period) or before.begin > period.begin:
        fail(say(sentence("command.comparison_before")))
    comparison = examiner(folder).compare(project, before, period, arguments.wort)
    show = comparison_as_json if arguments.json else comparison_as_markdown
    return show(comparison, language)


def go_on(say: Say) -> int:
    done = release_all(mailboxes())
    if done == Released():
        said = sentence("command.nobody_on_hold")
    else:
        said = sentence("command.released", number=str(done.released))
    sys.stdout.write(f"{say(said)}\n")
    if done.failed:
        still = sentence("command.still_on_hold", number=str(done.failed))
        sys.stderr.write(f"{say(still)}\n")
    return 1 if done.failed else 0


def show_windows(say: Say) -> int:
    """Auch ohne Büro: Es weiß von jedem Fenster, das irgendein Büro versteckt hat."""
    shown = open_backstage(say).show_all()
    said = sentence("terminal.shown", count=shown) if shown else sentence("terminal.none_hidden")
    sys.stdout.write(f"{say(said)}\n")
    return 0


def command_line(say: Say) -> argparse.ArgumentParser:
    """Befehle und Optionen heißen in jeder Sprache gleich, nur die Hilfe folgt ihr."""

    def words(key: str) -> str:
        return say(sentence(key))

    time, given = words("command.time"), partial(moment, say)
    parser = argparse.ArgumentParser(prog="officorama")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("messen", help=words("command.measure"))
    commands.add_parser("weiter", help=words("command.resume"))
    commands.add_parser("fenster", help=words("terminal.command"))
    describe_slots(commands.add_parser("platz", help=words("slots.command_help")), say)
    start = commands.add_parser("start", help=words("command.start"))
    start.add_argument("--port", type=int, default=PORT)
    start.add_argument("--vorfuehrung", "--demo", action="store_true", help=words("command.demo"))
    start.add_argument(
        "--zeit", type=float, metavar=words("command.seconds"), help=words("command.demo_time")
    )
    start.add_argument(
        "--sprache",
        "--language",
        type=Language,
        choices=list(Language),
        help=words("command.demo_language"),
    )
    start.add_argument("--ohne-board", action="store_true", help=words("command.demo_no_board"))
    start.add_argument("--neuere-version", action="store_true", help=words("command.demo_newer"))
    start.add_argument("--nach-absturz", action="store_true", help=words("command.demo_crash"))
    start.add_argument("--neue-fassung", action="store_true", help=words("command.demo_release"))
    start.add_argument(
        "--erster-start",
        nargs="?",
        const=Lacks.NOTHING,
        type=Lacks,
        choices=list(Lacks),
        help=words("command.demo_first_start"),
    )
    start.add_argument("--nach-meetings", action="store_true", help=words("command.demo_meetings"))
    start.add_argument("--fenster", action="store_true", help=words("command.window"))
    start.add_argument("--nach-update", action="store_true", help=words("command.after_update"))
    check = commands.add_parser(
        "pruefen", help=words("command.examine"), description=words("command.examine_does")
    )
    check.add_argument("--von", type=given, metavar=time, help=words("command.from"))
    check.add_argument("--bis", type=given, metavar=time, default=now(), help=words("command.to"))
    check.add_argument(
        "--vergleich",
        nargs="?",
        const=True,
        type=given,
        metavar=time,
        help=words("command.comparison"),
    )
    check.add_argument("--wort", action="append", default=[], help=words("command.word"))
    check.add_argument("--ordner", type=Path, help=words("command.folder"))
    check.add_argument("--runden", action="store_true", help=words("command.rounds"))
    check.add_argument("--json", action="store_true", help=words("command.json"))
    return parser


def check_demo_options(
    arguments: argparse.Namespace, refuse: Callable[[str], Never], say: Say
) -> None:
    """Was nur die Vorführung kann, lehnt der Start sonst ab, statt es zu übergehen."""
    if arguments.zeit is not None and not (arguments.vorfuehrung and arguments.zeit >= 0):
        refuse(say(sentence("command.time_needs_demo")))
    for name, given in (
        ("--sprache", arguments.sprache),
        ("--ohne-board", arguments.ohne_board),
        ("--neuere-version", arguments.neuere_version),
        ("--nach-absturz", arguments.nach_absturz),
        ("--neue-fassung", arguments.neue_fassung),
        ("--erster-start", arguments.erster_start),
        ("--nach-meetings", arguments.nach_meetings),
    ):
        if given and not arguments.vorfuehrung:
            refuse(say(sentence("command.needs_demo", option=name)))


def main(argv: Sequence[str] | None = None) -> int:
    language = own_language(Settings(own_folder())).language()
    say = speaking(language)
    parser = command_line(say)
    arguments = parser.parse_args(argv)
    if arguments.command == "messen":
        sys.stdout.write(table(open_meter().measure(), say) + "\n")
        return 0
    if arguments.command == "weiter":
        return go_on(say)
    if arguments.command == "platz":
        return wait_for_slot(own_folder(), arguments, say)
    if arguments.command == "fenster":
        if sys.platform != "win32":
            parser.error(say(sentence("terminal.only_windows")))
        return show_windows(say)
    if arguments.command == "pruefen":
        # Auch in einer Datei oder Pipe unter Windows UTF-8, sonst scheitert schon „→“.
        sys.stdout.buffer.write(examine(arguments, parser.error, language).encode())
        return 0
    check_demo_options(arguments, parser.error, say)
    if arguments.fenster:
        if sys.platform != "win32":
            parser.error(say(sentence("command.window_only_windows")))
        return start_in_window(arguments, say)
    return serve(chosen_building(arguments), arguments.port)


if __name__ == "__main__":
    raise SystemExit(main())
