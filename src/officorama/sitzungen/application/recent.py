"""Wo zuletzt gearbeitet wurde, aus Protokollen und Sitzungsliste zusammen."""

from officorama.sitzungen.domain.places import Place, latest
from officorama.sitzungen.ports.places import Places
from officorama.sitzungen.ports.registry import SessionRegistry


class RecentPlaces:
    def __init__(self, registry: SessionRegistry, transcripts: Places) -> None:
        self._registry = registry
        self._transcripts = transcripts

    def read(self) -> list[Place]:
        """Vor der ersten Eingabe hat eine Sitzung noch kein Protokoll, dann hilft die Liste."""
        listed = [
            Place(session.folder, session.updated)
            for session in self._registry.sessions()
            if session.folder
        ]
        return latest([*listed, *self._transcripts.places()])
