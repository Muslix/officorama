"""Das kleine Release nach je zehn Merges (`scripts/changelog.py`), in einem kleinen Repo."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[2] / "scripts" / "changelog.py"
TEN = [
    "feat: Karte zeigt die Übergabe (TB-31) (#26)",
    "ci: Windows läuft seltener (#38)",
    "fix(last): Posten heißt „WSL“: ohne Codex (TB-81) (#35)",
    "feat!: Team einrichten (TB-22) (#27)",
    "Ohne Vorsatz",
    "fix: Tür klemmt nicht mehr (#39)",
    "test: Abnahme wartet auf die Seite (#40)",
    "feat: Suche am Board (TB-138) (#41)",
    "docs: Anleitung (#42)",
    "fix: Kaffee ist wieder warm (#43)",
]


@pytest.fixture
def project(tmp_path: Path) -> Path:
    git(tmp_path, "init", "--quiet", "--initial-branch=main")
    merge(tmp_path, "feat: Anfang")
    git(tmp_path, "tag", "v0.1.0")
    return tmp_path


def git(folder: Path, *arguments: str) -> str:
    person = ["-c", "user.name=Test", "-c", "user.email=test@example.org"]
    command = ["git", *person, "-c", "commit.gpgsign=false", *arguments]
    done = subprocess.run(command, cwd=folder, capture_output=True, encoding="utf-8", check=True)
    return done.stdout.strip()


def merge(folder: Path, *titles: str) -> None:
    for title in titles:
        git(folder, "commit", "--quiet", "--allow-empty", "--message", title)


def changelog(folder: Path) -> dict[str, str] | None:
    command = [sys.executable, "-X", "utf8", str(SCRIPT)]
    done = subprocess.run(command, cwd=folder, capture_output=True, encoding="utf-8", check=True)
    return json.loads(done.stdout) if done.stdout else None


def test_nine_merges_are_too_early(project: Path) -> None:
    merge(project, *TEN[:9])
    assert changelog(project) is None


def test_the_tenth_brings_a_version_with_what_is_new_and_fixed(project: Path) -> None:
    merge(project, *TEN)
    assert changelog(project) == {
        "tag_name": "v0.2.0",
        "name": "v0.2.0",
        "target_commitish": git(project, "rev-parse", "HEAD"),
        "body": """## New

- Karte zeigt die Übergabe (TB-31) (#26)
- Team einrichten (TB-22) (#27)
- Suche am Board (TB-138) (#41)

## Fixed

- Posten heißt „WSL“: ohne Codex (TB-81) (#35)
- Tür klemmt nicht mehr (#39)
- Kaffee ist wieder warm (#43)

## Under the hood

- Windows läuft seltener (#38)
- Ohne Vorsatz
- Abnahme wartet auf die Seite (#40)
- Anleitung (#42)

10 merges since v0.1.0.""",
    }


def test_after_a_release_counting_starts_again(project: Path) -> None:
    merge(project, *TEN)
    git(project, "tag", "v0.2.0")
    merge(project, *TEN[:9])
    assert changelog(project) is None


def test_without_anything_new_only_the_last_number_rises(project: Path) -> None:
    git(project, "tag", "v0.9.3", "--message", "von Hand")
    merge(project, *["fix: Tür klemmt nicht mehr"] * 10)
    given = changelog(project)
    assert given is not None
    assert given["tag_name"] == "v0.9.4"
    assert "## Neu" not in given["body"]


def test_ten_is_more_than_nine(project: Path) -> None:
    git(project, "tag", "v0.9.0", "--message", "von Hand")
    merge(project, *TEN)
    given = changelog(project)
    assert given is not None
    assert given["tag_name"] == "v0.10.0"
