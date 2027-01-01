"""Eine Fassung laden, prüfen, einrichten, ausprobieren; die Daten sichern und zurückgehen."""

import errno
import hashlib
import io
import json
import os
import shutil
import sqlite3
import sys
import time
import zipfile
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest

from officorama.fassung.adapters import installations, switch
from officorama.fassung.adapters.installations import (
    KEPT,
    READY,
    Here,
    Installations,
    installed_uv,
    program,
)
from officorama.fassung.domain.release import Release
from officorama.fassung.domain.updating import Loss, Notes, Outcome, Previous, Report, UpdateError
from officorama.fassung.domain.version import Version
from officorama.fassung.ports.shelf import Shelf
from officorama.shared.language import Sentence
from tests.unit.offices import NOON
from tests.unit.test_releases import a_release
from tests.unit.test_switching import SERVER, database, rows_of

NEW = "v0.13.0"
RELEASE = a_release(NEW)
UV = """#!/bin/sh
mkdir -p .venv/bin
printf '#!/bin/sh\\nexec "{python}" "{server}" "$6" {status} neu\\n' > .venv/bin/python
chmod +x .venv/bin/python
echo "$@" "$VIRTUAL_ENV" > uv.log
exit {code}
"""


def packed(files: Mapping[str, str]) -> bytes:
    data = io.BytesIO()
    with zipfile.ZipFile(data, "w") as archive:
        for name, text in files.items():
            archive.writestr(name, text)
    return data.getvalue()


GOOD = packed({"VERSION": NEW, "src/officorama/main.py": "", "pyproject.toml": ""})


class FakeShelf(Shelf):
    def __init__(self) -> None:
        self.archive = GOOD
        self.checksum: str | None = None

    def releases(self) -> Sequence[Release]:
        raise AssertionError

    def fetch(self, version: Version, name: str, folder: Path) -> None:
        if name.endswith(".sha256"):
            checksum = self.checksum or hashlib.sha256(self.archive).hexdigest()
            (folder / name).write_text(f"{checksum}  {name}\n", encoding="utf-8")
        else:
            (folder / name).write_bytes(self.archive)


class Shop:
    def __init__(self, root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.root = root
        self.own = root / "Officorama"
        self.home = root / "daheim"
        self.home.mkdir()
        self.shelf = FakeShelf()
        self.changes = 4
        self.jobs: list[Any] = []
        self.version, self.folder = "v0.12.0", self.home
        self.layouts = {"board.db": 1, "verlauf.db": 2, "einstellungen.json": 1}
        self.tools = root / "werkzeug"
        self.tools.mkdir()
        monkeypatch.setenv("PATH", f"{self.tools}{os.pathsep}/usr/bin{os.pathsep}/bin")
        monkeypatch.setenv("VIRTUAL_ENV", "fremd")
        monkeypatch.setattr(Path, "home", lambda: root)
        monkeypatch.setattr(installations, "PATIENCE", 5)

    @property
    def here(self) -> Installations:
        """Jedes Mal wie nach einem Neustart."""
        return Installations(
            self.own,
            Here(lambda: self.version, self.folder, 8787, self.layouts),
            self.shelf,
            sys.executable,
            lambda _: self.changes,
            lambda: NOON,
            windows=False,
        )

    @property
    def place(self) -> Path:
        return self.own / "fassungen" / NEW

    def has_uv(self, status: int = 200, code: int = 0) -> None:
        server = self.root / "server.py"
        server.write_text(SERVER, encoding="utf-8")
        uv = self.tools / "uv"
        text = UV.format(python=sys.executable, server=server, status=status, code=code)
        uv.write_text(text, encoding="utf-8")
        uv.chmod(0o755)

    def has_environment(self, folder: Path) -> None:
        (folder / ".venv" / "bin").mkdir(parents=True)
        (folder / ".venv" / "bin" / "python").touch()

    def moved_on(self) -> None:
        """Die neue läuft: `switch.py` hat `danach` aufgeschrieben."""
        [job] = self.jobs
        switch.note(job, job["danach"] | {"meldung": switch.told(job, None)})
        self.version, self.folder = NEW, self.place
        self.jobs.clear()


@pytest.fixture
def shop(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Shop:
    shop = Shop(tmp_path, monkeypatch)
    popen = installations.subprocess.Popen

    def ordered(command: Sequence[str], **options: Any) -> Any:
        if switch.__file__ not in command:
            return popen(command, **options)
        assert command[1:3] == ["-I", "-S"]
        shop.jobs.append(json.loads(Path(command[-1]).read_text(encoding="utf-8")))
        return None

    monkeypatch.setattr(installations.subprocess, "Popen", ordered)
    return shop


def refused(step: Callable[[], object]) -> str:
    with pytest.raises(UpdateError) as caught:
        step()
    assert isinstance(caught.value.why, Sentence)
    assert str(caught.value)
    return caught.value.why.key.removeprefix("update.")


posix = pytest.mark.skipif(os.name == "nt", reason="braucht eine Shell")


@posix
def test_a_version_is_set_up_beside_the_running_one(shop: Shop) -> None:
    shop.has_uv()
    here = shop.here
    assert here.is_ready(RELEASE) is False
    here.load(RELEASE)
    assert (shop.place / "VERSION").read_text(encoding="utf-8") == NEW
    assert not (shop.own / "fassungen" / "laden").exists()
    here.set_up(RELEASE)
    # Die Umgebung, in der das Büro selbst läuft, geht `uv` nichts an.
    called = (shop.place / "uv.log").read_text(encoding="utf-8").strip()
    assert called == "sync --locked --no-dev --compile-bytecode"
    assert here.is_ready(RELEASE) is False
    here.try_out(RELEASE)
    assert here.is_ready(RELEASE) is True


@posix
def test_a_version_that_does_not_answer_is_not_ready(
    shop: Shop, monkeypatch: pytest.MonkeyPatch
) -> None:
    shop.has_uv(status=500)
    here = shop.here
    here.load(RELEASE)
    here.set_up(RELEASE)
    monkeypatch.setattr(installations, "PATIENCE", 1)
    assert refused(lambda: here.try_out(RELEASE)) == "does_not_run"
    assert here.is_ready(RELEASE) is False


@posix
def test_packages_that_cannot_be_fetched(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    here = shop.here
    here.load(RELEASE)
    assert refused(lambda: here.set_up(RELEASE)) == "no_uv"
    shop.has_uv(code=1)
    assert refused(lambda: here.set_up(RELEASE)) == "no_packages"
    (shop.tools / "uv").write_text("#!/bin/sh\nexec sleep 30\n", encoding="utf-8")
    monkeypatch.setattr(installations, "SLOW", 0.2)
    assert refused(lambda: here.set_up(RELEASE)) == "no_packages"


def test_a_wrong_checksum_leaves_nothing_behind(shop: Shop) -> None:
    for checksum in ("0" * 64, " "):
        shop.shelf.checksum = checksum
        assert refused(lambda: shop.here.load(RELEASE)) == "wrong_checksum"
        assert list((shop.own / "fassungen").iterdir()) == []


@pytest.mark.parametrize(
    "archive",
    [
        b"kein Zip",
        packed({"VERSION": "v0.99.0"}),
        packed({"VERSION": NEW, "../boese.txt": ""}),
        packed({"VERSION": NEW, "/boese.txt": ""}),
        packed({"VERSION": NEW, "C:/boese.txt": ""}),
        packed({"VERSION": NEW, "x\\..\\..\\boese.txt": ""}),
    ],
)
def test_an_archive_that_is_something_else(shop: Shop, archive: bytes) -> None:
    shop.shelf.archive = archive
    assert refused(lambda: shop.here.load(RELEASE)) == "wrong_archive"
    assert list(shop.root.rglob("boese*")) == []


def test_half_a_version_from_last_time_is_replaced(shop: Shop) -> None:
    shop.place.mkdir(parents=True)
    (shop.place / "rest").touch()
    shop.here.load(RELEASE)
    assert not (shop.place / "rest").exists()
    # Eine, die schon einmal lief, bleibt: Vielleicht braucht eine Sitzung ihren Code.
    (shop.place / READY).touch()
    shop.shelf.archive = b""
    shop.here.load(RELEASE)
    assert (shop.place / "VERSION").exists()


def test_without_room_nothing_begins(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    usage = shutil.disk_usage(shop.root)._replace(free=10_000_000)

    def nearly_full(_: object) -> object:
        return usage

    monkeypatch.setattr(shutil, "disk_usage", nearly_full)
    assert refused(lambda: shop.here.load(RELEASE)) == "no_room"
    assert refused(shop.here.save) == "no_room"


@pytest.mark.parametrize(("number", "key"), [(errno.ENOSPC, "full"), (errno.EACCES, "disk")])
def test_what_the_disk_says_becomes_a_sentence(
    shop: Shop, monkeypatch: pytest.MonkeyPatch, number: int, key: str
) -> None:
    def refuses(*_: object) -> None:
        raise OSError(number, os.strerror(number))

    monkeypatch.setattr(shop.shelf, "fetch", refuses)
    assert refused(lambda: shop.here.load(RELEASE)) == key


def test_saving_copies_databases_and_settings(shop: Shop) -> None:
    shop.own.mkdir()
    database(shop.own / "board.db", 1, "Karte")
    (shop.own / "einstellungen.json").write_text("{}", encoding="utf-8")
    (shop.own / "officorama.log").touch()
    name = shop.here.save()
    folder = shop.own / "fassungen" / name
    assert rows_of(folder / "board.db") == ["Karte"]
    assert {each.name for each in folder.iterdir()} == {
        "board.db",
        "einstellungen.json",
        "aufbau.json",
    }


def test_a_damaged_database_is_not_a_backup(shop: Shop, monkeypatch: pytest.MonkeyPatch) -> None:
    shop.own.mkdir()
    (shop.own / "board.db").write_bytes(b"keine Datenbank" * 100)
    assert refused(shop.here.save) == "not_saved_why"
    assert list((shop.own / "fassungen").iterdir()) == []
    (shop.own / "board.db").unlink()
    database(shop.own / "board.db", 1, "x")

    class Doubtful(sqlite3.Connection):
        def execute(self, sql: str, *more: Any) -> Any:
            return super().execute("SELECT 'Seite 3 fehlt'" if "quick_check" in sql else sql, *more)

    connect = sqlite3.connect

    def doubtful(path: Path, timeout: float = 5) -> sqlite3.Connection:
        return connect(path, timeout=timeout, factory=Doubtful)

    monkeypatch.setattr(installations.sqlite3, "connect", doubtful)
    assert refused(shop.here.save) == "not_saved"


def test_the_order_to_switch_says_everything(shop: Shop) -> None:
    here = shop.here
    here.put_off("v0.12.5")
    saved = here.save()
    here.switch(RELEASE, saved)
    [job] = shop.jobs
    assert job["nach"] == {
        "version": NEW,
        "name": NEW,
        "ordner": str(shop.place),
        "befehl": [
            str(shop.place / ".venv" / "bin" / "python"),
            *("-m", "officorama", "start", "--port", "8787"),
        ],
    }
    # Der Ordner, den der Nutzer selbst eingerichtet hat, heißt für die .bat nur „hier“.
    assert (job["von"]["name"], job["von"]["ordner"]) == ("-", str(shop.home))
    assert job["vorher"]["spaeter"] == "v0.12.5"
    assert job["danach"]["stamm"] == str(shop.home)
    assert job["danach"]["vorige"]["daten"] == saved
    assert job["daten"]["aufbau"] == shop.layouts
    assert job["zurueck"] is False


def test_a_version_from_before_is_started_by_its_old_name(shop: Shop) -> None:
    (shop.home / "src" / "teambuero").mkdir(parents=True)
    (shop.home / "src" / "teambuero" / "main.py").touch()
    here = shop.here
    here.switch(RELEASE, here.save())
    [job] = shop.jobs
    assert job["von"]["befehl"][1:4] == ["-m", "teambuero", "start"]
    assert job["nach"]["befehl"][1:4] == ["-m", "officorama", "start"]


def test_on_windows_the_window_comes_back(shop: Shop) -> None:
    here = Installations(
        shop.own,
        Here(lambda: "", shop.home, 1, {}),
        shop.shelf,
        "",
        lambda _: 0,
        lambda: NOON,
        windows=True,
    )
    here.switch(RELEASE, here.save())
    command = shop.jobs[0]["nach"]["befehl"]
    assert command[0].endswith("pythonw.exe")
    assert command[4:6] == ["--fenster", "--nach-update"]
    assert program("x", console=True, windows=True).endswith("python.exe")


def test_after_the_update_there_is_a_way_back(shop: Shop) -> None:
    shop.own.mkdir()
    database(shop.own / "board.db", 1, "alt")
    shop.has_environment(shop.home)
    here = shop.here
    here.switch(RELEASE, here.save())
    shop.moved_on()
    assert shop.here.notes() == Notes(
        Previous("v0.12.0", NOON), None, Report("v0.12.0", NEW, False, None)
    )
    assert shop.here.home == shop.home
    # Derselbe Aufbau: Nichts geht verloren.
    assert shop.here.losses() == []
    database(shop.own / "board.db", 2, "seitdem")
    (shop.own / "einstellungen.json").write_text('{"fassung": 2}', encoding="utf-8")
    # Die Einstellungen gab es damals noch nicht: Es gibt nichts zurückzuholen.
    assert shop.here.losses() == [Loss("board.db", 4)]
    shop.changes = 0
    assert shop.here.losses() == []
    shop.place.mkdir()
    (shop.place / READY).touch()
    shop.here.back()
    [job] = shop.jobs
    assert (job["zurueck"], job["nach"]["name"], job["danach"]["spaeter"]) == (True, "-", NEW)
    assert job["danach"]["stamm"] == str(shop.home)


def test_other_files_are_lost_without_a_number(shop: Shop) -> None:
    shop.own.mkdir()
    database(shop.own / "verlauf.db", 2, "alt")
    shop.has_environment(shop.home)
    shop.here.switch(RELEASE, shop.here.save())
    shop.moved_on()
    database(shop.own / "verlauf.db", 3)
    assert shop.here.losses() == [Loss("verlauf.db", None)]


def test_without_its_program_or_its_data_there_is_no_way_back(shop: Shop) -> None:
    assert refused(shop.here.losses) == "no_previous"
    shop.has_environment(shop.home)
    shop.here.switch(RELEASE, shop.here.save())
    shop.moved_on()
    assert shop.here.notes().previous
    [saved] = (shop.own / "fassungen").glob("daten-*")
    (saved / "aufbau.json").write_text("kaputt", encoding="utf-8")
    assert refused(shop.here.back) == "no_previous"
    shutil.rmtree(saved)
    assert shop.here.notes().previous is None
    # Wer wieder die alte startet, geht nicht zu sich selbst zurück.
    shop.folder = shop.home
    assert shop.here.notes().previous is None


def test_the_result_stays_until_it_is_read(shop: Shop) -> None:
    here = shop.here
    here.put_off(NEW)
    state = shop.own / "fassungen" / "stand.json"
    told = {"von": "a", "nach": "b", "zurueck": True, "grund": "platz"}
    state.write_text(json.dumps({"spaeter": NEW, "meldung": told}), encoding="utf-8")
    assert here.notes() == Notes(None, NEW, Report("a", "b", True, Outcome.FULL))
    here.forget_report()
    assert here.notes() == Notes(None, NEW, None)
    state.write_text("kaputt", encoding="utf-8")
    assert here.notes() == Notes()
    assert here.home == shop.home


def test_tidying_keeps_what_is_needed(shop: Shop) -> None:
    folder = shop.own / "fassungen"
    long_ago = time.time() - KEPT - 60
    for name in ("v0.10.0", "v0.11.0", "v0.12.0", NEW, "daten-alt", "daten-neu", "daten-jetzt"):
        (folder / name / ".venv" / "bin").mkdir(parents=True)
        (folder / name / ".venv" / "bin" / "python").touch()
        (folder / name / READY).touch()
        (folder / name / "aufbau.json").write_text('{"aufbau": {}}', encoding="utf-8")
    (folder / "fremd.txt").touch()
    for name in ("v0.10.0", "v0.12.0", "daten-alt", "daten-jetzt"):
        os.utime(folder / name / READY, (long_ago, long_ago))
    before = {
        "version": "v0.12.0",
        "ordner": str(folder / "v0.12.0"),
        "daten": "daten-jetzt",
        "zeit": NOON.isoformat(),
    }
    (folder / "stand.json").write_text(json.dumps({"vorige": before}), encoding="utf-8")
    shop.version, shop.folder = NEW, folder / NEW
    shop.here.tidy()
    left = {each.name for each in folder.iterdir()}
    assert left == {
        *("v0.11.0", "v0.12.0", NEW, "daten-neu", "daten-jetzt"),
        *("fremd.txt", "stand.json"),
    }
    # Den Code braucht vielleicht noch eine Sitzung, die Pakete nicht.
    assert not (folder / "v0.11.0" / ".venv").exists()
    assert (folder / "v0.12.0" / ".venv").exists()


def test_tidying_without_anything_there(shop: Shop) -> None:
    shop.here.tidy()
    assert not shop.own.exists()


def test_uv_is_found_where_the_starter_looks_too(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    assert installed_uv() == "uv"


def test_a_moment_is_kept_with_its_zone(shop: Shop) -> None:
    shop.here.switch(RELEASE, shop.here.save())
    assert datetime.fromisoformat(shop.jobs[0]["danach"]["vorige"]["zeit"]) == NOON
