"""Merkt sich je Projekt, welche Rollen „Team einrichten“ vorschlägt: Ein Büro ohne eigene bietet
dieselben an (docs/spec.md, Abschnitt 4)."""

import time
from collections.abc import Callable
from dataclasses import replace

from officorama.buero.domain.readings import Office, Offices
from officorama.shared.language import Language
from officorama.team.domain.projects import Proposal

AGAIN = 30.0
"""Sekunden. So bald gilt eine andere Art, wenn im Projekt etwas dazukommt."""


class ProposedRoles:
    """Aus jedem Thread. `of` liest nie die Platte."""

    def __init__(
        self,
        propose: Callable[[str, Language], Proposal],
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._propose = propose
        self._clock = clock
        self._known: dict[str, tuple[float, tuple[str, ...]]] = {}
        """Je Büro, wann es nachsah und was es fand. Auch, wenn sein Ordner gerade fehlt."""

    def look(self, offices: Offices) -> None:
        """Sieht nach, wo es nötig ist. Wo es eigene Rollen gibt, zählt der Vorschlag nicht."""
        for office in offices:
            looked, _ = self._known.get(office.id, (None, ()))
            due = looked is None or self._clock() - looked >= AGAIN
            if due and office.found and not office.roles.own:
                self.ask(office)

    def ask(self, office: Office) -> None:
        # Die Rollen heißen wie beim Eröffnen, auch wenn das Büro inzwischen anders schreibt.
        found = self._propose(office.folder, office.roles.language).roles
        self._known[office.id] = (self._clock(), found)

    def of(self, office: Office) -> Office:
        _, roles = self._known.get(office.id, (None, ()))
        return replace(office, proposed=roles)
