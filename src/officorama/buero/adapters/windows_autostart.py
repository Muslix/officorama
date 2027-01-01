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

    def on(self) -> bool:
        return (self._folder() / LINK).exists()

    def turn(self, on: bool) -> None:
        folder = self._folder()
        if not on:
            (folder / LINK).unlink(missing_ok=True)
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
