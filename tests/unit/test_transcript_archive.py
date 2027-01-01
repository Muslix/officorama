"""Welche Protokolle zu einem Projekt gehören und in welcher Reihenfolge sie gelesen werden."""

import os
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.sitzungen.adapters.transcript_archive import TranscriptArchive
from officorama.sitzungen.domain.events import (
    QUESTION,
    MessageReceived,
    ToolFinished,
    ToolStarted,
    TurnEnded,
)
from tests.claude import BEGIN, PROJECT, FakeClaude, line


@pytest.fixture
def claude(tmp_path: Path) -> FakeClaude:
    return FakeClaude(tmp_path)


def archive(claude: FakeClaude) -> TranscriptArchive:
    return TranscriptArchive(claude.projects, lambda path: path.open("rb"))


def found(claude: FakeClaude, project: str = PROJECT) -> list[tuple[str, str | None]]:
    return [(each.session, each.helper) for each in archive(claude).transcripts(project)]


def test_worktrees_belong_to_the_project_and_other_projects_do_not(claude: FakeClaude) -> None:
    folders = {
        "s-haupt": PROJECT,
        "s-klein": PROJECT.replace("E:", "e:") + "\\.claude\\worktrees\\licht",
        "s-tor": f"{PROJECT}\\.claude\\worktrees\\tor",
        "s-zwei": f"{PROJECT} 2",
        "s-unter": f"{PROJECT}\\werkzeuge",
    }
    for identifier, folder in folders.items():
        claude.session(identifier, identifier, folder).user("Hallo")
    assert found(claude) == [("s-haupt", None), ("s-klein", None), ("s-tor", None)]
    assert found(claude, PROJECT.lower()) == found(claude)


def test_copies_come_after_the_original_and_helpers_last(claude: FakeClaude) -> None:
    copy = claude.session("a-kopie", "Kopie")
    copy.write(line(copy.row("user", forkedFrom={"sessionId": "s-1"})))
    original = claude.session("s-1", "Spiel")
    original.user("Hallo")
    original.helper("h-1").says("Hm")
    assert found(claude) == [("s-1", None), ("a-kopie", None), ("s-1", "h-1")]


def test_when_a_transcript_was_written(claude: FakeClaude) -> None:
    claude.session("s-1", "Spiel").user("Hallo")
    [transcript] = archive(claude).transcripts(PROJECT)
    assert transcript.written == BEGIN


def test_a_transcript_that_cannot_be_opened(claude: FakeClaude) -> None:
    claude.session("s-1", "Spiel").user("Hallo")

    def locked(_path: Path) -> BinaryIO:
        raise PermissionError

    [transcript] = TranscriptArchive(claude.projects, locked).transcripts(PROJECT)
    assert not transcript.is_copy()
    with pytest.raises(PermissionError):
        list(transcript.rows())


def test_a_transcript_that_vanishes_meanwhile(
    claude: FakeClaude, monkeypatch: pytest.MonkeyPatch
) -> None:
    for identifier in ("s-1", "s-2"):
        claude.session(identifier, identifier).user("Hallo")
    stat = Path.stat

    def vanished(path: Path, *, follow_symlinks: bool = True) -> os.stat_result:
        if path.name == "s-2.jsonl":
            raise FileNotFoundError
        return stat(path, follow_symlinks=follow_symlinks)

    monkeypatch.setattr(Path, "stat", vanished)
    [first, second] = archive(claude).transcripts(PROJECT)
    second.path.unlink()
    assert (first.written, second.written.year) == (BEGIN, 1970)
    with pytest.raises(FileNotFoundError):  # So steht im Bericht, dass etwas fehlt.
        list(second.reaching_on())


def test_rows_and_failures(claude: FakeClaude) -> None:
    spiel = claude.session("s-1", "Spiel")
    spiel.user("Hallo")
    spiel.write(b"\n")
    spiel.write(b"kein JSON\n")
    spiel.ends("a", "ok")
    spiel.ends("b", "Klammer fehlt", failed=True)
    [transcript] = archive(claude).transcripts(PROJECT)
    rows = list(transcript.rows())
    assert [row is None for row in rows] == [False, True, False, False]
    [failure] = transcript.failures()
    assert failure == (ToolFinished(BEGIN, "b", failed=True, error="Klammer fehlt"),)


def test_what_reaches_beyond_the_end_of_a_transcript(claude: FakeClaude) -> None:
    """Nachrichten und Rückfragen, jede bis zu ihrer Antwort. Alles andere bleibt ungelesen."""
    spiel, grafik = claude.session("s-1", "Spiel"), claude.session("s-2", "Grafik")
    question: dict[str, object] = {"type": "tool_use", "id": "q-1", "name": QUESTION}
    read: dict[str, object] = {"type": "tool_use", "id": "r-1", "name": "Read"}
    spiel.user("Bau ein Tor")
    spiel.starts("a", "Read", file_path="tor.gd")
    spiel.sends("m-1", "Grafik", "Fertig?")
    spiel.ends("m-1", "Kein Empfänger", failed=True)
    spiel.hears(grafik, "Ja")
    spiel.write(line(spiel.row("call-started", toolUseId="q-1", name=QUESTION)))
    spiel.answers({"type": "text", "text": "Eine Frage"}, question, read)
    spiel.ends("r-1")
    spiel.ends("q-1", "Rot")
    spiel.says("Danke")
    spiel.calls("b", "Read", file_path="tor.gd")
    spiel.starts("q-2", QUESTION)
    spiel.interrupted()
    spiel.calls("c", "Read", file_path="tor.gd")
    transcript = archive(claude).transcripts(PROJECT)[0]
    found = [entry for row in transcript.reaching_on() for entry in row or ()]
    calls = [entry.call for entry in found if isinstance(entry, ToolStarted)]
    assert calls == ["m-1", "q-1", "q-1", "r-1", "q-2", "q-2"]
    finished = [entry.call for entry in found if isinstance(entry, ToolFinished)]
    assert finished == ["m-1", "r-1", "q-1"]
    assert [type(entry) for entry in found if isinstance(entry, MessageReceived | TurnEnded)] == [
        MessageReceived,
        TurnEnded,
    ]
