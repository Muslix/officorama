"""Der Nutzer richtet in einem Projekt ein Team ein (docs/spec.md, Abschnitt 10)."""

from typing import Protocol

from officorama.shared.language import Language
from officorama.team.domain.projects import Proposal


class Founder(Protocol):
    """`project` ist der Ordner eines Büros, `language` die Sprache, in der es schreibt."""

    def propose(self, project: str, language: Language = ...) -> Proposal: ...
