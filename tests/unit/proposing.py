"""Was „Team einrichten“ in echten Ordnern vorschlägt, wie es `__main__.py` zusammensetzt."""

from pathlib import Path

from officorama.buero.adapters.proposed_roles import ProposedRoles
from officorama.team.adapters.project_ground import ProjectGround
from officorama.team.application.founding import Founder


def proposing() -> ProposedRoles:
    return ProposedRoles(Founder(lambda folder: ProjectGround(Path(folder))).propose)
