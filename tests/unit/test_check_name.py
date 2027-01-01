"""Umbenennen, prüfen und über die Umbenennung hinweg mergen (ADR 0088), an einem kleinen Repo."""

import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.repo import Repo

ROOT = Path(__file__).parents[2]
SCRIPT = ROOT / "scripts" / "check_name.py"
BRIDGE = list((ROOT / "src" / "teambuero").rglob("*.py"))
START = 'from teambuero.kran import turn\n\nFOLDER = "Teambuero"\n\nturn(1)\nturn(2)\nturn(3)\n'
KRAN = "def turn(number: int) -> int:\n    return number\n"


class Tree(Repo):
    def write(self, path: str, content: str) -> None:
        file = self.folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8", newline="\n")

    def read(self, path: str) -> str:
        return (self.folder / path).read_text(encoding="utf-8")

    def saves(self, *names: str) -> None:
        self.git("add", "--all")
        self.git("commit", "--quiet", "--message", " ".join(names))

    def run(self, *arguments: str) -> tuple[int, str]:
        done = subprocess.run(
            [sys.executable, "-X", "utf8", SCRIPT, "--wurzel", self.folder, *arguments],
            capture_output=True,
            encoding="utf-8",
        )
        assert "Traceback" not in done.stderr, done.stderr
        return done.returncode, done.stdout + done.stderr

    def has_the_bridge(self) -> None:
        for path in BRIDGE:
            self.write(path.relative_to(ROOT).as_posix(), path.read_text(encoding="utf-8"))


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    """Ein Stand von vor der Umbenennung."""
    tree = Tree(tmp_path / "baum")
    tree.write("src/teambuero/__init__.py", "")
    tree.write("src/teambuero/__main__.py", START)
    tree.write("src/teambuero/kran.py", KRAN)
    tree.write("pyproject.toml", "[tool.ruff]\nline-length = 100\n")
    tree.write("README.md", "`uv run teambuero start`, https://github.com/Muslix/teambuero\n")
    (tree.folder / "bild.png").write_bytes(b"\x89PNG\xff teambuero")
    tree.saves("Anfang")
    return tree


def renamed(tree: Tree) -> None:
    tree.run("--ersetzen")
    tree.has_the_bridge()


def test_it_renames_everything_but_the_exceptions_and_only_once(tree: Tree) -> None:
    renamed(tree)
    assert tree.read("src/officorama/__main__.py") == START.replace("teambuero.", "officorama.")
    assert tree.read("README.md") == (
        "`uv run officorama start`, https://github.com/Muslix/teambuero\n"
    )
    assert (tree.folder / "bild.png").read_bytes() == b"\x89PNG\xff teambuero"
    assert tree.run() == (0, "")
    tree.saves("Umbenannt")
    assert tree.run("--ersetzen") == (0, "")
    status = ["git", "-C", str(tree.folder), "status", "--porcelain"]
    assert subprocess.run(status, capture_output=True, check=True).stdout == b""


def test_it_names_what_is_in_the_wrong_place_and_what_is_missing(tree: Tree) -> None:
    renamed(tree)
    tree.write("src/teambuero/neu.py", "")
    tree.write("src/officorama/neu.py", "\nfrom teambuero.kran import turn\n")
    (tree.folder / "src" / "teambuero" / "main.py").unlink()
    code, said = tree.run()
    assert code == 1
    assert said.splitlines()[:-1] == [
        "src/teambuero/main.py: fehlt, ohne sie kommt eine ältere Fassung nicht herein",
        "src/officorama/neu.py:2: from teambuero.kran import turn",
        "src/teambuero/neu.py: gehört nach src/officorama",
    ]


def on_a_branch(tree: Tree, start: str) -> None:
    """Der Branch ist von vor der Umbenennung, `main` hat sie schon."""
    tree.git("switch", "--quiet", "--create", "karte")
    tree.write("src/teambuero/__main__.py", start)
    tree.write("src/teambuero/tor.py", "from teambuero.kran import turn\n\nturn(4)\n")
    tree.saves("Karte")
    tree.git("switch", "--quiet", "main")
    renamed(tree)
    path = "src/officorama/__main__.py"
    tree.write(path, tree.read(path).replace("turn(1)", "turn(10)"))
    tree.saves("Umbenannt")
    tree.git("switch", "--quiet", "karte")


def test_a_branch_from_before_merges_without_a_conflict(tree: Tree) -> None:
    """Auch die Datei, an deren Stelle auf `main` jetzt die Brücke liegt."""
    on_a_branch(tree, START.replace("turn(3)", "turn(30)"))
    code, said = tree.run("--mergen", "main")
    assert (code, said.splitlines()[0]) == (0, "Passt. Jetzt prüfen und `git commit`.")
    tree.saves("Merge")
    assert tree.run() == (0, "")
    assert "turn(10)\nturn(2)\nturn(30)\n" in tree.read("src/officorama/__main__.py")
    assert "from officorama.kran" in tree.read("src/officorama/tor.py")
    bridge = (ROOT / "src" / "teambuero" / "__main__.py").read_text(encoding="utf-8")
    assert tree.read("src/teambuero/__main__.py") == bridge
    parents = ["git", "-C", str(tree.folder), "rev-parse", "HEAD^2", "main"]
    ours, theirs = subprocess.run(parents, capture_output=True, check=True).stdout.split()
    assert ours == theirs


def test_a_real_conflict_stays_one(tree: Tree) -> None:
    on_a_branch(tree, START.replace("turn(1)", "turn(11)"))
    code, said = tree.run("--mergen", "main")
    assert code == 1
    assert "CONFLICT (content): Merge conflict in src/officorama/__main__.py" in said
    text = tree.read("src/officorama/__main__.py")
    assert "<<<<<<<" in text
    assert "turn(11)" in text
    assert "turn(10)" in text


def test_it_merges_nothing_over_unsaved_work(tree: Tree) -> None:
    tree.write("README.md", "Noch nicht fertig\n")
    code, said = tree.run("--mergen", "HEAD")
    assert (code, said.startswith("Erst committen")) == (1, True)
    assert tree.read("README.md") == "Noch nicht fertig\n"
