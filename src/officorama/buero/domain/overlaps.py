"""Wer mit wem zusammenstößt (docs/adr/0030-ueberschneidungen.md).

Git sagt, wo zwei offene Branches zusammenstoßen und welche Dateien noch offen sind. Hier kommt
dazu, wer dort arbeitet und welche Dateien ohnehin alle ändern.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from fnmatch import fnmatchcase

from officorama.buero.domain.commits import inside, is_working_there, seated
from officorama.buero.domain.readings import Checkout, Checkouts, Office, Person
from officorama.git.domain.repository import Strand, Worktree
from officorama.shared.language import Sentence, sentence

SHARED_FILES = ("docs/team/", "docs/STATUS.md")
"""Diese ändern alle ständig. Der Nutzer kann je Büro andere nennen."""
SHOWN = 5
"""So viele Dateien nennt das Büro höchstens."""


@dataclass(frozen=True, slots=True)
class Party:
    """Wer auf der einen Seite steht: eine Person oder, wo das niemand sicher weiß, ihr Branch."""

    strand: Strand
    person: Person | None
    in_main_folder: bool = False
    present: bool = False
    """Dort läuft gerade eine Sitzung, auch im Hauptordner. Eine abgelöste arbeitet nicht mehr."""

    @property
    def key(self) -> str:
        """Bleibt gleich, wenn dort jemand anderes weiterarbeitet oder umbenannt wird."""
        return self.strand.branch or self.strand.worktree or ""

    @property
    def name(self) -> str | Sentence:
        branch, worktree = self.strand.branch, self.strand.worktree
        if self.person and branch:
            return sentence("overlap.person_on_branch", name=self.person.name, branch=branch)
        if self.person:
            return self.person.name
        if branch:
            return sentence("overlap.branch", branch=branch)
        if self.in_main_folder:
            return sentence("overlap.main_folder")
        return sentence("overlap.worktree", worktree=Worktree(worktree or "").name)


@dataclass(frozen=True, slots=True)
class Clash:
    one: Party
    other: Party
    files: tuple[str, ...]
    """Vom Ordner des Projekts aus gesehen, sortiert. Leer, wenn nur Uncommittetes dieselbe Datei
    trifft und nicht auf beiden Seiten jemand da ist: Das ist keine Warnung, aber noch dasselbe
    Paar."""
    certain: bool = False
    """Git meldet für alle diese Dateien einen Konflikt. Sonst ändern sie nur beide."""

    @property
    def key(self) -> tuple[str, str]:
        """Dasselbe Paar, egal in welcher Reihenfolge Git es nennt."""
        first, second = sorted((self.one.key, self.other.key))
        return first, second


@dataclass(frozen=True, slots=True)
class SharedWork:
    """Aus der Sicht einer Person: wer außer ihr dieselben Dateien ändert."""

    other: Party
    files: tuple[str, ...]


def clashes(office: Office, checkout: Checkout, people: Iterable[Person]) -> tuple[Clash, ...]:
    """`people` dürfen auch aus anderen Büros sein."""
    repository = checkout.repository
    here = [person for person in people if person.office == office.id]
    rules = SHARED_FILES if office.shared_files is None else office.shared_files
    found: list[Clash] = []
    for overlap in repository.overlaps:
        conflicts, uncommitted = (
            frozenset(file for file in files if not is_shared(file, rules))
            for files in (overlap.conflicts, overlap.uncommitted)
        )
        if conflicts or uncommitted:
            one, other = (
                _party(strand, repository.worktrees, here)
                for strand in (overlap.one, overlap.other)
            )
            if not (one.present and other.present):
                uncommitted = frozenset[str]()
            files = tuple(sorted(conflicts | uncommitted))
            certain = overlap.tried and uncommitted <= conflicts
            found.append(Clash(one, other, files, certain))
    return tuple(found)


def by_office(
    offices: Iterable[Office], checkouts: Checkouts, people: Sequence[Person]
) -> dict[str, tuple[Clash, ...]]:
    """Ein Büro, dessen Git wir nicht kennen, fehlt."""
    return {
        office.id: clashes(office, checkout, people)
        for office in offices
        if (checkout := checkouts.get(office.id))
    }


def shared_work(person: Person, found: Iterable[Clash]) -> tuple[SharedWork, ...]:
    return tuple(
        SharedWork(other, clash.files)
        for clash in found
        if clash.files
        for one, other in ((clash.one, clash.other), (clash.other, clash.one))
        if one.person and one.person.id == person.id
    )


def listed(files: Sequence[str]) -> str | Sentence:
    """Höchstens fünf beim Namen, dann nur noch die Zahl."""
    names = ", ".join(files[:SHOWN])
    more = len(files) - SHOWN
    return sentence("overlap.files_and_more", files=names, count=more) if more > 0 else names


def _party(strand: Strand, worktrees: Sequence[Worktree], people: Sequence[Person]) -> Party:
    place = next((each for each in worktrees if each.folder == strand.worktree), None)
    if place is None:
        return Party(strand, None)
    # Im Hauptordner arbeiten oft mehrere, dort wäre jeder Name geraten.
    there = inside(place, worktrees, people)
    return Party(
        strand,
        there[0] if len(there) == 1 else None,
        in_main_folder=place.main,
        present=any(map(is_working_there, seated(place, worktrees, people))),
    )


def is_shared(file: str, rules: Iterable[str]) -> bool:
    return any(_meets(file.casefold(), rule.replace("\\", "/").casefold()) for rule in rules)


def _meets(file: str, rule: str) -> bool:
    """`*` steht für alles. Endet die Angabe mit `/`, ist der ganze Ordner gemeint; ohne `/` gilt
    sie in jedem Ordner."""
    pattern = rule.replace("[", "[[]") + ("*" if rule.endswith("/") else "")
    return fnmatchcase(file if "/" in rule else file.rsplit("/", 1)[-1], pattern)
