"""`lauf.json`: liegt da, solange das Büro läuft. Liegt sie beim Start noch da, ging etwas schief.

Fährt der Nutzer den PC herunter, beendet Windows das Büro ohne ein Wort. Das ist kein Absturz.
Darum steht dabei, seit wann er angemeldet war: Bei derselben Anmeldung gab es kein Herunterfahren.
Die Startzeit des PCs taugt dafür nicht, mit dem Schnellstart von Windows läuft sie weiter.
"""

import json
import logging
import os
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import psutil
from pydantic import AwareDatetime, BaseModel, ValidationError

from officorama.diagnose.domain.trouble import Crash, Fault
from officorama.diagnose.ports.runs import RunMemory

logger = logging.getLogger(__name__)

NAME = "lauf.json"
SAME_LOGON = 5.0
"""Sekunden. Windows rundet die Zeit der Anmeldung nicht immer gleich."""


def logged_on() -> float | None:
    """Seit wann der Nutzer angemeldet ist; `None`, wenn es niemand weiß."""
    return max((each.started for each in psutil.users()), default=None)


class _Fault(BaseModel):
    zeit: AwareDatetime
    art: str
    stellen: tuple[str, ...]


class _Run(BaseModel):
    begonnen: AwareDatetime
    anmeldung: float | None
    absturz: _Fault | None = None


class RunFile(RunMemory):
    def __init__(self, folder: Path, logon: Callable[[], float | None] = logged_on) -> None:
        self._path = folder / NAME
        self._logon = logon
        self._run: _Run | None = None

    def begin(self, now: datetime) -> Crash | None:
        before, logon = self._read(), self._logon()
        self._write(_Run(begonnen=now, anmeldung=logon))
        return _crash(before, logon) if before else None

    def crashed(self, now: datetime, fault: Fault) -> None:
        # Stürzt es ab, bevor es den Port hat, gibt es noch keinen Lauf.
        run = self._run or _Run(begonnen=now, anmeldung=None)
        noted = _Fault(zeit=now, art=fault.kind, stellen=fault.places)
        self._write(run.model_copy(update={"absturz": noted}))

    def end(self) -> None:
        self._run = None
        try:
            self._path.unlink(missing_ok=True)
        except OSError:
            logger.warning("%s ließ sich nicht löschen", NAME, exc_info=True)

    def _read(self) -> _Run | None:
        try:
            return _Run.model_validate_json(self._path.read_text(encoding="utf-8"))
        except OSError, ValidationError, UnicodeDecodeError:
            return None  # Es gibt keine, oder der PC ging mitten im Schreiben aus.

    def _write(self, run: _Run) -> None:
        """Geht es nicht, fehlt beim nächsten Mal nur der Hinweis. Daran scheitert kein Start."""
        self._run = run
        draft = self._path.with_suffix(".neu")
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            text = json.dumps(run.model_dump(mode="json"), ensure_ascii=False)
            draft.write_text(text, encoding="utf-8")
            os.replace(draft, self._path)
        except OSError:
            logger.warning("%s ließ sich nicht schreiben", NAME, exc_info=True)


def _crash(before: _Run, logon: float | None) -> Crash | None:
    if noted := before.absturz:
        return Crash(before.begonnen, noted.zeit, Fault(noted.art, noted.stellen))
    same = None not in (before.anmeldung, logon) and (
        abs((before.anmeldung or 0) - (logon or 0)) <= SAME_LOGON
    )
    return Crash(before.begonnen) if same else None
