"""In welchem Ordner eine Person gerade baut.

Ihr Werkzeug läuft da, wo ihre Sitzung begann. Zieht sie danach in einen anderen Worktree um, weiß
das nur das Büro. Der Ordner vom Anfang zählt daneben nur, wenn er ein eigener Worktree ist.
"""

from pathlib import Path

from officorama.board.adapters.access_files import FOLDER


class FolderFiles:
    def __init__(self, own: Path) -> None:
        self._folder = own / FOLDER

    def note(self, person: str, folder: str) -> None:
        """Wirft `OSError`, wenn es nicht geht."""
        self._folder.mkdir(parents=True, exist_ok=True)
        self._path(person).write_text(folder, encoding="utf-8")

    def of(self, person: str) -> Path | None:
        """`None`, wenn dort nichts steht oder es den Ordner nicht mehr gibt."""
        try:
            folder = Path(self._path(person).read_text(encoding="utf-8"))
            return folder if folder.is_absolute() and folder.is_dir() else None
        except OSError, ValueError:
            return None

    def _path(self, person: str) -> Path:
        return self._folder / f"{person}.ordner.txt"
