"""Welche Sitzungen lassen sich fortsetzen, wo, und wie heißen sie in der Auswahl?"""

import contextlib
import time
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.buero.domain.spending import Former
from officorama.buero.domain.starting import LONGEST_TITLE, as_choice
from officorama.sitzungen.adapters.transcript_earlier import ENDING, MOST, TranscriptEarlier
from officorama.sitzungen.adapters.transcript_files import OPENING
from officorama.sitzungen.domain.earlier import EarlierSession
from tests.claude import BEGIN, PROJECT, FakeClaude, FakeSession, line
from tests.unit.language import said

TIME_ZONE_CHANGED: Callable[[], None] | None = getattr(time, "tzset", None)
"""Übernimmt `TZ` aus der Umgebung. Unter Windows gibt es das nicht."""
WORKTREE = PROJECT + "\\.claude\\worktrees\\neues-tor"


class Scene:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.opened: list[Path] = []
        self.files = TranscriptEarlier(self.claude.projects, self._open)

    def _open(self, path: Path) -> BinaryIO:
        self.opened.append(path)
        return path.open("rb")

    def talk(self, identifier: str, *said: str, folder: str = PROJECT) -> FakeSession:
        """Eine beendete Sitzung, eine Minute nach der vorigen."""
        self.claude.now += timedelta(minutes=1)
        session = self.claude.session(identifier, identifier, folder)
        for text in said or ("Guten Tag",):
            session.input(text, origin={"kind": "human"}, cwd=folder)
        session.quits()
        return session

    def found(self, project: str = PROJECT) -> list[EarlierSession]:
        return list(self.files.of(project))


@pytest.fixture
def scene(tmp_path: Path) -> Scene:
    return Scene(tmp_path)


def test_the_newest_comes_first_with_its_folder_and_its_words(scene: Scene) -> None:
    scene.talk("s-1", "Du bist die Leitung.", "Los", "Weiter", "Zu spät")
    scene.talk("s-2", folder=WORKTREE)
    scene.talk("s-3", folder="E:\\Beispiel\\Mein Spiel 2")
    second, first = scene.found()
    assert (second.id, second.folder) == ("s-2", WORKTREE)
    assert first == EarlierSession(
        "s-1",
        PROJECT,
        BEGIN + timedelta(minutes=1),
        opening=("Du bist die Leitung.", "Los", "Weiter"),
    )


@pytest.mark.skipif(TIME_ZONE_CHANGED is None, reason="Windows liest die Zeitzone nicht aus TZ")
def test_the_time_is_the_one_on_the_clock_of_the_pc(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert TIME_ZONE_CHANGED
    scene.talk("s-1")
    with monkeypatch.context() as patch:
        patch.setenv("TZ", "Asia/Kathmandu")
        TIME_ZONE_CHANGED()
        found = scene.found()
    TIME_ZONE_CHANGED()
    assert [each.last.utcoffset() for each in found] == [timedelta(hours=5, minutes=45)]


def test_the_last_name_title_and_folder_count(scene: Scene) -> None:
    session = scene.talk("s-1")
    for row in (
        {"type": "custom-title", "customTitle": "Alt"},
        {"type": "ai-title", "aiTitle": "Tore bauen"},
        {"type": "custom-title", "customTitle": "Spiel (Mein Spiel)"},
    ):
        session.write(line(row))
    session.input("Weiter", origin={"kind": "human"}, cwd="e:\\Beispiel\\Mein Spiel")
    session.input("Weiter", origin={"kind": "human"}, cwd=PROJECT + "\\src")
    [found] = scene.found()
    assert (found.name, found.title) == ("Spiel (Mein Spiel)", "Tore bauen")
    assert found.folder == "e:\\Beispiel\\Mein Spiel"


def test_of_a_large_transcript_only_both_ends_are_read(scene: Scene) -> None:
    session = scene.talk("s-1")
    hidden, filler = {"type": "ai-title", "aiTitle": "Mitte"}, {"type": "x", "text": "x" * OPENING}
    for row in (filler, hidden, filler, {"type": "custom-title", "customTitle": "Ende"}):
        session.write(line(row))
    [found] = scene.found()
    assert (found.name, found.title, found.opening) == ("Ende", "", ("Guten Tag",))
    assert session.path.stat().st_size > OPENING + ENDING


def test_the_model_is_that_of_the_last_own_answer(scene: Scene) -> None:
    session = scene.talk("s-1")
    assert scene.found()[0].model == ""
    word = {"type": "text", "text": "Fertig."}
    for model in ("claude-opus-5-6", "claude-sonnet-5-6"):
        session.answers(word, model=model, usage={"input_tokens": 5})
    session.answers(word, model="claude-haiku-5-5")  # Ohne Verbrauch war es keine Antwort.
    session.write(line({"type": "assistant"}))
    [found] = scene.found()
    assert found.model == "claude-sonnet-5-6"
    assert as_choice(found, {}).model == "claude-sonnet-5-6"


def test_what_nobody_can_resume_is_not_offered(scene: Scene) -> None:
    scene.talk("s 1; & x")  # So heißt keine Kennung, und sie käme in den Befehl.
    empty = scene.claude.session("s-2", "Leer")
    empty.write(line({"type": "custom-title", "customTitle": "Leer", "cwd": PROJECT}))
    scene.claude.session("s-3", "Ohne Ordner").user("Guten Tag")
    assert scene.found() == []


def test_a_transcript_that_just_left_is_skipped(scene: Scene) -> None:
    scene.talk("s-1")
    gone = scene.talk("s-2")

    def vanish(path: Path) -> BinaryIO:
        raise PermissionError(path)

    # Unter Windows darf nicht jeder Verknüpfungen anlegen. Dann bleibt der Rest der Prüfung.
    with contextlib.suppress(OSError):
        (gone.path.parent / "s-3.jsonl").symlink_to(gone.path.parent / "fehlt")
    assert [each.id for each in scene.found()] == ["s-2", "s-1"]
    files = TranscriptEarlier(scene.claude.projects, vanish)
    assert list(files.of(PROJECT)) == []


def test_only_the_newest_are_opened_and_each_only_once(scene: Scene) -> None:
    for number in range(MOST + 5):
        scene.talk(f"s-{number}")
    assert next(iter(scene.files.of(PROJECT))).id == f"s-{MOST + 4}"
    assert len(scene.opened) == 1
    assert len(scene.found()) == MOST
    assert len(scene.opened) == MOST
    scene.claude.now += timedelta(minutes=1)
    path = next(iter(scene.claude.projects.glob("*/s-9.jsonl")))
    path.write_bytes(path.read_bytes() + line({"type": "ai-title", "aiTitle": "Neu"}))
    assert next(each for each in scene.found() if each.id == "s-9").title == "Neu"
    assert len(scene.opened) == MOST + 1


@pytest.mark.parametrize(
    ("name", "title", "opening", "shown"),
    [
        ("Kräne steuern", "Kran", ("Hallo",), "Kräne steuern"),
        ("Spiel (Mein Spiel)", "Kran", ("Hallo",), "Kran"),
        ("", "Kran", ("Hallo",), "Kran"),
        ("Spiel", "", (" Bau\n  ein Tor ",), "Bau ein Tor"),
        ("", "", (), "Ohne Titel"),
        ("", "", ("x" * 200,), "x" * (LONGEST_TITLE - 1) + "…"),
    ],
)
def test_the_choice_shows_what_tells_them_apart(
    name: str, title: str, opening: tuple[str, ...], shown: str
) -> None:
    session = EarlierSession("s-1", PROJECT, BEGIN, name, title, opening)
    assert said(as_choice(session, {}).title) == shown


def test_the_role_is_the_one_the_office_knows_then_the_name_then_the_words() -> None:
    words = ("Du bist die Grafik.",)
    named = EarlierSession("s-1", PROJECT, BEGIN, "Spiel (Mein Spiel)", opening=words)
    unnamed = EarlierSession("s-2", PROJECT, BEGIN, opening=words)
    lead, nobody = Former("p1", "Chefin", "Leitung"), Former("p1", "Chefin", None)
    assert as_choice(named, {"s-1": lead}).role == "Leitung"
    assert as_choice(named, {"s-1": nobody}).role == "Spiel"
    assert as_choice(named, {"s-9": lead}).role == "Spiel"
    assert as_choice(unnamed, {}).role == "Grafik"
    assert as_choice(EarlierSession("s-3", PROJECT, BEGIN), {}).role is None
