"""Bei wem die gezählten Tokens nicht stimmen, auch wenn die Sitzung längst zu Ende ist."""

from collections.abc import Mapping
from typing import Protocol

from officorama.sitzungen.domain.fit import Doubt


class DoubtBook(Protocol):
    """Hält über das Ende der Sitzung und des Programms hinaus. Alles darin wirft `LedgerError`,
    wenn es gerade nicht geht."""

    def doubt(self, doubts: Mapping[str, Doubt]) -> None:
        """Je Sitzung. Es gilt das jüngste."""
        ...

    def doubts(self) -> Mapping[str, Doubt]:
        """Nur die, seit denen niemand eine neuere Version von Claude Code geprüft hat."""
        ...
