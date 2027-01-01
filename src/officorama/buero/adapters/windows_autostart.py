"""Ob Windows das Büro beim Anmelden öffnet: eine Verknüpfung im Ordner „Autostart“.

Dieselbe legt `scripts/verknuepfung.ps1 -Autostart` an. Der Nutzer darf sie auch selbst löschen;
darum merkt sich das Büro nichts, sondern sieht nach.
"""

import os
import subprocess
from collections.abc import Callable
from pathlib import Path

from officorama.buero.ports.settings import Autostart

REPOSITORY = Path(__file__).parents[4]
PATIENCE = 30.0
LINK = "Officorama.lnk"
OLD_LINK = "Teambüro.lnk"  # kein Text: So hieß die Datei früher.
"""Sie gilt weiter, bis der Nutzer sie ausschaltet oder eine neue entsteht (ADR 0085), auch mit
eigenen Angaben wie `--port 8790`. Startet sie etwas anderes, zählt sie nicht und bleibt liegen."""
OLD_START = "Teambüro starten.bat"  # kein Text: So heißt die Startdatei, auf die sie zeigt.
_LOOK = (
    "[Console]::OutputEncoding = [Text.Encoding]::UTF8;"
    "$link = (New-Object -ComObject WScript.Shell).CreateShortcut($env:OFFICORAMA_LINK);"
    "$link.TargetPath; $link.WorkingDirectory"
)


def startup_folder() -> Path:
    return Path(os.environ["APPDATA"], "Microsoft", "Windows", "Start Menu", "Programs", "Startup")


class WindowsAutostart(Autostart):
    def __init__(
        self, folder: Callable[[], Path] = startup_folder, home: Path = REPOSITORY
    ) -> None:
        """`home`: Dorthin zeigt die Verknüpfung. Auch nach einem Update ist es der Ordner, den der
        Nutzer eingerichtet hat, denn der bleibt (ADR 0058)."""
        self._folder = folder
        self._home = home
        self._seen: tuple[bytes, bool] | None = None
        """Die alte Verknüpfung, wie sie zuletzt war, und ob sie von hier ist."""

    def on(self) -> bool:
        folder = self._folder()
        return (folder / LINK).exists() or self._is_ours(folder / OLD_LINK)

    def turn(self, on: bool) -> None:
        folder = self._folder()
        if not on:
            (folder / LINK).unlink(missing_ok=True)
            self._drop_old(folder)
            return
        script = self._home / "scripts" / "verknuepfung.ps1"
        command = ("powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script))
        try:
            # Ohne `-Autostart` legt es genau eine Verknüpfung an, dort, wo „Desktop“ hinzeigt.
            subprocess.run(  # noqa: S603 (feste Befehle, keine Shell)
                [*command, "-Desktop", str(folder)],
                check=True,
                capture_output=True,
                timeout=PATIENCE,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        except subprocess.SubprocessError as error:
            raise OSError(str(error)) from None
        # Ein Ordner von vor der Umbenennung legt noch die alte an. Beide zusammen gibt es nie.
        if (folder / LINK).exists():
            self._drop_old(folder)

    def _drop_old(self, folder: Path) -> None:
        if self._is_ours(folder / OLD_LINK):
            (folder / OLD_LINK).unlink(missing_ok=True)

    def _is_ours(self, link: Path) -> bool:
        """Ob sie dieses Büro startet, gleich mit welchen Angaben. PowerShell braucht dafür eine
        halbe Sekunde, darum fragt es nur einmal, solange sie bleibt, wie sie ist. Scheitert die
        Frage, gilt sie nur dieses Mal als fremd."""
        try:
            now = link.read_bytes()
        except OSError:
            return False
        if self._seen is None or self._seen[0] != now:
            ours = self._starts_here(link)
            if ours is None:
                return False
            self._seen = now, ours
        return self._seen[1]

    def _starts_here(self, link: Path) -> bool | None:
        """`None`: Es kam keine Antwort."""
        command = ("powershell", "-NoProfile", "-Command", _LOOK)
        try:
            seen = subprocess.run(  # noqa: S603 (feste Befehle, der Pfad steht in der Umgebung)
                command,
                check=True,
                capture_output=True,
                timeout=PATIENCE,
                creationflags=subprocess.CREATE_NO_WINDOW,
                env={**os.environ, "OFFICORAMA_LINK": str(link)},
            )
        except OSError, subprocess.SubprocessError:
            return None
        found = seen.stdout.decode("utf-8-sig", "replace").split("\r\n")
        if len(found) < 2:
            return None
        return [*map(_plain, found[:2])] == [
            _plain(str(self._home / OLD_START)),
            _plain(str(self._home)),
        ]


def _plain(path: str) -> str:
    """Windows unterscheidet Groß und Klein nicht und kennt lange Namen auch kurz."""
    return os.path.normcase(os.path.realpath(path)) if path else ""
