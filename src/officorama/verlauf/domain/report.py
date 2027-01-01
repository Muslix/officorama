"""Der Bericht: Zahlen mit dem Satz, wie sie gezählt wurden. Er urteilt nicht."""

from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from enum import StrEnum

from officorama.shared.language import Sentence, sentence, together
from officorama.verlauf.domain.directory import Directory
from officorama.verlauf.domain.failures import FailureChange
from officorama.verlauf.domain.messages import Message
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.tally import Counts, SessionCount

FEW_CALLS = 100
"""Darunter verschiebt ein einzelner Vorfall jede Quote stark."""


class Unit(StrEnum):
    """Die Werte stehen in JSON und in jeder abgelegten Runde, in jeder Sprache gleich."""

    COUNT = "Anzahl"  # kein Text: Wert der Schnittstelle.
    SECONDS = "Sekunden"
    TOKENS = "Tokens"
    PERCENT = "Prozent"


@dataclass(frozen=True, slots=True)
class Part:
    name: str
    value: float


SESSION = sentence("figure.session")
PAIR = sentence("figure.pair")
ARROW = " → "
"""Zwischen Absender und Empfänger im Namen eines Teils."""


@dataclass(frozen=True, slots=True)
class Wording:
    """Wie eine Zahl heißt und wie sie gezählt wurde."""

    title: Sentence
    counted: Sentence
    """Ein Satz: So wurde gezählt."""
    split_by: Sentence | None = None
    """Wonach ihre Teile aufgeteilt sind, zum Beispiel „Sitzung“ oder „Branch“."""


@dataclass(frozen=True, slots=True)
class Figure:
    key: str
    value: float | None
    """`None` heißt unbekannt, nicht 0."""
    wording: Wording
    unit: Unit = Unit.COUNT
    has_quota: bool = True
    """Ob es sie je 100 Aufrufe gibt. Ohne Quote sähe ein langer Tag wie ein schlechter aus."""
    parts: tuple[Part, ...] = ()


@dataclass(frozen=True, slots=True)
class Report:
    project: str
    period: Period
    transcripts: int
    """So viele Protokolle haben Einträge aus dem Zeitraum."""
    rows: int
    """So viele Zeilen darin zählten mit."""
    figures: tuple[Figure, ...]
    failures: tuple[tuple[str, int], ...]
    """Fehlertexte ohne Zahlen, der häufigste zuerst."""
    warnings: tuple[Sentence, ...]

    def value(self, key: str) -> float | None:
        return next(figure.value for figure in self.figures if figure.key == key)

    def quota(self, figure: Figure) -> float | None:
        """Je 100 Aufrufe. `None`, wenn das nichts bedeutet oder es keine Aufrufe gibt."""
        if not figure.has_quota or figure.value is None:
            return None
        calls = self.value(CALLS)
        return figure.value / calls * 100 if calls else None


@dataclass(frozen=True, slots=True)
class Comparison:
    before: Report
    after: Report
    failures: tuple[FailureChange, ...]


def change_in_percent(before: float | None, after: float | None) -> float | None:
    """`None`, wenn es vorher nichts gab: Dann sagen nur die beiden Werte etwas."""
    if not before or after is None:
        return None
    return 100 * (after - before) / before


CALLS = "aufrufe"
GODOT = "godot_zeit"
BLENDER = "blender_zeit"


def _program(name: str) -> Wording:
    return Wording(
        sentence("figure.program", program=name),
        sentence("figure.program_counted", program=name),
        SESSION,
    )


WORDINGS: Mapping[str, Wording] = {
    "nachrichten": Wording(sentence("figure.messages"), sentence("figure.messages_counted"), PAIR),
    "commits": Wording(
        sentence("figure.commits"), sentence("figure.commits_counted"), sentence("figure.branch")
    ),
    "gemeinsame_dateien": Wording(
        sentence("figure.shared_files"),
        sentence("figure.shared_files_counted"),
        sentence("figure.file"),
    ),
    CALLS: Wording(sentence("figure.calls"), sentence("figure.calls_counted"), SESSION),
    "gescheitert": Wording(sentence("figure.failed"), sentence("figure.failed_counted"), SESSION),
    "laengste_fehlerreihe": Wording(
        sentence("figure.failed_in_a_row"), sentence("figure.failed_in_a_row_counted"), SESSION
    ),
    "wiederholungen": Wording(
        sentence("figure.repeated"), sentence("figure.repeated_counted"), SESSION
    ),
    "zusammenfassungen": Wording(
        sentence("figure.compactions"), sentence("figure.compactions_counted"), SESSION
    ),
    "zusammenfassungen_mitten": Wording(
        sentence("figure.compactions_mid_task"),
        sentence("figure.compactions_mid_task_counted"),
        SESSION,
    ),
    "wartezeit": Wording(sentence("figure.waited"), sentence("figure.waited_counted"), SESSION),
    "offene_rueckfragen": Wording(
        sentence("figure.unanswered"), sentence("figure.unanswered_counted"), SESSION
    ),
    "offene_wartezeit": Wording(
        sentence("figure.waiting"), sentence("figure.waiting_counted"), SESSION
    ),
    "korrigiert": Wording(
        sentence("figure.corrected"), sentence("figure.corrected_counted"), SESSION
    ),
    "abgebrochen": Wording(
        sentence("figure.interrupted"), sentence("figure.interrupted_counted"), SESSION
    ),
    "verbrauch": Wording(sentence("figure.usage"), sentence("figure.usage_counted"), SESSION),
    "neu_eingelesen": Wording(
        sentence("figure.reread"), sentence("figure.reread_counted"), SESSION
    ),
    "anteil_neu_eingelesen": Wording(
        sentence("figure.reread_share"), sentence("figure.reread_share_counted")
    ),
    "antworten": Wording(sentence("figure.answers"), sentence("figure.answers_counted"), SESSION),
    "eingabe": Wording(sentence("figure.input"), sentence("figure.input_counted"), SESSION),
    "cache_schreiben": Wording(
        sentence("figure.cache_written"), sentence("figure.cache_written_counted"), SESSION
    ),
    "cache_lesen": Wording(sentence("figure.cache_read"), sentence("figure.unweighted"), SESSION),
    "ausgabe": Wording(sentence("figure.output"), sentence("figure.unweighted"), SESSION),
    GODOT: _program("Godot"),
    BLENDER: _program("Blender"),
    "buero_lief": Wording(sentence("figure.office_ran"), sentence("figure.office_ran_counted")),
}
"""Zu jeder Zahl, die in jedem Bericht steht. So findet auch eine abgelegte Runde ihre Worte."""

type _Value = Callable[[SessionCount], float]


def _by_session(
    counts: Counts, directory: Directory, value: _Value, largest: bool = False
) -> tuple[Part, ...]:
    """Heißen zwei Sitzungen gleich, etwa nach `/clear`, sind sie eine Zeile."""
    found: defaultdict[str, list[float]] = defaultdict(list)
    for session, count in counts.sessions.items():
        found[directory.name(session)].append(value(count))
    combine = max if largest else sum
    return parts((name, combine(values)) for name, values in found.items())


def parts(found: Iterable[tuple[str, float]]) -> tuple[Part, ...]:
    """Ohne Nullen, das Größte vorn."""
    kept = (Part(name, value) for name, value in found if value)
    return tuple(sorted(kept, key=lambda part: (-part.value, part.name)))


def session_figures(counts: Counts, directory: Directory) -> tuple[Figure, ...]:
    """Was in den Protokollen je Sitzung steht."""

    def summed(
        key: str,
        value: _Value,
        *,
        unit: Unit = Unit.COUNT,
        has_quota: bool = True,
    ) -> Figure:
        shares = _by_session(counts, directory, value)
        total = sum(part.value for part in shares)
        return Figure(key, total, WORDINGS[key], unit, has_quota, shares)

    longest = _by_session(counts, directory, lambda each: each.longest_failure, largest=True)
    reread = sum(each.reread for each in counts.sessions.values())
    spent = sum(each.weighted for each in counts.sessions.values())
    return (
        summed(CALLS, lambda each: each.calls, has_quota=False),
        summed("gescheitert", lambda each: each.failed),
        Figure(
            "laengste_fehlerreihe",
            max((part.value for part in longest), default=0),
            WORDINGS["laengste_fehlerreihe"],
            has_quota=False,
            parts=longest,
        ),
        summed("wiederholungen", lambda each: each.repeated),
        summed("zusammenfassungen", lambda each: each.compactions),
        summed("zusammenfassungen_mitten", lambda each: each.compactions_mid_task),
        summed("wartezeit", lambda each: each.waited, unit=Unit.SECONDS),
        summed("offene_rueckfragen", lambda each: each.unanswered, has_quota=False),
        summed("offene_wartezeit", lambda each: each.waiting, unit=Unit.SECONDS, has_quota=False),
        summed("korrigiert", lambda each: each.corrected),
        summed("abgebrochen", lambda each: each.interrupted),
        summed("verbrauch", lambda each: each.weighted, unit=Unit.TOKENS),
        summed("neu_eingelesen", lambda each: each.reread, unit=Unit.TOKENS),
        Figure(
            "anteil_neu_eingelesen",
            100 * reread / spent if spent else None,
            WORDINGS["anteil_neu_eingelesen"],
            Unit.PERCENT,
            has_quota=False,
        ),
        summed("antworten", lambda each: each.answers),
        summed("eingabe", lambda each: each.tokens.input, unit=Unit.TOKENS),
        summed("cache_schreiben", lambda each: each.tokens.cache_write, unit=Unit.TOKENS),
        summed("cache_lesen", lambda each: each.tokens.cache_read, unit=Unit.TOKENS),
        summed("ausgabe", lambda each: each.tokens.output, unit=Unit.TOKENS),
    )


def message_figures(found: Iterable[Message], words: Iterable[str]) -> tuple[Figure, ...]:
    pairs: defaultdict[str, int] = defaultdict(int)
    with_word: dict[str, int] = dict.fromkeys(words, 0)
    total = any_word = 0
    for message in found:
        total += 1
        pairs[f"{message.sender}{ARROW}{message.recipient}"] += 1
        text = message.text.casefold()
        said = [word for word in with_word if word.casefold() in text]
        any_word += bool(said)
        for word in said:
            with_word[word] += 1
    every = Figure("nachrichten", total, WORDINGS["nachrichten"], parts=parts(pairs.items()))
    quoted = together((sentence("figure.quoted", word=word) for word in with_word), "source.comma")
    if quoted is None:
        return (every,)
    return (
        every,
        Figure(
            "nachrichten_mit_wort",
            any_word,
            Wording(
                sentence("figure.with_word", words=quoted),
                sentence("figure.with_word_counted"),
                sentence("figure.word"),
            ),
            parts=tuple(Part(word, number) for word, number in with_word.items()),
        ),
    )


def warnings(figures: Iterable[Figure]) -> tuple[Sentence, ...]:
    """Was man wissen muss, bevor man eine Quote liest."""
    values: Mapping[str, float | None] = {figure.key: figure.value for figure in figures}
    calls = values[CALLS] or 0
    if calls >= FEW_CALLS:
        return ()
    return (sentence("numbers.few_calls", calls=round(calls), few=FEW_CALLS),)
