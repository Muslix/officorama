"""Der Bericht als Markdown, zum Lesen für die Prüfer-Sitzung und den Nutzer."""

from collections.abc import Iterable, Sequence
from datetime import timedelta

from officorama.shared.language import Language, Sentence, Value, in_words, sentence, speaking
from officorama.shared.moments import full_clock_of
from officorama.verlauf.application.as_json import KeptFigure, read_numbers
from officorama.verlauf.application.names import called, failure
from officorama.verlauf.domain.failures import Change
from officorama.verlauf.domain.report import (
    SESSION,
    Comparison,
    Report,
    Unit,
    change_in_percent,
)
from officorama.verlauf.ports.storage import Round

SHOWN_FAILURES = 20
SHOWN_PARTS = 30
SHOWN_ROUNDS = 8
NONE = "–"

_CHANGES = {
    Change.NEW: sentence("numbers.new"),
    Change.BACK: sentence("numbers.back"),
    Change.STAYED: sentence("numbers.stayed"),
    Change.GONE: sentence("numbers.gone"),
}


def report_as_markdown(report: Report, language: Language) -> str:
    return _Paper(language).report(report)


def comparison_as_markdown(comparison: Comparison, language: Language) -> str:
    return _Paper(language).comparison(comparison)


def rounds_as_markdown(rounds: Sequence[Round], language: Language) -> str:
    """Eine Spalte je Runde, die neueste rechts. Neben der Summe steht ihre Quote."""
    return _Paper(language).rounds(rounds)


class _Paper:
    def __init__(self, language: Language) -> None:
        self._language = language
        self._say = speaking(language)
        self._numbers = Numbers(language)

    def report(self, report: Report) -> str:
        amount, quota = self._numbers.amount, self._numbers.quota
        return _joined(
            *self._head("numbers.title", level=1, span=self._span(report)),
            self._fact("numbers.project", report.project),
            self._fact("numbers.transcripts", self._read(report)),
            "",
            *_notes(map(self._say, report.warnings)),
            *self._head("numbers.all"),
            *_table(
                (
                    self._words("numbers.number"),
                    self._words("numbers.value"),
                    self._words("numbers.per_calls"),
                    self._words("numbers.counted"),
                ),
                (
                    (
                        self._say(figure.wording.title),
                        amount(figure.value, figure.unit),
                        quota(report.quota(figure), figure.unit),
                        self._say(figure.wording.counted),
                    )
                    for figure in report.figures
                ),
            ),
            *self._sessions(report),
            *self._other_parts(report),
            *self._failures(report),
        )

    def comparison(self, comparison: Comparison) -> str:
        before, after = comparison.before, comparison.after
        numbers = self._numbers
        both = self._words("numbers.read_both", before=self._read(before), after=self._read(after))
        old_and_new = (self._words("numbers.before"), self._words("numbers.after"))
        same, back = self._words("numbers.same_failure"), self._words("numbers.back_means")
        return _joined(
            *self._head("numbers.compared", level=1),
            self._fact("numbers.before", self._span(before)),
            self._fact("numbers.after", self._span(after)),
            self._fact("numbers.project", after.project),
            self._fact("numbers.transcripts", both),
            "",
            *_notes(self._words("numbers.about_before", warning=each) for each in before.warnings),
            *_notes(self._words("numbers.about_after", warning=each) for each in after.warnings),
            *self._head("numbers.all"),
            self._words("numbers.rates_first"),
            "",
            *_table(
                (
                    self._words("numbers.number"),
                    *old_and_new,
                    self._words("numbers.change"),
                    self._words("numbers.per_calls"),
                    self._words("numbers.counted"),
                ),
                (
                    (
                        self._say(new.wording.title),
                        numbers.amount(old.value, old.unit),
                        numbers.amount(new.value, new.unit),
                        numbers.change(old.value, new.value, new.unit),
                        numbers.quotas(before.quota(old), after.quota(new), new.unit),
                        self._say(new.wording.counted),
                    )
                    for old, new in zip(before.figures, after.figures, strict=True)
                ),
            ),
            *self._head("numbers.failures"),
            f"{same} {back}",
            "",
            *_table(
                (self._words("numbers.status"), *old_and_new, self._words("numbers.text")),
                (
                    (
                        self._say(_CHANGES[each.change]),
                        numbers.written(each.before),
                        numbers.written(each.after),
                        in_words(failure(each.text), self._say),
                    )
                    for each in comparison.failures[:SHOWN_FAILURES]
                ),
            ),
            *self._left_out(len(comparison.failures), SHOWN_FAILURES),
        )

    def rounds(self, rounds: Sequence[Round]) -> str:
        kept = [
            (each, read_numbers(each.numbers, self._language)) for each in rounds if each.numbers
        ]
        kept = kept[-SHOWN_ROUNDS:]
        if not kept:
            return _joined(self._words("numbers.no_round"))
        titles = {key: found.title for _, numbers in kept for key, found in numbers.items()}
        ends = (
            self._words("numbers.round", number=str(each.number), end=full_clock_of(each.end))
            for each, _ in kept
        )
        return _joined(
            *self._head("numbers.rounds", level=1),
            self._words("numbers.in_brackets"),
            "",
            *_table(
                (self._words("numbers.number"), *ends),
                (
                    (title, *(self._kept(numbers.get(key)) for _, numbers in kept))
                    for key, title in titles.items()
                ),
            ),
        )

    def _words(self, key: str, **values: Value) -> str:
        return self._say(sentence(key, **values))

    def _head(self, key: str, level: int = 2, **values: Value) -> Iterable[str]:
        return (f"{'#' * level} {self._words(key, **values)}", "")

    def _fact(self, key: str, value: str) -> str:
        return f"- **{self._words(key)}:** {value}"

    def _kept(self, found: KeptFigure | None) -> str:
        if found is None:
            return NONE  # Diese Zahl gab es damals noch nicht.
        shown = self._numbers.amount(found.value, found.unit)
        if found.per_calls is None:
            return shown
        return f"{shown} ({self._numbers.quota(found.per_calls, found.unit)})"

    def _read(self, report: Report) -> str:
        return self._words("numbers.read", transcripts=report.transcripts, rows=report.rows)

    def _sessions(self, report: Report) -> Iterable[str]:
        """Eine Zeile je Sitzung, eine Spalte je Zahl."""
        figures = [
            figure
            for figure in report.figures
            if figure.wording.split_by == SESSION and figure.parts
        ]
        names = sorted({part.name for figure in figures for part in figure.parts})
        if not names:
            return
        values = {
            (figure.key, part.name): part.value for figure in figures for part in figure.parts
        }
        yield from self._head("numbers.by_session")
        yield self._words("numbers.same_name")
        yield ""
        yield from _table(
            (self._words("numbers.number"), *(called(name, SESSION, self._say) for name in names)),
            (
                (
                    self._say(figure.wording.title),
                    *(
                        self._numbers.amount(values.get((figure.key, name), 0), figure.unit)
                        for name in names
                    ),
                )
                for figure in figures
            ),
        )

    def _other_parts(self, report: Report) -> Iterable[str]:
        for figure in report.figures:
            split_by = figure.wording.split_by
            if figure.parts and split_by and split_by != SESSION:
                yield f"## {self._say(figure.wording.title)}"
                yield ""
                yield from _table(
                    (self._say(split_by), self._words("numbers.count")),
                    (
                        (
                            called(part.name, split_by, self._say),
                            self._numbers.amount(part.value, figure.unit),
                        )
                        for part in figure.parts[:SHOWN_PARTS]
                    ),
                )
                yield from self._left_out(len(figure.parts), SHOWN_PARTS)

    def _failures(self, report: Report) -> Iterable[str]:
        if report.failures:
            yield from self._head("numbers.failures")
            yield self._words("numbers.same_failure")
            yield ""
            yield from _table(
                (self._words("numbers.text"), self._words("numbers.count")),
                (
                    (in_words(failure(text), self._say), self._numbers.written(number))
                    for text, number in report.failures[:SHOWN_FAILURES]
                ),
            )
            yield from self._left_out(len(report.failures), SHOWN_FAILURES)

    def _left_out(self, number: int, shown: int) -> Iterable[str]:
        if number > shown:
            yield self._words("numbers.more", number=str(number - shown))
            yield ""

    def _span(self, report: Report) -> str:
        period = report.period
        return self._words(
            "numbers.span",
            begin=full_clock_of(period.begin),
            end=full_clock_of(period.end),
            length=self._length(period.length),
        )

    def _length(self, length: timedelta) -> str | Sentence:
        days, rest = divmod(round(length.total_seconds() / 60), 24 * 60)
        parts = [self._words("numbers.days", count=days)] if days else []
        parts += [
            f"{number} {unit}" for number, unit in ((rest // 60, "h"), (rest % 60, "min")) if number
        ]
        return " ".join(parts) or sentence("numbers.under_a_minute")


class Numbers:
    """Schreibt Zahlen, wie man sie in der Sprache des Berichts liest."""

    def __init__(self, language: Language) -> None:
        self._language = language
        self._say = speaking(language)

    def amount(self, value: float | None, unit: Unit) -> str:
        if value is None:
            return self._say(sentence("numbers.unknown"))
        if unit is Unit.SECONDS:
            return _duration(value)
        return (
            self._percent(self.written(value, 1)) if unit is Unit.PERCENT else self.written(value)
        )

    def quota(self, value: float | None, unit: Unit) -> str:
        if value is None:
            return NONE
        if unit is Unit.SECONDS:
            return _duration(value)
        return self.written(value, 0 if value >= 100 else 1)

    def quotas(self, before: float | None, after: float | None, unit: Unit) -> str:
        if before is None and after is None:
            return NONE
        shown = f"{self.quota(before, unit)} → {self.quota(after, unit)}"
        change = change_in_percent(before, after)
        return shown if change is None else f"{shown} ({self._percent(self._signed(change))})"

    def change(self, before: float | None, after: float | None, unit: Unit) -> str:
        """War es vorher 0, sagen die beiden Werte daneben schon alles."""
        if unit is Unit.PERCENT:
            if before is None or after is None:
                return NONE
            return self._say(sentence("numbers.points", number=self._signed(after - before)))
        change = change_in_percent(before, after)
        return NONE if change is None else self._percent(self._signed(change))

    def written(self, value: float, digits: int = 0) -> str:
        """Auf Deutsch 1.234,5, auf Englisch 1,234.5."""
        text = f"{value:,.{digits}f}"
        if self._language is Language.GERMAN:
            return text.translate(str.maketrans(",.", ".,"))
        return text

    def _percent(self, number: str) -> str:
        return self._say(sentence("numbers.percent", number=number))

    def _signed(self, value: float) -> str:
        text = self.written(abs(value), 0 if abs(value) >= 10 else 1)
        if not text.strip("0.,"):
            return "±0"
        return f"{'+' if value > 0 else '−'}{text}"


def _joined(*lines: str) -> str:
    return "\n".join(lines).rstrip() + "\n"


def _notes(warnings: Iterable[str]) -> Iterable[str]:
    for warning in warnings:
        yield f"> {warning}"
        yield ""


def _table(head: Sequence[str], rows: Iterable[Sequence[str]]) -> Iterable[str]:
    yield _line(head)
    yield _line(["---"] * len(head))
    for row in rows:
        yield _line(row)
    yield ""


def _line(cells: Iterable[str]) -> str:
    return "| " + " | ".join(" ".join(cell.split()).replace("|", "\\|") for cell in cells) + " |"


def _duration(seconds: float) -> str:
    whole = round(seconds)
    if whole < 60:
        return f"{whole} s"
    minutes = round(whole / 60)
    return f"{minutes} min" if minutes < 60 else f"{minutes // 60} h {minutes % 60} min"
