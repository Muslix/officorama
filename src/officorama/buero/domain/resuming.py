"""Mit welchem Modell jemand am nächsten Tag weitermacht (Spec 8,
docs/adr/0069-meeting-und-tagesabschluss.md)."""

from officorama.buero.domain.day_end import Ran, Step
from officorama.buero.domain.models import starts_like
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.state import OfficeState
from officorama.steuerung.domain.models import ModelChoice


def evening_model(step: Step, place: OfficeState) -> ModelChoice | None:
    """Das vom Abend, wenn es ein anderes ist als das der Rolle; `None`: Es gilt das der Rolle.

    Hat der Nutzer das der Rolle seit dem Feierabend geändert, ist das die neuere Wahl.
    """
    role = crew_of(place.office, place.team).called(step.role or "")
    today = place.office.models.of(role)
    if step.ran is None or step.chosen != Ran(today.model, today.effort):
        return None
    model = starts_like(step.ran.model, step.ran.effort, today)
    return None if model == today else model
