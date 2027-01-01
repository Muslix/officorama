"""Eigene Ordner in der Vorführung. Auf der Platte entsteht nichts."""

from collections.abc import Callable, Collection
from pathlib import PureWindowsPath

from officorama.buero.ports.grounds import Grounds
from officorama.git.domain.ground import Ground


class DemoGrounds(Grounds):
    def lay(
        self, project: str, name: str, mine: Callable[[str], bool], used: Collection[str] = ()
    ) -> Ground:
        folder = PureWindowsPath(project, ".claude", "worktrees", name)
        return Ground(project, str(folder), str(folder), name, "")

    def clear(self, ground: Ground) -> None:
        """Es gibt nichts wegzuräumen."""
