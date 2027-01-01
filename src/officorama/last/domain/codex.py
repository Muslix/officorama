"""Welche Codex gerade laufen, und für welche Sitzung."""

from collections.abc import Mapping
from dataclasses import dataclass

from officorama.last.domain.processes import Owner, Process, ancestors, owner_of
from officorama.last.domain.programs import CODEX, program


@dataclass(frozen=True, slots=True)
class CodexRun:
    pid: int
    started: int
    """FILETIME, wie bei `Process`."""
    owner: Owner | None


def codex_runs(
    processes: Mapping[int, Process], roots: Mapping[int, Owner], known: Mapping[str, Owner]
) -> tuple[CodexRun, ...]:
    """Nur die obersten: Was Codex selbst startet, heißt oft auch so und ist kein weiteres."""
    return tuple(
        CodexRun(process.pid, process.started, owner_of(process, processes, roots, known))
        for process in processes.values()
        if program(process.name) == CODEX
        and not any(program(each.name) == CODEX for each in ancestors(process, processes))
    )
