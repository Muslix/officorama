"""`officorama platz blender -- <Befehl>`: wartet auf einen Platz, startet und gibt ihn zurück.

Er startet beim Warten nichts und fragt nur die eigene Datei. Antwortet das Büro nicht, läuft der
Befehl mit einer Warnung ohne Platz: Kein Skript soll stehen bleiben, weil das Büro zu ist.
"""

from collections.abc import Callable, Sequence
from contextlib import suppress
from dataclasses import replace
from datetime import datetime

from officorama.plaetze.application.asking import PATIENCE, STEP, too_many
from officorama.plaetze.domain.limits import called
from officorama.plaetze.domain.line import Request, Stand
from officorama.plaetze.ports.line_store import LineError, LineStore, Wait
from officorama.plaetze.ports.program import Programs
from officorama.shared.language import Sentence, sentence

LOOK = 1.0
"""Sekunden zwischen zwei Blicken in die Schlange."""
BEAT = 5
"""So viele Blicke liegen zwischen zwei Lebenszeichen."""
CLOSED = 15
"""So oft sieht er hin, ohne dass sich das Büro meldet, dann ist es zu. Gezählt und nicht gemessen:
Nach dem Ruhezustand des PCs ist jede Uhr weit voraus."""
REFUSED = 2
NOT_FOUND = 127


class QueueingUp:
    def __init__(
        self,
        store: LineStore,
        programs: Programs,
        now: Callable[[], datetime],
        *,
        wait: Wait,
        new_id: Callable[[], str],
        tell: Callable[[Sentence], None],
        session: str = "",
    ) -> None:
        """`session`: aus welcher Sitzung der Befehl kommt. `tell`: für den, der davorsitzt."""
        self._store = store
        self._programs = programs
        self._now = now
        self._wait = wait
        self._new_id = new_id
        self._tell = tell
        self._session = session

    def run(self, program: str, count: int, command: Sequence[str]) -> int:
        """Endet wie der Befehl. Bricht ihn jemand ab, ist der Platz trotzdem wieder frei."""
        now = self._now()
        asked = Request(
            self._new_id(), called(program), count, now, session=self._session, alive=now
        )
        try:
            held = self._in_line(asked)
            if held and held.stand is Stand.TOO_MANY:
                self._tell(too_many(held))
                return REFUSED
            if held is None:
                self._give_back(asked)
                self._tell(sentence("slots.without", program=asked.program))
            return self.start(command, held)
        finally:
            self._give_back(asked)

    def start(self, command: Sequence[str], held: Request | None = None) -> int:
        """Ohne noch einmal zu fragen. `held`: der Platz, auf dem es läuft."""
        try:
            started = self._programs.start(command)
        except OSError:
            self._tell(sentence("slots.not_found", command=command[0]))
            return NOT_FOUND
        while (code := started.wait(BEAT)) is None:
            if held:
                with suppress(LineError):  # Was läuft, wird auch so gezählt.
                    held = self._seen(held, beats=True)
        return code

    def _give_back(self, request: Request) -> None:
        with suppress(LineError), self._store.changing() as sheet:
            sheet.drop([request.id])

    def _in_line(self, asked: Request) -> Request | None:
        """Was das Büro antwortet, wenn sie dran ist; `None`, wenn es zu ist."""
        try:
            with self._store.changing() as sheet:
                sheet.put(asked)
            request = asked
            for _ in range(round(PATIENCE / STEP)):
                self._wait(STEP)
                request = self._seen(asked, beats=False)
                if request.stand is not Stand.ASKED:
                    return self._waited(request)
        except LineError:
            return None
        return None

    def _waited(self, request: Request) -> Request | None:
        rank, looks, silent = 0, 0, 0
        looked: datetime | None = None
        while request.stand in (Stand.ASKED, Stand.WAITING):
            if request.rank != rank:
                rank = request.rank
                self._tell(sentence("slots.in_line", program=request.program, rank=rank))
            self._wait(LOOK)
            looks += 1
            request = self._seen(request, beats=looks % BEAT == 0)
            with self._store.changing() as sheet:
                last = sheet.looked()
            silent = silent + 1 if last == looked else 0
            looked = last
            if silent >= CLOSED:
                return None
        return request

    def _seen(self, request: Request, *, beats: bool) -> Request:
        """Der Stand von jetzt. Nach dem Ruhezustand hielt ihn das Büro vielleicht für beendet: Dann
        stellt er sich mit seiner alten Zeit wieder an."""
        with self._store.changing() as sheet:
            found = sheet.find(request.id)
            if found is None or beats:
                found = replace(found or request, alive=self._now())
                sheet.put(found)
        return found
