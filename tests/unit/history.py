"""Ein erfundener Vormittag mit zwei Sitzungen, für den Bericht des Prüfers.

Von 10 bis 12 Uhr ist wenig los, von 12 bis 14 Uhr viel. Alle Zahlen im erwarteten Bericht unter
`tests/golden` lassen sich hier von Hand nachzählen.
"""

from collections.abc import Callable, Mapping, Sequence
from datetime import datetime, timedelta
from pathlib import Path

from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_archive import TranscriptArchive
from officorama.sitzungen.domain.events import QUESTION
from officorama.verlauf.application.examine import Examiner
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import HistoryError
from officorama.verlauf.ports.sources import (
    ProgramTime,
    Repository,
    RepositoryError,
    SharedFile,
    Watched,
)
from tests.claude import BEGIN, PROJECT, FakeClaude, FakeSession, line

MINUTE = timedelta(minutes=1)
DAY = timedelta(days=1)
QUIET = Period(BEGIN, BEGIN + 120 * MINUTE)
BUSY = Period(BEGIN + 120 * MINUTE, BEGIN + 240 * MINUTE)
NOW = BEGIN + 300 * MINUTE

USAGE = {
    "input_tokens": 100,
    "cache_creation_input_tokens": 1000,
    "cache_read_input_tokens": 10_000,
    "output_tokens": 200,
}
"""Gewichtet 100 + 1000 · 1,25 + 10000 · 0,05 + 200 · 5 = 2850."""


class FakeRepository(Repository):
    def __init__(self) -> None:
        self.failure: str | None = None
        self.fails_for: tuple[str, ...] = ("commits", "shared_files")

    def _answer(self, question: str) -> None:
        if self.failure and question in self.fails_for:
            raise RepositoryError(self.failure)

    def commits(self, period: Period) -> Mapping[str, int]:
        self._answer("commits")
        return {"main": 1, "tor": 0} if period == QUIET else {"main": 2, "tor": 3}

    def shared_files(self, at: datetime) -> Sequence[SharedFile]:
        self._answer("shared_files")
        return [SharedFile("spiel/welt.gd", ("licht", "tor"))] if at == BUSY.end else []


class FakeChronicle:
    def __init__(self) -> None:
        self.failure: str | None = None

    def watched(self, project: str, period: Period) -> Watched:
        if self.failure:
            raise HistoryError(self.failure)
        if project != PROJECT or period != BUSY:
            return Watched(0)
        return Watched(3600, (ProgramTime("Spiel", "Godot", 1500), ProgramTime("Spiel", "Git", 9)))


class Morning:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.spiel = self.claude.session("s-spiel", "Spiel")
        self.grafik = self.claude.session("s-grafik", "Grafik")
        self.repository = FakeRepository()
        self.chronicle = FakeChronicle()
        self._calls = 0
        self._write()

    def examiner(self) -> Examiner:
        return Examiner(
            TranscriptArchive(self.claude.projects, lambda path: path.open("rb")),
            RegistryFiles(self.claude.registry),
            self.repository,
            self.chronicle,
            lambda: NOW,
        )

    def _write(self) -> None:
        spiel, grafik = self.spiel, self.grafik
        # Vor allem: ein Fehler von gestern, der später wiederkommt.
        self._at(-2000, lambda: self._call(spiel, "Bash", "Sperre belegt"))
        # 10 bis 12 Uhr: 5 Aufrufe, davon 1 gescheitert; 2 Nachrichten; 5 Minuten Rückfrage.
        self._at(1, lambda: spiel.user("Bau ein Tor"))
        self._at(2, lambda: self._call(spiel, "Read"))
        self._at(3, lambda: self._call(spiel, "Bash", "Zeile 12: Klammer fehlt"))
        self._at(4, lambda: self._send(spiel, grafik, "Der Platz ist frei"))
        self._at(10, lambda: spiel.starts("frage", QUESTION, questions=[{"question": "Rot?"}]))
        self._at(15, lambda: spiel.ends("frage", "Ja"))
        # Gesendet vor 12 Uhr, angekommen danach: zählt vorher.
        self._at(119.9, lambda: spiel.sends("spaet", "Grafik", "Mittag?"))
        self._at(120.5, lambda: grafik.hears(spiel, "Mittag?"))
        # 12 bis 14 Uhr: 23 Aufrufe, davon 4 gescheitert; 2 Nachrichten; 10 Minuten Rückfrage.
        for number in range(10):
            self._at(121 + number, lambda n=number: self._call(spiel, "Read" if n % 2 else "Bash"))
        self._at(132, lambda: spiel.compacts(300_000))
        for number in range(6):
            self._at(133 + number, lambda n=number: self._call(spiel, "Read" if n % 2 else "Bash"))
        for number in range(3):  # derselbe Aufruf dreimal, jedes Mal gescheitert
            self._at(
                140 + number, lambda: self._call(grafik, "Bash", "Zeile 7: Farbe | fehlt", "x")
            )
        self._at(144, lambda: self._call(grafik, "Bash", "Sperre belegt"))
        self._at(145, lambda: self._send(grafik, spiel, "Welcher PLATZ? Und welcher Slot?"))
        self._at(146, lambda: self._send(spiel, grafik, "Der erste"))
        self._at(150, lambda: self._meanwhile(grafik, "Nein, blau"))
        self._at(151, grafik.interrupted)
        helper = grafik.helper("h-1")
        self._at(160, lambda: helper.answers({"type": "text", "text": "Hm"}, usage=USAGE))
        self._at(230, lambda: grafik.starts("offen", QUESTION, questions=[{"question": "Wo?"}]))
        # Nach 14 Uhr zählt nichts mehr.
        self._at(241, lambda: self._call(spiel, "Bash", "Zu spät"))

    def _at(self, minute: float, action: Callable[[], object]) -> None:
        self.claude.now = BEGIN + minute * MINUTE
        action()

    def _call(
        self, session: FakeSession, tool: str, failure: str = "", given: str | None = None
    ) -> None:
        self._calls += 1
        call = f"c-{self._calls}"
        use = {"type": "tool_use", "id": call, "name": tool, "input": {"x": given or call}}
        session.answers(use, use, usage=USAGE)
        session.ends(call, failure or "ok", failed=bool(failure))

    def _send(self, sender: FakeSession, recipient: FakeSession, text: str) -> None:
        self._calls += 1
        sender.sends(f"c-{self._calls}", recipient.name, text)
        recipient.hears(sender, text)

    def _meanwhile(self, session: FakeSession, text: str) -> None:
        queued = {"type": "queued_command", "commandMode": "prompt", "prompt": text}
        session.write(line(session.row("attachment", attachment=queued)))
