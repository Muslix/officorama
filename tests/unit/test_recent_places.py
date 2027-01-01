"""Wo zuletzt eine Sitzung lief: die Vorschläge für ein neues Büro."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_files import folder_name
from officorama.sitzungen.adapters.transcript_places import BITE, TranscriptPlaces
from officorama.sitzungen.application.recent import RecentPlaces
from officorama.sitzungen.domain.places import Place, latest
from tests.claude import BEGIN, FakeClaude, line

NOW = datetime(2026, 12, 28, 9, tzinfo=UTC)
HAFEN = "E:\\Häfen\\Mein Hafen"


def ago(hours: float) -> datetime:
    return NOW - timedelta(hours=hours)


def test_every_folder_once_the_newest_first() -> None:
    places = [
        Place("D:\\Turm", ago(5)),
        Place("e:\\häfen\\mein hafen", ago(9)),
        Place(HAFEN + "\\.claude\\worktrees\\neues-tor", ago(1)),
        Place(HAFEN, ago(2)),
    ]
    assert latest(places) == [Place(HAFEN, ago(1)), Place("D:\\Turm", ago(5))]


def transcript(projects: Path, folder: str, *pieces: bytes, name: str = "s-1") -> Path:
    path = projects / folder_name(folder) / f"{name}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"".join(pieces))
    return path


@pytest.fixture
def projects(tmp_path: Path) -> Path:
    folder = tmp_path / "projects"
    folder.mkdir()
    return folder


def found(projects: Path) -> list[str]:
    files = TranscriptPlaces(projects, lambda path: path.open("rb"))
    return [place.folder for place in files.places()]


def test_the_folder_stands_in_the_transcript(projects: Path) -> None:
    path = transcript(projects, HAFEN, line({"type": "summary"}), line({"cwd": HAFEN}))
    os.utime(path, (NOW.timestamp(), NOW.timestamp()))
    files = TranscriptPlaces(projects, lambda path: path.open("rb"))
    assert list(files.places()) == [Place(HAFEN, NOW)]


def test_only_both_ends_of_a_large_transcript_are_read(projects: Path) -> None:
    filling = b"x" * BITE + b"\n"
    transcript(projects, HAFEN, filling, filling, line({"cwd": HAFEN}))
    transcript(projects, "D:\\Turm", filling, line({"cwd": "D:\\Turm"}), filling, filling)
    assert found(projects) == [HAFEN]


def test_a_session_that_went_elsewhere_belongs_to_its_project(projects: Path) -> None:
    transcript(projects, HAFEN, line({"cwd": "D:\\Anderswo"}), line({"cwd": HAFEN}))
    assert found(projects) == [HAFEN]


def test_the_newest_transcript_counts(projects: Path) -> None:
    old = transcript(projects, HAFEN, line({"cwd": HAFEN}), name="alt")
    os.utime(old, (1, 1))
    transcript(projects, HAFEN, b'{"cwd":"E:\\\\H\\x"}\n', name="neu")
    assert found(projects) == []


def test_what_cannot_be_read_is_left_out(projects: Path) -> None:
    (projects / folder_name("D:\\Leer")).mkdir()
    (projects / folder_name("D:\\Kaputt") / "s-1.jsonl").mkdir(parents=True)
    transcript(projects, HAFEN, line({"cwd": HAFEN}))
    assert found(projects) == [HAFEN]
    assert found(projects / "fehlt") == []


def test_a_session_without_a_transcript_counts_too(tmp_path: Path) -> None:
    claude = FakeClaude(tmp_path)
    claude.session("s-1", "Neu", HAFEN)
    claude.session("s-2", "Ohne Ordner", "")
    claude.session("s-3", "Turm", "D:\\Turm").input("Hallo", cwd="D:\\Turm")
    places = TranscriptPlaces(claude.projects, lambda path: path.open("rb"))
    recent = RecentPlaces(RegistryFiles(claude.registry), places).read()
    assert {place.folder for place in recent} == {HAFEN, "D:\\Turm"}
    assert {place.last for place in recent} == {BEGIN}
