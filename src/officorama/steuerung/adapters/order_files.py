"""Der Auftrag liegt im Briefkasten der neuen Sitzung, die Schlösser liegen daneben.

Zu jedem Start im Hintergrund gibt es dort auch eine Datei `<Briefkasten>.fenster` mit einer Zeile
JSON je Meldung: Die erste schreibt das Büro, die anderen das Startskript, das sie dabei
verschlossen hält. So findet auch ein neues Büro jedes Fenster wieder, und ein altes Schloss gibt es
nie.
"""

import contextlib
import json
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from pydantic import AwareDatetime, BaseModel, Field, ValidationError

from officorama.shared.language import Say, sentence
from officorama.steuerung.adapters import start
from officorama.steuerung.adapters.hook_file import python
from officorama.steuerung.domain.background import Launched
from officorama.steuerung.ports.terminals import Background, Orders

ORDER = "start.json"
WINDOW = ".fenster"


class _Report(BaseModel):
    """Alle Zeilen zusammen."""

    session: str = Field(alias="sitzung", default="")
    begun: AwareDatetime | None = Field(alias="begonnen", default=None)
    window: int | None = Field(alias="fenster", default=None)
    end: int | None = Field(alias="ende", default=None)
    clears: int = Field(alias="leert", default=0)
    leaves: int = Field(alias="beendet", default=0)


class OrderFiles(Orders):
    def __init__(self, mailboxes: Path, locks: Path, say: Say) -> None:
        """`say`: für das, was das Startskript dem Nutzer im Fenster sagt."""
        self._mailboxes = mailboxes
        self._locks = locks
        self._say = say

    def write(
        self,
        mailbox: str,
        program: str,
        arguments: Sequence[str],
        folder: str,
        resume: str | None,
        background: Background | None = None,
        fresh: str | None = None,
    ) -> list[str]:
        lock = self._lock(resume) if resume else self._opened(fresh) if fresh else None
        if lock or background:
            self._locks.mkdir(parents=True, exist_ok=True)
        order = {
            "programm": program,
            "argumente": list(arguments),
            "ordner": folder,
            "schloss": str(lock) if lock else None,
            "hintergrund": self._announce(mailbox, background) if background else None,
            "texte": {
                "laeuft_schon": self._say(sentence("terminal.already_running")),
                "abschied": self._say(sentence("terminal.farewell")),
                "startet_nicht": self._say(
                    sentence("terminal.not_started", program=program, folder=folder)
                ),
            },
        }
        path = self._mailboxes / mailbox / ORDER
        path.write_text(json.dumps(order, ensure_ascii=False, indent=2), encoding="utf-8")
        return [python(), "-I", "-S", start.__file__, str(path)]

    def is_open(self, session: str) -> bool:
        return _is_held(self._opened(session))

    def is_running(self, session: str) -> bool:
        return _is_held(self._lock(session))

    def launched(self) -> tuple[Launched, ...]:
        # Ein Name genügt: Bis wir hineinsehen, kann die Datei schon weg sein.
        found = (_launched(path) for path in sorted(self._locks.glob(f"*{WINDOW}")))
        return tuple(filter(None, found))

    def forget(self, mailbox: str) -> None:
        # Hat sie gerade jemand offen, löschen wir sie beim nächsten Mal.
        with contextlib.suppress(OSError):
            self._window(mailbox).unlink(missing_ok=True)

    def _announce(self, mailbox: str, background: Background) -> dict[str, object]:
        path = self._window(mailbox)
        first = {"sitzung": background.session, "begonnen": background.begun.isoformat()}
        path.write_text(f"{json.dumps(first)}\n", encoding="utf-8")
        return {
            "datei": str(path),
            "titel": background.title,
            "abschied": background.farewell,
        }

    def _window(self, mailbox: str) -> Path:
        return self._locks / f"{mailbox}{WINDOW}"

    def _lock(self, session: str) -> Path:
        return self._locks / f"{session}.schloss"

    def _opened(self, session: str) -> Path:
        """Ein eigenes: Nach `/clear` darf der Nutzer das erste Gespräch einer neuen Sitzung
        fortsetzen, auch wenn ihr Fenster noch offen ist."""
        return self._locks / f"{session}.offen"


def _is_held(lock: Path) -> bool:
    try:
        with lock.open("rb+") as file:
            return not start.only_one(file.fileno())
    except FileNotFoundError:
        return False


def _launched(path: Path) -> Launched | None:
    try:
        with path.open("rb+") as file:
            report = _report(file.read())
            # Nur, wenn das Startskript sich schon gemeldet hat: Vorher nähmen wir ihm das Schloss.
            held = report.window is not None and not start.locked_far_out(file.fileno())
        # Die erste Zeile fehlt nur, wenn jemand die Datei löschte, während es begann.
        begun = report.begun or datetime.fromtimestamp(path.stat().st_mtime).astimezone()
    except OSError:
        return None
    return Launched(
        id=path.name.removesuffix(WINDOW),
        session=report.session,
        begun=begun,
        window=report.window,
        held=held,
        failed=bool(report.end),
        clears=bool(report.clears),
        leaves=bool(report.leaves),
    )


def _report(content: bytes) -> _Report:
    """Eine halbe Zeile am Ende schreibt gerade jemand. Sie zählt beim nächsten Mal."""
    facts: dict[str, object] = {}
    for line in content.split(b"\n")[:-1]:
        with contextlib.suppress(ValueError, TypeError):
            facts |= json.loads(line)
    try:
        return _Report.model_validate(facts)
    except ValidationError:
        return _Report()
