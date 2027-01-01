"""Vergibt die Plätze. Das tut nur das Büro, und nur an einer Stelle: So kann ein Platz nie an zwei
gehen, auch wenn sie im selben Augenblick fragen."""

from dataclasses import replace
from datetime import datetime, timedelta

from officorama.plaetze.domain.line import Line, Request, Scene, Stand, lines, settle
from officorama.plaetze.ports.line_store import LineStore

LOOKS = timedelta(seconds=5)
"""So oft sagt das Büro, dass es noch da ist, solange jemand wartet."""
ANSWERED = timedelta(seconds=10)
"""So lange wartet ein Werkzeug höchstens selbst auf die Antwort. Danach ist es abgebrochen."""
_ANSWERS = (Stand.GRANTED, Stand.UNLIMITED, Stand.TOO_MANY)


class Granting:
    """`tend` ruft immer derselbe Thread."""

    def __init__(self, store: LineStore) -> None:
        self._store = store
        self._empty: object = None
        """Woran zu sehen ist, dass seit dem letzten Mal niemand fragte."""
        self._lines: tuple[Line, ...] = ()

    def lines(self) -> tuple[Line, ...]:
        """Was zuletzt galt. Darf aus jedem Thread kommen."""
        return self._lines

    def tend(self, scene: Scene, now: datetime) -> tuple[Request, ...]:
        """Eine Runde. Liefert, wer dran ist und es noch nicht weiß. Wirft `LineError`."""
        mark = self._store.mark()
        if mark is None or mark == self._empty:
            self._lines = lines((), scene)
            return ()
        with self._store.changing() as sheet:
            before = sheet.requests()
            settled = settle(before, scene, now)
            sheet.drop({each.id for each in before} - {each.id for each in settled})
            for each in settled:
                if each not in before:
                    sheet.put(each)
            looked = sheet.looked()
            if settled and (looked is None or abs(now - looked) >= LOOKS):
                sheet.look(now)
        # Nur, wenn auch vorher nichts darin stand: Sonst hat es sie eben selbst geändert.
        self._empty = None if before else mark
        self._lines = lines(settled, scene)
        return tuple(each for each in settled if _is_due(each, now))

    def told(self, request: Request) -> None:
        """Sie weiß es jetzt. Wirft `LineError`."""
        with self._store.changing() as sheet:
            found = sheet.find(request.id)
            if found:
                sheet.put(replace(found, told=True))


def _is_due(request: Request, now: datetime) -> bool:
    if request.by_command or request.told or request.stand not in _ANSWERS:
        return False
    return request.leaves or now - request.asked > ANSWERED
