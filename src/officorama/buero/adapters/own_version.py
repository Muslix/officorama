"""Welche Fassung läuft. Eine mit einem Klick eingerichtete sagt es selbst (ADR 0058), im Repo weiß
es Git."""

from contextlib import suppress
from pathlib import Path

from officorama.shared.git import run_git
from officorama.shared.git_command import GitError

REPOSITORY = Path(__file__).parents[4]


def own_version(folder: Path = REPOSITORY) -> str:
    """Etwa `v0.6.0` oder `v0.6.0-3-gcf04c60`, drei Commits danach. Leer, wenn es niemand weiß."""
    with suppress(OSError, UnicodeDecodeError):
        return (folder / "VERSION").read_text(encoding="utf-8").strip()
    try:
        return run_git(folder, "describe", "--tags", "--always", patience=5).decode().strip()
    except GitError:
        return ""
