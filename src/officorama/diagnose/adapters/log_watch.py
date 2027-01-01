"""Hört im Protokoll des Programms mit und trägt ins Heft ein, was schiefging."""

import logging
import re
import traceback
from itertools import pairwise
from types import TracebackType

from officorama.diagnose.application.notebook import Notebook
from officorama.diagnose.domain.trouble import Fault, innermost
from officorama.shared.language import Sentence, sentence

SAID = "said"
"""Unter diesem Namen reicht ein Aufrufer in `extra` mit, was dem Nutzer davon zu sagen ist."""
_PROGRAM = "officorama"
_ABOVE = {"src", "site-packages"}
"""In einem dieser Ordner liegt das Paket. Auch der Ordner des Repos kann `officorama` heißen."""


class LogWatch(logging.Handler):
    """Nimmt nie die Meldung selbst: Sie kann zitieren, was gerade gelesen wurde."""

    def __init__(self, notebook: Notebook) -> None:
        super().__init__(logging.WARNING)
        self._notebook = notebook

    def emit(self, record: logging.LogRecord) -> None:
        said = getattr(record, SAID, None)
        if not isinstance(said, Sentence):
            said = sentence("trouble.somewhere", part=record.name)
        fault = getattr(record, "fault", None)
        if not isinstance(fault, Fault):
            error = record.exc_info[1] if record.exc_info else None
            here = f"{_short(record.pathname)}:{record.lineno}"
            fault = fault_of(error) if error else Fault(places=(here,))
        self._notebook.note(said, fault)


def fault_of(error: BaseException) -> Fault:
    return Fault(type(error).__name__, innermost(_places(error.__traceback__)))


def _places(trace: TracebackType | None) -> list[str]:
    return [
        f"{_short(frame.f_code.co_filename)}:{line} in {frame.f_code.co_name}"
        for frame, line in traceback.walk_tb(trace)
    ]


def _short(file: str) -> str:
    """Ab dem Paket, sonst nur Ordner und Datei: Davor steht, wo es beim Nutzer liegt."""
    parts = re.split(r"[/\\]", file)
    pairs = enumerate(pairwise(parts), 1)
    inside = [index for index, (above, part) in pairs if part == _PROGRAM and above in _ABOVE]
    return "/".join(parts[inside[-1] :] if inside else parts[-2:])
