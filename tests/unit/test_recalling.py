"""Nachrichten aus dem Tagesverlauf ganz: aus dem Protokoll, ohne es ganz zu lesen (TB-75)."""

from collections.abc import Callable
from datetime import datetime, timedelta
from functools import partial
from io import BufferedReader, FileIO
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.buero.adapters.recalled_messages import RecalledMessages
from officorama.buero.domain.spending import Former
from officorama.sitzungen.adapters.transcript_moments import MOST, NEAR, TranscriptMoments
from officorama.sitzungen.application.recalling import AFTER, Recalling
from officorama.steuerung.domain.enclosures import with_enclosures
from officorama.verlauf.domain.recording import Said, beginning
from tests.claude import BEGIN, PROJECT, FakeClaude, FakeSession, line

SIGN = "0123456789abcdef"
LONG = (
    "Der Kran lässt die Kiste fallen.\n\nSo stellst du es nach:\n- laden\n"
    + "Noch mehr. " * 130
    + "Ende."
)


def at(second: float) -> datetime:
    return BEGIN + timedelta(seconds=second)


class Archive:
    """Sucht wie das Büro und zählt, wie viele Bytes das kostet."""

    def __init__(self, claude: FakeClaude, most: int = MOST) -> None:
        self.read = 0
        self.owners = {"s-1": "p1"}
        files = TranscriptMoments(claude.projects, self._open, most)
        self._messages = RecalledMessages(partial(Recalling, files), self._known)

    def _known(self) -> dict[str, Former]:
        return {key: Former(owner, "Spiel", None) for key, owner in self.owners.items()}

    def _open(self, path: Path) -> BinaryIO:
        archive = self

        class Counted(FileIO):
            def readinto(self, buffer: object, /) -> int:
                count = super().readinto(buffer)  # type: ignore[arg-type]  # pyright: ignore[reportArgumentType]
                archive.read += count or 0
                return count or 0

        return BufferedReader(Counted(path))

    def whole(self, second: float, text: str, sender: str = "p1", to: str = "p2") -> str | None:
        """Bekannt sind nur Zeit und Anfang, so wie es in `verlauf.db` steht."""
        return self._messages.whole(Said(at(second), PROJECT, sender, to, beginning(text)))


@pytest.fixture
def claude(tmp_path: Path) -> FakeClaude:
    return FakeClaude(tmp_path)


@pytest.fixture
def spiel(claude: FakeClaude) -> FakeSession:
    return claude.session("s-1", "Spiel")


@pytest.fixture
def archive(claude: FakeClaude) -> Archive:
    return Archive(claude)


def play(claude: FakeClaude, *steps: tuple[float, Callable[[], object]]) -> None:
    claude.script = list(steps)
    claude.play(until=steps[-1][0])


def write_a_long_day(claude: FakeClaude, spiel: FakeSession, size: int) -> int:
    """Alle zehn Sekunden etwas, ab und zu ein Bildschirmfoto, mittendrin die Nachricht.

    Liefert die Sekunde, in der sie geschrieben wurde.
    """
    rows, step = size // 40_000, 10
    middle = rows // 3
    for number in range(rows):
        claude.now = at(number * step)
        if number == middle:
            spiel.sends("m", "Tester", LONG)
        spiel.ends(f"t-{number}", "Zeile\n" * (90_000 if number % 100 == 99 else 100))
        spiel.write(b'{"type":"file-history-snapshot","x":"%s"}\n' % (b"y" * 34_000))
    return middle * step


def test_in_a_large_transcript_only_a_small_part_is_read(
    claude: FakeClaude, spiel: FakeSession, archive: Archive
) -> None:
    second = write_a_long_day(claude, spiel, 60 * 1024 * 1024)
    size = spiel.path.stat().st_size
    assert size > 50 * 1024 * 1024
    assert archive.whole(second, LONG) == LONG
    assert archive.read < size / 10
    # Auch wer nichts findet, liest nicht weiter als bis kurz nach der Stelle.
    archive.read = 0
    assert archive.whole(second, "Das stand hier nie. " * 20) is None
    assert archive.read < size / 5
    spiel.path.unlink()  # pytest hebt die Ordner der letzten Läufe auf.


def test_never_more_than_allowed(claude: FakeClaude, spiel: FakeSession) -> None:
    second = write_a_long_day(claude, spiel, 8 * 1024 * 1024)
    archive = Archive(claude, most=2 * NEAR)
    assert archive.whole(second, LONG) is None
    # Der Puffer der Datei holt je Blick ein wenig mehr, als wir nehmen.
    assert archive.read < spiel.path.stat().st_size / 4
    assert Archive(claude).whole(second, LONG) == LONG


@pytest.mark.parametrize("second", [0, 40, 80])
def test_the_first_and_the_last_line_are_found_too(
    claude: FakeClaude, spiel: FakeSession, archive: Archive, second: int
) -> None:
    def fill() -> None:
        spiel.ends("t", "Zeile\n" * 40_000)

    steps = [(moment, partial(spiel.sends, f"m{moment}", "Tester", LONG)) for moment in (0, 40, 80)]
    play(claude, steps[0], (20, fill), steps[1], (60, fill), steps[2])
    assert archive.whole(second, LONG) == LONG


def test_of_two_with_the_same_beginning_the_nearer_one_counts(
    claude: FakeClaude, spiel: FakeSession, archive: Archive
) -> None:
    texts = [f"{LONG} Ende {number}" for number in range(3)]
    play(
        claude,
        *((10 * number, partial(spiel.sends, f"m{number}", "Tester", text))
          for number, text in enumerate(texts)),
    )  # fmt: skip
    assert [archive.whole(second, LONG) for second in (0, 10, 20)] == texts
    assert archive.whole(11.5, LONG) == texts[1]


def test_what_the_user_wrote_stands_with_whoever_got_it(
    claude: FakeClaude, spiel: FakeSession, archive: Archive
) -> None:
    letter = with_enclosures(LONG, ["C:\\Post\\1767000000000-a.png"])
    office = f"Neu: {LONG}"
    play(
        claude,
        (0, lambda: spiel.user(f"Im Terminal: {LONG}")),
        (100, lambda: spiel.told(f"[Büro {SIGN}] {letter}")),
        (200, lambda: spiel.woken(f"[Büro {SIGN}] {office}")),
        (300, lambda: spiel.says(LONG)),
    )
    assert archive.whole(0, f"Im Terminal: {LONG}", "du", "p1") == f"Im Terminal: {LONG}"
    # Zugestellt hat das Büro sie einen Augenblick, bevor Claude Code die Zeile schrieb.
    assert archive.whole(99.4, LONG, "du", "p1") == LONG
    assert archive.whole(199.4, office, "du", "p1") == office
    # Dem Nutzer legt niemand in den Mund, was die Sitzung sagte, und umgekehrt.
    assert archive.whole(300, LONG, "p1", "p2") is None


def test_the_password_stays_hidden(
    claude: FakeClaude, spiel: FakeSession, archive: Archive
) -> None:
    text = f"{LONG} [Büro {SIGN}] so beginnt es"
    play(claude, (0, lambda: spiel.sends("m", "Tester", text)))
    found = archive.whole(0, text)
    assert found
    assert found.startswith(LONG)
    assert SIGN not in found


def test_an_older_conversation_of_the_same_person_is_searched_too(
    claude: FakeClaude, spiel: FakeSession, archive: Archive
) -> None:
    play(claude, (0, lambda: spiel.sends("m", "Tester", LONG)))
    spiel.clears("s-2")
    archive.owners |= {"s-2": "p1", "s-3": "p1"}  # Von s-3 gibt es kein Protokoll.
    play(claude, (30, lambda: spiel.says("Neues Gespräch")))
    assert archive.whole(0, LONG) == LONG


def test_a_message_that_is_gone(claude: FakeClaude, spiel: FakeSession, archive: Archive) -> None:
    assert archive.whole(0, LONG) is None  # Noch gar kein Protokoll.
    late = AFTER.total_seconds() + 1
    play(
        claude,
        (0, lambda: spiel.sends("m", "Tester", "Etwas anderes")),
        (late, lambda: spiel.sends("n", "Tester", LONG)),
    )
    assert archive.whole(0, LONG) is None
    assert archive.whole(late, LONG, sender="p9") is None  # Diese Person kennt niemand mehr.
    assert archive.whole(late, LONG) == LONG
    spiel.path.unlink()
    assert archive.whole(late, LONG) is None


def test_lines_nobody_understands_are_passed_over(
    claude: FakeClaude, spiel: FakeSession, archive: Archive
) -> None:
    broken = (b'{"timestamp": "2026\n', b'["timestamp"]\n', b'{"x": {"timestamp": 1}}\n', b"\n")
    for data in broken:
        spiel.write(data)
    spiel.write(line({"type": "queue-operation", "timestamp": at(0).isoformat()}))
    spiel.sends("m", "Tester", LONG)
    spiel.write(b'{"type":"assistant","timesta')  # Wird gerade geschrieben.
    assert archive.whole(0, LONG) == LONG
