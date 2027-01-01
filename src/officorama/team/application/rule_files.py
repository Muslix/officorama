"""Die Dateien eines Projekts, in denen Arbeitsregeln stehen, so wie sie gerade daliegen.
Geschrieben wird keine."""

from collections.abc import Callable

from officorama.team.application.sheet import SheetUnreadableError
from officorama.team.domain.rule_files import RULE_FILES, RuleFile
from officorama.team.ports.project import Project, UnreadableError


class RuleFiles:
    def __init__(self, project: Callable[[str], Project]) -> None:
        self._project = project

    def read(self, folder: str) -> tuple[RuleFile, ...]:
        """Nur, was es gibt. Lässt sich eine davon nicht lesen, kommt `SheetUnreadableError`: Sonst
        fehlte in der Vorschau still, was darin steht."""
        project = self._project(folder)
        try:
            pages = [(name, project.page(name)) for name in RULE_FILES]
        except UnreadableError as error:
            raise SheetUnreadableError from error
        return tuple(RuleFile(name, page.text) for name, page in pages if page)
