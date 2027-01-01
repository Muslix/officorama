"""„Team einrichten“ in der Vorführung: was in den erfundenen Projekten liegt."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from officorama.buero.domain.readings import Office
from officorama.team.application.founding import Founder


@dataclass(frozen=True, slots=True)
class _Lying:
    files: tuple[str, ...]

    def names(self) -> tuple[str, ...]:
        return self.files


class DemoProjects:
    def __init__(self, lying: Mapping[str, Sequence[str]]) -> None:
        """`lying`: je Ordner, was in seinen oberen zwei Ebenen liegt."""
        self.founder = Founder(lambda folder: _Lying(tuple(lying.get(folder, ()))))

    def proposed(self, office: Office) -> Office:
        """Mit den Rollen, die es ohne eigene anbietet. Was daliegt, ändert sich hier nie."""
        found = self.founder.propose(office.folder, office.roles.language)
        return replace(office, proposed=found.roles)
