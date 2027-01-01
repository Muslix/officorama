from collections.abc import Iterable
from typing import Protocol

from officorama.sitzungen.domain.places import Place


class Places(Protocol):
    def places(self) -> Iterable[Place]:
        """Wo Sitzungen liefen, auch längst beendete. Ein Ordner darf mehrfach vorkommen."""
        ...
