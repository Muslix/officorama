"""„Team einrichten“: schlägt vor, welche Rollen zu einem Projekt passen."""

from collections.abc import Callable

from officorama.shared.language import Language
from officorama.team.domain.projects import Proposal, proposal
from officorama.team.ports.ground import Ground


class Founder:
    """Aus jedem Thread. Im Projekt ändert es nichts."""

    def __init__(self, ground: Callable[[str], Ground]) -> None:
        self._ground = ground

    def propose(self, project: str, language: Language = Language.GERMAN) -> Proposal:
        """Was hier entsteht und wer dafür gebraucht wird, nach dem, was schon daliegt."""
        return proposal(self._ground(project).names(), language)
