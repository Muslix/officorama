"""Was wir nicht mehr verstehen, zeigt das Büro als unbekannt und nie als falschen Wert."""

from dataclasses import replace

from officorama.buero.domain.alarms import CROWDED, MANY
from officorama.buero.domain.readings import Activity, Alert, Alerts, Condition, People, Person
from officorama.shared.language import Sentence, sentence, together
from officorama.sitzungen.domain.fit import Fit, Part

CONDITION_UNKNOWN = sentence("doing.condition_unknown")
ACTIVITY_UNKNOWN = sentence("doing.activity_unknown")
_NAMES = {
    Part.STATES: sentence("fit.states"),
    Part.ROWS: sentence("fit.rows"),
    Part.TOKENS: sentence("fit.tokens"),
    Part.HOOKS: sentence("fit.hooks"),
}
_FURTHER = {
    Part.STATES: sentence("fit.further_states"),
    Part.ROWS: sentence("fit.further_rows"),
    Part.TOKENS: sentence("fit.further_tokens"),
    Part.HOOKS: sentence("fit.further_hooks"),
}
"""Hinter dem ersten Namen, mitten im Satz: Auf Englisch steht er dort klein."""


def in_one_line(fit: Fit) -> str | Sentence | None:
    """Welcher Teil gerade nicht stimmt; `None`, wenn alles passt."""
    names = ((_FURTHER if place else _NAMES)[part] for place, part in enumerate(fit.parts))
    parts = together(names, "fit.and")
    if parts is None:
        return None
    if fit.version is None:
        return sentence("fit.hint_without_version", parts=parts)
    return sentence("fit.hint", version=fit.version, parts=parts)


def masked(people: People, fit: Fit) -> People:
    if not fit.findings and not fit.doubts:
        return people
    return tuple(_masked(person, fit) for person in people)


def unread(fit: Fit) -> frozenset[str]:
    """Bei diesen Sitzungen stimmen die gezählten Tokens gerade nicht."""
    return fit.affected(Part.TOKENS, Part.ROWS)


def trusted(alerts: Alerts, before: People, shown: People) -> Alerts:
    """Ohne Warnungen über jemanden, bei dem gerade etwas unbekannt ist: Sie bauen darauf auf."""
    doubtful = {
        one.id
        for one, other in zip(before, shown, strict=True)
        if one != other and one.condition is not Condition.AWAY
    }
    working = sum(person.condition is Condition.WORKING for person in shown)

    def holds(alert: Alert) -> bool:
        if alert.id.startswith(f"{CROWDED}:") and doubtful:
            return working > MANY  # Wessen Zustand unbekannt ist, zählt nicht mit.
        return alert.person not in doubtful

    return tuple(filter(holds, alerts))


def _masked(person: Person, fit: Fit) -> Person:
    session = person.all_sessions[-1]
    if person.condition is Condition.AWAY:
        # Ihr Befund ist mit ihr gegangen, ihre letzte Antwort nicht.
        return replace(person, context=None) if session in (fit.doubts or {}) else person
    if person.terminal and person.terminal.trouble:
        return person  # Dafür brauchte es keinen Blick in ihre Dateien.
    if session in unread(fit):
        person = replace(person, context=None)
    if session in fit.affected(Part.HOOKS) and person.pause is None:
        # Wer auf „Hold“ steht, muss sich auch dann lösen lassen.
        person = replace(person, steerable=False, mute=True)
    if session in fit.affected(Part.STATES):
        return _without_doing(person, Condition.UNKNOWN, CONDITION_UNKNOWN)
    if session in fit.affected(Part.ROWS) and person.condition is Condition.WORKING:
        return _without_doing(person, person.condition, ACTIVITY_UNKNOWN)
    return person


def _without_doing(person: Person, condition: Condition, says: Sentence) -> Person:
    return replace(
        person,
        condition=condition,
        activity=Activity.NOTHING,
        sentence=says,
        needs_approval=False,
        inquiry=None,
        answered=None,
    )
