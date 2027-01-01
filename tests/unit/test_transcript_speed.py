"""300 MB Protokoll: beim ersten Lesen unter 1 Sekunde, danach je Runde unter 20 ms (TB-2)."""

import time
from collections.abc import Callable
from pathlib import Path
from statistics import median

from officorama.sitzungen.adapters.transcript_files import TranscriptFiles
from officorama.sitzungen.application.following import Follower
from tests.claude import FakeClaude, FakeSession

SIZE = 300 * 1024 * 1024


def milliseconds(action: Callable[[], object]) -> float:
    begin = time.perf_counter()
    action()
    return (time.perf_counter() - begin) * 1000


def write_large_transcript(session: FakeSession) -> None:
    """Zeilen wie an einem Arbeitstag: viele kurze, manche mit langem Inhalt."""
    session.user("Bau ein Tor")
    for number in range(200):
        call = f"t-{number}"
        session.starts(call, "Bash", command=f"grep -n Tor karte_{number}.gd", description="Sucht")
        session.ends(call, "Zeile\n" * 800)
        session.says("Ich habe es gefunden und baue es ein. " * 20)
        session.write(
            b'{"type":"attachment","attachment":{"type":"file","x":"%s"}}\n' % (b"y" * 9000)
        )
    block = session.path.read_bytes()
    session.write(block * (SIZE // len(block)))


def test_a_transcript_of_300_megabytes(tmp_path: Path) -> None:
    claude = FakeClaude(tmp_path)
    spiel = claude.session("s-1", "Spiel")
    write_large_transcript(spiel)
    assert spiel.path.stat().st_size >= SIZE
    follower = Follower(
        TranscriptFiles(claude.projects, lambda path: path.open("rb")), claude.clock
    )
    running = claude.running()

    first = milliseconds(lambda: follower.read(running))
    quiet = [milliseconds(lambda: follower.read(running)) for _ in range(50)]
    busy: list[float] = []
    for number in range(50):
        claude.play(number)
        spiel.starts(f"n-{number}", "Read", file_path="tor.gd")
        spiel.ends(f"n-{number}", "Zeile\n" * 800)
        busy.append(milliseconds(lambda: follower.read(running)))

    spiel.path.unlink()  # pytest hebt die Ordner der letzten Läufe auf.
    print(
        f"\nerstes Lesen {first:.0f} ms, Runde ohne Neues {median(quiet):.2f} ms, "
        f"mit Neuem {median(busy):.2f} ms (längste {max(quiet + busy):.2f} ms)"
    )
    assert first < 1000
    assert median(quiet) < 20
    assert median(busy) < 20
