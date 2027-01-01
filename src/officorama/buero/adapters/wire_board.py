"""Karten und Fragen als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from collections.abc import Iterable, Sequence
from datetime import datetime

from officorama.board.application.board import CardDetail, Overview
from officorama.board.domain.actors import Actor
from officorama.board.domain.card import Card, Contents, OnlyIf, Question, Verdict
from officorama.board.domain.commission import Progress, progress_of
from officorama.board.domain.delivery import Delivery
from officorama.board.domain.gates import gate_of
from officorama.board.domain.handing_in import HandedIn
from officorama.board.domain.history import RECEIVER, Entry, What, sent_back, written_at
from officorama.board.domain.insight import Insight
from officorama.board.domain.observations import Observation
from officorama.board.domain.replies import Wanted, wanted, wanted_at
from officorama.board.domain.rules import waits_for
from officorama.board.domain.searching import Hit
from officorama.buero.adapters.wire_exhibits import Json, Shown
from officorama.buero.application.exhibiting import asked_in, texts_of


def board_as_json(overview: Overview, *, hidden: bool, shown: Shown | None = None) -> Json:
    """Von den Texten nur Titel und „Fertig, wenn“, der Rest steht in `card_as_json`. `hidden`: auch
    Ausgeblendetes. Bei einer beantworteten Frage sieht es nicht nach Dateien: Hier stehen alle, die
    es je gab."""
    contents = overview.contents
    return {
        "aenderung": overview.change,
        "karten": [
            _card(
                card,
                contents,
                waits_for(card, contents),
                overview.shelved.get(card.number),
                overview.sent_back.get(card.number, 0),
            )
            for card in sorted(contents.cards.values(), key=lambda card: card.place)
            if hidden or not card.hidden
        ],
        "fragen": [
            question_as_json(
                question,
                wanted_at(question, contents),
                shown if question.answer is None else shown and _nothing,
            )
            for question in contents.questions.values()
            if hidden or not question.hidden
        ],
        "wissen": [
            insight_as_json(insight)
            for insight in contents.insights.values()
            if hidden or not insight.hidden
        ],
        "beitraege": [observation_as_json(each) for each in overview.observations],
        "auftraege": [
            commission_as_json(progress_of(each, contents))
            for each in overview.commissions
            if hidden or not each.hidden
        ],
    }


def card_as_json(detail: CardDetail, shown: Shown | None = None) -> Json:
    """Mit `shown` steht bei jedem Text, was darin zu sehen ist. Die Kopie hat nur die Pfade."""
    texts = detail.card.texts
    shelved = next((each for each in reversed(detail.entries) if each.what is What.SHELVED), None)
    return (
        _card(
            detail.card,
            detail.needed,
            detail.waits_for,
            shelved,
            sent_back(detail.entries, detail.card.reopened),
        )
        | {
            "beschreibung": texts.description,
            "nachweis": _evidence(detail, shown),
            "dateien": list(texts.files),
            "nutzen": texts.benefit,
            "aufwand": texts.effort,
            "erster_schritt": texts.first_step,
            "fragen": [
                question_as_json(question, wanted(question, detail.card), shown)
                for question in detail.questions
            ],
            "kommentare": [
                {
                    "zeit": time_as_json(entry.at),
                    "wer": actor_as_json(entry.who),
                    "text": entry.text,
                    "dateien": list(entry.files),
                }
                | _media(shown, (entry.text,), entry.files, entry.at)
                for entry in detail.entries
                if entry.what is What.COMMENTED
            ],
            "verlauf": [
                _entry(entry) | _media(shown, (entry.text,), entry.files, entry.at)
                for entry in detail.entries
                if entry.what is not What.COMMENTED
            ],
        }
        | _media(shown, texts_of(detail.card), (), written_at(detail.entries))
    )


def hits_as_json(hits: Iterable[Hit]) -> Json:
    return {
        "treffer": [
            {
                "nummer": each.number,
                "stellen": [
                    {
                        "feld": place.field.value,
                        "text": place.excerpt,
                        "wer": actor_as_json(place.who) if place.who else None,
                        "kommentar": place.comment,
                    }
                    for place in each.places
                ],
            }
            for each in hits
        ]
    }


def question_as_json(question: Question, goes_to: Wanted, shown: Shown | None = None) -> Json:
    return {
        "nummer": question.number,
        "frage": question.text,
        "hintergrund": question.background,
        "dateien": list(question.files),
        "antworten": list(question.answers),
        "empfehlung": question.recommendation,
        "karte": question.card,
        "von": actor_as_json(question.asked_by),
        "gefragt": time_as_json(question.asked_at),
        "antwort": question.answer,
        "beantwortet": time_as_json(question.answered_at) if question.answered_at else None,
        "fassung": question.version,
        "bisher": question.known_as or None,
        "ausgeblendet": question.hidden,
        "fuer": question.meant_for or None,
        "geht_an": goes_to.name,
        "zustellung": _delivery(question.delivery, goes_to) if question.delivery else None,
    } | _media(shown, asked_in(question), question.files, question.asked_at)


def _delivery(delivery: Delivery, goes_to: Wanted) -> Json:
    to = delivery.to
    return {
        "stand": delivery.stand.value,
        "an": to.role or to.name if to else goes_to.name,
        "zeit": time_as_json(delivery.at) if delivery.at else None,
    }


def _nothing(*_: object) -> list[Json]:
    return []


def _media(
    shown: Shown | None, texts: Iterable[str], given: Sequence[str], at: datetime | None
) -> Json:
    return {} if shown is None else {"medien": shown(texts, given, at)}


def insight_as_json(insight: Insight) -> Json:
    return {
        "nummer": insight.number,
        "art": insight.kind.value,
        "titel": insight.title,
        "text": insight.text,
        "grund": insight.reason,
        "beleg": insight.proof,
        "fuer": list(insight.roles),
        "von": actor_as_json(insight.by),
        "zeit": time_as_json(insight.at),
        "frage": insight.question,
        "vorschlag": insight.proposed,
        "ueberholt": insight.outdated,
        "ersetzt_durch": insight.replaced_by,
        "pruefen_ab": time_as_json(insight.check_from),
        "ausgeblendet": insight.hidden,
    }


def commission_as_json(progress: Progress) -> Json:
    commission = progress.commission
    return {
        "nummer": commission.number,
        "text": commission.text,
        "zeit": time_as_json(commission.at),
        "stand": progress.stage.value,
        "karten": [card.number for card in progress.cards],
        "fertig": progress.done,
        "wartet_auf_dich": list(progress.waiting),
        "aufgeteilt": commission.split,
        "ausgeblendet": commission.hidden,
    }


def observation_as_json(observation: Observation) -> Json:
    closing = observation.closed
    return {
        "nummer": observation.number,
        "art": observation.way.value,
        "text": observation.text,
        "beleg": observation.proof,
        "fuer": list(observation.roles),
        "von": actor_as_json(observation.by),
        "zeit": time_as_json(observation.at),
        "auch": [
            {
                "wer": actor_as_json(voice.by),
                "zeit": time_as_json(voice.at),
                "text": voice.text,
                "beleg": voice.proof,
            }
            for voice in observation.voices
        ],
        "ausgang": observation.outcome.value,
        "bekamen": [
            {"wer": actor_as_json(each.who), "zeit": time_as_json(each.at)}
            for each in observation.reached
        ],
        "wissen": observation.insight,
        "geschlossen": {
            "wer": actor_as_json(closing.who),
            "zeit": time_as_json(closing.at),
            "grund": closing.reason,
        }
        if closing
        else None,
    }


def _card(
    card: Card, needed: Contents, waiting: tuple[int, ...], shelved: Entry | None, returned: int
) -> Json:
    meant, by_lead = card.meant_for, card.verdict is Verdict.SHELVED
    return {
        "nummer": card.number,
        "titel": card.texts.title,
        "fertig_wenn": card.texts.done_when,
        "spalte": card.column.value,
        "platz": card.place,
        "prioritaet": card.priority.value,
        "fuer": {"name": meant.name, "person": meant.person} if meant else None,
        "hat": actor_as_json(card.holder) if card.holder else None,
        "gebaut_von": [actor_as_json(builder) for builder in card.builders],
        "braucht": list(card.texts.needs),
        "wartet_auf": list(waiting),
        "nur_bei": [_only_if(each, needed) for each in card.texts.only_if],
        "wieder_offen": card.reopened,
        "war_fertig": card.reopened - returned,
        "fassung": card.version,
        "bisher": card.known_as or None,
        "ausgeblendet": card.hidden,
        "entschieden": card.verdict,
        "zurueckgestellt_weil": shelved.text if by_lead and shelved else None,
        "abgegeben": _handed_in(card.handed_in) if card.handed_in else None,
        "auftrag": card.commission,
    }


def _only_if(only: OnlyIf, contents: Contents) -> Json:
    """Mit der Antwort: Eine ausgeblendete Frage kennt die Seite sonst nicht."""
    question = contents.questions.get(only.number)
    return {
        "nummer": only.number,
        "antworten": list(only.answers),
        "stand": gate_of(only, contents).value,
        "antwort": question.answer if question else None,
    }


def _handed_in(handed: HandedIn) -> Json:
    tip, reached = handed.tip, handed.reached
    return {
        "commit": tip.commit if tip else None,
        "branch": tip.branch or None if tip else None,
        "stand": reached.reach.value,
        "dateien": list(reached.files),
    }


def _evidence(detail: CardDetail, shown: Shown | None) -> Json | None:
    evidence = detail.card.evidence
    if evidence is None:
        return None
    handed = next((each for each in reversed(detail.entries) if each.what is What.SUBMITTED), None)
    return {
        "geprueft": evidence.proof,
        "grund": evidence.reason or None,
        "ohne": [lack.value for lack in evidence.lacks],
        "unklar": [doubt.value for doubt in evidence.doubts],
        "commits": [{"commit": each.commit, "titel": each.title} for each in evidence.made],
        "anzahl": evidence.commits,
        "geaendert": evidence.files,
    } | _media(shown, (evidence.proof, evidence.reason), (), handed.at if handed else None)


def _entry(entry: Entry) -> Json:
    return {
        "zeit": time_as_json(entry.at),
        "wer": actor_as_json(entry.who),
        "was": entry.what.value,
        "text": entry.text,
        "vorher": {name: text for name, text in entry.before.items() if name != RECEIVER},
        "dateien": list(entry.files),
    }


def actor_as_json(actor: Actor) -> Json:
    return {"id": actor.id, "name": actor.name, "rolle": actor.role}


def time_as_json(moment: datetime) -> str:
    return moment.isoformat(timespec="seconds")
