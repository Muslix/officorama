from typing import Protocol

from officorama.sitzungen.domain.fit import Sample
from officorama.sitzungen.domain.session import Session


class Probe(Protocol):
    def sample(self, session: Session) -> Sample | None:
        """`None`, solange sie kein Protokoll hat oder es gerade nicht lesbar ist."""
        ...
