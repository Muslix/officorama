"""Merkt sich, wer gerade übergibt und wer schon abgelöst ist (docs/adr/0035)."""

from typing import Protocol

from officorama.buero.domain.readings import Relief


class Reliefs(Protocol):
    """Beides wirft `UnknownPersonError`, wenn niemand mit dieser Kennung im Büro ist."""

    def relief(self, person: str) -> Relief | None:
        """Was jetzt gilt, auch wenn der Stand es noch nicht zeigt."""
        ...

    def note_relief(self, person: str, relief: Relief | None) -> None:
        """Gilt auch nach einem Neustart. Mit `relieved` hat sie keine Rolle mehr, mit `None` wieder
        ihre alte.

        Wirft `OSError`, wenn es sich nicht speichern lässt; dann bleibt alles, wie es war.
        """
        ...
