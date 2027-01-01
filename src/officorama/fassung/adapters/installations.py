"""Jede Fassung in ihrem eigenen Ordner, die Daten von vorher daneben.

    %LOCALAPPDATA%\\Officorama\\fassung.txt      welche gilt (`shared/pointer.py`)
    %LOCALAPPDATA%\\Officorama\\fassungen\\
        v0.13.0\\                              Programm und `.venv`; `fertig`, wenn sie taugt
        daten-2026-12-29-164500\\              Sicherung vor einem Umschalten, mit `aufbau.json`
        stand.json                            die vorige Fassung, „Später“, wie es ausging
"""

import contextlib
import errno
import hashlib
import json
import logging
import os
import shutil
import socket
import sqlite3
import subprocess
import time
import zipfile
from collections.abc import Callable, Generator, Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path, PurePosixPath
from typing import Any

from pydantic import AwareDatetime, BaseModel, ValidationError

from officorama.fassung.adapters import switch
from officorama.fassung.domain.release import Release, checksum_of
from officorama.fassung.domain.updating import (
    Loss,
    Notes,
    Outcome,
    Previous,
    Report,
    UpdateError,
)
from officorama.fassung.ports.shelf import Shelf
from officorama.fassung.ports.workshop import Workshop
from officorama.shared.language import sentence
from officorama.shared.pointer import CHECKOUT, FOLDER, PACKAGES, package_in

logger = logging.getLogger(__name__)

READY, LAYOUTS, JOB = "fertig", "aufbau.json", "auftrag.json"
VERSION_FILE = "VERSION"
DATA = "daten-"
ROOM = 400_000_000
"""Bytes, die frei sein müssen, dazu noch einmal so viel, wie die Datenbanken groß sind."""
KEPT = 30 * 24 * 60 * 60
"""Sekunden. So lange findet eine laufende Sitzung den Code der Fassung, die sie startete."""
PATIENCE = 120
"""Sekunden, in denen eine Fassung antworten muss: Beim ersten Mal prüft sie der Virenschutz."""
SLOW = 900.0
_NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_OF_ANOTHER = frozenset({"VIRTUAL_ENV", "UV_PROJECT_ENVIRONMENT", "PYTHONPATH", "PYTHONHOME"})
"""Startet jemand das Büro mit `uv run`, meinen diese dessen Umgebung."""


class _Previous(BaseModel):
    version: str
    ordner: str
    daten: str
    zeit: AwareDatetime


class _Report(BaseModel):
    von: str
    nach: str
    zurueck: bool
    grund: Outcome | None


class _State(BaseModel):
    """`stand.json`."""

    stamm: str | None = None
    """Der Ordner, den der Nutzer eingerichtet hat. Dorthin zeigen seine Verknüpfungen."""
    vorige: _Previous | None = None
    spaeter: str | None = None
    meldung: _Report | None = None


class _Layouts(BaseModel):
    """`aufbau.json`: was die Fassung kannte, die diese Daten schrieb."""

    aufbau: dict[str, int]


@dataclass(frozen=True, slots=True)
class Here:
    """Das Büro, das gerade läuft."""

    version: Callable[[], str]
    folder: Path
    port: int
    layouts: Mapping[str, int]
    """Je Datei der Aufbau, den es kennt."""


def program(folder: str, *, console: bool, windows: bool = os.name == "nt") -> str:
    if windows:
        return os.path.join(folder, ".venv", "Scripts", f"python{'' if console else 'w'}.exe")
    return os.path.join(folder, ".venv", "bin", "python")


def installed_uv() -> str:
    """Wie „Officorama starten.bat“: Der Explorer kennt den Pfad oft erst nach dem Anmelden."""
    local, home = os.environ.get("LOCALAPPDATA", ""), str(Path.home())
    usual = (
        os.path.join(local, "Microsoft", "WinGet", "Links"),
        os.path.join(home, ".local", "bin"),
    )
    return shutil.which("uv") or shutil.which("uv", path=os.pathsep.join(usual)) or "uv"


class Installations(Workshop):
    def __init__(
        self,
        own: Path,
        here: Here,
        shelf: Shelf,
        python: str,
        changes_since: Callable[[datetime], int],
        now: Callable[[], datetime],
        *,
        windows: bool = os.name == "nt",
    ) -> None:
        """`changes_since` zählt, was seitdem am Board geschah."""
        self._own = own
        self._folder = own / FOLDER
        self._here = here
        self._shelf = shelf
        self._python = python
        self._changes_since = changes_since
        self._now = now
        self._windows = windows
        self._switching: subprocess.Popen[bytes] | None = None
        """Solange dieses Büro lebt, bleibt die Verbindung dorthin offen. So merkt es das Ende."""

    @property
    def running(self) -> str:
        return self._here.version()

    @property
    def home(self) -> Path:
        """Wohin Verknüpfungen zeigen sollen: Diesen Ordner räumt niemand weg."""
        root = self._state().stamm
        return Path(root) if root and Path(root).is_dir() else self._here.folder

    def notes(self) -> Notes:
        state = self._state()
        previous, report = self._previous(state), state.meldung
        return Notes(
            previous=previous and Previous(previous.version, previous.zeit),
            later=state.spaeter,
            report=report and Report(report.von, report.nach, report.zurueck, report.grund),
        )

    def put_off(self, version: str) -> None:
        self._remember(self._state().model_copy(update={"spaeter": version}))

    def forget_report(self) -> None:
        self._remember(self._state().model_copy(update={"meldung": None}))

    def tidy(self) -> None:
        state = self._state()
        needed = {self._here.folder.name}
        if state.vorige:
            needed |= {Path(state.vorige.ordner).name, state.vorige.daten}
        for folder in self._folders():
            if folder.name in needed:
                continue
            # Ohne `.venv` sind es wenige MB, und mehr brauchen Hook und Board einer Sitzung nicht.
            if folder.name.startswith("v"):
                shutil.rmtree(folder / ".venv", ignore_errors=True)
            with contextlib.suppress(OSError):
                if time.time() - _last_used(folder) > KEPT:
                    shutil.rmtree(folder, ignore_errors=True)

    def is_ready(self, release: Release) -> bool:
        folder = self._place(release)
        return (folder / READY).is_file() and os.path.exists(self._program(folder))

    def load(self, release: Release) -> None:
        folder = self._place(release)
        if (folder / READY).is_file():
            # Es fehlt nur ihr `.venv`. Der Code bleibt liegen: Vielleicht braucht ihn eine Sitzung.
            return
        assert release.archive  # noqa: S101 (ein anderes bietet `news` nicht an)
        name = release.archive.name
        loading = self._folder / "laden"
        with _spoken():
            self._need_room()
            for old in (loading, folder):
                if old.exists():
                    shutil.rmtree(old)
            loading.mkdir(parents=True)
            try:
                for each in (checksum_of(name), name):
                    self._shelf.fetch(release.version, each, loading)
                _check(loading / name, loading / checksum_of(name))
                _unpack(loading / name, folder)
                if (folder / VERSION_FILE).read_text(encoding="utf-8") != str(release.version):
                    raise UpdateError(sentence("update.wrong_archive"))
            finally:
                shutil.rmtree(loading, ignore_errors=True)

    def set_up(self, release: Release) -> None:
        # Der Ordner hat schon seinen endgültigen Namen: Ein `.venv` lässt sich nicht verschieben.
        command = [installed_uv(), "sync", "--locked", "--no-dev", "--compile-bytecode"]
        with _spoken():
            try:
                done = subprocess.run(  # noqa: S603 (fester Befehl, keine Shell)
                    command,
                    cwd=self._place(release),
                    stdin=subprocess.DEVNULL,
                    capture_output=True,
                    timeout=SLOW,
                    creationflags=_NO_WINDOW,
                    env={key: each for key, each in os.environ.items() if key not in _OF_ANOTHER},
                )
            except FileNotFoundError:
                raise UpdateError(sentence("update.no_uv")) from None
            except subprocess.TimeoutExpired:
                raise UpdateError(sentence("update.no_packages")) from None
        if done.returncode:
            logger.warning("uv sync: %s", done.stderr.decode(errors="replace"))
            raise UpdateError(sentence("update.no_packages"))

    def try_out(self, release: Release) -> None:
        folder = self._place(release)
        with closing(socket.socket()) as probe:
            probe.bind(("127.0.0.1", 0))
            port = int(probe.getsockname()[1])
        command = [self._program(folder, console=True), *_start(str(folder)), "--vorfuehrung"]
        with _spoken():
            process = switch.start([*command, "--port", str(port)], str(folder))
            try:
                if not switch.answers(process, port, PATIENCE):
                    raise UpdateError(sentence("update.does_not_run", version=str(release.version)))
            finally:
                switch.stop(process)
            (folder / READY).touch()

    def save(self) -> str:
        stamp = self._now().astimezone().strftime("%Y-%m-%d-%H%M%S")
        folder = self._folder / f"{DATA}{stamp}"
        with _spoken():
            self._need_room()
            folder.mkdir(parents=True)
            try:
                self._copy_data(folder)
            except BaseException:
                # Eine halbe Sicherung hielte später jemand für eine ganze.
                shutil.rmtree(folder, ignore_errors=True)
                raise
        return folder.name

    def _copy_data(self, folder: Path) -> None:
        for name in self._here.layouts:
            if name.endswith(".db") and (self._own / name).is_file():
                _copy_database(self._own / name, folder / name)
        for path in self._own.glob("*.json"):
            shutil.copy2(path, folder / path.name)
        layouts = _Layouts(aufbau=dict(self._here.layouts))
        (folder / LAYOUTS).write_text(layouts.model_dump_json(), encoding="utf-8")

    def switch(self, release: Release, saved: str) -> None:
        state = self._state()
        previous = {
            "version": self.running,
            "ordner": str(self._here.folder),
            "daten": saved,
            "zeit": self._now().isoformat(),
        }
        after = {"stamm": state.stamm or str(self._here.folder), "vorige": previous}
        side = self._side(str(release.version), str(self._place(release)))
        self._hand_over(side, after, self._folder / saved, self._here.layouts, back=False)

    def losses(self) -> Sequence[Loss]:
        previous = self._needed()
        folder = self._folder / previous.daten
        with _spoken():
            files = switch.unfit(str(self._own), str(folder), _layouts(folder))
            changes = self._changes_since(previous.zeit) if "board.db" in files else None
            # Umgebaut, aber seitdem nicht benutzt: Dann fehlt nachher nichts.
            lost = [name for name in files if name != "board.db" or changes]
            return [Loss(name, changes if name == "board.db" else None) for name in lost]

    def back(self) -> None:
        previous = self._needed()
        folder = self._folder / previous.daten
        # Sonst böte die alte Fassung gleich wieder an, was der Nutzer gerade verlässt.
        after = {"stamm": self._state().stamm, "spaeter": self.running}
        side = self._side(previous.version, previous.ordner)
        with _spoken():
            self._hand_over(side, after, folder, _layouts(folder), back=True)

    def _hand_over(
        self,
        target: Mapping[str, object],
        after: Mapping[str, object],
        data: Path,
        layouts: Mapping[str, int],
        *,
        back: bool,
    ) -> None:
        job = {
            "eigenes": str(self._own),
            "fassungen": str(self._folder),
            "port": self._here.port,
            "geduld": PATIENCE,
            "zurueck": back,
            "von": self._side(self.running, str(self._here.folder)),
            "nach": target,
            "vorher": self._state().model_dump(mode="json"),
            "danach": after,
            "daten": {"ordner": str(data), "aufbau": dict(layouts)},
        }
        with _spoken():
            # Ab jetzt zählt, wie lange sie niemand mehr benutzt.
            with contextlib.suppress(FileNotFoundError):
                os.utime(self._here.folder / READY)
            path = self._folder / JOB
            path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
            self._switching = subprocess.Popen(  # noqa: S603 (eigenes Skript)
                [self._python, "-I", "-S", switch.__file__, str(path)],
                cwd=self._folder,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_NO_WINDOW,
            )

    def _side(self, version: str, folder: str) -> dict[str, object]:
        inside = Path(folder).parent == self._folder
        how = ["--fenster", "--nach-update"] if self._windows else []
        port = ["--port", str(self._here.port)]
        return {
            "version": version,
            "name": Path(folder).name if inside else CHECKOUT,
            "ordner": folder,
            "befehl": [self._program(Path(folder)), *_start(folder), *how, *port],
        }

    def _program(self, folder: Path, *, console: bool = False) -> str:
        return program(str(folder), console=console, windows=self._windows)

    def _place(self, release: Release) -> Path:
        return self._folder / str(release.version)

    def _folders(self) -> Iterable[Path]:
        with contextlib.suppress(OSError):
            for each in list(self._folder.iterdir()):
                if each.is_dir() and each.name.startswith(("v", DATA)):
                    yield each

    def _need_room(self) -> None:
        self._own.mkdir(parents=True, exist_ok=True)
        sizes = (self._own / name for name in self._here.layouts)
        needed = ROOM + sum(path.stat().st_size for path in sizes if path.is_file())
        free = shutil.disk_usage(self._own).free
        if free < needed:
            raise UpdateError(
                sentence("update.no_room", free=free // 10**6, needed=needed // 10**6)
            )

    def _needed(self) -> _Previous:
        previous = self._previous(self._state())
        if previous is None:
            raise UpdateError(sentence("update.no_previous"))
        return previous

    def _previous(self, state: _State) -> _Previous | None:
        """Nur, wenn sich dorthin noch zurückgehen lässt."""
        previous = state.vorige
        if previous is None or Path(previous.ordner) == self._here.folder:
            return None
        there = os.path.exists(self._program(Path(previous.ordner)))
        saved = (self._folder / previous.daten / LAYOUTS).is_file()
        return previous if there and saved else None

    def _state(self) -> _State:
        try:
            return _State.model_validate_json((self._folder / switch.STATE).read_bytes())
        except OSError, ValidationError:
            return _State()

    def _remember(self, state: _State) -> None:
        with _spoken():
            self._folder.mkdir(parents=True, exist_ok=True)
            job: dict[str, Any] = {"fassungen": str(self._folder)}
            switch.note(job, state.model_dump(mode="json"))


def _start(folder: str) -> tuple[str, ...]:
    """Diesen Aufruf mit `--port`, `--fenster`, `--nach-update` und `--vorfuehrung` kennt jede
    Fassung: Eine ältere startet damit die neue und umgekehrt. Vor der Umbenennung hieß nur das
    Paket anders (ADR 0088)."""
    return ("-m", package_in(folder) or PACKAGES[0], "start")


def _layouts(folder: Path) -> dict[str, int]:
    try:
        return _Layouts.model_validate_json((folder / LAYOUTS).read_bytes()).aufbau
    except OSError, ValidationError:
        raise UpdateError(sentence("update.no_previous")) from None


def _last_used(folder: Path) -> float:
    ready = folder / READY
    return (ready if ready.exists() else folder).stat().st_mtime


def _check(archive: Path, checksum: Path) -> None:
    published = checksum.read_text(encoding="utf-8").split()[:1]
    with archive.open("rb") as file:
        found = hashlib.file_digest(file, "sha256").hexdigest()
    if published != [found]:
        raise UpdateError(sentence("update.wrong_checksum"))


def _unpack(archive: Path, folder: Path) -> None:
    try:
        with zipfile.ZipFile(archive) as packed:
            for name in packed.namelist():
                parts = PurePosixPath(name.replace("\\", "/")).parts
                if ".." in parts or name.startswith(("/", "\\")) or ":" in name:
                    raise UpdateError(sentence("update.wrong_archive"))
            packed.extractall(folder)
    except zipfile.BadZipFile:
        raise UpdateError(sentence("update.wrong_archive")) from None


def _copy_database(path: Path, target: Path) -> None:
    """Der ganze Stand von jetzt, auch wenn gerade jemand schreibt (ADR 0034)."""
    with closing(sqlite3.connect(path, timeout=10)) as file, closing(sqlite3.connect(target)) as to:
        file.backup(to)
        [verdict] = to.execute("PRAGMA quick_check(1)").fetchone()
    if verdict != "ok":
        raise UpdateError(sentence("update.not_saved", file=path.name, problem=str(verdict)))


@contextlib.contextmanager
def _spoken() -> Generator[None]:
    """Was die Platte dagegen hat, als ganzer Satz."""
    try:
        yield
    except OSError as error:
        logger.warning("Aktualisieren: %s", error)
        if error.errno in (errno.ENOSPC, errno.EDQUOT):
            raise UpdateError(sentence("update.full")) from error
        problem = error.strerror or type(error).__name__
        raise UpdateError(sentence("update.disk", problem=problem)) from error
    except sqlite3.Error as error:
        raise UpdateError(sentence("update.not_saved_why", problem=str(error))) from error
