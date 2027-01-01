"""Was eine Sitzung bis zur ersten Arbeit liest, und welche Dateien dafür zu groß geworden sind."""

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.buero.domain.beginnings import LARGEST, Grown, Start, StartFile, grown, start_of
from officorama.shared import places
from officorama.sitzungen.adapters import transcript_beginning
from officorama.sitzungen.adapters.transcript_beginning import TranscriptBeginnings
from officorama.sitzungen.adapters.transcript_rows import steps
from officorama.sitzungen.domain.beginning import Beginning, FileRead
from officorama.sitzungen.domain.tools import files_read, works
from tests.claude import FakeClaude, FakeSession, line

BASE = 20_000


class World:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.spiel = self.claude.session("s-1", "Spiel")
        self.opened = 0
        self.locked = False
        self.beginnings = TranscriptBeginnings(self.claude.projects, self._open)

    def _open(self, path: Path) -> BinaryIO:
        self.opened += 1
        if self.locked:
            raise PermissionError(path)
        return path.open("rb")

    def asks(self, prompt: int, call: str, tool: str, **given: object) -> None:
        """Eine Antwort, für die Claude `prompt` Tokens las, mit einem Aufruf."""
        usage = {"input_tokens": 10, "cache_read_input_tokens": prompt - 10}
        block = {"type": "tool_use", "id": call, "name": tool, "input": given}
        self.spiel.answers(block, usage=usage)

    def now(self) -> Beginning | None:
        return self.beginnings.of("s-1")


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_it_counts_what_came_in_until_the_first_work(world: World) -> None:
    assert world.now() is None  # Noch ohne Protokoll.
    world.spiel.user("Bau den Kran um")
    assert world.now() is None
    world.asks(BASE, "a", "Read", file_path="E:\\Beispiel\\Mein Spiel\\docs\\STATUS.md")
    assert world.now() == Beginning(BASE)
    world.spiel.ends("a", "x" * 300)
    world.asks(BASE + 9000, "b", "Bash", command="git pull && cat docs/a.md docs/b.md | head -50")
    world.spiel.ends("b", "x" * 100)
    world.asks(BASE + 10_000, "c", "Grep", pattern="Kran")
    world.spiel.ends("c", "x" * 40)
    world.asks(BASE + 10_500, "d", "SendMessage", to="Leitung", message="Bin da")
    world.spiel.ends("d")
    files = (
        FileRead(("E:\\Beispiel\\Mein Spiel\\docs\\STATUS.md",), 9000),
        FileRead(("docs/a.md", "docs/b.md"), 1000),
    )
    assert world.now() == Beginning(BASE, 10_500, files)
    world.asks(BASE + 10_600, "e", "Edit", file_path="kran.gd")
    world.spiel.ends("e", "x" * 900)
    world.asks(BASE + 80_000, "f", "Read", file_path="danach.md")
    done = Beginning(BASE, 10_600, files, done=True)
    assert world.now() == done
    # Danach steht es fest, und niemand öffnet das Protokoll noch einmal.
    world.asks(BASE + 90_000, "g", "Read", file_path="gross.md")
    before = world.opened
    assert (world.now(), world.opened) == (done, before)


def test_files_read_together_share_what_came_in_by_their_length(world: World) -> None:
    world.asks(BASE, "a", "Read", file_path="lang.md")
    world.asks(BASE, "b", "Read", file_path="kurz.md")
    world.asks(BASE, "c", "Read", file_path="bild.png")
    world.spiel.ends("a", "x" * 300)
    world.spiel.ends("b", "x" * 100)
    world.spiel.ends("c", "")
    world.asks(BASE + 4000, "d", "Read", file_path="kurz.md")
    world.spiel.ends("d", "x" * 100)
    world.asks(BASE + 4500, "e", "Bash", command="uv run pytest")
    found = world.now()
    assert found
    assert found.files == (
        FileRead(("lang.md",), 3000),
        FileRead(("kurz.md",), 1500),
        FileRead(("bild.png",), 0),
    )


def test_nothing_is_shared_when_the_results_were_empty(world: World) -> None:
    world.asks(BASE, "a", "Read", file_path="bild.png")
    world.spiel.ends("a", "")
    world.asks(BASE + 4000, "b", "Glob", pattern="*.md")
    assert world.now() == Beginning(BASE, 4000)


def test_what_was_read_stays_read_after_a_summary(world: World) -> None:
    world.asks(BASE, "a", "Read", file_path="lang.md")
    world.spiel.ends("a")
    world.asks(BASE + 50_000, "b", "Glob", pattern="*")
    world.spiel.compacts(BASE + 50_000)
    world.asks(BASE + 5000, "c", "Write", file_path="neu.md")
    found = world.now()
    assert found
    assert (found.read, found.done) == (50_000, True)


def test_one_answer_in_several_rows_counts_once(world: World) -> None:
    usage = {"input_tokens": BASE}
    calls = [
        {"type": "tool_use", "id": call, "name": "Read", "input": {"file_path": f"{call}.md"}}
        for call in ("a", "b")
    ]
    world.spiel.answers(*calls, usage=usage)
    assert world.now() == Beginning(BASE)


def test_a_helper_and_an_error_do_not_count(world: World) -> None:
    usage = {"input_tokens": 500}
    text = {"type": "text", "text": "API Error"}
    world.spiel.answers(text, usage=usage, isSidechain=True)
    world.spiel.answers(text, usage=usage, model="<synthetic>")
    assert world.now() is None


@pytest.mark.parametrize(
    "data",
    [
        b'{"type":"assistant"',
        b'["type", {"type":"assistant"}]',
        b'{"type":"assistant","message":{"content":[{"type":"tool_use"}]}}',
        b'{"type":"assistant","message":5}',
        b'{"type":"ai-title","aiTitle":"Kran"}',
    ],
)
def test_a_row_of_another_shape_says_nothing(data: bytes) -> None:
    assert steps(data) == ()


def test_a_result_without_content_has_no_length(world: World) -> None:
    row = {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "a"}]}}
    world.asks(BASE, "a", "Read", file_path="leer.md")
    world.spiel.write(line(row))
    world.asks(BASE + 10, "b", "Read", file_path="leer.md")
    assert world.now() == Beginning(BASE, 10)


def test_a_file_that_cannot_be_read_is_read_later(world: World) -> None:
    world.asks(BASE, "a", "Read", file_path="lang.md")
    world.locked = True
    assert world.now() is None
    world.locked = False
    assert world.now() == Beginning(BASE)


def test_another_file_of_the_same_name_is_read_from_the_front(world: World) -> None:
    world.asks(BASE, "a", "Read", file_path="lang.md")
    assert world.now() == Beginning(BASE)
    world.spiel.path.unlink()
    world.asks(BASE + 5, "a", "Read", file_path="lang.md")
    assert world.now() == Beginning(BASE + 5)


def test_who_only_reads_is_not_followed_forever(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    for module in (places, transcript_beginning):
        monkeypatch.setattr(module, "LARGEST_BITE", 2000)
    monkeypatch.setattr(transcript_beginning, "LONGEST", 4000)
    for number in range(40):
        world.asks(BASE + number, str(number), "Read", file_path="lang.md")
    found = [world.now() for _ in range(10)]
    assert found[-1] == found[-2]
    assert world.opened < 5


@pytest.mark.parametrize(
    ("command", "files"),
    [
        ("cat docs/STATUS.md", ("docs/STATUS.md",)),
        ("cd docs && sed -n '1,80p' STATUS.md | grep Kran", ("STATUS.md",)),
        ("Get-Content -Path docs\\STATUS.md -Tail 40", ("docs\\STATUS.md",)),
        ('cat "docs/mein plan.md" docs/a.md docs/a.md', ("docs/mein plan.md", "docs/a.md")),
        ("cat docs/*.md; ls docs/a.md; cat Makefile", ()),
        ("cat > neu.md <<'EOF'\ncat docs/a.md\nEOF", ()),
    ],
)
def test_the_files_a_command_shows(command: str, files: tuple[str, ...]) -> None:
    assert files_read("Bash", {"command": command}) == files


def test_only_reading_a_file_names_it() -> None:
    assert files_read("Read", {"file_path": "a.md"}) == ("a.md",)
    assert files_read("Read", {}) == files_read("Edit", {"file_path": "a.md"}) == ()


@pytest.mark.parametrize(
    ("tool", "given", "is_work"),
    [
        ("Edit", {}, True),
        ("Write", {}, True),
        ("Read", {}, False),
        ("Agent", {}, False),
        ("TodoWrite", {}, False),
        ("mcp__board__einstieg", {}, False),
        ("Bash", {"command": "git fetch && git switch -c kran"}, False),
        ("Bash", {"command": "cd game && ls"}, False),
        ("Bash", {"command": "git pull; uv run pytest"}, True),
        ("PowerShell", {"command": "echo a > b.txt"}, True),
        ("Bash", {}, False),
    ],
)
def test_what_counts_as_work(tool: str, given: Mapping[str, object], is_work: bool) -> None:
    assert works(tool, given) is is_work


FOLDER = "E:\\Beispiel\\Mein Spiel"


@pytest.mark.parametrize(
    ("file", "name", "inside"),
    [
        ("docs/STATUS.md", "docs/STATUS.md", True),
        ("e:\\beispiel\\mein spiel\\docs\\STATUS.md", "docs/STATUS.md", True),
        ("/e/Beispiel/Mein Spiel/docs/STATUS.md", "docs/STATUS.md", True),
        ("C:\\Users\\beispiel\\notiz.md", "notiz.md", False),
        ("../Anderes/notiz.md", "notiz.md", False),
    ],
)
def test_a_file_is_named_from_the_folder_of_its_session(file: str, name: str, inside: bool) -> None:
    start = start_of("s-1", Beginning(1, 2, (FileRead((file,), 2),), done=True), FOLDER)
    expected = frozenset({name} if inside else ())
    assert start == Start("s-1", 1, 2, (StartFile(name, 2),), True, expected)


def test_without_a_folder_only_the_name_is_known() -> None:
    start = start_of("s-1", Beginning(1, 2, (FileRead(("docs/a.md", "b.md"), 2),)), "")
    assert (start.files, start.inside) == ((StartFile("a.md + b.md", 2),), frozenset())


def reads(*names: str) -> Start:
    return Start("s", 1, 1, (), True, frozenset(names))


def of(**sizes: int) -> Callable[[str], int | None]:
    names = {"status": "docs/STATUS.md", "claude": "CLAUDE.md", "plan": "docs/PLAN.md"}
    known = {names.get(key, key): size for key, size in sizes.items()}
    return known.get


def test_a_team_file_counts_with_one_reader_any_other_with_two() -> None:
    size = of(status=41_000, plan=20_000, claude=LARGEST)
    assert grown([reads("docs/STATUS.md", "docs/PLAN.md")], size) == (
        Grown("docs/STATUS.md", 41_000),
    )
    both = [reads("docs/PLAN.md", "docs/STATUS.md"), reads("docs/PLAN.md")]
    assert [file.name for file in grown(both, size)] == ["docs/STATUS.md", "docs/PLAN.md"]
    # Was darin steht, steht jetzt am Board: Aufteilen muss sie niemand mehr.
    assert [file.name for file in grown(both, size, ["docs/status.md"])] == ["docs/PLAN.md"]


def test_what_claude_code_reads_itself_counts_and_code_does_not() -> None:
    size = of(claude=LARGEST + 1, **{"kran.gd": 90_000})
    [file] = grown([reads("kran.gd"), reads("kran.gd")], size)
    assert (file.name, file.kilobytes) == ("CLAUDE.md", 11)
    assert grown([], size) == ()


def test_a_session_that_never_answered_reads_nothing(world: World) -> None:
    other: FakeSession = world.claude.session("s-2", "Grafik")
    other.user("Hallo")
    assert world.beginnings.of("s-2") is None
