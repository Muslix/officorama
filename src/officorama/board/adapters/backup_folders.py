"""Die Sicherungen als Dateien: `board-2026-12-28-120000-taeglich.db`, in dem Ordner, den der Nutzer
gewählt hat, sonst unter `%LOCALAPPDATA%\\Officorama\\sicherungen`."""

import contextlib
import os
import tempfile
import time
from collections.abc import Callable, Sequence
from datetime import datetime
from pathlib import Path

from officorama.board.adapters.board_file import NAME, PATIENCE, BoardCopy, BoardFile
from officorama.board.adapters.snapshots import FOLDER, file_of, own_folder, read, snapshot, write
from officorama.board.domain.backups import Backup, Health, newest_first
from officorama.board.domain.refusals import BoardError, DamagedError
from officorama.board.ports.store import Reader, Store
from officorama.board.ports.vault import Vault
from officorama.shared.language import sentence


class BackupFolders(Vault):
    def __init__(
        self,
        home: Path,
        chosen: Callable[[], str | None],
        there: Callable[[str], bool],
        now: Callable[[], datetime],
        patience: float = PATIENCE,
    ) -> None:
        self._board = home / NAME
        self._own = home / FOLDER
        self._chosen = chosen
        self._there = there
        """Ob es einen Ordner gibt. Bleibt nicht an einem fehlenden Netzlaufwerk hängen."""
        self._now = now
        self._patience = patience

    @property
    def folder(self) -> str:
        return self._chosen() or str(self._own)

    @property
    def elsewhere(self) -> bool:
        return self._chosen() is not None

    def same_drive(self) -> bool:
        folder = self._place(aside=False)
        # Den eigenen Ordner gibt es vielleicht noch nicht, er liegt aber neben `board.db`.
        if folder == self._own:
            return True
        with contextlib.suppress(OSError):
            return self._there(str(folder)) and (
                folder.stat().st_dev == self._board.parent.stat().st_dev
            )
        return False

    def health(self) -> Health:
        if not self.begun():
            return Health.MISSING
        try:
            snapshot(self._board, self._patience)
        except DamagedError:
            return Health.DAMAGED
        return Health.SOUND

    def begun(self) -> bool:
        return self._board.is_file()

    def kept(self) -> Sequence[Backup]:
        # Wer seine alten in den neuen Ordner kopiert hat, sieht jede nur einmal.
        found = {
            backup.name: backup
            for aside in ((True, False) if self.elsewhere else (False,))
            for backup in self._in(aside)
        }
        return newest_first(found.values())

    def keep(self, backup: Backup) -> None:
        folder = self._ready(backup.aside)
        write(folder / file_of(backup), snapshot(self._board, self._patience))

    def drop(self, backup: Backup) -> None:
        with contextlib.suppress(OSError):  # Dann eben beim nächsten Mal.
            self._path(backup).unlink()

    def open(self, backup: Backup) -> Reader:
        return BoardCopy(read(self._path(backup)))

    def put_back(self, backup: Backup, prepare: Callable[[Store], None] | None = None) -> None:
        data = read(self._path(backup))
        fresh = self._board.with_name(f"{NAME}.zurueck")
        try:
            self._board.parent.mkdir(parents=True, exist_ok=True)
        except OSError as error:
            raise BoardError(sentence("cards.file_no_place", file=NAME)) from error
        write(fresh, self._prepared(data, prepare) if prepare else data)
        try:
            self._swap_patiently(fresh)
        except OSError as error:
            raise BoardError(sentence("backup.in_use", file=NAME)) from error
        finally:
            fresh.unlink(missing_ok=True)

    def _prepared(self, data: bytes, prepare: Callable[[Store], None]) -> bytes:
        """In einem Ordner für sich: Bricht es ab, liegt dort nur etwas herum."""
        with tempfile.TemporaryDirectory(
            prefix=f"{NAME}.", dir=self._board.parent, ignore_cleanup_errors=True
        ) as folder:
            file = Path(folder) / NAME
            write(file, data)
            prepare(BoardFile(Path(folder), patience=self._patience))
            return snapshot(file, self._patience)

    def _swap_patiently(self, fresh: Path) -> None:
        """Windows ersetzt keine Datei, die gerade jemand liest, und das Büro selbst liest sie alle
        paar Sekunden."""
        until = time.monotonic() + self._patience
        while True:
            try:
                return self._swap(fresh)
            except PermissionError:
                if time.monotonic() > until:
                    raise
                time.sleep(0.01)

    def _swap(self, fresh: Path) -> None:
        """Die alte zieht mit allem um, was SQLite daneben gelegt hat: Sonst mischte es das in die
        neue. Geht es nicht, etwa weil ein Programm sie offen hat, liegt alles wieder wie zuvor."""
        stamp = self._now().astimezone().strftime("%Y-%m-%d-%H%M%S")
        moved: list[tuple[Path, Path]] = []
        try:
            for ending in ("-shm", "-wal", ""):
                old = self._board.with_name(f"{NAME}{ending}")
                if old.exists():
                    aside = self._board.with_name(f"board.defekt-{stamp}.db{ending}")
                    os.replace(old, aside)
                    moved.append((old, aside))
            os.replace(fresh, self._board)
        except OSError:
            for old, aside in reversed(moved):
                with contextlib.suppress(OSError):
                    os.replace(aside, old)
            raise

    def _in(self, aside: bool) -> list[Backup]:
        folder = self._place(aside=aside)
        return _in_folder(folder, aside) if self._there(str(folder)) else []

    def _place(self, *, aside: bool) -> Path:
        chosen = None if aside else self._chosen()
        return Path(chosen) if chosen else self._own

    def _path(self, backup: Backup) -> Path:
        return self._place(aside=backup.aside) / file_of(backup)

    def _ready(self, aside: bool) -> Path:
        folder = self._place(aside=aside)
        if folder == self._own:
            return own_folder(self._board.parent)
        if not self._there(str(folder)):  # Angelegt wird er nicht: Meist fehlt das Laufwerk.
            raise BoardError(sentence("backup.no_folder", folder=str(folder)))
        return folder


def _in_folder(folder: Path, aside: bool) -> list[Backup]:
    """Nur, was so heißt wie unsere. Alles andere sehen und löschen wir nie."""
    try:
        names = os.listdir(folder)
    except OSError:
        return []
    return [
        backup
        for name in names
        if name.startswith("board-") and name.endswith(".db")
        if (backup := Backup.named(name[len("board-") : -len(".db")], aside=aside))
    ]
