"""Merkt sich, wen das Büro nach einer Karte weitermachen ließ (docs/adr/0042)."""

from typing import Protocol

from officorama.buero.domain.readings import Fresh


class FreshNotes(Protocol):
    """Beides wirft `UnknownPersonError`, wenn niemand mit dieser Kennung im Büro ist."""

    def fresh(self, person: str) -> Fresh | None:
        """Was jetzt gilt, auch wenn der Stand es noch nicht zeigt."""
        ...

    def note_fresh(self, person: str, fresh: Fresh | None) -> None:
        """Gilt auch nach einem Neustart. Wirft `OSError`, wenn es sich nicht speichern lässt; dann
        bleibt alles, wie es war."""
        ...
