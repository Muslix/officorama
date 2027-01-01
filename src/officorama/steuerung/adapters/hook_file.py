"""Die Datei für `claude --settings`: welcher Hook wann läuft (docs/adr/0003-briefkasten.md), dass
die Sitzung am Board arbeiten darf, ohne im Terminal zu fragen, und was sie nicht laden soll."""

import sys
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import cast

from officorama.board.domain.access import ITS_TOOLS
from officorama.steuerung.adapters.hook import ASK, ASKING, INTRODUCE, REPORT, WATCH

SCRIPT = Path(__file__).with_name("hook.py")
TWELVE_HOURS = 43_200
"""In Sekunden: So lange darf ein „Hold“ dauern und ein Hook auf Nachricht oder Antwort warten."""

RUN = (
    "import os, sys; del sys.argv[0]; p = sys.argv[0]; "
    "os.path.isfile(p) and exec(open(p, 'rb').read())"
)
"""Fehlt das Skript, weil jemand das Programm verschoben hat, geschieht nichts. Bekäme Python
dessen Pfad direkt, endete es mit 2, und das hieße „nicht weiter“."""

ENTRY_MAY_TAKE = 30
"""Sekunden. So lange wartet eine Sitzung höchstens auf ihren Einstieg, dann beginnt sie ohne."""

type Json = dict[str, object]


def python() -> str:
    """Nicht der Starter aus `.venv`: Der startet unter Windows erst noch das richtige Python.

    Und nie `pythonw.exe`, mit dem das Büro nach dem Doppelklick läuft (ADR 0014).
    """
    executable = str(getattr(sys, "_base_executable", None) or sys.executable)
    if executable.lower().endswith("pythonw.exe"):
        return executable[: -len("w.exe")] + ".exe"
    return executable


def settings_for(mailbox: Path, slim: Mapping[str, object], entry: Sequence[str] = ()) -> Json:
    """`slim` kommt aus `slim_settings`. Was das Büro selbst braucht, steht danach und gilt."""
    own = hooks(mailbox, entry)
    allowed = cast("Json", own["permissions"])
    denied = cast("Json", slim.get("permissions", {}))
    return {**slim, **own, "permissions": {**denied, **allowed}}


def hooks(mailbox: Path, entry: Sequence[str] = ()) -> Json:
    """`entry`: der Befehl, der den Einstieg am Board ausgibt; leer, wenn es keinen gibt."""

    def run(task: str, **more: object) -> Json:
        # Ohne `site` startet es schneller. `-I`: Kein Modul aus dem Projekt drängt sich vor.
        arguments = ["-I", "-S", "-c", RUN, str(SCRIPT), task, str(mailbox)]
        return {"type": "command", "command": python(), "args": arguments, **more}

    def on(*handlers: Json, only: str | None = None) -> list[Json]:
        group: Json = {"hooks": list(handlers)}
        return [group | {"matcher": only} if only else group]

    says = run(REPORT)
    watches = run(WATCH, asyncRewake=True, timeout=TWELVE_HOURS)
    return {
        "permissions": {"allow": [ITS_TOOLS]},
        "hooks": {
            "PreToolUse": on(run(REPORT, timeout=TWELVE_HOURS, onFailure="block")),
            "PostToolUse": on(says),
            "PostToolUseFailure": on(says),
            "UserPromptSubmit": on(says, watches),
            "Stop": on(says, watches),
            "SessionStart": [
                *on(watches, only="startup|resume|clear"),
                # `--append-system-prompt` liest Claude Code nur beim ersten Start eines Gesprächs,
                # und was hier herauskommt, geht beim Zusammenfassen verloren.
                *on(run(INTRODUCE), only="resume|clear|compact"),
                *(on(_shows(entry), only="startup|resume|clear|compact") if entry else ()),
            ],
            "Interrupt": on(says),
            "StopFailure": on(says),
            # Geht hier etwas schief, bleibt die Frage im Terminal, wie ohne Büro.
            "PermissionRequest": on(
                run(ASK, timeout=TWELVE_HOURS, onFailure="continue"), only=ASKING
            ),
            "Notification": on(says, only="permission_prompt|elicitation_dialog"),
        },
    }


def _shows(entry: Sequence[str]) -> Json:
    program, *arguments = entry
    return {
        "type": "command",
        "command": program,
        "args": arguments,
        "timeout": ENTRY_MAY_TAKE,
    }
