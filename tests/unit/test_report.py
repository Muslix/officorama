"""Der Bericht des Prüfers aus erfundenen Protokollen (`tests/unit/history.py`)."""

import json
import os
from collections.abc import Iterator
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.shared.language import Language, speaking
from officorama.sitzungen.domain.events import Entry
from officorama.verlauf.application.as_json import comparison_as_json, report_as_json
from officorama.verlauf.application.examine import Examiner
from officorama.verlauf.application.markdown import (
    SHOWN_FAILURES,
    Numbers,
    comparison_as_markdown,
    report_as_markdown,
)
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.report import Part, Report, Unit, change_in_percent, warnings
from tests.claude import PROJECT, line
from tests.unit.history import BUSY, DAY, MINUTE, NOW, QUIET, Morning
from tests.unit.language import german

GOLDEN = Path(__file__).parents[1] / "golden"
WORDS = ("Platz", "Slot")


@pytest.fixture
def morning(tmp_path: Path) -> Morning:
    return Morning(tmp_path)


def golden(name: str) -> str:
    return (GOLDEN / name).read_text(encoding="utf-8")


def test_the_report_is_exactly_as_counted_by_hand(morning: Morning) -> None:
    report = morning.examiner().report(PROJECT, BUSY, WORDS)
    assert report_as_markdown(report, Language.GERMAN) == golden("bericht.md")
    assert report_as_json(report, Language.GERMAN) == golden("bericht.json")


def test_the_comparison_is_exactly_as_counted_by_hand(morning: Morning) -> None:
    """Verschieden volle Zeiträume, die aneinandergrenzen, und vieles war vorher 0."""
    comparison = morning.examiner().compare(PROJECT, QUIET, BUSY, WORDS)
    assert comparison_as_markdown(comparison, Language.GERMAN) == golden("vergleich.md")
    assert comparison_as_json(comparison, Language.GERMAN) == golden("vergleich.json")


def test_the_same_period_has_the_same_numbers_alone_or_compared_now_or_later(
    morning: Morning,
) -> None:
    alone = morning.examiner().report(PROJECT, QUIET)
    comparison = morning.examiner().compare(PROJECT, QUIET, BUSY)
    assert comparison.before == alone
    morning.claude.now = NOW
    morning.spiel.sends("neu", "Grafik", "Mittag?")
    morning.grafik.hears(morning.spiel, "Mittag?")
    morning.spiel.compacts(1)
    morning.claude.session("s-neu", "Neu").user("Hallo")
    assert morning.examiner().report(PROJECT, QUIET) == alone


def test_a_question_in_a_transcript_nobody_wrote_to_since(morning: Morning) -> None:
    """Gefragt um 13:50 Uhr. Was für den nächsten Tag gilt, steht schon vor der Antwort fest."""
    days = [Period(BUSY.begin + n * DAY, BUSY.begin + (n + 1) * DAY) for n in range(1, 4)]
    before = [morning.examiner().report(PROJECT, day) for day in days]
    hours = [(report.value("offene_wartezeit") or 0) / 3600 for report in before]
    assert hours == [24, 24, 24]
    morning.claude.now = days[1].end + 60 * MINUTE
    morning.grafik.ends("offen", "Dort")
    after = [morning.examiner().report(PROJECT, day) for day in days]
    assert after[:2] == before[:2]
    assert (after[2].value("wartezeit"), after[2].value("offene_rueckfragen")) == (3600, 0)


def test_an_old_transcript_says_the_same_read_in_part_or_in_whole(morning: Morning) -> None:
    morning.claude.now = BUSY.end + 2 * DAY
    morning.grafik.hears(morning.spiel, "Mittag?")
    morning.grafik.hears(morning.spiel, "Neu")
    later = Period(BUSY.end + DAY, BUSY.end + 3 * DAY)
    in_part = morning.examiner().report(PROJECT, later)
    for path in morning.claude.projects.rglob("*.jsonl"):
        os.utime(path, (later.end.timestamp(), later.end.timestamp()))
    assert morning.examiner().report(PROJECT, later) == in_part
    assert in_part.value("nachrichten") == 2
    assert in_part.transcripts == 1


def test_only_what_git_did_not_answer_is_missing(morning: Morning) -> None:
    morning.repository.failure = "Git meldet: kaputt"
    morning.repository.fails_for = ("shared_files",)
    report = morning.examiner().report(PROJECT, BUSY)
    assert warned(report, "Gemeinsame Dateien fehlen: Git meldet: kaputt.")
    assert report.value("commits") == 5
    assert report.value("gemeinsame_dateien") is None


def test_periods_that_touch_share_nothing_and_miss_nothing(morning: Morning) -> None:
    examiner = morning.examiner()
    whole = examiner.report(PROJECT, Period(QUIET.begin, BUSY.end))
    halves = examiner.compare(PROJECT, QUIET, BUSY)
    for key in ("nachrichten", "aufrufe", "gescheitert", "antworten", "verbrauch", "wartezeit"):
        both = (halves.before.value(key) or 0) + (halves.after.value(key) or 0)
        assert both == whole.value(key), key


def test_a_change_from_nothing_has_no_percentage(morning: Morning) -> None:
    compared = morning.examiner().compare(PROJECT, QUIET, BUSY)
    found = json.loads(comparison_as_json(compared, Language.GERMAN))
    assert found["vorher"]["zahlen"]["zusammenfassungen"]["wert"] == 0
    assert found["nachher"]["zahlen"]["zusammenfassungen"]["wert"] == 1
    assert found["aenderung_in_prozent"]["zusammenfassungen"] == {
        "wert": None,
        "je_100_aufrufe": None,
    }
    assert change_in_percent(None, 3) is None
    assert change_in_percent(3, None) is None


def test_a_full_day_does_not_look_worse_than_a_quiet_one(morning: Morning) -> None:
    """Viermal so viele Fehler, fast fünfmal so viel Arbeit: Die Quote fällt."""
    compared = morning.examiner().compare(PROJECT, QUIET, BUSY)
    found = json.loads(comparison_as_json(compared, Language.GERMAN))
    change = found["aenderung_in_prozent"]["gescheitert"]
    assert change["wert"] == 300
    assert change["je_100_aufrufe"] < 0


def test_two_sessions_with_one_name_are_one_row(morning: Morning) -> None:
    again = morning.claude.session("s-spiel-2", "Spiel")
    morning.claude.now = BUSY.begin
    again.calls("nach-clear", "Read", file_path="tor.gd")
    [calls] = [f for f in morning.examiner().report(PROJECT, BUSY).figures if f.key == "aufrufe"]
    assert {part.name: part.value for part in calls.parts} == {"Spiel": 18, "Grafik": 6}


def warned(report: Report, words: str) -> bool:
    return any(words in german(warning) for warning in report.warnings)


def test_what_is_missing_is_unknown_and_not_zero(morning: Morning) -> None:
    morning.repository.failure = "der Ordner hat kein Git"
    morning.chronicle.failure = "verlauf.db lässt sich nicht lesen"
    report = morning.examiner().report(PROJECT, BUSY)
    for key in ("commits", "gemeinsame_dateien", "godot_zeit", "buero_lief"):
        assert report.value(key) is None, key
    assert warned(report, "Commits und gemeinsame Dateien fehlen: der Ordner hat kein Git.")
    assert warned(report, "Rechenzeiten fehlen: verlauf.db lässt sich nicht lesen.")
    assert "| Commits | unbekannt | – |" in report_as_markdown(report, Language.GERMAN)


def test_an_empty_period_says_so(morning: Morning) -> None:
    later = Period(NOW - MINUTE, NOW + MINUTE)
    report = morning.examiner().report("E:\\Anderes Spiel", later)
    assert warned(report, "Kein Protokoll hat Einträge aus diesem Zeitraum")
    assert warned(report, "noch nicht zu Ende")
    assert "## Pro Session" not in report_as_markdown(report, Language.GERMAN)
    assert report.value("anteil_neu_eingelesen") is None


class BrokenTranscript:
    session = "s-kaputt"
    helper = None
    written = NOW

    def __init__(self, rows: list[tuple[Entry, ...] | None], error: bool) -> None:
        self._rows = rows
        self._error = error

    def rows(self) -> Iterator[tuple[Entry, ...] | None]:
        yield from self._rows
        if self._error:
            raise PermissionError

    failures = reaching_on = rows


@pytest.mark.parametrize(
    ("error", "words"),
    [(True, "Nicht ganz lesbare Protokolle: 1"), (False, "Keine Zeile der Protokolle war")],
)
def test_transcripts_that_cannot_be_read(morning: Morning, error: bool, words: str) -> None:
    class Archive:
        def transcripts(self, project: str) -> list[BrokenTranscript]:
            return [BrokenTranscript([None], error)]

    class NoSessions:
        def sessions(self) -> list[Any]:
            return []

    examiner = Examiner(Archive(), NoSessions(), morning.repository, morning.chronicle, lambda: NOW)
    assert warned(examiner.report(PROJECT, BUSY), words)


def test_an_unreadable_past_does_not_stop_the_comparison(
    morning: Morning, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fail(_transcript: object) -> Iterator[None]:
        raise PermissionError
        yield

    name = "officorama.sitzungen.adapters.transcript_archive.Transcript.failures"
    monkeypatch.setattr(name, fail)
    comparison = morning.examiner().compare(PROJECT, QUIET, BUSY)
    assert {each.change.value for each in comparison.failures} == {"neu", "weg"}


def test_an_unknown_model_is_named(morning: Morning) -> None:
    morning.claude.now = BUSY.begin
    text = {"type": "text", "text": "Hm"}
    morning.spiel.answers(text, model="claude-neu-9", usage={"output_tokens": 1})
    morning.grafik.answers(text, model="", usage={"output_tokens": 1})
    report = morning.examiner().report(PROJECT, BUSY)
    assert warned(report, "gewichtet wie Opus 5.6: claude-neu-9, ohne Namen.")


def test_with_enough_work_there_is_no_warning(morning: Morning) -> None:
    report = morning.examiner().report(PROJECT, BUSY)
    enough = tuple(
        replace(each, value=100) if each.key == "aufrufe" else each for each in report.figures
    )
    assert warnings(enough) == ()


def test_long_lists_are_cut_in_markdown_only(morning: Morning) -> None:
    report = morning.examiner().report(PROJECT, BUSY)
    many = replace(report, failures=tuple((f"Fehler {n}", 1) for n in range(SHOWN_FAILURES + 5)))
    assert "Und 5 weitere, alle mit `--json`." in report_as_markdown(many, Language.GERMAN)
    assert len(json.loads(report_as_json(many, Language.GERMAN))["fehler"]) == SHOWN_FAILURES + 5


@pytest.mark.parametrize(
    ("value", "unit", "text"),
    [
        (1234567, Unit.COUNT, "1.234.567"),
        (12.345, Unit.PERCENT, "12,3 %"),
        (59.4, Unit.SECONDS, "59 s"),
        (59.6, Unit.SECONDS, "1 min"),
        (3599, Unit.SECONDS, "1 h 0 min"),
        (90_000, Unit.SECONDS, "25 h 0 min"),
        (None, Unit.TOKENS, "unbekannt"),
    ],
)
def test_numbers_read_as_in_german(value: float | None, unit: Unit, text: str) -> None:
    assert Numbers(Language.GERMAN).amount(value, unit) == text


@pytest.mark.parametrize(
    ("length", "text"),
    [
        (timedelta(days=1), "(1 Tag)"),
        (timedelta(days=2, hours=3, minutes=4), "(2 Tage 3 h 4 min)"),
        (timedelta(seconds=5), "(unter 1 min)"),
    ],
)
def test_the_length_of_the_period(morning: Morning, length: timedelta, text: str) -> None:
    report = morning.examiner().report(PROJECT, Period(BUSY.begin, BUSY.begin + length))
    assert text in report_as_markdown(report, Language.GERMAN).splitlines()[0]


def test_a_session_is_called_as_the_user_named_it(morning: Morning) -> None:
    morning.claude.now = BUSY.begin
    nameless = morning.claude.session("abcdefgh-1", "")
    nameless.write(line({"type": "custom-title", "customTitle": "Hafen"}))
    nameless.calls("c", "Read")
    [calls] = [f for f in morning.examiner().report(PROJECT, BUSY).figures if f.key == "aufrufe"]
    assert "Hafen" in {part.name for part in calls.parts}


def test_what_happened_between_the_periods_is_not_new(morning: Morning) -> None:
    morning.claude.now = QUIET.end + 90 * MINUTE
    morning.spiel.calls("zwischen", "Bash")
    morning.spiel.ends("zwischen", "Zu spät", failed=True)
    evening = Period(QUIET.begin + 240 * MINUTE, QUIET.end + 240 * MINUTE)
    failures = morning.examiner().compare(PROJECT, QUIET, evening).failures
    assert {each.text: each.change.value for each in failures} == {
        "Zu spät": "wieder da",
        "Zeile #: Klammer fehlt": "weg",
    }


def test_the_report_in_english(morning: Morning) -> None:
    """Dieselben Zahlen, nur anders geschrieben. Felder und feste Werte in JSON bleiben."""
    report = morning.examiner().report(PROJECT, BUSY, WORDS)
    comparison = morning.examiner().compare(PROJECT, QUIET, BUSY, WORDS)
    assert report_as_markdown(report, Language.ENGLISH) == golden("bericht.en.md")
    assert report_as_json(report, Language.ENGLISH) == golden("bericht.en.json")
    assert comparison_as_markdown(comparison, Language.ENGLISH) == golden("vergleich.en.md")
    found = json.loads(comparison_as_json(comparison, Language.ENGLISH))
    german = json.loads(golden("vergleich.json"))
    for name in ("fehler", "aenderung_in_prozent"):
        assert found[name] == german[name]


@pytest.mark.parametrize(
    ("language", "everyone", "unknown", "no_text", "why"),
    [
        (Language.GERMAN, "alle", "unbekannt", "(ohne Text)", "ohne Namen."),
        (Language.ENGLISH, "everyone", "unknown", "(no text)", "no name."),
    ],
)
def test_names_nobody_gave_are_in_the_language_of_the_report(
    morning: Morning, language: Language, everyone: str, unknown: str, no_text: str, why: str
) -> None:
    """Ein Branch, der „alle“ heißt, bleibt, wie er ist."""
    morning.claude.now = BUSY.begin
    morning.spiel.sends("an-alle", "*", "Hallo")
    morning.spiel.sends("ins-leere", "uds:/fort", "Hallo")
    morning.spiel.calls("leer", "Bash")
    morning.spiel.ends("leer", "", failed=True)
    morning.grafik.answers({"type": "text", "text": "Hm"}, model="", usage={"output_tokens": 1})
    report = morning.examiner().report(PROJECT, BUSY)
    [commits] = [each for each in report.figures if each.key == "commits"]
    renamed = replace(commits, parts=(Part("alle", 2),))
    figures = tuple(renamed if each is commits else each for each in report.figures)
    text = report_as_markdown(replace(report, figures=figures), language)
    for row in (
        f"| Spiel → {everyone} | 1 |",
        f"| Spiel → {unknown} | 1 |",
        f"| {no_text} | 1 |",
        "| alle | 2 |",
    ):
        assert row in text
    [model] = [each for each in map(speaking(language), report.warnings) if "Opus" in each]
    assert model.endswith(why)
    found = json.loads(report_as_json(report, language))
    assert no_text in [each["text"] for each in found["fehler"]]
    names = [each["name"] for each in found["zahlen"]["nachrichten"]["teile"]]
    assert {f"Spiel → {everyone}", f"Spiel → {unknown}"} <= set(names)
