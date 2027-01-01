from pathlib import Path

import pytest

from officorama.last.domain.processes import ENDED, unknown
from officorama.last.domain.programs import HELPERS, is_wsl, program, takes_godot_place
from officorama.last.domain.usage import MORE, OTHERS

PAGE = Path(__file__).parents[2] / "src/officorama/buero/adapters/static/sentences.mjs"


@pytest.mark.parametrize(
    ("process", "name"),
    [
        ("Godot_v4.6-stable_win64.exe", "Godot"),
        ("godot.exe", "Godot"),
        ("godot.windows.opt.tools.64.exe", "Godot"),
        ("UnrealEditor.exe", "UnrealEditor"),
        ("Unity.exe", "Unity"),
        ("Godot_v4.6-stable_win64_console.exe", "Hilfsprogramme"),
        ("blender.exe", "Blender"),
        ("blender-launcher.exe", "Hilfsprogramme"),
        ("python.exe", "Python"),
        ("pythonw.exe", "Python"),
        ("python3.14.exe", "Python"),
        ("node.exe", "Node"),
        ("claude.exe", "Claude"),
        ("codex.exe", "Codex"),
        ("Codex.exe", "Codex"),
        ("codex-x86_64-pc-windows-msvc.exe", "Codex"),
        ("codex-command-runner.exe", "Codex"),
        ("codexe.exe", "codexe"),
        ("git.exe", "Git"),
        ("git-remote-https.exe", "Git"),
        ("conhost.exe", "Hilfsprogramme"),
        ("OpenConsole.EXE", "Hilfsprogramme"),
        ("bash.exe", "Hilfsprogramme"),
        ("nodepad.exe", "nodepad"),
        ("Musik App.exe", "Musik App"),
        ("Memory Compression", "Memory Compression"),
        ("", "Ohne Namen"),
    ],
)
def test_processes_are_named_like_programs(process: str, name: str) -> None:
    assert program(process) == name


def test_only_the_real_godot_takes_a_place() -> None:
    assert takes_godot_place("Godot_v4.6-stable_win64.exe")
    assert takes_godot_place("Godot_v4.6-stable_mono_win64.exe")
    assert not takes_godot_place("Godot_v4.6-stable_win64_console.exe")
    assert not takes_godot_place("blender.exe")


def test_godot_takes_a_place_on_other_computers_too() -> None:
    assert takes_godot_place("Godot_v4.6-stable_win32.exe")
    assert takes_godot_place("Godot_v4.6-stable_windows_arm64.exe")
    assert not takes_godot_place("Godot_v4.6-stable_windows_arm64_console.exe")
    assert takes_godot_place("godot.windows.opt.tools.64.exe")
    assert not takes_godot_place("godot.windows.opt.tools.64.console.exe")
    assert not takes_godot_place("godot.exe")  # der Starter von `scoop`, dahinter läuft das echte


def test_wsl_is_one_process() -> None:
    assert is_wsl("vmmemWSL")
    assert not is_wsl("wsl.exe")


def test_the_page_knows_every_name_the_measurement_gives_itself() -> None:
    """Sonst stünde er auch auf Englisch auf Deutsch da."""
    page = PAGE.read_text(encoding="utf-8")
    for name in (HELPERS, OTHERS, MORE, program(""), ENDED, unknown("")):
        assert name in page
