"""Zahlen und Änderungen am Ablauf als JSON, genau im Aufbau von docs/spec.md, Abschnitt 5."""

from officorama.board.domain.measuring import MeasuredCard
from officorama.board.domain.meetings import awaits_lead
from officorama.board.domain.reforms import Average, Case, Filed, Half, Judged
from officorama.board.domain.rule import Rule, Standing
from officorama.buero.adapters.wire_board import Json, actor_as_json, time_as_json
from officorama.buero.application.numbering import Seen
from officorama.buero.domain.known_settings import BY_LEAD, BY_USER
from officorama.shared.language import Say


def numbers_as_json(seen: Seen, say: Say) -> Json:
    return {
        "karten": [_card(card) for card in seen.numbers.cards],
        "aenderungen": [
            _reform(each, say, entrusted=seen.numbers.lead_decides) for each in seen.numbers.reforms
        ],
        "in_datei": seen.in_files,
    }


def _card(card: MeasuredCard) -> Json:
    return {
        "nummer": card.number,
        "titel": card.title,
        "genommen": card.begun and time_as_json(card.begun),
        "fertig": time_as_json(card.done),
        "werte": {str(measure): value for measure, value in card.values.items()},
    }


def _reform(judged: Judged, say: Say, *, entrusted: bool) -> Json:
    reform = judged.reform
    return {
        "nummer": reform.number,
        "was": reform.change,
        "von": actor_as_json(reform.by),
        "seit": reform.since and time_as_json(reform.since),
        "mass": reform.measure and str(reform.measure),
        "gezaehlt": reform.own,
        "je": reform.per,
        "genug": reform.enough,
        "besser": str(reform.better),
        "vorher": _half(judged.before),
        "nachher": _half(judged.after),
        "urteil": str(judged.verdict),
        "hinweise": [say(remark) for remark in judged.remarks],
        "notizen": [
            {"text": hint.text, "wer": actor_as_json(hint.who), "zeit": time_as_json(hint.at)}
            for hint in reform.hints
        ],
        "faelle": [_case(case) for case in judged.cases],
        "datei": reform.filed and _filed(reform.filed),
        "regel": reform.rule
        and _rule(reform.rule, by_lead=awaits_lead(reform, entrusted=entrusted)),
    }


def _rule(rule: Rule, *, by_lead: bool) -> Json:
    decided = rule.decided
    return {
        "meeting": rule.meeting,
        "stand": rule.standing.value,
        "fuer": rule.roles,
        "beitraege": rule.sources,
        "bewaehrt": rule.helped,
        "bekommen": [
            {"wer": actor_as_json(each.who), "zeit": time_as_json(each.at)} for each in rule.reached
        ],
        "entscheidet": (BY_LEAD if by_lead else BY_USER)
        if rule.standing is Standing.PROPOSED
        else None,
        "entschieden": decided
        and {
            "wer": actor_as_json(decided.who),
            "zeit": time_as_json(decided.at),
            "grund": decided.reason,
        },
    }


def _half(half: Half) -> Json:
    return _average(half.counted) | {"alle": _average(half.everything)}


def _average(average: Average) -> Json:
    return {"faelle": average.count, "schnitt": average.mean}


def _case(case: Case) -> Json:
    out = case.left_out
    return {
        "id": case.id,
        "seite": str(case.side),
        "text": case.text,
        "wert": case.value,
        "zeit": time_as_json(case.at),
        "karte": case.card,
        "zaehlt_nicht": out
        and {"grund": out.why, "wer": actor_as_json(out.who), "zeit": time_as_json(out.at)},
    }


def _filed(row: Filed) -> Json:
    return {
        "rueckblick": row.round,
        "gemessen_an": row.measure,
        "vorher": row.before,
        "nachher": row.after,
        "urteil": row.verdict,
    }
