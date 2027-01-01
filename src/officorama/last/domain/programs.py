"""Aus dem Namen eines Prozesses wird ein Programm, wie der Nutzer es nennt."""

import re

HELPERS = "Hilfsprogramme"
NAMELESS = "Ohne Namen"  # kein Text: So nennt es die Messung.
GODOT = "Godot"
BLENDER = "Blender"
CLAUDE = "Claude"
CODEX = "Codex"

_KNOWN = (
    # Die `_console.exe` startet nur das eigentliche Godot und zählt nicht als eines.
    (re.compile(r"godot.*_console"), HELPERS),
    (re.compile(r"godot.*"), GODOT),
    (re.compile(r"blender"), BLENDER),
    (re.compile(r"pythonw?[\d.]*"), "Python"),
    (re.compile(r"node"), "Node"),
    (re.compile(r"claude"), CLAUDE),
    # Auch `codex-command-runner.exe` und die Datei von GitHub, die nach ihrem Zielsystem heißt.
    (re.compile(r"codex(-.+)?"), CODEX),
    (re.compile(r"git(-.+)?"), "Git"),
    # Fenster, Shells und die kleinen Werkzeuge, mit denen Skripte warten und filtern.
    (re.compile(r"conhost|openconsole|bash|sh|cmd|powershell|pwsh|blender-launcher|py"), HELPERS),
    (re.compile(r"cat|cygpath|env|grep|head|sed|sleep|sort|tail|tasklist|tee|timeout"), HELPERS),
)
_PLACE = re.compile(
    r"godot_v.*_(win64|win32|windows_arm64)\.exe|godot\.windows\..*(?<!\.console)\.exe",
    re.IGNORECASE,
)
"""Wie es von godotengine.org und von Steam heißt. Ein bloßes `godot.exe` ist oft nur ein Starter
von `scoop` oder `winget`, hinter dem das eigentliche läuft, und zählte dann zweimal."""


def program(process: str) -> str:
    """Name für die Anzeige; Unbekanntes heißt wie seine Datei ohne `.exe`."""
    name = process[:-4] if process.casefold().endswith(".exe") else process
    for pattern, label in _KNOWN:
        if pattern.fullmatch(name.casefold()):
            return label
    return name or NAMELESS


def is_wsl(process: str) -> bool:
    """Alles, was in WSL läuft, zeigt Windows nur als diesen einen Prozess, egal was es ist."""
    return process.casefold().removesuffix(".exe") == "vmmemwsl"


def takes_godot_place(process: str) -> bool:
    return _PLACE.fullmatch(process) is not None
