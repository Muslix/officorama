"""Der Nutzer speichert eigene Vorlagen für den ersten Auftrag, je Büro (docs/spec.md, 8)."""

from collections.abc import Callable
from dataclasses import replace

from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.readings import Office, Teams
from officorama.buero.domain.templates import Template, Templates, kept, with_role_names, without
from officorama.buero.ports.attachments import Attachments


class Templating:
    """Aus jedem Thread. Geprüft wird beim Speichern, unter dessen Sperre."""

    def __init__(
        self,
        attachments: Attachments,
        teams: Callable[[], Teams],
        changed: Callable[[], None],
    ) -> None:
        self._attachments = attachments
        self._teams = teams
        self._changed = changed

    def save(self, office: str, template: Template, before: str | None = None) -> None:
        """`before`: So heißt sie bisher. Ohne ist es eine neue."""
        self._change(office, lambda templates: kept(templates, template, before))

    def remove(self, office: str, name: str) -> None:
        self._change(office, lambda templates: without(templates, name))

    def _change(self, office: str, change: Callable[[Templates], Templates]) -> None:
        def changed(place: Office) -> Office:
            called = crew_of(place, self._teams().get(place.id)).called
            return replace(place, templates=change(with_role_names(place.templates, called)))

        self._attachments.change(office, changed)
        self._changed()
