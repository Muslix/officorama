"""Eine laufende Sitzung kennt die Pfade der Fassung, die sie startete, und landet bei der, die
gilt."""

import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

import officorama
from officorama.board.adapters import entry_call, mcp_call
from officorama.shared import pointer
from officorama.steuerung.adapters import hook

PACKAGE = Path(officorama.__file__).parent


def points(own: Path, folder: Path | str) -> None:
    own.mkdir(exist_ok=True)
    text = f"v0.13.0\r\n{folder}\r\n"
    (own / pointer.NAME).write_text(text, encoding="utf-8", newline="")


@pytest.fixture
def other(tmp_path: Path) -> Path:
    """Eine zweite Fassung, die sich von dieser nur in dem unterscheidet, was sie sagt."""
    folder = tmp_path / "Fassungen mit Leerzeichen" / "v0.13.0"
    shutil.copytree(
        PACKAGE,
        folder / "src" / "officorama",
        ignore=shutil.ignore_patterns("static", "__pycache__"),
    )
    return folder


def says(folder: Path, module: str, words: str) -> None:
    path = folder / "src" / "officorama" / module
    path.write_text(
        f"import sys\nprint({words!r}, sys.argv[1:])\nraise SystemExit(3)\n", encoding="utf-8"
    )


def test_without_a_pointer_this_version_counts(tmp_path: Path) -> None:
    assert pointer.folder_in_force(str(tmp_path)) is None
    pointer.follow(str(tmp_path), "gibt.es.nicht")


@pytest.mark.parametrize("text", [b"", b"v0.13.0", b"v0.13.0\n/gibt/es/nicht\n", b"\xff\xfe\n\xff"])
def test_a_pointer_to_nothing_does_not_count(tmp_path: Path, text: bytes) -> None:
    (tmp_path / pointer.NAME).write_bytes(text)
    assert pointer.folder_in_force(str(tmp_path)) is None


def test_the_new_name_counts_before_the_bridge(tmp_path: Path) -> None:
    assert pointer.package_in(str(tmp_path)) is None
    for name in ("teambuero", "officorama"):
        (tmp_path / "src" / name).mkdir(parents=True)
        (tmp_path / "src" / name / "main.py").touch()
        assert pointer.package_in(str(tmp_path)) == name


def test_whoever_is_meant_stays_here(tmp_path: Path) -> None:
    points(tmp_path, PACKAGE.parents[1])
    assert pointer.folder_in_force(str(tmp_path)) == str(PACKAGE.parents[1])
    pointer.follow(str(tmp_path), "gibt.es.nicht")


def test_the_other_version_takes_over(
    tmp_path: Path, other: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    points(tmp_path, other)
    says(other, "board/adapters/entry_call.py", "die andere")
    monkeypatch.setattr(sys, "path", list(sys.path))
    monkeypatch.setattr(sys, "argv", ["x", "eins"])
    before = dict(sys.modules)
    try:
        with pytest.raises(SystemExit) as ended:
            pointer.follow(str(tmp_path), "board.adapters.entry_call")
    finally:
        for name in [each for each in sys.modules if each.partition(".")[0] == "officorama"]:
            del sys.modules[name]
        sys.modules.update(before)
    assert ended.value.code == 3
    assert capsys.readouterr().out == "die andere ['eins']\n"


@pytest.mark.parametrize(
    ("script", "module"),
    [(mcp_call.__file__, "mcp_call.py"), (entry_call.__file__, "entry_call.py")],
)
def test_the_board_of_a_running_session_is_the_one_in_force(
    tmp_path: Path, other: Path, script: str, module: str
) -> None:
    own = tmp_path / "Officorama"
    points(own, other)
    says(other, f"board/adapters/{module}", "die andere")
    name = f"officorama.board.adapters.{Path(script).stem}"
    done = subprocess.run(
        [sys.executable, "-m", name, str(own), "hafen", "p-1"],
        cwd=PACKAGE.parent,
        input=b"",
        capture_output=True,
        timeout=30,
    )
    assert done.returncode == 3, done.stderr
    assert done.stdout.decode().startswith("die andere")


def test_the_hook_of_a_running_session_is_the_one_in_force(tmp_path: Path, other: Path) -> None:
    mailbox = tmp_path / "Officorama" / "post" / "k-1"
    mailbox.mkdir(parents=True)
    assert hook.in_force(hook.__file__, str(mailbox)) == ("", b"")
    points(tmp_path / "Officorama", PACKAGE.parents[1])
    assert hook.in_force(hook.__file__, str(mailbox)) == ("", b"")
    points(tmp_path / "Officorama", other)
    path = other / "src" / "officorama" / "steuerung" / "adapters" / "hook.py"
    assert hook.in_force(hook.__file__, str(mailbox)) == (str(path), path.read_bytes())
    path.write_text("import sys\nsys.stdout.write(str(sys.argv))\nsys.exit(0)\n", encoding="utf-8")
    done = subprocess.run(
        [sys.executable, "-I", "-S", hook.__file__, "PreToolUse", str(mailbox)],
        input=json.dumps({}).encode(),
        capture_output=True,
        timeout=30,
    )
    assert (done.returncode, done.stdout.decode()) == (
        0,
        str([str(path), "PreToolUse", str(mailbox)]),
    ), done.stderr


def test_the_hook_finds_a_version_that_only_has_the_old_package(tmp_path: Path) -> None:
    folder, mailbox = tmp_path / "v0.21.0", tmp_path / "Officorama" / "post" / "k-1"
    mailbox.mkdir(parents=True)
    path = folder / "src" / "teambuero" / "steuerung" / "adapters" / "hook.py"
    path.parent.mkdir(parents=True)
    path.write_bytes(b"alt")
    points(tmp_path / "Officorama", folder)
    assert hook.in_force(hook.__file__, str(mailbox)) == (str(path), b"alt")


def test_the_real_hook_runs_through_the_other_version(tmp_path: Path, other: Path) -> None:
    """Der ganze Weg mit der unveränderten Datei: Sie sieht noch einmal nach und bleibt bei sich."""
    mailbox = tmp_path / "Officorama" / "post" / "k-1"
    mailbox.mkdir(parents=True)
    points(tmp_path / "Officorama", other)
    call = [sys.executable, "-I", "-S", hook.__file__, "PreToolUse", str(mailbox)]
    done = subprocess.run(call, input=b"{}", capture_output=True, timeout=30)
    (tmp_path / "Officorama" / pointer.NAME).unlink()
    alone = subprocess.run(call, input=b"{}", capture_output=True, timeout=30)
    assert (done.returncode, done.stdout, done.stderr) == (
        alone.returncode,
        alone.stdout,
        alone.stderr,
    )
