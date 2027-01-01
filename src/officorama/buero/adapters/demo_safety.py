"""Sicherungen und Kopien in der Vorführung. Auf die Platte schreibt sie nichts."""

from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import PureWindowsPath

from officorama.board.application.copying import Copying
from officorama.board.application.safekeeping import Safekeeping
from officorama.board.domain.backups import Backup, Health, newest_first
from officorama.buero.adapters.demo_board import DemoBoard
from officorama.buero.adapters.demo_offices import DemoOffices
from officorama.buero.adapters.demo_script import Script, ScriptEarlierBoard
from officorama.buero.adapters.demo_settings import DemoSettings
from officorama.buero.domain.known_settings import BACKUPS
from officorama.buero.domain.offices import copy_wanted
from officorama.buero.domain.recasting import rosters_of
from officorama.buero.ports.safety import Guard, SafeFolderError, SafetySettings
from officorama.shared.language import sentence

OWN = "C:\\Users\\du\\AppData\\Local\\Officorama\\sicherungen"  # kein Text: ein Pfad.


class DemoVault:
    """Dasselbe wie `Vault`. Verloren geht `board.db` hier nie."""

    def __init__(self, board: DemoBoard, script: Script, settings: DemoSettings) -> None:
        self._board = board
        self._kept: dict[Backup, DemoBoard] = {}
        self._settings = settings
        for office in script.offices:
            for earlier in office.board.earlier if office.board else ():
                at = script.begin - timedelta(days=earlier.days_ago, hours=4, minutes=50)
                self._kept[Backup.of(at, earlier.occasion)] = _as_it_was(board, office.id, earlier)

    @property
    def folder(self) -> str:
        chosen = self._settings.chosen(BACKUPS)
        return OWN if chosen is None else str(chosen)

    @property
    def elsewhere(self) -> bool:
        return self._settings.chosen(BACKUPS) is not None

    def same_drive(self) -> bool:
        return PureWindowsPath(self.folder).drive.upper() == PureWindowsPath(OWN).drive

    def health(self) -> Health:
        return Health.SOUND

    def begun(self) -> bool:
        return True

    def kept(self) -> Sequence[Backup]:
        return newest_first(self._kept)

    def keep(self, backup: Backup) -> None:
        self._kept[backup] = self._board.copy()

    def drop(self, backup: Backup) -> None:
        del self._kept[backup]

    def open(self, backup: Backup) -> DemoBoard:
        return self._kept[backup]

    def put_back(self, backup: Backup, prepare: Callable[[DemoBoard], None] | None = None) -> None:
        fresh = self._kept[backup].copy()
        if prepare:
            prepare(fresh)
        self._board.become(fresh)


class DemoSafety(SafetySettings):
    def __init__(self, settings: DemoSettings, offices: DemoOffices) -> None:
        self._settings = settings
        self._offices = offices

    def choose_folder(self, folder: str | None) -> None:
        if folder and not PureWindowsPath(folder).is_absolute():
            raise SafeFolderError(sentence("backup.no_path"))
        self._settings.keep({BACKUPS: folder})

    def want_copy(self, office: str, wanted: bool) -> None:
        self._offices.want_copy(office, wanted)

    def wants_copy(self, office: str) -> bool | None:
        return copy_wanted(self._offices.offices(), office)


class _DemoPaper:
    def put(self, folder: str, text: str, *, hint: str, empty: bool) -> None:
        pass


def demo_guard(
    board: DemoBoard,
    script: Script,
    offices: DemoOffices,
    settings: DemoSettings,
    now: Callable[[], datetime],
) -> Guard:
    return Guard(
        Safekeeping(
            board,
            DemoVault(board, script, settings),
            now,
            rosters=lambda: rosters_of(offices.offices()),
        ),
        Copying(board, _DemoPaper()),
        DemoSafety(settings, offices),
    )


def _as_it_was(board: DemoBoard, office: str, earlier: ScriptEarlierBoard) -> DemoBoard:
    then = board.copy()
    with then.changing(office) as sheet:
        for number in earlier.without:
            sheet.cards.pop(number, None)
            sheet.questions.pop(number, None)
        for number, title in earlier.titles.items():
            card = sheet.cards[number]
            sheet.cards[number] = replace(card, texts=replace(card.texts, title=title))
        for number, column in earlier.columns.items():
            sheet.cards[number] = replace(sheet.cards[number], column=column)
    return then
