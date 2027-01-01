"""Zählt für den Prüfer, was in einem Zeitraum geschah, oder vergleicht zwei Zeiträume.

Protokolle und Git sind immer die Quelle, damit es auch für Zeiten stimmt, in denen das Büro nicht
lief. Nur die Rechenzeit der Programme kennt allein das Büro.
"""

import contextlib
from collections import defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.shared.language import Sentence, sentence, together
from officorama.sitzungen.domain.events import Entry, Titled, ToolFinished
from officorama.sitzungen.domain.tokens import NAMELESS
from officorama.verlauf.domain.directory import Directory
from officorama.verlauf.domain.failures import changes, most_frequent, without_numbers
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import HistoryError
from officorama.verlauf.domain.report import (
    BLENDER,
    GODOT,
    WORDINGS,
    Comparison,
    Figure,
    Report,
    Unit,
    message_figures,
    parts,
    session_figures,
    warnings,
)
from officorama.verlauf.domain.tally import Tally
from officorama.verlauf.ports.sources import (
    Archive,
    Chronicle,
    Repository,
    RepositoryError,
    SessionList,
    Transcript,
    Watched,
)

SEEN_BEFORE = timedelta(days=30)
"""So weit vor dem ersten Zeitraum suchen wir einen Fehler, der „wieder da“ ist. Länger hebt Claude
Code Protokolle nicht auf."""


@dataclass(slots=True)
class _Read:
    """Was beim Lesen der Protokolle auffiel."""

    directory: Directory
    rows: int = 0
    understood: int = 0
    unreadable: int = 0

    def warnings(self) -> Iterable[Sentence]:
        if self.unreadable:
            yield sentence("numbers.unreadable", number=str(self.unreadable))
        if self.rows and not self.understood:
            yield sentence("numbers.not_understood")


class Examiner:
    def __init__(
        self,
        archive: Archive,
        sessions: SessionList,
        repository: Repository,
        chronicle: Chronicle,
        now: Callable[[], datetime],
    ) -> None:
        self._archive = archive
        self._sessions = sessions
        self._repository = repository
        self._chronicle = chronicle
        self._now = now

    def report(self, project: str, period: Period, words: Sequence[str] = ()) -> Report:
        tally = Tally(period)
        read = self._read(project, [tally])
        return self._report(project, tally, read, words)

    def compare(
        self, project: str, before: Period, after: Period, words: Sequence[str] = ()
    ) -> Comparison:
        tallies = [Tally(before), Tally(after)]
        read = self._read(project, tallies)
        old, new = (self._report(project, tally, read, words) for tally in tallies)
        failed_before, failed_after = (tally.failures for tally in tallies)
        unseen = failed_after.keys() - failed_before.keys()
        earlier = set[str]()
        if unseen:  # Auch, was zwischen den beiden Zeiträumen geschah, ist nicht neu.
            known = Period(before.begin - SEEN_BEFORE, after.begin)
            earlier = self._failures_in(project, known)
        return Comparison(old, new, changes(failed_before, failed_after, earlier))

    def _read(self, project: str, tallies: Sequence[Tally]) -> _Read:
        read = _Read(Directory(self._sessions.sessions()))
        begin = min(tally.period.begin for tally in tallies)
        for transcript in self._archive.transcripts(project):
            # Auch in einem alten Protokoll kann eine Rückfrage stehen, die noch offen ist.
            rows = transcript.rows() if transcript.written >= begin else transcript.reaching_on()
            try:
                self._read_one(transcript, rows, tallies, read)
            except OSError:
                read.unreadable += 1
        return read

    def _read_one(
        self,
        transcript: Transcript,
        rows: Iterable[Sequence[Entry] | None],
        tallies: Sequence[Tally],
        read: _Read,
    ) -> None:
        counting = [tally.transcript(transcript.session, transcript.helper) for tally in tallies]
        try:
            for row in rows:
                read.rows += 1
                read.understood += row is not None
                for entry in row or ():
                    if isinstance(entry, Titled):
                        read.directory.titled(transcript.session, entry.title, entry.chosen)
                for each in counting:
                    each.add_row(row or ())
        finally:
            for each in counting:
                each.close()

    def _failures_in(self, project: str, period: Period) -> set[str]:
        found: set[str] = set()
        transcripts = self._archive.transcripts(project)
        for transcript in (each for each in transcripts if each.written >= period.begin):
            with contextlib.suppress(OSError):  # Gemeldet hat es schon `_read`.
                found.update(
                    without_numbers(entry.error)
                    for row in transcript.failures()
                    for entry in row or ()
                    if isinstance(entry, ToolFinished) and entry.failed and entry.at in period
                )
        return found

    def _report(self, project: str, tally: Tally, read: _Read, words: Sequence[str]) -> Report:
        period = tally.period
        counts = tally.counts(read.directory)
        in_git, hints = self._from_git(period)
        try:
            measured = _programs(self._chronicle.watched(project, period))
        except HistoryError as error:
            measured = _programs(None)
            hints.append(sentence("numbers.no_running_time", why=error.why))
        figures = (
            *message_figures(counts.messages, words),
            *in_git,
            *session_figures(counts, read.directory),
            *measured,
        )
        if not tally.transcripts:
            hints.append(sentence("numbers.no_transcript"))
        hints += read.warnings()
        if period.end > self._now():
            hints.append(sentence("numbers.not_over"))
        nameless = sentence("numbers.nameless")
        models = (nameless if each == NAMELESS else each for each in counts.unknown_models)
        if names := together(models, "source.comma"):
            hints.append(sentence("numbers.unknown_model", names=names))
        return Report(
            project=project,
            period=period,
            transcripts=tally.transcripts,
            rows=tally.rows,
            figures=figures,
            failures=most_frequent(counts.failures),
            warnings=(*warnings(figures), *hints),
        )

    def _from_git(self, period: Period) -> tuple[tuple[Figure, ...], list[Sentence]]:
        missing: defaultdict[str | Sentence, list[_Name]] = defaultdict(list)

        def ask[T](what: _Name, question: Callable[[], T]) -> T | None:
            try:
                return question()
            except RepositoryError as error:
                missing[error.why].append(what)
                return None

        repository = self._repository
        commits = ask(_COMMITS, lambda: dict(repository.commits(period)))
        shared = ask(
            _FILES,
            lambda: {
                f"{each.path} ({', '.join(each.branches)})": len(each.branches)
                for each in repository.shared_files(period.end)
            },
        )
        hints = [
            sentence("numbers.missing", what=_listed(what), why=why)
            for why, what in missing.items()
        ]

        return (
            Figure(
                "commits",
                None if commits is None else sum(commits.values()),
                WORDINGS["commits"],
                parts=parts((commits or {}).items()),
            ),
            Figure(
                "gemeinsame_dateien",
                None if shared is None else len(shared),
                WORDINGS["gemeinsame_dateien"],
                has_quota=False,
                parts=parts((shared or {}).items()),
            ),
        ), hints


type _Name = tuple[Sentence, Sentence]
"""Was fehlt: wie es am Anfang eines Satzes heißt und wie mitten darin."""

_COMMITS: _Name = (sentence("numbers.commits"), sentence("numbers.commits"))
_FILES: _Name = (sentence("numbers.files_first"), sentence("numbers.files"))


def _listed(names: Sequence[_Name]) -> str | Sentence:
    """„Commits, Aufgaben und gemeinsame Dateien“."""
    (first, _), *others = names
    if not others:
        return first
    *between, (_, last) = others
    before = together((first, *(name for _, name in between)), "source.comma")
    return sentence("numbers.and", one=before or first, other=last)


def _programs(watched: Watched | None) -> tuple[Figure, ...]:
    seconds = watched.seconds if watched else None

    def running(key: str, program: str) -> Figure:
        found = parts(
            (each.person, each.seconds)
            for each in (watched.programs if watched else ())
            if each.program == program
        )
        total = sum(part.value for part in found) if seconds else None
        return Figure(key, total, WORDINGS[key], Unit.SECONDS, parts=found)

    return (
        running(GODOT, "Godot"),
        running(BLENDER, "Blender"),
        Figure("buero_lief", seconds, WORDINGS["buero_lief"], Unit.SECONDS, has_quota=False),
    )
