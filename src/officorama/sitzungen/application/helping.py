"""Verfolgt, was die Helfer der Sitzungen tun, für die Quelle „Helfer“ (ADR 0044)."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import datetime

from officorama.sitzungen.domain.helper import About, HelperLog, Subagent
from officorama.sitzungen.ports.helpers import HelperFiles


@dataclass(frozen=True, slots=True)
class Employer:
    """Eine Sitzung, die Helfer haben kann."""

    session: str
    folder: str
    since: datetime | None
    """Seit wann ihr Prozess läuft; `None`, wenn sie beendet ist."""


@dataclass(frozen=True, slots=True)
class Helping:
    subagents: tuple[tuple[str, Subagent], ...] = ()
    """Je Helfer die Kennung seiner Sitzung und was er tut."""
    unreadable: bool = False


@dataclass(slots=True)
class _Known:
    helper: str
    session: str
    about: About
    log: HelperLog = field(default_factory=HelperLog)


class HelperFollower:
    """Ruft immer derselbe Thread."""

    def __init__(self, files: HelperFiles, now: Callable[[], datetime]) -> None:
        self._files = files
        self._now = now
        self._known: dict[str, _Known] = {}

    def look(self, employers: Sequence[Employer]) -> Helping:
        now = self._now()
        round_ = self._files.read({each.session: each.folder for each in employers}, now)
        self._known = {file: each for file, each in self._known.items() if file in round_.files}
        for page in round_.pages:
            if page.afresh:
                self._known[page.file] = _Known(page.helper, page.session, page.about)
            known = self._known[page.file]
            known.about = page.about
            for entry in page.entries:
                known.log.add(entry)
        since = {each.session: each.since for each in employers}
        return Helping(
            tuple(
                (each.session, found)
                for each in self._known.values()
                if (found := each.log.subagent(each.helper, each.about, now, since[each.session]))
            ),
            round_.unreadable,
        )
