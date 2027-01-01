"""Die Suche nach Privatem (`scripts/check_private.py`), in einem kleinen Repo ohne GitHub."""

import subprocess
import sys
from pathlib import Path

import pytest
from PIL import Image

from tests.unit.test_changelog import git

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_private.py"
# Zusammengesetzt, damit weder die Suche noch GitHub diese Datei für ein Leck hält.
TOKEN = "ghp" + "_" + "a1B2" * 9
MAIL = "kapitaen" + "@" + "hafenamt.de"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "projekt"
    folder.mkdir()
    git(folder, "init", "--quiet", "--initial-branch=main")
    save(folder, "README.md", "Ein Hafen. Fragen an hafen@example.org, http://127.0.0.1:8787")
    git(folder, "remote", "add", "origin", str(folder))
    return folder


def save(folder: Path, name: str, text: str) -> None:
    (folder / name).write_text(text, encoding="utf-8")
    git(folder, "add", ".")
    git(folder, "commit", "--quiet", "--message", f"docs: {name}")


def check(folder: Path, *options: str) -> tuple[int, str]:
    command = [sys.executable, "-X", "utf8", str(SCRIPT), *options]
    done = subprocess.run(command, cwd=folder, capture_output=True, encoding="utf-8")
    assert not done.stderr, done.stderr
    return done.returncode, done.stdout


def test_examples_are_not_private(project: Path) -> None:
    assert check(project) == (0, "Nichts Privates gefunden\n")


@pytest.mark.parametrize(
    ("text", "said"),
    [
        (MAIL, f"Mailadresse: {MAIL}"),
        ("http://192.168" + ".178.20:3000", "Adresse im Heimnetz: 192.168" + ".178.20"),
        ("C:\\Users" + "\\Käpt'n\\x", "Ordner eines Benutzers: C:\\Users" + "\\Käpt"),
        ("Machine name: " + "'KAI-PC'", "Name eines Rechners: Machine name: " + "'KAI-PC'"),
    ],
)
def test_private_things_are_named_with_their_place(project: Path, text: str, said: str) -> None:
    (project / "notiz.txt").write_text(f"Siehe {text} im Hafen", encoding="utf-8")
    code, answer = check(project)
    assert code == 1
    assert f"{said}\n    notiz.txt\n" in answer


@pytest.mark.parametrize("secret", [TOKEN, "https://ich:" + "ein-langes-kennwort@nas/x"])
def test_a_secret_is_never_repeated(project: Path, secret: str) -> None:
    save(project, "geheim.txt", secret)
    code, answer = check(project)
    assert code == 1
    assert "Zugangsdaten\n    geheim.txt\n" in answer
    assert "a1B2" not in answer
    assert "kennwort" not in answer


def test_the_history_keeps_what_was_deleted(project: Path, tmp_path: Path) -> None:
    save(project, "geheim.txt", TOKEN)
    git(project, "rm", "--quiet", "geheim.txt")
    git(project, "commit", "--quiet", "--message", "fix: Sturmflut entfernt")
    git(project, "update-ref", "refs/pull/1/head", "HEAD")
    git(project, "reset", "--quiet", "--hard", "HEAD~2")
    assert check(project)[0] == 0
    words = tmp_path / "woerter.txt"
    words.write_text("sturmflut\n\n", encoding="utf-8")
    code, answer = check(project, "--alles", "--ohne-github", "--woerter", str(words))
    assert code == 1
    assert "Zugangsdaten\n    geheim.txt (Objekt " in answer
    assert "Privates Wort: Sturmflut\n    Commit " in answer


def test_the_history_keeps_every_former_name(project: Path, tmp_path: Path) -> None:
    """Der Inhalt bleibt gleich, also kennt Git nur ein Objekt für beide Namen."""
    (project / "sturmflut").mkdir()
    (project / "sturmflut" / "springtide.txt").write_text("Der Pegel steigt.", encoding="utf-8")
    save(project, "neu.txt", "nichts")
    git(project, "mv", "sturmflut", "wetter")
    git(project, "mv", "wetter/springtide.txt", "wetter/pegel.txt")
    git(project, "commit", "--quiet", "--message", "refactor: umbenannt")
    words = tmp_path / "woerter.txt"
    words.write_text("sturmflut\nspringtide", encoding="utf-8")
    code, answer = check(project, "--alles", "--ohne-github", "--woerter", str(words))
    assert code == 1
    assert "Privates Wort: springtide\n    Dateiname" in answer
    assert "Privates Wort: sturmflut\n    Dateiname" in answer


@pytest.mark.parametrize("coding", ["utf-16", "utf-16-be"])
@pytest.mark.parametrize("options", [(), ("--alles", "--ohne-github")])
def test_utf_16_is_text_too(project: Path, coding: str, options: tuple[str, ...]) -> None:
    start = "" if coding == "utf-16" else "\ufeff"
    (project / "ausgabe.txt").write_bytes(f"{start}Fragen an {MAIL}".encode(coding))
    save(project, "neu.txt", "nichts")
    code, answer = check(project, *options)
    assert code == 1
    assert f"Mailadresse: {MAIL}\n    ausgabe.txt" in answer


@pytest.mark.parametrize("options", [(), ("--alles", "--ohne-github")])
def test_what_is_no_text_is_named(project: Path, options: tuple[str, ...]) -> None:
    (project / "ton.ogg").write_bytes(b"OggS\0\2")
    save(project, "neu.txt", "nichts")
    code, answer = check(project, *options)
    assert code == 0
    assert "Kein Text, nicht durchsucht: 1 mal .ogg, etwa ton.ogg\n" in answer


def test_what_cannot_be_read_is_not_called_clean(project: Path) -> None:
    """Ohne GitHub hinter `origin` gibt es keine Pull Requests zu lesen."""
    code, answer = check(project, "--alles")
    assert code == 2
    assert "Nicht gelesen, also nicht geprüft: GitHub, repos/" in answer
    assert "Nichts Privates" not in answer


def test_every_different_picture_is_on_a_sheet(project: Path, tmp_path: Path) -> None:
    left = Image.linear_gradient("L")
    shorter = left.crop((0, 0, 256, 200))  # Fast gleich.
    for name, picture in (("a", left), ("b", shorter), ("c", left.rotate(270))):
        picture.save(project / f"{name}.png")
    save(project, "bilder.txt", "drei Bilder")
    sheets = tmp_path / "blaetter"
    code, answer = check(project, "--alles", "--ohne-github", "--bilder", str(sheets))
    assert (code, [path.name for path in sheets.iterdir()]) == (0, ["00.jpg"])
    assert "3 Bilder, davon 2 verschiedene" in answer
