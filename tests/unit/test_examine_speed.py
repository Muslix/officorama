"""1 GB Protokoll: ein Bericht in unter 30 Sekunden und unter 200 MB (TB-14).

Gemessen an einem Zehntel davon; das Lesen wächst mit der Größe und sonst mit nichts.

Es zählt die Rechenzeit dieses Prozesses, nicht die Uhrzeit: Nebenan laufen andere Tests, und nach
der Uhr wäre das Lesen so langsam, wie der Rechner gerade beschäftigt ist (TB-86).
"""

import os
import time
import tracemalloc
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_archive import TranscriptArchive
from officorama.verlauf.application.examine import Examiner
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.report import Report
from tests.claude import BEGIN, PROJECT, FakeClaude
from tests.unit.history import USAGE, FakeChronicle, FakeRepository

MIB = 1024 * 1024
SIZE = 100 * MIB
SHARE = SIZE / (1024 * MIB)
LONGEST = 30 * SHARE
ATTEMPTS = 3
"""Auf einem beschäftigten Rechner kostet dieselbe Arbeit auch etwas mehr Rechenzeit. Ein guter
Versuch genügt; ist das Lesen selbst zu langsam, ist es das in jedem."""
DAY = Period(BEGIN, BEGIN + timedelta(days=1))
PLACE = "nummer-0000000"
"""Steht in jeder Kennung, damit keine Antwort und kein Aufruf zweimal vorkommt."""


@pytest.fixture
def examiner(tmp_path: Path) -> Iterator[Examiner]:
    claude = FakeClaude(tmp_path)
    spiel = claude.session("s-1", "Spiel")
    for number in range(100):
        call = f"{PLACE}-{number}"
        given = {"command": f"grep -n Tor karte_{number}.gd"}
        use = {"type": "tool_use", "id": call, "name": "Bash", "input": given}
        spiel.answers({"type": "text", "text": "Ich baue es ein. " * 30}, use, usage=USAGE)
        spiel.ends(call, "Zeile\n" * 1500, failed=number % 25 == 0)
        spiel.write(
            b'{"type":"attachment","attachment":{"type":"file","x":"%s"}}\n' % (b"y" * 2500)
        )
    block = spiel.path.read_bytes().replace(b"msg_s-1_", f"msg_{PLACE}_".encode())
    spiel.path.unlink()
    with spiel.path.open("wb") as file:
        for number in range(SIZE // len(block) + 1):
            file.write(block.replace(PLACE.encode(), f"nummer-{number:07}".encode()))
    os.utime(spiel.path, (DAY.end.timestamp(), DAY.end.timestamp()))
    yield Examiner(
        TranscriptArchive(claude.projects, lambda path: path.open("rb")),
        RegistryFiles(claude.registry),
        FakeRepository(),
        FakeChronicle(),
        lambda: DAY.end,
    )
    spiel.path.unlink()  # pytest hebt die Ordner der letzten Läufe auf.


def timed(examiner: Examiner) -> tuple[Report, float]:
    begin = time.process_time()
    report = examiner.report(PROJECT, DAY)
    return report, time.process_time() - begin


def test_a_tenth_of_a_gigabyte(examiner: Examiner) -> None:
    report, seconds = timed(examiner)
    for _ in range(ATTEMPTS - 1):
        if seconds >= LONGEST:
            seconds = min(seconds, timed(examiner)[1])
    calls = report.value("aufrufe") or 0
    assert calls == report.value("antworten") == report.rows / 3
    assert calls > 5000

    tracemalloc.start()
    try:
        examiner.compare(PROJECT, DAY.before(), DAY)
        peak = tracemalloc.get_traced_memory()[1] / MIB
    finally:
        tracemalloc.stop()
    print(f"\n{SIZE // MIB} MB in {seconds:.1f} s Rechenzeit, Vergleich mit {peak:.0f} MB")
    assert seconds < LONGEST
    assert peak < 200 * SHARE
