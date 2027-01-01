"""Was in der Mediathek aufzuräumen wäre als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from officorama.buero.adapters.wire_board import Json
from officorama.mediathek.domain.findings import Finding, Survey
from officorama.mediathek.domain.order import Order
from officorama.shared.texts import mended


def survey_as_json(survey: Survey, order: Order) -> Json:
    settled = frozenset(order.settled)
    return {
        "vollstaendig": survey.complete,
        "code": survey.has_code,
        "befunde": [_finding(each, each.key in settled) for each in survey.findings],
    }


def _finding(finding: Finding, settled: bool) -> Json:
    return {
        "id": finding.id,
        "art": finding.reason.value,
        "name": mended(finding.name),
        "eintrag": finding.entry,
        "dateien": [mended(path) for path in finding.paths],
        "gleich": [[mended(path) for path in group] for group in finding.same],
        "groesse": finding.size,
        "ueblich": finding.usual or None,
        "fehlt": [mended(path) for path in finding.missing],
        "genannt_in": [mended(path) for path in finding.named_in],
        "in_ordnung": settled,
    }
