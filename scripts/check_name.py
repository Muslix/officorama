"""Das Paket heißt `officorama` (ADR 0088). Läuft in `scripts/ci.sh pruefungen`.

Findet jedes `teambuero` außerhalb der Brücke `src/teambuero` und der Ausnahmen unten. Neue
Ausnahmen brauchen einen Grund.

    --ersetzen         benennt alles um und schiebt Dateien nach `src/officorama`; geht beliebig oft
    --mergen <Stand>   merged ihn, auch wenn einer von beiden die Umbenennung noch nicht hat

Für einen Branch von vor der Umbenennung, der dieses Skript noch nicht hat:

    git show origin/main:scripts/check_name.py > .venv/check_name.py
    uv run python .venv/check_name.py --mergen origin/main; rm .venv/check_name.py

Es benennt dafür beide Seiten und ihren gemeinsamen Vorgänger um und vergleicht erst dann. So
bleiben nur Konflikte, die es auch ohne die Umbenennung gäbe.
"""

import argparse
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

OLD, NEW = "teambuero", "officorama"
BRIDGE = frozenset(
    f"src/{OLD}/{name}"
    for name in (
        "__init__.py",
        "__main__.py",
        "main.py",
        "board/adapters/entry_call.py",
        "board/adapters/mcp_call.py",
        "board/adapters/mcp_server.py",
        "steuerung/adapters/hook.py",
    )
)
"""Genau das, was eine ältere Fassung oder eine laufende Sitzung aufruft."""

EVERYWHERE = (
    # Dort liegen die Releases von vor dem Öffnen (ADR 0078).
    rf"Muslix/{OLD}",
    # Darauf zeigen Verknüpfungen, die es schon gibt.
    rf"{OLD}\.ico",
    # Die Antwort von `/health` kennt eine ältere Fassung fest, und zu ihr geht es zurück.
    rf'"programm": ?"{OLD}"',
)
WHOLE = frozenset(
    {
        "docs/adr/0085-name-officorama.md",
        "docs/adr/0088-bruecke-vom-alten-namen.md",
        "scripts/check_name.py",
        "tests/unit/test_bridge.py",
        "tests/unit/test_check_name.py",
    }
)
"""Hier geht es um den alten Namen."""
_FOLDER = r"%LOCALAPPDATA%\\Teambuero(?=`)"
_ZIP = rf"{OLD}-(?=v\d|\{{version\}}|\{{tag\}})"
ONLY_THERE = {
    # Was es beim Nutzer schon gibt, bleibt, wo es ist, und wird weiter gefunden (ADR 0085): der
    # Datenordner, Einträge im Schlüsselspeicher, Ordner zum Mergen und Marken in Dateien.
    f"src/{NEW}/__main__.py": r'"Teambuero"',
    f"src/{NEW}/git/adapters/windows_keyring.py": r'"Teambuero"',
    f"src/{NEW}/git/adapters/git_places.py": rf'"{OLD}-merge-"',
    f"src/{NEW}/board/adapters/board_paper.py": rf'"{OLD}"',
    f"src/{NEW}/buero/adapters/web_settings.py": rf'"{OLD}"',
    "docs/anleitung.md": _FOLDER,
    "docs/spec.md": rf"{_FOLDER}|`Teambuero:<Server>`",
    "tests/unit/test_command_line.py": r'"Teambuero"',
    "tests/unit/test_window.py": r"\\Teambuero\b",
    "tests/unit/test_git_merging.py": rf"{OLD}-merge-",
    "tests/unit/test_board_copy.py": rf"<!-- {OLD} ",
    "tests/unit/test_settings_web.py": rf'"{OLD}"',
    "tests/windows/test_start.py": r'"Teambuero"',
    # Unter diesem Namen sucht eine ältere Fassung das Zip.
    f"src/{NEW}/fassung/domain/release.py": _ZIP,
    "scripts/publish.py": _ZIP,
    "tests/unit/test_publish.py": _ZIP,
    "tests/unit/test_releases.py": _ZIP,
    # Eine Fassung von vor der Umbenennung hat nur dieses Paket.
    f"src/{NEW}/shared/pointer.py": rf'"{OLD}"',
    f"src/{NEW}/steuerung/adapters/hook.py": rf'"{OLD}"',
    "Officorama starten.bat": rf"PAKET={OLD}|%\\Teambuero(?=\\?\")",
    "tests/unit/test_installations.py": rf'"{OLD}"',
    "tests/unit/test_pointer.py": rf'"{OLD}"',
    # Hier wird sie beschrieben.
    "docs/development.md": rf"`src/{OLD}`",
    # Ihr Befehl, dass sie mit ins Paket kommt, und dass niemand sie importiert.
    "pyproject.toml": (
        rf'^{OLD} = "{OLD}\.__main__:main"$|(?<=, )"{OLD}"\]|^forbidden_modules = \["{OLD}"\]$'
    ),
    "docs/adr/0040-einstieg.md": rf"`{OLD}[.\w]*`",
    "docs/adr/0058-fassungen.md": rf"`(?:python -m )?{OLD}[ \w]*`",
}
ANY_CASE = re.compile(OLD, re.IGNORECASE)


def allowed_in(path: str) -> re.Pattern[str]:
    special = ONLY_THERE.get(path)
    return re.compile("|".join([*EVERYWHERE, *([special] if special else [])]), re.MULTILINE)


def renamed(text: str, path: str) -> str:
    """Ohne das, was `path` behalten darf."""

    def other(found: re.Match[str]) -> str:
        word = found[0]
        return NEW.upper() if word.isupper() else NEW.title() if word[0].isupper() else NEW

    parts: list[str] = []
    at = 0
    for kept in allowed_in(path).finditer(text):
        parts += [ANY_CASE.sub(other, text[at : kept.start()]), kept[0]]
        at = kept.end()
    return "".join([*parts, ANY_CASE.sub(other, text[at:])])


def git(root: Path, *arguments: str, may_fail: bool = False) -> str:
    done = subprocess.run(  # noqa: S603 (feste Befehle)
        ["git", "-C", str(root), "-c", "core.quotePath=false", *arguments],  # noqa: S607
        stdout=subprocess.PIPE,
        encoding="utf-8",
        check=not may_fail,
    )
    return done.stdout


def files(root: Path) -> Iterator[tuple[str, str]]:
    """Pfad und Text von allem, was im Repo liegt oder dazukommt und nicht zur Brücke gehört."""
    listed = git(root, "ls-files", "-z", "-co", "--exclude-standard").split("\0")
    for path in sorted({*listed} - {""} - BRIDGE - WHOLE):
        try:
            with (root / path).open(encoding="utf-8", newline="") as file:
                yield path, file.read()
        except UnicodeDecodeError:
            yield path, ""  # Bilder, Klänge und Schriften.
        except FileNotFoundError:
            continue


def problems(root: Path) -> Iterator[str]:
    for path in sorted(BRIDGE):
        if not (root / path).is_file():
            yield f"{path}: fehlt, ohne sie kommt eine ältere Fassung nicht herein"
    for path, text in files(root):
        if path.startswith(f"src/{OLD}/"):
            yield f"{path}: gehört nach src/{NEW}"
        after = renamed(text, path)
        if after != text:
            lines = zip(text.split("\n"), after.split("\n"), strict=True)
            for number, (line, new) in enumerate(lines, 1):
                if line != new:
                    yield f"{path}:{number}: {line.strip()[:100]}"


def replace(root: Path) -> None:
    # Vor der Umbenennung ist das, was heute die Brücke ist, das Programm selbst.
    bridge = BRIDGE if (root / "src" / NEW).is_dir() else frozenset[str]()
    for path in git(root, "ls-files", "-z", "-co", "--exclude-standard").split("\0"):
        if path.startswith(f"src/{OLD}/") and path not in bridge and (root / path).exists():
            target = root / path.replace(f"src/{OLD}/", f"src/{NEW}/", 1)
            if target.exists():
                raise SystemExit(f"{path}: gibt es in src/{NEW} schon.")
            target.parent.mkdir(parents=True, exist_ok=True)
            (root / path).rename(target)
    for path, text in files(root):
        after = renamed(text, path)
        if after != text:
            with (root / path).open("w", encoding="utf-8", newline="") as file:
                file.write(after)
    # Der neue Name ist einen Buchstaben länger, da bricht manche Zeile anders um.
    for command in (["check", "--fix", "--silent", "--exit-zero"], ["format", "--quiet"]):
        subprocess.run(["ruff", *command, "."], cwd=root, check=True)  # noqa: S603, S607


def merge(root: Path, other: str) -> int:
    if git(root, "status", "--porcelain", "--untracked-files=no"):
        raise SystemExit("Erst committen: Es gibt Änderungen, die noch niemand gesichert hat.")
    base = git(root, "merge-base", "HEAD", other).strip()
    before, ours, theirs = (_as_renamed(root, commit) for commit in (base, "HEAD", other))
    merged = git(
        root, "merge-tree", "--write-tree", f"--merge-base={before}", ours, theirs, may_fail=True
    )
    tree, _, told = merged.partition("\n")
    # Zwei Vorgänger wie bei jedem Merge, und der Inhalt ist der von eben.
    git(root, "merge", "--quiet", "--no-commit", "--no-ff", "--strategy=ours", other)
    git(root, "read-tree", "--reset", "-u", tree)
    conflicts = [line for line in told.splitlines() if line.startswith("CONFLICT")]
    if conflicts:
        print(*conflicts, sep="\n")
        print("Die Stellen stehen mit <<<<<<< in den Dateien. Lösen, `git add -A`, `git commit`.")
        return 1
    print("Passt. Jetzt prüfen und `git commit`.")
    return 0


def _as_renamed(root: Path, commit: str) -> str:
    """Ein loser Commit mit demselben Inhalt nach der Umbenennung."""
    with TemporaryDirectory() as place:
        folder = Path(place, "stand")
        git(root, "worktree", "add", "--quiet", "--detach", str(folder), commit)
        try:
            replace(folder)
            git(folder, "add", "--all")
            tree = git(folder, "write-tree").strip()
            return git(root, "commit-tree", "-m", "umbenannt", tree).strip()
        finally:
            git(root, "worktree", "remove", "--force", str(folder))


def main() -> int:
    parser = argparse.ArgumentParser(description="Hält den alten Namen draußen.")
    parser.add_argument("--ersetzen", action="store_true", help="benennt um, statt zu prüfen")
    parser.add_argument("--mergen", metavar="STAND", help="merged über die Umbenennung hinweg")
    parser.add_argument("--wurzel", type=Path, default=Path())
    arguments = parser.parse_args()
    root = Path(git(arguments.wurzel, "rev-parse", "--show-toplevel").strip())
    if arguments.mergen:
        return merge(root, arguments.mergen)
    if arguments.ersetzen:
        replace(root)
    found = list(problems(root))
    for problem in found:
        sys.stderr.write(f"{problem}\n")
    if found:
        sys.stderr.write("`uv run python scripts/check_name.py --ersetzen` benennt sie um.\n")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
