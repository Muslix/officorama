"""Der Leser mit gemerkter Stelle: Es sind Dateien, die ein anderes Programm gerade beschreibt."""

import io
import os
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO, cast

import pytest

from officorama.sitzungen.adapters import transcript_files
from officorama.sitzungen.adapters.transcript_files import (
    GLIMPSE,
    HELPER_DONE,
    LARGEST_BITE,
    OPENING,
    SEARCH_PAUSE,
    TranscriptFiles,
    folder_name,
)
from officorama.sitzungen.domain.events import ToolStarted, UserWrote
from officorama.sitzungen.ports.transcripts import Beginning, Page, UnreadableError
from tests.claude import FakeClaude, FakeSession, line
from tests.unit.language import said


def open_file(path: Path) -> BinaryIO:
    return path.open("rb")


@pytest.fixture
def claude(tmp_path: Path) -> FakeClaude:
    return FakeClaude(tmp_path)


@pytest.fixture
def spiel(claude: FakeClaude) -> FakeSession:
    return claude.session("s-1", "Spiel")


@pytest.fixture
def files(claude: FakeClaude) -> TranscriptFiles:
    return TranscriptFiles(claude.projects, open_file)


def pages(files: TranscriptFiles, claude: FakeClaude) -> list[Page]:
    [session] = claude.running()
    return list(files.news(session, claude.now))


def texts(found: list[Page]) -> list[str]:
    """Was der Nutzer geschrieben hat, über alle Seiten."""
    rows = [row for page in found for row in page.rows]
    return [entry.text for row in rows for entry in row or () if isinstance(entry, UserWrote)]


def test_the_folder_is_named_like_claude_code_does() -> None:
    assert folder_name("E:\\Projekte\\Mein Spiel") == "E--Projekte-Mein-Spiel"
    assert folder_name("/home/käthe_1/x-y") == "-home-k-the-1-x-y"


def test_without_a_transcript_there_is_nothing_to_read(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    assert pages(files, claude) == []
    spiel.user("Los")
    [page] = pages(files, claude)
    assert (page.helper, page.beginning, texts([page])) == (None, Beginning.FIRST, ["Los"])


def test_every_row_comes_once(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    assert texts(pages(files, claude)) == ["eins"]
    assert pages(files, claude) == []
    spiel.user("zwei")
    spiel.user("drei")
    [page] = pages(files, claude)
    assert (page.beginning, texts([page])) == (Beginning.CONTINUED, ["zwei", "drei"])


def test_half_a_row_waits_for_its_rest(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    message = {"content": "zwei: äöü"}
    whole = line(spiel.row("user", message=message, origin={"kind": "human"}))
    middle = whole.index("ö".encode()) + 1  # mitten in einem Umlaut
    spiel.write(whole[:middle])
    assert texts(pages(files, claude)) == ["eins"]
    spiel.write(whole[middle:-1])
    assert texts(pages(files, claude)) == []
    spiel.write(whole[-1:])
    assert texts(pages(files, claude)) == ["zwei: äöü"]


def test_a_row_of_three_megabytes(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("davor")
    spiel.starts("t-1", "Write", file_path="karte.json", content="x" * 3_000_000)
    spiel.user("danach")
    [page] = pages(files, claude)
    assert texts([page]) == ["davor", "danach"]
    started = [entry for row in page.rows for entry in row or () if isinstance(entry, ToolStarted)]
    assert {said(entry.sentence) for entry in started} == {"Schreibt karte.json"}


def test_broken_and_unknown_rows_are_counted_and_skipped(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.write(b'{"type":"user","kaputt\n')
    spiel.write(b'{"type":"neuheit"}\n\n')
    spiel.user("weiter")
    [page] = pages(files, claude)
    assert [row is None for row in page.rows] == [True, True, False]


@pytest.mark.parametrize("whole_rows", [True, False])
def test_only_the_end_of_a_large_file_is_read(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession, whole_rows: bool
) -> None:
    spiel.user("ganz am Anfang")
    spiel.user("Letzte Zeile davor")
    last = line(spiel.row("user", message={"content": "am Ende"}, origin={"kind": "human"}))
    # Einmal beginnt das Ende genau an einer Zeile, einmal mitten in einer.
    filler = LARGEST_BITE - len(last) + (0 if whole_rows else 10)
    spiel.write(b"x" * (filler - 1) + b"\n" + last)
    page, opening = pages(files, claude)
    assert texts([page]) == ["am Ende"]
    assert len(page.rows) == (2 if whole_rows else 1)
    # Der Anfang kommt für sich, damit niemand ihn für etwas Neues hält.
    assert (opening.beginning, texts([opening])) == (
        Beginning.OPENING,
        ["ganz am Anfang", "Letzte Zeile davor"],
    )
    spiel.user("Neues")
    [page] = pages(files, claude)
    assert (page.beginning, texts([page])) == (Beginning.CONTINUED, ["Neues"])


def test_a_beginning_without_a_whole_row_is_still_the_beginning(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.write(b"x" * (OPENING + 5) + b"\n" + b"y" * LARGEST_BITE + b"\n")
    spiel.user("mitten im Gespräch")
    _, opening = pages(files, claude)
    assert (opening.beginning, list(opening.rows)) == (Beginning.OPENING, [])


def test_the_beginning_of_a_helper_is_of_no_interest(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("Los")
    spiel.helper("a1").write(b"x" * (LARGEST_BITE + 5) + b"\n")
    assert [page.beginning for page in pages(files, claude)] == [Beginning.FIRST] * 2


def test_a_long_backlog_is_read_in_bites(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    pages(files, claude)
    spiel.write(b"x" * (LARGEST_BITE - 100) + b"\n")
    spiel.user("zwei")
    spiel.user("drei")
    assert texts(pages(files, claude)) + texts(pages(files, claude)) == ["zwei", "drei"]
    assert pages(files, claude) == []


def test_a_row_larger_than_a_bite_is_left_out(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    pages(files, claude)
    spiel.write(b"x" * (2 * LARGEST_BITE + 5) + b"\n")
    spiel.user("zwei")
    found = [text for _ in range(4) for text in texts(pages(files, claude))]
    assert found == ["zwei"]


def test_a_shorter_file_starts_again(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    spiel.user("zwei")
    pages(files, claude)
    spiel.path.write_bytes(b"")
    spiel.user("neu")
    [page] = pages(files, claude)
    assert (page.beginning, texts([page])) == (Beginning.AGAIN, ["neu"])


def test_another_file_of_the_same_name_starts_again(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("alt")
    pages(files, claude)
    spiel.path.unlink()
    assert pages(files, claude) == []
    for number in range(5):  # länger als vorher, die alte Stelle liegt mitten darin
        spiel.user(f"neu {number}")
    [page] = pages(files, claude)
    assert page.beginning is Beginning.AGAIN
    assert texts([page]) == [f"neu {number}" for number in range(5)]


def test_a_transcript_that_moves_to_another_folder_goes_on(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    spiel.helper("h").starts("t-1", "Read")
    pages(files, claude)
    spiel.moves_to("E:\\Beispiel\\Mein Spiel\\.claude\\worktrees\\tor")
    spiel.user("zwei")
    # Die Sitzungsliste nennt noch den alten Ordner.
    [page] = pages(files, claude)
    assert (page.beginning, texts([page])) == (Beginning.CONTINUED, ["zwei"])


def test_a_missing_transcript_is_not_searched_every_round(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    assert pages(files, claude) == []
    elsewhere = claude.projects / "anderswo" / "s-1.jsonl"
    elsewhere.parent.mkdir()
    elsewhere.write_bytes(line(spiel.row("user", message={"content": "x"})))
    assert pages(files, claude) == []
    claude.now += SEARCH_PAUSE
    assert len(pages(files, claude)) == 1


def test_helpers_have_their_own_files(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    spiel.helper("a1").starts("t-1", "Read", file_path="a.gd")
    spiel.helper("b2").starts("t-2", "Read", file_path="b.gd")
    assert [page.helper for page in pages(files, claude)] == [None, "a1", "b2"]
    spiel.helper("b2").ends("t-2")
    assert [page.helper for page in pages(files, claude)] == ["b2"]


@pytest.mark.parametrize("ends_whole", [True, False])
def test_of_a_helper_that_was_done_long_ago_only_the_end_is_known(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession, ends_whole: bool
) -> None:
    spiel.user("eins")
    helper = spiel.helper("a1")
    helper.starts("t-1", "Read", file_path="a.gd")
    if not ends_whole:
        helper.write(b'{"halb')
    long_ago = (claude.now - HELPER_DONE - timedelta(seconds=1)).timestamp()
    os.utime(helper.path, (long_ago, long_ago))
    first, last = (page for page in pages(files, claude) if page.helper)
    assert (first.beginning, first.rows) == (Beginning.FIRST, [])
    assert last.beginning is Beginning.LAST
    entries = [entry for row in last.rows for entry in row or ()]
    assert isinstance(entries[-1], ToolStarted)
    if not ends_whole:
        helper.write(b'e Zeile"}\n')
    helper.ends("t-1")
    [page] = pages(files, claude)
    assert (page.helper, page.beginning, len(page.rows)) == ("a1", Beginning.CONTINUED, 1)


@pytest.mark.parametrize(
    ("after", "most"), [(b"", GLIMPSE), (b"x" * GLIMPSE + b"\n", LARGEST_BITE)]
)
def test_only_a_little_is_read_to_see_when_a_quiet_helper_last_wrote(
    claude: FakeClaude, spiel: FakeSession, after: bytes, most: int
) -> None:
    spiel.user("eins")
    helper = spiel.helper("a1")
    helper.write(b"x" * 2 * GLIMPSE + b"\n")
    helper.starts("t-1", "Read", file_path="a.gd")
    helper.write(after)
    long_ago = (claude.now - HELPER_DONE - timedelta(seconds=1)).timestamp()
    os.utime(helper.path, (long_ago, long_ago))
    read: list[int] = []

    class Counted(io.FileIO):
        def read(self, size: int | None = -1, /) -> bytes:
            data = super().read(size) or b""
            read.append(len(data))
            return data

    files = TranscriptFiles(claude.projects, lambda path: cast("BinaryIO", Counted(path)))
    last = pages(files, claude)[-1]
    assert last.beginning is Beginning.LAST
    assert [type(entry) for row in last.rows for entry in row or ()][-1] is ToolStarted
    assert GLIMPSE <= max(read) <= most


def test_a_quiet_helper_nobody_understands_says_nothing(
    files: TranscriptFiles, claude: FakeClaude, spiel: FakeSession
) -> None:
    spiel.user("eins")
    helper = spiel.helper("a1")
    helper.write(b"???\n")
    long_ago = (claude.now - 2 * HELPER_DONE).timestamp()
    os.utime(helper.path, (long_ago, long_ago))
    last = pages(files, claude)[-1]
    assert (last.beginning, last.rows) == (Beginning.LAST, [None])


def test_a_file_that_refuses_is_tried_again(claude: FakeClaude, spiel: FakeSession) -> None:
    refusing = True

    def sometimes(path: Path) -> BinaryIO:
        if refusing:
            raise PermissionError(path)
        return open_file(path)

    files = TranscriptFiles(claude.projects, sometimes)
    spiel.user("eins")
    with pytest.raises(UnreadableError):
        pages(files, claude)
    refusing = False
    [page] = pages(files, claude)
    assert (page.beginning, texts([page])) == (Beginning.FIRST, ["eins"])


def test_a_file_that_vanishes_while_we_look_is_no_error(
    claude: FakeClaude, spiel: FakeSession
) -> None:
    def gone(path: Path) -> BinaryIO:
        raise FileNotFoundError(path)

    spiel.user("eins")
    spiel.helper("a1").starts("t-1", "Read")
    assert pages(TranscriptFiles(claude.projects, gone), claude) == []


def test_a_helper_that_vanishes_before_we_look_at_its_age_is_no_error(tmp_path: Path) -> None:
    now = FakeClaude(tmp_path).now
    assert transcript_files.history(tmp_path / "fehlt.jsonl", now) == LARGEST_BITE


def test_keys_are_never_opened(claude: FakeClaude, spiel: FakeSession) -> None:
    opened: list[Path] = []

    def watched(path: Path) -> BinaryIO:
        opened.append(path)
        return open_file(path)

    spiel.user("eins")
    for folder in (spiel.path.parent, spiel.path.with_suffix("") / "subagents", claude.registry):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "s-1.key").write_text("geheim", encoding="utf-8")
    pages(TranscriptFiles(claude.projects, watched), claude)
    assert opened == [spiel.path]
