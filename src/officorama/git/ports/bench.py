"""Die Werkbank: der eigene Worktree, in dem das Büro zusammenführt, und was es dort tut."""

from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from threading import Event
from typing import Protocol

from officorama.git.domain.merging import Landing, Local, There
from officorama.shared.language import Sentence


class Bench(Protocol):
    """Alle warten auf Git und werfen `MergeError`. Wer `stopped` bekommt, hört auf, sobald es
    gesetzt ist, und wirft dann `Failure.CANCELLED`."""

    def local(self, project: Path, branch: str, approved: datetime | None) -> Local:
        """`approved`: wann er geprüft wurde."""
        ...

    def there(self, project: Path, local: Local, branch: str, stopped: Event) -> There:
        """Fragt `origin`, ohne etwas zu ändern."""
        ...

    def fetch(self, project: Path, local: Local, stopped: Event) -> None:
        """Holt die Commits des Hauptbranches, ohne einen Branch oder eine Marke zu bewegen."""
        ...

    def arrival(self, project: Path, base: str, commit: str) -> str | None:
        """Mit welchem Commit `commit` in die Reihe bis `base` kam; `None`, wenn er dort fehlt.
        Kennt Git ihn hier nicht, fehlt er auch dort: Die Reihe ist schon geholt."""
        ...

    def carried(self, project: Path, base: str, approved: str, tip: str) -> bool:
        """Ob seit dem geprüften Commit nur `base` hereinkam und jede Datei des Branches noch so
        ist, wie sie geprüft wurde."""
        ...

    def stand(self, project: Path, base: str, stopped: Event) -> Path:
        """Ein frischer eigener Worktree mit genau diesem Commit."""
        ...

    def join(self, project: Path, base: str, tip: str, message: str, stopped: Event) -> str:
        """Führt beide in einem frischen eigenen Worktree zusammen und nennt den Commit."""
        ...

    def check(
        self,
        project: Path,
        command: str,
        limit: float,
        stopped: Event,
        hear: Callable[[str], None],
    ) -> str:
        """Führt den Prüfbefehl dort aus. `hear` bekommt zwischendurch, was er bisher sagte."""
        ...

    def push(self, project: Path, landing: Landing) -> bool:
        """Ohne `--force`. `False`, wenn der Hauptbranch dort inzwischen weiter ist."""
        ...

    def catch_up(
        self, project: Path, landing: Landing, free: Callable[[], bool]
    ) -> Sentence | None:
        """Zieht den Hauptordner nach, nur vorwärts, und sagt sonst, warum nicht. `free`: ob
        niemand dort arbeitet."""
        ...

    def note(self, project: Path, landing: Landing | None) -> None:
        """Vor dem Push, damit nach einem Absturz noch dasteht, wofür er war. `None` streicht es."""
        ...

    def noted(self, project: Path) -> Landing | None: ...

    def known_there(self, project: Path, landing: Landing) -> bool:
        """Ob Git schon weiß, dass er bei `origin` ankam. Fragt niemanden."""
        ...

    def tidy(self, project: Path) -> None:
        """Räumt den eigenen Worktree weg, auch einen von vor einem Absturz. Wirft nichts."""
        ...
