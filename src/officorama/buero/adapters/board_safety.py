"""Die Quelle „Sicherung“: sorgt für die von heute und für die Kopien in den Projekten."""

from collections.abc import Callable
from dataclasses import replace

from officorama.board.domain.refusals import BoardError
from officorama.buero.application.securing import project_of
from officorama.buero.domain.readings import Offices, Safety
from officorama.buero.ports.safety import Guard
from officorama.buero.ports.sources import Reading
from officorama.shared.language import sentence


class BoardSafety:
    name = "Sicherung"  # kein Text: So heißt die Quelle.
    interval = 10.0

    def __init__(self, guard: Guard, offices: Callable[[], Offices]) -> None:
        self._guard = guard
        self._offices = offices
        self._latest: Safety | None = None

    def read(self) -> Reading[Safety]:
        offices = {office.id: office for office in self._offices() if office.copy and office.found}
        standing = self._guard.keeping.attend()
        # Zuerst: Die Warnung hängt nicht daran, ob die Kopien gelingen.
        safety = self._latest = Safety(standing.last, standing.problem, standing.since)
        try:
            problems = self._guard.copying.refresh(map(project_of, offices.values()))
        except BoardError:  # Dass das Board nicht lesbar ist, sagt schon die Quelle „Board“.
            return Reading(safety, hint=standing.problem)
        copied = frozenset(offices.keys() - problems.keys())
        safety = self._latest = replace(safety, copied=copied)
        hint = standing.problem or next(
            (
                sentence("copy.of_office", office=offices[office].name, problem=problem)
                for office, problem in problems.items()
            ),
            None,
        )
        return Reading(safety, hint=hint)

    def latest(self) -> Safety | None:
        """`None`, solange noch niemand nachsah."""
        return self._latest
