"""Das Gespräch mit einer Person seitenweise, auch über `/clear` hinweg.

Gemerkt wird nichts: Wo es weitergeht, steht in der Stelle, die jede Seite mitbringt.
"""

import re
from collections.abc import Sequence
from dataclasses import replace

from officorama.sitzungen.domain.talk import (
    Part,
    PartKind,
    ReadLetters,
    TalkPage,
    joined,
    parts_of,
    said_something,
)
from officorama.sitzungen.ports.talk import Stretch, TalkFiles

ENOUGH = 30
"""So viele Texte stehen auf einer Seite, wenn es so viele gibt."""
MOST = 8 * 1024 * 1024
"""So viele Bytes lesen wir höchstens für eine Seite, auch wenn dann weniger darauf steht."""
_PLACE = re.compile(r"(.+):([0-9]{1,15})")


class Talking:
    """Aus jedem Thread. `sessions` sind die Sitzungen einer Person, die jetzige zuletzt."""

    def __init__(self, files: TalkFiles, letters: ReadLetters) -> None:
        self._files = files
        self._letters = letters

    def latest(self, sessions: Sequence[str]) -> TalkPage:
        end = self._files.size(sessions[-1])
        return self._back(sessions, end or 0)

    def before(self, sessions: Sequence[str], place: str) -> TalkPage:
        known = _found(sessions, place)
        if known is None:
            return TalkPage((), None, place)
        session, end = known
        return self._back(sessions[: sessions.index(session) + 1], end)

    def after(self, sessions: Sequence[str], place: str) -> TalkPage:
        known = _found(sessions, place)
        stretch = self._files.after(*known) if known else None
        if known is None or stretch is None:
            return self._again(sessions)
        session, begin = known
        if stretch.end == begin and session != sessions[-1]:
            return self._again(sessions)
        return TalkPage(tuple(self._parts(session, stretch)), None, _place(session, stretch.end))

    def _again(self, sessions: Sequence[str]) -> TalkPage:
        return replace(self.latest(sessions), afresh=True)

    def _back(self, sessions: Sequence[str], end: int) -> TalkPage:
        """Vom Ende der letzten dieser Sitzungen nach oben."""
        *earlier, session = sessions
        found: list[Part] = []
        newer, left = "", MOST
        while left and sum(map(said_something, found)) < ENOUGH:
            stretch = self._files.before(session, end, left)
            if stretch is None:
                newer = newer or _place(session, end)
                if left == MOST:  # Diese Zeile passt nie hinein. Wir übergehen sie.
                    end -= MOST
                break  # Sonst kommt sie mit der nächsten Seite, die wieder alles lesen darf.
            left -= stretch.read
            newer = newer or _place(session, stretch.end)
            found, end = joined(self._parts(session, stretch), found), stretch.begin
            if end == 0:
                size = None
                begun = session
                while earlier and size is None:
                    session = earlier.pop()
                    size = self._files.size(session)
                if size is None:
                    return TalkPage(tuple(found), None, newer)
                found, end = [Part(f"{begun}:neu", PartKind.AFRESH, None), *found], size
        return TalkPage(tuple(found), _place(session, end), newer)

    def _parts(self, session: str, stretch: Stretch) -> list[Part]:
        lines = ((_place(session, begin), entries) for begin, entries in stretch.lines)
        return parts_of(lines, self._letters)


def _place(session: str, offset: int) -> str:
    return f"{session}:{offset}"


def _found(sessions: Sequence[str], place: str) -> tuple[str, int] | None:
    """Nur Sitzungen dieser Person: Aus einer Anfrage wird nie ein Pfad."""
    match = _PLACE.fullmatch(place)
    return (match[1], int(match[2])) if match and match[1] in sessions else None
