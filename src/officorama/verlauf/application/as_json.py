"""Der Bericht als JSON, für Programme und zum Ablegen. Unbekannt ist `null`, nicht 0.

Felder und ihre festen Werte heißen in jeder Sprache gleich. Titel und Sätze folgen ihr. Abgelegt
wird eine Runde immer auf Deutsch, siehe `translated`.
"""

import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Any

from officorama.shared.language import Language, Say, Sentence, in_words, speaking
from officorama.verlauf.application.names import called, failure
from officorama.verlauf.domain.report import (
    WORDINGS,
    Comparison,
    Figure,
    Report,
    Unit,
    change_in_percent,
)
from officorama.verlauf.ports.storage import Round

type Json = Mapping[str, object]

PER_CALLS = "je_100_aufrufe"

KEPT_IN = Language.GERMAN
"""In dieser Sprache liegt jede Runde da, auch die von früher."""


def report_as_json(report: Report, language: Language) -> str:
    return _text(_report(report, speaking(language)))


def comparison_as_json(comparison: Comparison, language: Language) -> str:
    say = speaking(language)
    before, after = comparison.before, comparison.after
    return _text(
        {
            "projekt": after.project,
            "vorher": _report(before, say),
            "nachher": _report(after, say),
            "aenderung_in_prozent": {
                new.key: {
                    "wert": _rounded(change_in_percent(old.value, new.value)),
                    PER_CALLS: _rounded(change_in_percent(before.quota(old), after.quota(new))),
                }
                for old, new in zip(before.figures, after.figures, strict=True)
            },
            "fehler": [
                {
                    "text": in_words(failure(each.text), say),
                    "stand": each.change.value,
                    "vorher": each.before,
                    "nachher": each.after,
                }
                for each in comparison.failures
            ],
        }
    )


def rounds_as_json(rounds: Iterable[Round], language: Language) -> str:
    """Die Warnungen bleiben, wie sie abgelegt wurden: Ihre Werte stehen nicht einzeln da."""
    return _text(
        [
            {"runde": each.number, **_in_language(json.loads(each.numbers), language)}
            for each in rounds
            if each.numbers
        ]
    )


def _in_language(numbers: dict[str, Any], language: Language) -> dict[str, Any]:
    for key, figure in numbers["zahlen"].items():
        if wording := WORDINGS.get(key):
            for name, wanted in (
                ("titel", wording.title),
                ("gezaehlt", wording.counted),
                ("aufgeteilt_nach", wording.split_by),
            ):
                if wanted and name in figure:
                    figure[name] = translated(figure[name], wanted, language)
    return numbers


def translated(kept: str, wanted: Sentence, language: Language) -> str:
    """Hieß es beim Ablegen noch anders, bleibt das stehen: Vielleicht wurde anders gezählt."""
    return speaking(language)(wanted) if kept == speaking(KEPT_IN)(wanted) else kept


@dataclass(frozen=True, slots=True)
class KeptFigure:
    """Eine Zahl aus einem abgelegten Bericht."""

    title: str
    value: float | None
    unit: Unit
    per_calls: float | None


def read_numbers(numbers: str, language: Language) -> dict[str, KeptFigure]:
    """Liest zurück, was `report_as_json` einmal abgelegt hat, auch eine ältere Fassung."""
    figures: dict[str, Any] = _in_language(json.loads(numbers), language)["zahlen"]
    return {
        key: KeptFigure(each["titel"], each["wert"], Unit(each["einheit"]), each[PER_CALLS])
        for key, each in figures.items()
    }


def _report(report: Report, say: Say) -> Json:
    return {
        "projekt": report.project,
        "von": report.period.begin.isoformat(),
        "bis": report.period.end.isoformat(),
        "protokolle": report.transcripts,
        "zeilen": report.rows,
        "warnungen": [say(each) for each in report.warnings],
        "zahlen": {figure.key: _figure(report, figure, say) for figure in report.figures},
        "fehler": [
            {"text": in_words(failure(text), say), "anzahl": number}
            for text, number in report.failures
        ],
    }


def _figure(report: Report, figure: Figure, say: Say) -> Json:
    wording = figure.wording
    found: dict[str, object] = {
        "titel": say(wording.title),
        "wert": _rounded(figure.value),
        "einheit": figure.unit.value,
        PER_CALLS: _rounded(report.quota(figure)),
        "gezaehlt": say(wording.counted),
    }
    if wording.split_by:
        found["aufgeteilt_nach"] = say(wording.split_by)
        found["teile"] = [
            {"name": called(part.name, wording.split_by, say), "wert": _rounded(part.value)}
            for part in figure.parts
        ]
    return found


def _rounded(value: float | None) -> float | None:
    """Ganze Zahlen ohne „.0“, alles andere auf zwei Stellen."""
    if value is None:
        return None
    rounded = round(value, 2)
    return int(rounded) if rounded == int(rounded) else rounded


def _text(content: Json | Iterable[Json]) -> str:
    return json.dumps(content, ensure_ascii=False, indent=2) + "\n"
