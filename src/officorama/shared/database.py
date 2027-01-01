"""Eine eigene SQLite-Datei des Büros. Jeder Zugriff öffnet sie neu und gilt ganz oder gar nicht, so
darf er aus jedem Thread kommen."""

import contextlib
import logging
import os
import sqlite3
from collections.abc import Callable, Generator
from pathlib import Path

from officorama.shared.language import Sentence, sentence

logger = logging.getLogger(__name__)

_PATIENCE = 10.0


class Database:
    def __init__(
        self,
        path: Path,
        prepare: Callable[[sqlite3.Connection], None],
        failure: Callable[[Sentence], Exception],
    ) -> None:
        """`prepare` legt an, was fehlt. `failure` macht aus einem Satzteil den Fehler,
        den der Aufrufer erwartet."""
        self._path = path
        self._prepare = prepare
        self._failure = failure

    @contextlib.contextmanager
    def writing(self) -> Generator[sqlite3.Connection]:
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with self._open(self._path) as file:
                yield file
        except sqlite3.DatabaseError as error:
            if error.sqlite_errorcode in (sqlite3.SQLITE_NOTADB, sqlite3.SQLITE_CORRUPT):
                self._set_aside()
            raise self._failure(
                sentence("file.unwritable_why", file=self._path.name, error=str(error))
            ) from error
        except OSError as error:
            raise self._failure(sentence("file.unwritable", file=self._path.name)) from error

    @contextlib.contextmanager
    def reading(self) -> Generator[sqlite3.Connection]:
        """Ohne Datei ist alles leer. Lesen legt keine an."""
        try:
            with self._open(self._path if self._path.is_file() else ":memory:") as file:
                yield file
        except (sqlite3.Error, OSError) as error:
            raise self._failure(
                sentence("file.unreadable", file=self._path.name, error=str(error))
            ) from error

    def _set_aside(self) -> None:
        """Beschädigt, aber vielleicht steht noch etwas Lesbares darin. Danach geht es neu los."""
        aside = self._path.with_suffix(".defekt.db")
        try:
            os.replace(self._path, aside)
        except (
            OSError
        ):  # Unter Windows, solange sie noch jemand offen hat. Der Nächste holt es nach.
            logger.warning("%s ist beschädigt, wird aber gerade benutzt", self._path.name)
            return
        logger.warning("%s war beschädigt und liegt jetzt in %s", self._path.name, aside)

    @contextlib.contextmanager
    def _open(self, path: Path | str) -> Generator[sqlite3.Connection]:
        with contextlib.closing(sqlite3.connect(path, timeout=_PATIENCE)) as file, file:
            self._prepare(file)
            yield file
