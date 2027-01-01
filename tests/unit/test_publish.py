"""Das Release mit Programm und Prüfsumme (`scripts/publish.py`), gegen ein erfundenes GitHub."""

import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from collections.abc import Generator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from officorama.fassung.domain.release import archives_of, checksum_of
from officorama.fassung.domain.version import Version
from tests.unit.test_changelog import FIVE, git, merge

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "publish.py"
VERSION = "v0.2.0"


class GitHub(HTTPServer):
    """Merkt sich jeden Aufruf; `refuses` antwortet auf diesen Teil einer Adresse mit 500."""

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), Handler)
        self.calls: list[tuple[str, str, bytes]] = []
        self.refuses = "nichts"

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server_address[1]}"


class Handler(BaseHTTPRequestHandler):
    server: GitHub  # pyright: ignore[reportIncompatibleVariableOverride]

    def _answer(self) -> None:
        body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        assert self.headers["Authorization"] == "Bearer geheim"
        self.server.calls.append((self.command, self.path, body))
        self.send_response(500 if self.server.refuses in self.path else 200)
        self.end_headers()
        if self.path.endswith("/releases"):
            links = {
                "url": f"{self.server.url}/repos/ich/buero/releases/7",
                "upload_url": f"{self.server.url}/hoch/7/assets{{?name,label}}",
            }
            self.wfile.write(json.dumps(links).encode())

    do_POST = do_PATCH = do_DELETE = _answer  # noqa: N815

    def log_message(self, format: str, *args: object) -> None:
        """Leise."""


@pytest.fixture
def github() -> Generator[GitHub]:
    server = GitHub()
    Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def project(tmp_path: Path) -> Path:
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    for name in (
        "src/officorama/main.py",
        "tests/test_x.py",
        "pyproject.toml",
        "uv.lock",
        "README.md",
        "LICENSE",
        "vorfuehrung/tag.json",
        "scripts/verknuepfung.ps1",
        "scripts/teambuero.ico",
        "scripts/ci.sh",
        "Officorama starten.bat",
        "Teambüro starten.bat",
    ):
        (tmp_path / name).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / name).write_text(name, encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "--quiet", "--message", "feat: Anfang")
    git(tmp_path, "tag", "v0.1.0")
    return tmp_path


def publish(folder: Path, github: GitHub) -> subprocess.CompletedProcess[str]:
    world = {
        "GH_TOKEN": "geheim",
        "GITHUB_API_URL": github.url,
        "GITHUB_REPOSITORY": "ich/buero",
    }
    return subprocess.run(
        [sys.executable, "-X", "utf8", str(SCRIPT)],
        cwd=folder,
        env=os.environ | world,
        capture_output=True,
        encoding="utf-8",
    )


def test_too_early_nothing_is_published(project: Path, github: GitHub) -> None:
    merge(project, *FIVE[:4])
    done = publish(project, github)
    assert (done.returncode, done.stdout) == (0, "Noch keine fünf Merges\n")
    assert github.calls == []


def test_the_release_becomes_visible_with_all_its_files(project: Path, github: GitHub) -> None:
    merge(project, *FIVE)
    done = publish(project, github)
    assert done.returncode == 0, done.stderr
    draft, packed, checksum, packed_before, checksum_before, visible = github.calls
    wanted = json.loads(draft[2])
    assert (draft[1], wanted["tag_name"], wanted["draft"]) == (
        "/repos/ich/buero/releases",
        VERSION,
        True,
    )
    version = Version.exactly(VERSION)
    assert version
    # Dieselben Namen sucht das Büro, den zweiten nur eine Fassung von vor der Umbenennung.
    pairs = ((packed, checksum), (packed_before, checksum_before))
    for name, (archive, its_sum) in zip(archives_of(version), pairs, strict=True):
        assert archive[1] == f"/hoch/7/assets?name={name}"
        assert its_sum[1] == f"/hoch/7/assets?name={checksum_of(name)}"
        assert its_sum[2].decode() == f"{hashlib.sha256(archive[2]).hexdigest()}  {name}\n"
    assert packed[2] == packed_before[2]
    assert packed_before[1].endswith("name=teambuero-v0.2.0.zip")
    assert visible[:2] == ("PATCH", "/repos/ich/buero/releases/7")
    assert json.loads(visible[2]) == {"draft": False}
    with zipfile.ZipFile(io.BytesIO(packed[2])) as archive:
        names = {name for name in archive.namelist() if not name.endswith("/")}
        assert archive.read("VERSION").decode() == VERSION
    assert {"Officorama starten.bat", "Teambüro starten.bat"} <= names
    assert "src/officorama/main.py" in names
    assert "LICENSE" in names  # Ohne sie gäbe es das Programm nicht zum Weitergeben.
    assert not {"tests/test_x.py", "scripts/ci.sh"} & names


@pytest.mark.parametrize("refuses", ["name=teambuero-v0.2.0.zip.sha256", "/releases/7"])
def test_half_a_release_disappears_again(project: Path, github: GitHub, refuses: str) -> None:
    merge(project, *FIVE)
    github.refuses = refuses
    assert publish(project, github).returncode == 1
    assert github.calls[-1][:2] == ("DELETE", "/repos/ich/buero/releases/7")


def test_everything_the_archive_names_is_there() -> None:
    listed = SCRIPT.read_text(encoding="utf-8").partition("CONTENTS = (")[2].partition("\n)")[0]
    names = [line.strip().strip('",') for line in listed.splitlines() if line.strip()]
    assert len(names) == 10
    assert [name for name in names if not (ROOT / name).exists()] == []
