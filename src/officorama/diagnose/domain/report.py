"""Der Bericht zum Weitergeben, als Markdown.

Er nennt nur, was hier aufgezählt ist. Texte aus Gesprächen, Nachrichten und Rollen, Kennwörter und
der Name des Nutzers kommen darin nicht vor (ADR 0045).
"""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime

from officorama.diagnose.domain.discretion import discreet, without_user
from officorama.diagnose.domain.trouble import Crash, Fault, Trouble
from officorama.diagnose.domain.use import OwnUse
from officorama.shared.language import Say, Sentence, in_words, sentence

UNKNOWN = "–"


@dataclass(frozen=True, slots=True)
class SourceRow:
    name: str | Sentence
    hint: str | Sentence | None
    """Was fehlt; `None`, wenn alles lesbar ist."""
    read: datetime | None
    """Wann die letzte Lesung fertig war, ob gut oder nicht."""
    seconds: float | None
    """So lange dauerte sie."""


@dataclass(frozen=True, slots=True)
class Fact:
    name: Sentence
    value: str | Sentence


@dataclass(frozen=True, slots=True)
class Report:
    at: datetime
    own_version: str
    claude_version: str
    tested: str
    system: str
    use: OwnUse
    findings: Sequence[Sentence]
    crash: Crash | None
    sources: Sequence[SourceRow]
    troubles: Sequence[Trouble]
    settings: Sequence[Fact]

    def written(self, say: Say, user: str) -> str:
        return without_user("\n".join(self._lines(say)), user) + "\n"

    def _lines(self, say: Say) -> Iterator[str]:
        yield "# " + say(sentence("report.title"))
        yield ""
        for fact in self._facts():
            yield _fact(fact, say)
        if self.crash:
            yield from _heading("report.crash", say)
            yield from _crash(self.crash, say)
        if self.findings:
            yield from _heading("report.findings", say)
            for finding in self.findings:
                yield f"- {_plainly(finding, say)}"
        yield from _heading("report.sources", say)
        for row in self.sources:
            yield _source(row, say)
        yield from _heading("report.troubles", say)
        if not self.troubles:
            yield "- " + say(sentence("report.none"))
        for trouble in self.troubles:
            times = f" ({trouble.count}×)" if trouble.count > 1 else ""
            yield f"- {_time(trouble.last)}{times} {_plainly(trouble.said, say)}"
            yield from _fault(trouble.fault)
        yield from _heading("report.settings", say)
        for fact in self.settings:
            yield _fact(fact, say)

    def _facts(self) -> Iterator[Fact]:
        yield Fact(sentence("report.at"), _time(self.at))
        yield Fact(sentence("report.own_version"), self.own_version or UNKNOWN)
        about = sentence("report.claude", version=self.claude_version, tested=self.tested)
        yield Fact(sentence("report.claude_version"), about)
        yield Fact(sentence("report.system"), self.system)
        values = f"{self.use.cpu:.1f} % CPU, {self.use.ram_mb} MB RAM"
        yield Fact(sentence("report.own_use"), values)
        yield Fact(sentence("report.running_since"), _time(self.use.since))


def _heading(key: str, say: Say) -> tuple[str, str, str]:
    return "", f"## {say(sentence(key))}", ""


def _fact(fact: Fact, say: Say) -> str:
    return f"- {say(fact.name)}: {in_words(fact.value, say)}"


def _crash(crash: Crash, say: Say) -> Iterator[str]:
    yield _fact(Fact(sentence("report.crash_began"), _time(crash.began)), say)
    at = _time(crash.at) if crash.at else sentence("report.crash_unseen")
    yield _fact(Fact(sentence("report.crash_at"), at), say)
    yield from _fault(crash.fault)


def _source(row: SourceRow, say: Say) -> str:
    state = _plainly(row.hint, say) if row.hint else say(sentence("report.source_fine"))
    when = _time(row.read) if row.read else UNKNOWN
    took = UNKNOWN if row.seconds is None else f"{row.seconds * 1000:.0f} ms"
    return f"- {in_words(row.name, say)}: {state} · {when} · {took}"


def _fault(fault: Fault) -> Iterator[str]:
    """Was zuerst dasteht, ist die Stelle, an der es geschah."""
    if fault.kind:
        yield f"  - {fault.kind}"
    for place in reversed(fault.places):
        yield f"  - `{place}`"


def _plainly(text: str | Sentence, say: Say) -> str:
    return in_words(discreet(text), say)


def _time(at: datetime) -> str:
    return at.isoformat(" ", "seconds")
