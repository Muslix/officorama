"""Was jeder Aufruf von Git braucht, nur mit der Standardbibliothek: Auch die Werkzeuge der
Sitzungen fragen es (docs/adr/0033-board-fuer-sitzungen.md)."""

import os
import shutil
import subprocess
from collections.abc import Iterable
from pathlib import Path

from officorama.shared.language import SpokenError, sentence

NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)
"""Sonst blitzt unter Windows bei jedem Aufruf ein schwarzes Fenster auf."""
_COMMAND = (
    *("git", "--no-optional-locks"),
    # Sonst startet `git status` je nach Einstellung einen Dienst, der danach weiterläuft.
    *("-c", "core.fsmonitor=false"),
)
_ANSWERS = {
    "LC_ALL": "C",
    # Fehlt in einem unvollständigen Klon etwas, holte Git es sonst aus dem Netz.
    "GIT_NO_LAZY_FETCH": "1",
}
_OTHER_REPOSITORY = frozenset(
    {"GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR", "GIT_OBJECT_DIRECTORY"}
    | {"GIT_PREFIX", "GIT_ALTERNATE_OBJECT_DIRECTORIES"}
)
"""Startet jemand das Büro aus einem Hook von Git, meinen diese das Repo von dort."""


class GitError(SpokenError):
    """Git antwortet nicht."""


class NoRepositoryError(GitError):
    """Der Ordner hat kein Git. Oft ist das ganz normal."""


def git_command(folder: Path, arguments: Iterable[str]) -> list[str]:
    return [git_program(), *_COMMAND[1:], "-C", str(folder), *arguments]


def git_surroundings() -> dict[str, str]:
    return {**surroundings(), **_ANSWERS}


def surroundings() -> dict[str, str]:
    """Die Umgebungsvariablen des Büros, ohne die, die ein anderes Repo meinen."""
    return {key: value for key, value in os.environ.items() if key not in _OTHER_REPOSITORY}


def git_program() -> str:
    """Unter Windows liegt im Suchpfad `Git/cmd/git.exe`. Das startet nur das eigentliche Git, und
    jeden Start prüft der Virenschutz. Bei jedem Aufruf neu gesucht: Ein Update kann es verlegen.
    """
    program = _COMMAND[0]
    found = Path(shutil.which(program) or program)
    if found.parent.name.casefold() != "cmd":
        return program
    return next((str(git) for git in found.parent.parent.glob("*64/bin/git.exe")), program)


def complained(complaint: str) -> GitError:
    # „not a git repository: <Pfad>“ heißt etwas anderes: Da fehlt das Repo eines Worktrees.
    if "not a git repository (or any" in complaint:
        return NoRepositoryError(sentence("git.no_repository"))
    # Auf Netzlaufwerken und fremden Festplatten gehört der Ordner für Windows oft jemand anderem.
    if "dubious ownership" in complaint:
        return GitError(sentence("git.not_trusted"))
    # Darunter stehen oft noch Ratschläge für das Terminal.
    return GitError(sentence("git.says", said=complaint.partition("\n")[0]))
