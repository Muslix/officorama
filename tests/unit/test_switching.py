"""Umschalten mit echten Prozessen: Die neue Fassung kommt, oder die alte ist wieder da."""

import errno
import io
import json
import os
import shutil
import socket
import sqlite3
import sys
import time
import urllib.request
from collections.abc import Generator, Mapping
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest

from officorama.fassung.adapters import switch

SERVER = """
import http.server, os, sys
port, status, name = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
class Office(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(status if self.path == "/api/stand" else 200)
        self.send_header("X-Pid", str(os.getpid()))
        self.end_headers()
        self.wfile.write(name.encode())
    def log_message(self, *_):
        pass
http.server.HTTPServer(("127.0.0.1", port), Office).serve_forever()
"""
OLD, NEW = "v0.12.0", "v0.13.0"


def database(path: Path, layout: int, *rows: str) -> None:
    with closing(sqlite3.connect(path)) as file:
        file.execute("CREATE TABLE IF NOT EXISTS row (text TEXT)")
        file.executemany("INSERT INTO row VALUES (?)", [(row,) for row in rows])
        file.execute(f"PRAGMA user_version = {layout}")
        file.commit()


def rows_of(path: Path) -> list[str]:
    with closing(sqlite3.connect(path)) as file:
        return [text for (text,) in file.execute("SELECT text FROM row")]


class Bed:
    """Der Datenordner, zwei Fassungen und eine Sicherung."""

    def __init__(self, root: Path) -> None:
        self.own = root / "Officorama"
        self.versions = self.own / "fassungen"
        self.saved = self.versions / "daten-1"
        self.saved.mkdir(parents=True)
        self.server = root / "server.py"
        self.server.write_text(SERVER, encoding="utf-8")
        with closing(socket.socket()) as probe:
            probe.bind(("127.0.0.1", 0))
            self.port: int = probe.getsockname()[1]
        self.layouts = {"board.db": 1}

    def side(self, name: str, status: int = 200, command: list[str] | None = None) -> Any:
        serves = [sys.executable, str(self.server), str(self.port), str(status), name]
        return {
            "version": name,
            "name": name,
            "ordner": str(self.server.parent),
            "befehl": command or serves,
        }

    def job(
        self, new: Mapping[str, Any], *, back: bool = False, patience: float = 10
    ) -> dict[str, Any]:
        return {
            "eigenes": str(self.own),
            "fassungen": str(self.versions),
            "port": self.port,
            "geduld": patience,
            "zurueck": back,
            "von": self.side(OLD),
            "nach": new,
            "vorher": {"stamm": None, "spaeter": "v0.11.0"},
            "danach": {"stamm": "daheim"},
            "daten": {"ordner": str(self.saved), "aufbau": self.layouts},
        }

    @property
    def state(self) -> Any:
        return json.loads((self.versions / "stand.json").read_text(encoding="utf-8"))

    @property
    def pointer(self) -> list[str]:
        return (self.own / "fassung.txt").read_text(encoding="utf-8").splitlines()

    def answer(self) -> str | None:
        """Welche Fassung gerade antwortet."""
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/", timeout=5) as answer:
                self.pid = int(answer.headers["X-Pid"])
                return answer.read().decode()
        except OSError:
            return None


@pytest.fixture
def bed(tmp_path: Path) -> Generator[Bed]:
    bed = Bed(tmp_path)
    yield bed
    while bed.answer():
        os.kill(bed.pid, 9)
        time.sleep(0.05)


GONE = io.BytesIO()
"""Das alte Büro hat sich beendet: Die Verbindung ist zu Ende."""


def test_the_new_version_comes_and_is_pointed_to(bed: Bed) -> None:
    assert switch.switch(bed.job(bed.side(NEW)), GONE) == 0
    assert bed.answer() == NEW
    assert bed.pointer == [NEW, str(bed.server.parent)]
    assert (bed.own / "fassung.txt").read_bytes().count(b"\r\n") == 2  # `set /p` will das so.
    told = {"von": OLD, "nach": NEW, "zurueck": False, "grund": None}
    assert bed.state == {"stamm": "daheim", "meldung": told}


@pytest.mark.parametrize(
    "broken",
    [
        {"status": 500},
        {"command": [sys.executable, "-c", "raise SystemExit(1)"]},
        {"command": ["/gibt/es/nicht"]},
        {"command": [sys.executable, "-c", "import time; time.sleep(60)"]},
    ],
)
def test_if_the_new_one_does_not_come_the_old_one_is_back(bed: Bed, broken: Any) -> None:
    job = bed.job(bed.side(NEW, **broken), patience=1.5)
    assert switch.switch(job, GONE) == 1
    assert bed.answer() == OLD
    assert bed.pointer[0] == OLD
    assert bed.state["meldung"]["grund"] == "start"
    assert bed.state["spaeter"] == "v0.11.0"


def test_whoever_closes_the_new_one_at_once_does_not_get_the_old_one_back(bed: Bed) -> None:
    job = bed.job(bed.side(NEW, command=[sys.executable, "-c", ""]))
    assert switch.switch(job, GONE) == 0
    assert (bed.answer(), bed.pointer[0], bed.state["meldung"]["grund"]) == (None, NEW, None)


def test_if_the_new_one_already_changed_the_data_the_old_gets_its_own_back(bed: Bed) -> None:
    database(bed.saved / "board.db", 1, "alt")
    database(bed.own / "board.db", 2, "alt", "umgebaut")
    assert switch.switch(bed.job(bed.side(NEW, 500), patience=2), GONE) == 1
    assert rows_of(bed.own / "board.db") == ["alt"]
    assert rows_of(bed.saved / "board.danach.db") == ["alt", "umgebaut"]


def test_if_the_layout_is_the_same_nothing_is_brought_back(bed: Bed) -> None:
    database(bed.saved / "board.db", 1, "alt")
    database(bed.own / "board.db", 1, "alt", "seitdem")
    assert switch.switch(bed.job(bed.side(NEW), back=True), GONE) == 0
    assert rows_of(bed.own / "board.db") == ["alt", "seitdem"]
    assert not (bed.saved / "board.danach.db").exists()


def test_going_back_brings_the_old_layout_and_keeps_the_new_beside(bed: Bed) -> None:
    database(bed.saved / "board.db", 1, "alt")
    database(bed.own / "board.db", 2, "alt", "seitdem")
    (bed.own / "board.db-wal").touch()
    assert switch.switch(bed.job(bed.side(NEW), back=True), GONE) == 0
    assert rows_of(bed.own / "board.db") == ["alt"]
    assert rows_of(bed.saved / "board.danach.db") == ["alt", "seitdem"]
    assert not (bed.own / "board.db-wal").exists()
    # Die Sicherung selbst bleibt.
    assert rows_of(bed.saved / "board.db") == ["alt"]
    assert bed.state["meldung"]["zurueck"] is True


def test_if_going_back_fails_everything_is_as_it_was(bed: Bed) -> None:
    database(bed.saved / "board.db", 1, "alt")
    database(bed.own / "board.db", 2, "alt", "seitdem")
    assert switch.switch(bed.job(bed.side(NEW, 500), back=True, patience=2), GONE) == 1
    assert rows_of(bed.own / "board.db") == ["alt", "seitdem"]
    assert (bed.answer(), bed.pointer[0]) == (OLD, OLD)


def test_what_the_other_version_left_beside_goes_with_the_way_back(bed: Bed) -> None:
    database(bed.own / "board.db", 2, "seitdem")
    aside = bed.saved / "board.danach.db"
    swapped = [(str(bed.own / "board.db"), str(aside))]
    shutil.copy(bed.own / "board.db", aside)
    (bed.own / "board.db-shm").touch()
    switch.undo(swapped)
    assert rows_of(bed.own / "board.db") == ["seitdem"]
    assert not (bed.own / "board.db-shm").exists()


@pytest.mark.parametrize(("number", "why"), [(errno.ENOSPC, "platz"), (errno.EIO, "daten")])
def test_if_the_disk_refuses_the_old_one_is_back(
    bed: Bed, monkeypatch: pytest.MonkeyPatch, number: int, why: str
) -> None:
    database(bed.saved / "board.db", 1, "alt")
    database(bed.own / "board.db", 2, "alt", "seitdem")

    def refuses(*_: object) -> None:
        raise OSError(number, "geht nicht")

    monkeypatch.setattr(switch, "copy", refuses)
    assert switch.switch(bed.job(bed.side(NEW), back=True), GONE) == 1
    assert rows_of(bed.own / "board.db") == ["alt", "seitdem"]
    assert (bed.answer(), bed.pointer[0], bed.state["meldung"]["grund"]) == (OLD, OLD, why)


def test_even_if_nothing_can_be_written_the_old_one_starts(
    bed: Bed, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuses(*_: object) -> None:
        raise OSError(errno.ENOSPC, "voll")

    monkeypatch.setattr(switch, "replace_with", refuses)
    assert switch.switch(bed.job(bed.side(NEW)), GONE) == 1
    assert bed.answer() == OLD


def test_as_long_as_the_old_office_lives_nothing_changes(bed: Bed) -> None:
    read, write = os.pipe()
    with open(read, "rb") as parent, open(write, "wb"):
        assert switch.switch(bed.job(bed.side(NEW), patience=0.1), parent) == 1
    assert not (bed.own / "fassung.txt").exists()
    assert bed.state["meldung"]["grund"] == "besetzt"
    assert bed.answer() is None


def test_the_script_reads_its_job_and_writes_what_went_wrong(bed: Bed) -> None:
    job = bed.versions / "auftrag.json"
    text = json.dumps(bed.job(bed.side(NEW, command=["/gibt/es/nicht"])))
    job.write_text(text, encoding="utf-8")
    assert switch.main([str(job)], GONE) == 1
    log = (bed.versions / "auftrag.json.log").read_text(encoding="utf-8")
    assert "FileNotFoundError" in log  # Welche Datei es war, sagt Windows nicht.


def test_layouts_of_files_nobody_understands(tmp_path: Path) -> None:
    file = tmp_path / "einstellungen.json"
    assert switch.layout_of(str(file)) is None
    for text, layout in (("{}", 1), ('{"fassung": 3}', 3), ("kaputt", None), ("[]", None)):
        file.write_text(text, encoding="utf-8")
        assert switch.layout_of(str(file)) == layout
    file.write_bytes(b'\xef\xbb\xbf{"fassung": 2}')  # Der Editor von Windows.
    assert switch.layout_of(str(file)) == 2


def test_a_file_somebody_reads_is_moved_a_moment_later() -> None:
    calls: list[int] = []

    def step() -> None:
        calls.append(1)
        if len(calls) < 3:
            raise PermissionError

    switch.patiently(step)
    assert len(calls) == 3

    def never() -> None:
        raise PermissionError

    with pytest.raises(PermissionError):
        switch.patiently(never, patience=0.1)
