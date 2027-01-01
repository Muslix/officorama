"""Wer einer Sitzung einen eigenen Ordner mit eigenem Branch gibt."""

from collections.abc import Callable, Collection
from typing import Protocol

from officorama.git.domain.ground import Ground


class Grounds(Protocol):
    """Siehe `git.adapters.git_grounds.GitGrounds`."""

    def lay(
        self, project: str, name: str, mine: Callable[[str], bool], used: Collection[str] = ()
    ) -> Ground: ...

    def clear(self, ground: Ground) -> None: ...
