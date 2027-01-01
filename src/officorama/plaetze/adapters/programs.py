"""Startet, was hinter `officorama platz` steht, mit derselben Konsole wie der Befehl selbst."""

import contextlib
import os
import shutil
import subprocess
from collections.abc import Mapping, Sequence

from officorama.plaetze.ports.program import Programs, Started


class _Running(Started):
    def __init__(self, process: subprocess.Popen[bytes]) -> None:
        self._process = process

    def wait(self, seconds: float) -> int | None:
        try:
            return self._process.wait(seconds)
        except subprocess.TimeoutExpired:
            return None
        except KeyboardInterrupt:
            # Strg+C geht auch an das Programm. Beendet wird es hier nie, nur abgewartet.
            with contextlib.suppress(KeyboardInterrupt):
                self._process.wait()
            raise


class LocalPrograms(Programs):
    def __init__(self, more: Mapping[str, str]) -> None:
        """`more`: was es außer der geerbten Umgebung noch wissen soll."""
        self._more = more

    def start(self, command: Sequence[str]) -> Started:
        # Auch `blender.cmd` und was im PATH liegt: Ohne `which` fände Windows nur `.exe`.
        found = shutil.which(command[0]) or command[0]
        return _Running(
            subprocess.Popen(  # noqa: S603 (genau das soll er starten)
                [found, *command[1:]], env={**os.environ, **self._more}
            )
        )
