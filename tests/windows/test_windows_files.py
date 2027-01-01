"""Läuft nur auf dem PC: Die Dateien gehören Claude Code."""

from io import UnsupportedOperation
from pathlib import Path

import pytest

from officorama.sitzungen.adapters.transcript_files import TranscriptFiles
from officorama.sitzungen.adapters.windows_files import open_shared
from officorama.sitzungen.application.following import Follower
from officorama.sitzungen.domain.events import UserWrote
from tests.claude import FakeClaude

pytestmark = pytest.mark.windows


def test_claude_can_write_rename_and_delete_while_we_read(tmp_path: Path) -> None:
    old, new = tmp_path / "käthe.jsonl", tmp_path / "umgezogen.jsonl"
    old.write_bytes(b"eins\n")
    with open_shared(old) as file:
        with old.open("ab") as writer:
            writer.write(b"zwei\n")
        old.rename(new)
        assert file.read() == b"eins\nzwei\n"
        new.unlink()
    assert not new.exists()


def test_the_file_is_open_for_reading_only(tmp_path: Path) -> None:
    path = tmp_path / "a.jsonl"
    path.write_bytes(b"eins\n")
    with open_shared(path) as file, pytest.raises(UnsupportedOperation):
        file.write(b"zwei")


def test_a_missing_file_is_reported_as_missing(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        open_shared(tmp_path / "fehlt.jsonl")


def test_a_transcript_that_moves_while_it_is_followed(tmp_path: Path) -> None:
    claude = FakeClaude(tmp_path)
    spiel = claude.session("s-1", "Spiel")
    spiel.user("eins")
    follower = Follower(TranscriptFiles(claude.projects, open_shared), claude.clock)
    follower.read(claude.running())
    spiel.moves_to("E:\\Beispiel\\Mein Spiel\\.claude\\worktrees\\tor")
    spiel.register()
    spiel.user("zwei")
    news = follower.read(claude.running()).news
    assert [item.event for item in news] == [UserWrote(claude.now, "zwei")]
