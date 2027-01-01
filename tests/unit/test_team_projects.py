"""Was entsteht hier? Erkannt an Namen in zwei Ebenen, und wer dafür vorgeschlagen wird."""

import os
import sys
from pathlib import Path

import pytest

from officorama.shared.language import Language
from officorama.team.adapters.project_ground import ProjectGround
from officorama.team.application.founding import Founder
from officorama.team.domain.founding import Kind, suggested
from officorama.team.domain.projects import Proposal, proposal

GAME = ("Leitung", "Spiel", "Grafik", "Test", "Prüfer")
WITH_SOUND = ("Leitung", "Spiel", "Grafik", "Ton", "Test", "Prüfer")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    folder = tmp_path / "Häfen & Größen"
    folder.mkdir()
    return folder


def lay(project: Path, *names: str) -> None:
    for name in names:
        path = project / name
        if name.endswith("/"):
            path.mkdir(parents=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"")


def propose(project: Path) -> Proposal:
    return Founder(lambda folder: ProjectGround(Path(folder))).propose(str(project))


@pytest.mark.parametrize(
    ("names", "because"),
    [
        (["project.godot", "main.tscn"], "project.godot"),
        (["README.md", "spiel/project.godot"], "spiel/project.godot"),
        (["Assets/", "ProjectSettings/ProjectVersion.txt"], "ProjectSettings"),
        (["Hafen/Assets/", "Hafen/ProjectSettings/"], "Hafen/ProjectSettings"),
        (["Mein Hafen.uproject", "Content/"], "Mein Hafen.uproject"),
    ],
)
def test_a_game(project: Path, names: list[str], because: str) -> None:
    lay(project, *names)
    found = propose(project)
    assert (found.kind, found.because, found.empty) == (Kind.GAME, because, False)
    assert found.teams[Kind.GAME] == GAME


@pytest.mark.parametrize(
    "sound", ["wellen.ogg", "klang/Wellen.WAV", "Audio/", "Assets/Sounds/", "Klänge/"]
)
def test_a_game_with_sounds_gets_somebody_for_them(project: Path, sound: str) -> None:
    lay(project, "project.godot", sound)
    assert propose(project).teams[Kind.GAME] == WITH_SOUND


@pytest.mark.parametrize(
    "name",
    ["package.json", "pyproject.toml", "Cargo.toml", "Hafen.sln", "app/go.mod", "index.html"],
)
def test_a_website_or_a_program(project: Path, name: str) -> None:
    lay(project, name, "README.md", "bilder/kran.png")
    found = propose(project)
    assert (found.kind, found.because) == (Kind.SOFTWARE, name)
    assert found.teams[Kind.SOFTWARE] == (
        "Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer",
    )  # fmt: skip


def test_what_lies_further_up_is_the_reason(project: Path) -> None:
    lay(project, "app/package.json", "pyproject.toml")
    assert propose(project).because == "pyproject.toml"


@pytest.mark.parametrize(
    ("names", "kind", "because"),
    [
        (["package.json", "demo/project.godot"], Kind.SOFTWARE, "package.json"),
        (["index.html", "demo/Assets/", "demo/ProjectSettings/"], Kind.SOFTWARE, "index.html"),
        (["project.godot", "werkzeug/package.json"], Kind.GAME, "project.godot"),
        # Nebeneinander bleibt es ein Spiel.
        (["package.json", "project.godot"], Kind.GAME, "project.godot"),
        (["werkzeug/package.json", "spiel/project.godot"], Kind.GAME, "spiel/project.godot"),
    ],
)
def test_what_lies_further_up_decides(
    project: Path, names: list[str], kind: Kind, because: str
) -> None:
    lay(project, *names)
    found = propose(project)
    assert (found.kind, found.because) == (kind, because)


@pytest.mark.parametrize(
    ("names", "because"),
    [
        (["App.xcodeproj/project.pbxproj", "App/App.swift", "App/Start.swift"], "App.xcodeproj"),
        (["ios/App.xcworkspace/"], "ios/App.xcworkspace"),
        (["App/App.swift"], "App/App.swift"),
        (["public/index.html"], "public/index.html"),
        (["WWW/Index.html", "README.md"], "WWW/Index.html"),
        (["skript.py"], "skript.py"),
        (["notiz.txt", "plan.md", "skript.py"], "skript.py"),
        (["a.md", "b.md", "c.md", "d.py", "e.py", "f.py"], "d.py"),
    ],
)
def test_software_without_a_file_for_its_packages(
    project: Path, names: list[str], because: str
) -> None:
    lay(project, *names)
    found = propose(project)
    assert (found.kind, found.because) == (Kind.SOFTWARE, because)


def test_a_script_beside_many_texts_changes_nothing(project: Path) -> None:
    lay(project, *(f"kapitel/{number}.docx" for number in range(9)), "zusammensetzen.py")
    assert propose(project).kind is Kind.TEXTS


def test_the_roles_are_those_of_what_was_found(project: Path) -> None:
    assert propose(project).roles == suggested(Language.GERMAN)[Kind.UNCLEAR]
    lay(project, "package.json")
    assert propose(project).roles == suggested(Language.GERMAN)[Kind.SOFTWARE]


def test_texts(project: Path) -> None:
    lay(project, "README.md", "Kapitel/1.docx", "Kapitel/2.docx", "Quellen.PDF", "bilder/a.png")
    found = propose(project)
    assert (found.kind, found.because, found.empty) == (Kind.TEXTS, "", False)
    assert found.teams[Kind.TEXTS] == ("Leitung", "Recherche", "Texte", "Prüfer")


@pytest.mark.parametrize(
    "names",
    [
        ["README.md", "CLAUDE.md", "LICENSE", "CHANGELOG.md", "AGENTS.md"],  # Hat jedes Projekt.
        ["notiz.txt", "plan.md"],
        ["a.md", "b.md", "c.md", "d.py"],
        ["bericht/index.html"],
        ["package.json/", "ProjectSettings/"],  # Nur Ordner, die so heißen.
        ["App.xcodeproj"],  # Hier ist es umgekehrt.
        ["daten.csv", "bild.png"],
    ],
)
def test_unclear(project: Path, names: list[str]) -> None:
    lay(project, *names)
    found = propose(project)
    assert (found.kind, found.because, found.empty) == (Kind.UNCLEAR, "", False)
    assert found.teams[Kind.UNCLEAR] == ("Leitung", "Programmierung", "Test", "Prüfer")


def test_an_empty_folder(project: Path) -> None:
    lay(project, ".git/config", ".gitignore")
    found = propose(project)
    assert (found.kind, found.because, found.empty) == (Kind.UNCLEAR, "", True)


def test_two_kinds_at_once(project: Path) -> None:
    """Unity legt selbst eine `.sln` an, und viele Spiele haben Werkzeuge und Dokumente daneben."""
    lay(project, "a.md", "b.md", "c.md", "d.md", "e.md")
    assert propose(project).kind is Kind.TEXTS
    lay(project, "werkzeug/package.json")
    assert propose(project).kind is Kind.SOFTWARE
    lay(project, "Hafen.sln", "Assets/", "ProjectSettings/")
    assert propose(project).kind is Kind.GAME


def test_every_kind_can_be_chosen_whatever_is_there(project: Path) -> None:
    lay(project, "package.json")
    assert propose(project).teams == {**suggested(Language.GERMAN), Kind.GAME: GAME}


def test_nobody_looks_deeper_than_two_levels_or_into_what_is_foreign(project: Path) -> None:
    lay(
        project,
        *("a/b/project.godot", "node_modules/package.json", "Build/x.uproject", ".x/setup.py"),
    )
    assert ProjectGround(project).names() == ("a/", "a/b/")


def test_a_huge_folder_is_not_read_to_its_end(project: Path) -> None:
    lay(project, *(f"{number}.txt" for number in range(600)))
    names = ProjectGround(project).names()
    assert names is not None
    assert len(names) == 500


def test_a_link_leads_nowhere(project: Path, tmp_path: Path) -> None:
    lay(tmp_path / "anderswo", "project.godot")
    link = project / "verweis"
    try:
        link.symlink_to(tmp_path / "anderswo", target_is_directory=True)
    except OSError:  # Windows erlaubt das nur mit eigenem Recht.
        pytest.skip("keine Verweise")
    assert ProjectGround(project).names() == ("verweis",)


def test_a_folder_that_cannot_be_read_is_not_called_empty(project: Path) -> None:
    assert ProjectGround(project / "weg").names() is None
    found = propose(project / "weg")
    assert (found.kind, found.empty) == (Kind.UNCLEAR, False)


@pytest.mark.skipif(
    sys.platform == "win32" or os.geteuid() == 0, reason="Rechte an Ordnern gelten hier anders"
)
def test_a_closed_folder_inside_is_left_out(project: Path) -> None:
    lay(project, "zu/geheim.txt", "package.json")
    (project / "zu").chmod(0)
    try:
        assert ProjectGround(project).names() == ("package.json", "zu/")
    finally:
        (project / "zu").chmod(0o755)


def test_half_a_letter_in_a_name_does_not_stop_the_answer() -> None:
    assert proposal(["\ud83d/package.json"]).because == "\ud83d/package.json"


@pytest.mark.skipif(sys.platform != "linux", reason="Andere Systeme erlauben solche Namen nicht")
def test_such_a_name_is_mended(project: Path) -> None:
    folder = os.fsencode(project) + b"/caf\xe9"
    os.mkdir(folder)
    Path(os.fsdecode(folder), "package.json").write_bytes(b"")
    because = propose(project).because
    assert because.endswith("/package.json")
    because.encode()
