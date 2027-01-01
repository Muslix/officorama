"""Ein eigener Ordner mit eigenem Branch für eine Sitzung (docs/adr/0083)."""

from dataclasses import dataclass

from officorama.shared.language import SpokenError


class GroundError(SpokenError):
    """Er ließ sich nicht anlegen. Dann ist alles, wie es war."""


@dataclass(frozen=True, slots=True)
class Ground:
    project: str
    folder: str
    begins: str
    """Wo die Sitzung startet: Liegt das Projekt in einem Unterordner des Repos, dort."""
    branch: str
    commit: str
    """Der Stand des Hauptbranches, mit dem er beginnt."""
    is_new: bool = True
    """`False`: Er stand noch von einem Start da, der erst im Fenster scheiterte."""
