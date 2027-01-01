"""Aufräumen: Was wird nicht gebraucht, was gibt es doppelt, was fehlt? Nur auf Knopfdruck, denn
dafür liest das Büro den ganzen Code des Projekts. Geändert wird dabei nichts."""

from collections import defaultdict
from collections.abc import Collection, Iterator, Mapping, Sequence
from hashlib import sha256

from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.credits import credited
from officorama.mediathek.domain.findings import (
    Finding,
    Survey,
    finding_id,
    large,
    names_of,
    nowhere,
    same_size,
    sorted_findings,
    twice,
    uncredited,
    unused,
    without_layer,
)
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.mentions import Mentions, references, uid_in
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import GoneError, UnknownMediumError
from officorama.mediathek.ports.project import Found, Project

LARGEST_TEXT = 8_000_000
"""Bytes je Datei. Größer ist nur, was ein Programm schrieb."""
MOST_TEXT = 300_000_000
"""Bytes insgesamt."""
CHUNK = 1_048_576


class Tidying:
    """Aus jedem Thread. `place` ist der Ordner eines Projekts."""

    def __init__(self, browsing: Browsing) -> None:
        self._browsing = browsing
        self._seen: dict[str, Mapping[str, str]] = {}
        """Je Projekt die Befunde, die die Seite kennt: Kennung und Schlüssel."""

    def look(self, place: str, order: Order) -> Survey:
        """Liest alles, auch was für den Nutzer in Ordnung ist. Wirft `UnreadableError`."""
        survey = _survey(*self._browsing.fresh(place, order), order)
        self._seen[place] = {finding.id: finding.key for finding in survey.findings}
        return survey

    def key(self, place: str, order: Order, finding: str) -> str:
        """Zu einer Kennung, wie der Befund in den Einstellungen steht. Wirft
        `UnknownMediumError`."""
        settled = {finding_id(key): key for key in order.settled}
        key = settled.get(finding) or self._seen.get(place, {}).get(finding)
        if key is None:
            raise UnknownMediumError
        return key


def _survey(project: Project, found: Found, library: Library, order: Order) -> Survey:
    entries = list(library.entries.values())
    written = project.written(order)
    mentions = Mentions(name for entry in entries for name in names_of(entry))
    described = {entry.description.path: entry for entry in entries if entry.description}
    lacking: dict[str, Finding | None] = {}
    named: dict[str, set[str]] = defaultdict(set)
    left, has_code, complete = MOST_TEXT, False, written.complete and found.complete
    for file in written.texts:
        if file.size > min(LARGEST_TEXT, left):
            complete = False
            continue
        if (text := _text(project, file, order)) is None:
            continue
        left -= file.size
        entry = described.get(file.path)
        mentions.read(file.path, text, describes=entry is not None)
        for path in references(file.path, text):
            named[path].add(file.path)
        if entry:
            lacking[entry.id] = without_layer(entry, text)
        elif not file.path.casefold().endswith((".md", ".json")):
            has_code = True
    for entry in entries:
        if entry.id not in lacking:
            text = _text(project, entry.description, order) if entry.description else None
            lacking[entry.id] = without_layer(entry, text)
    incomplete = [finding for finding in lacking.values() if finding]
    findings = [
        *(_unused(project, entries, mentions, order) if has_code else ()),
        *twice(entries, _contents(project, same_size(entries), order)),
        *large(library),
        *incomplete,
        *nowhere(_lost(project, named, written.media), incomplete),
        *uncredited(library, _credited(project, found, order)),
    ]
    return Survey(sorted_findings(findings), has_code, complete)


def _unused(
    project: Project, entries: Sequence[Entry], mentions: Mentions, order: Order
) -> Iterator[Finding]:
    """Was der Name nicht verrät, verrät vielleicht noch die `uid` von Godot."""

    def by_uid(path: str) -> bool:
        note = project.at(f"{path}.import")
        text = _text(project, note, order) if note else None
        uid = uid_in(text) if text else None
        return uid is not None and mentions.knows_uid(uid)

    for finding in unused(entries, mentions, order):
        if not (mentions.any_uid and any(by_uid(path) for path in finding.paths)):
            yield finding


def _contents(project: Project, files: Sequence[File], order: Order) -> Mapping[str, str]:
    contents: dict[str, str] = {}
    for file in files:
        try:
            with project.open(file, order).data as data:
                digest = sha256()
                while chunk := data.read(CHUNK):
                    digest.update(chunk)
        except GoneError, OSError:
            continue
        contents[file.path] = digest.hexdigest()
    return contents


def _lost(
    project: Project, named: Mapping[str, set[str]], media: Collection[str]
) -> Mapping[str, set[str]]:
    """Was es davon nirgends gibt. Ein Pfad zählt von irgendwo im Projekt: Wo der Ordner des Spiels
    beginnt, weiß das Büro nicht."""
    by_name: dict[str, list[str]] = defaultdict(list)
    for path in media:
        by_name[path.casefold().rpartition("/")[2]].append(f"/{path.casefold()}")

    def there(path: str, those: set[str]) -> bool:
        wanted = f"/{path.casefold()}"
        if any(each.endswith(wanted) for each in by_name.get(wanted.rpartition("/")[2], ())):
            return True
        # Auch, was Git ignoriert, etwa weil es erst beim Bauen entsteht.
        folders = {folder for each in those for folder in _above(each)}
        return any(project.at(f"{folder}{path}") for folder in folders)

    return {path: those for path, those in named.items() if not there(path, those)}


def _above(path: str) -> Iterator[str]:
    """`a/b/`, `a/` und nichts für `a/b/c.gd`."""
    while path:
        path = path.rpartition("/")[0]
        yield f"{path}/" if path else ""


def _credited(project: Project, found: Found, order: Order) -> frozenset[str]:
    listed: set[str] = set()
    for each in found.credits:
        if text := _text(project, each, order):
            listed |= credited(found.files, each, text)
    return frozenset(listed)


def _text(project: Project, file: File, order: Order) -> str | None:
    """`None`, wenn sie inzwischen weg ist oder sich nicht lesen lässt."""
    try:
        with project.open(file, order).data as data:
            return data.read(LARGEST_TEXT).decode("utf-8-sig", errors="replace")
    except GoneError, OSError:
        return None
