"""Ein echtes kleines Git-Repo mit erfundenen Zeiten."""

import os
import subprocess
from datetime import datetime, timedelta
from pathlib import Path

BEGIN = datetime.fromisoformat("2026-12-28T10:00:00+01:00")
"""Alle Zeiten sind Minuten ab hier."""


class Repo:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir()
        self.git("init", "--quiet", "--initial-branch=main")
        for key, value in (("user.name", "Test"), ("user.email", "t@example.org")):
            self.git("config", key, value)
        self.git("config", "core.autocrlf", "false")
        self.git("config", "commit.gpgsign", "false")
        # Sonst räumt Git nach einem Commit im Hintergrund auf und ändert etwas, während ein Test
        # hinsieht.
        self.git("config", "maintenance.auto", "false")

    def git(self, *arguments: str, minute: float = 0, written: float | None = None) -> None:
        def at(value: float) -> str:
            return (BEGIN + timedelta(minutes=value)).isoformat()

        dates = {
            "GIT_AUTHOR_DATE": at(minute if written is None else written),
            "GIT_COMMITTER_DATE": at(minute),
        }
        subprocess.run(
            ["git", "-C", str(self.folder), *arguments],
            check=True,
            capture_output=True,
            env=os.environ | dates,
        )

    def head(self) -> str:
        """Die Kennung des letzten Commits."""
        command = ["git", "-C", str(self.folder), "rev-parse", "HEAD"]
        return subprocess.run(command, check=True, capture_output=True, text=True).stdout.strip()

    def commit(
        self, path: str, data: str | bytes | None, minute: float, written: float | None = None
    ) -> None:
        file = self.folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        if data is None:
            file.unlink()
        else:
            file.write_bytes(data.encode() if isinstance(data, str) else data)
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", f"{path} {minute}", minute=minute, written=written)


def lose_repository(worktree: Path) -> None:
    """Danach zeigt der Worktree auf ein Repo, das es nicht gibt."""
    link = worktree / ".git"
    link.unlink()  # Unter Windows ist sie versteckt und lässt sich darum nicht überschreiben.
    link.write_text(f"gitdir: {worktree / 'weg'}\n", encoding="utf-8")
