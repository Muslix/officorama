"""Mit welchen Angaben `claude` startet, und was Windows Terminal dafür bekommt (Spec 8)."""

import re
from collections.abc import Sequence
from pathlib import Path, PurePath, PureWindowsPath

from officorama.steuerung.domain.models import ModelChoice

_NOT_IN_A_NAME = re.compile(r"[^\w .,+#'-]+")
"""Klammern trennen im Namen Rolle und Projekt, alles andere könnte jemand als Befehl lesen."""


class StillRunningError(Exception):
    """Diese Sitzung läuft noch oder startet gerade."""


class WindowOpenError(Exception):
    """Das Fenster, in dem das Büro diese Sitzung fortgesetzt hat, ist noch offen. Vielleicht fragt
    Claude dort noch etwas, oder es läuft nach `/clear` schon ein anderes Gespräch."""


class UnclearSessionsError(Exception):
    """Die Sitzungsliste ist nicht ganz zu verstehen: Vielleicht läuft diese Sitzung schon."""


class NoClaudeError(Exception):
    """`claude` ist nicht zu finden."""


class NoTerminalError(Exception):
    """Windows Terminal ist nicht zu finden."""


class NetworkFolderError(Exception):
    """In diesem Ordner auf einem Netzpfad startete Claude Code an der falschen Stelle."""


class NoWindowError(Exception):
    """Zu dieser Sitzung ist kein Fenster zu finden."""


BATCH = (".cmd", ".bat")
"""So endet `claude`, wenn `npm` es installiert hat. Das liest immer `cmd.exe`."""


def usual_places(home: Path, roaming: str | None, local: str | None) -> tuple[Path, ...]:
    """Wo `claude` liegt, wenn es nicht in `PATH` steht: vom Installationsprogramm, von `npm` und
    von `winget`. Frisch installiert kennt ein laufendes Programm den neuen Pfad noch nicht.

    `roaming` und `local` sind `%APPDATA%` und `%LOCALAPPDATA%`."""
    return (
        home / ".local" / "bin" / "claude.exe",
        *((Path(roaming, "npm", "claude.cmd"),) if roaming else ()),
        *((Path(local, "Microsoft", "WinGet", "Links", "claude.exe"),) if local else ()),
    )


def lands_elsewhere(program: str, folder: str) -> bool:
    r"""`cmd.exe` kann in `\\server\freigabe` nicht arbeiten und nimmt still `C:\Windows`. Ein
    verbundenes Laufwerk wie `Z:` geht."""
    return program.lower().endswith(BATCH) and PureWindowsPath(folder).drive.startswith("\\\\")


def session_name(role: str, project: str) -> str:
    """So haben zwei Büros nicht zwei gleichnamige Leitungen."""
    place = " ".join(_NOT_IN_A_NAME.sub(" ", project).split())
    return f"{role} ({place})" if place else role


def claude_arguments(
    settings: Path,
    introduction: str,
    model: ModelChoice,
    name: str | None = None,
    resume: str | None = None,
    session: str | None = None,
    board: Path | None = None,
    task: str | None = None,
) -> list[str]:
    """`resume` ist die Kennung: Ein Name kann auf mehrere Sitzungen passen. `task` ist die erste
    Eingabe, eine Zeile mit festem Text.

    `session` ist die Kennung für ein neues Gespräch, `board` die Datei mit dem Zugang zum Board.

    Modell und Aufwand stehen immer da. Sonst gälte beim Fortsetzen das Modell von damals und beim
    Aufwand, was der Nutzer zuletzt in irgendeinem Terminal wählte.
    """
    return [
        *(["--resume", resume] if resume else []),
        *(["--session-id", session] if session else []),
        *(["--name", name] if name else []),
        *("--model", model.model),
        *("--effort", model.effort),
        *("--permission-mode", "auto"),
        *("--settings", str(settings)),
        *(["--mcp-config", str(board)] if board else []),
        *("--append-system-prompt", introduction),
        *([task] if task else []),
    ]


def board_command(session: str, board: PurePath) -> str:
    """Zum Einfügen im Terminal: Eine Sitzung, die der Nutzer selbst gestartet hat, macht damit
    weiter und hat das Board dabei. Gilt in PowerShell und in `cmd.exe`."""
    return f'claude --resume {session} --mcp-config "{board}"'


def terminal_arguments(folder: str, title: str | None, command: Sequence[str]) -> list[str]:
    """Ein Fenster je Sitzung: So bringt „Fenster nach vorn“ genau diese.

    Der Titel bleibt, was immer Claude Code dort anzeigen will. Ihn nennt die Oberfläche, wenn der
    Nutzer mehrere Reiter in ein Fenster zieht. Ohne `title` bestimmt ihn Claude Code.
    """
    arguments = [
        *("--window", "new", "new-tab"),
        *(["--title", title, "--suppressApplicationTitle"] if title else []),
        *("--startingDirectory", folder, *command),
    ]
    # Auch mitten in einem Pfad beginnt für Windows Terminal nach `;` der nächste Befehl.
    return [argument.replace(";", "\\;") for argument in arguments]
