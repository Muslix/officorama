"""Sieht nach, ob Claude Code installiert und jemand angemeldet ist. Liest nur, und nur, ob es einen
Eintrag gibt: Der Wert dahinter wird nie weitergereicht.

`claude auth status` wüsste es genauer, erneuert dabei aber die Anmeldung und schreibt in
`~/.claude`; ältere Versionen meldeten den Nutzer dabei manchmal ab (ADR 0089).

Wo was steht: <https://code.claude.com/docs/en/authentication>, nachgelesen am 01.01.2027.
"""

import json
import os
import shutil
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import BinaryIO, cast

from officorama.steuerung.domain.launch import usual_places
from officorama.steuerung.domain.readiness import Readiness, SignIn

_LARGEST = 32 * 1024 * 1024
"""So groß ist keine dieser Dateien."""
_ACCOUNT = ("oauthAccount", "primaryApiKey")
"""Eines davon steht in `.claude.json`, solange jemand angemeldet ist."""
_KEYS = (
    *("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "CLAUDE_CODE_OAUTH_TOKEN"),
    *("CLAUDE_CODE_USE_BEDROCK", "CLAUDE_CODE_USE_VERTEX", "CLAUDE_CODE_USE_FOUNDRY"),
)
"""Mit einer davon braucht Claude Code keine Anmeldung."""


def find_claude(home: Path, environment: Mapping[str, str]) -> str | None:
    """Dasselbe, das der Nutzer im Terminal bekommt. Der Pfad des Installationsprogramms steht
    nicht immer in `PATH`."""
    if found := shutil.which("claude", path=environment.get("PATH", "")):
        return found
    places = usual_places(home, environment.get("APPDATA"), environment.get("LOCALAPPDATA"))
    return next((str(place) for place in places if place.is_file()), None)


class ClaudeSetup:
    def __init__(
        self,
        home: Path,
        open_file: Callable[[Path], BinaryIO],
        environment: Mapping[str, str] = os.environ,
    ) -> None:
        """`home` ist der Ordner des Nutzers. Steht `CLAUDE_CONFIG_DIR` in der Umgebung, liegt dort
        alles aus `~/.claude` und auch `.claude.json`."""
        moved = environment.get("CLAUDE_CONFIG_DIR")
        self._home = home
        self._settings = (Path(moved) if moved else home / ".claude") / "settings.json"
        self._register = (Path(moved) if moved else home) / ".claude.json"
        self._open = open_file
        self._environment = environment

    def look(self) -> Readiness:
        return Readiness(find_claude(self._home, self._environment) is not None, self._sign_in())

    def _sign_in(self) -> SignIn:
        if any(self._environment.get(key) for key in _KEYS):
            return SignIn.THERE
        try:
            register, settings = self._read(self._register), self._read(self._settings)
        except OSError, ValueError, RecursionError:
            return SignIn.UNCLEAR
        given = settings.get("env")
        own = cast("Mapping[str, object]", given if isinstance(given, dict) else {})
        there = (
            any(register.get(key) for key in _ACCOUNT)
            or settings.get("apiKeyHelper")
            or any(own.get(key) for key in _KEYS)
        )
        return SignIn.THERE if there else SignIn.MISSING

    def _read(self, path: Path) -> Mapping[str, object]:
        try:
            with self._open(path) as file:
                content: object = json.loads(file.read(_LARGEST).decode("utf-8-sig"))
        except FileNotFoundError, NotADirectoryError:
            return {}
        if not isinstance(content, dict):
            raise ValueError(path.name)
        return cast("Mapping[str, object]", content)
