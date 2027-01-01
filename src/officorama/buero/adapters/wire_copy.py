"""Die lesbare Kopie des Boards als JSON (docs/spec.md, Abschnitte 3.10 und 5)."""

from officorama.board.application.board import Everything
from officorama.board.domain.replies import wanted
from officorama.buero.adapters.wire_board import (
    Json,
    card_as_json,
    commission_as_json,
    insight_as_json,
    observation_as_json,
    question_as_json,
)
from officorama.buero.adapters.wire_guidelines import rules_as_json
from officorama.buero.adapters.wire_recurring import recurring_as_json


def everything_as_json(office: str, everything: Everything) -> Json:
    """Die lesbare Kopie. Anders als im Markdown steht hier auch Ausgeblendetes."""
    cards = {detail.card.number: detail.card for detail in everything.cards}
    return {
        "buero": office,
        "karten": [card_as_json(detail) for detail in everything.cards],
        "fragen": [
            question_as_json(
                question,
                wanted(question, None if question.card is None else cards.get(question.card)),
            )
            for question in everything.questions
        ],
        "wissen": [insight_as_json(insight) for insight in everything.insights],
        "beitraege": [observation_as_json(each) for each in everything.observations],
        "auftraege": [commission_as_json(each) for each in everything.commissions],
        "rollen": [
            {"name": each.name, "aufgabe": each.does, "frueher": list(each.earlier)}
            for each in everything.roster
        ],
        "arbeitsregeln": rules_as_json(everything.rulebook, everything.rule_history),
        "wiederkehrend": [recurring_as_json(each) for each in everything.recurring],
    }
