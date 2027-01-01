"""Frühere Fassungen einer Datei und solche, die es erst in einem anderen Branch gibt."""

from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath

from officorama.mediathek.domain.details import Made


@dataclass(frozen=True, slots=True)
class Step:
    """Was ein Commit an einer Datei änderte. Ein leerer Inhalt heißt: Da gab es sie nicht."""

    before: str
    """So hieß sie davor, meist wie danach."""
    path: str
    old: str
    new: str
    """Kennungen des Inhalts."""


@dataclass(frozen=True, slots=True)
class Changed:
    """Ein Commit und was er an den Dateien eines Eintrags änderte."""

    made: Made
    steps: tuple[Step, ...]

    @property
    def only_moved(self) -> bool:
        """Danach sieht alles aus wie davor."""
        return all(step.old == step.new for step in self.steps)


@dataclass(frozen=True, slots=True)
class Version:
    made: Made
    """Der letzte Commit, der diese Fassung ausmacht."""
    commit: str
    """Hier ist sie zu lesen: bei einem Branch sein letzter Commit."""
    path: str
    """So heißt dort, wonach gefragt war."""
    branch: str | None = None


@dataclass(frozen=True, slots=True)
class Past:
    earlier: tuple[Version, ...] = ()
    """Die neueste zuerst, ohne die, die jetzt im Ordner liegt."""
    branches: tuple[Version, ...] = ()
    """Neuere aus offenen Branches."""


def renamed(path: str, before: str, after: str) -> str:
    """Wie `path` hieß, als `after` noch `before` hieß. Zieht die JSON eines Sprites um, ziehen
    seine Bögen mit: `rover/rover.json` und `rover/rover_walk.png`."""
    if before == after:
        return path
    old, new = PurePosixPath(before), PurePosixPath(after)
    each = PurePosixPath(path)
    name = each.name
    if name.casefold().startswith(new.stem.casefold()):
        name = old.stem + name[len(new.stem) :]
    return str(old.parent / name)


def names_of_old(path: str, history: Iterable[Changed]) -> tuple[str, ...]:
    """Alle Namen, die diese Datei je hatte, der jetzige zuerst."""
    names = [path]
    for commit in history:
        names += [step.before for step in commit.steps if step.before not in names]
    return tuple(names)


def committed(path: str, history: Sequence[Changed], whole: Sequence[Changed]) -> Iterator[Version]:
    """Jede Fassung, auch die von jetzt. `history` sind die Commits dieser einen Datei, auch unter
    früheren Namen, `whole` die aller Dateien ihres Eintrags; beide das Neueste zuerst."""
    steps = {commit.made.commit: step for commit in history for step in commit.steps}
    for commit in whole:
        step = steps.get(commit.made.commit)
        if step and not step.new:  # Hier gab es sie nicht, davor vielleicht schon.
            path = step.before
            continue
        if not commit.only_moved:
            yield Version(commit.made, commit.made.commit, path)
        if step:
            path = step.before
            if not step.old:
                return


def newer_in(
    branch: str, tip: str, made: Made, steps: Iterable[Step], known: Collection[str], anchor: str
) -> Version | None:
    """Ob ein Branch an diesen Dateien etwas hat, das es hier noch nie gab. Wurde er per Squash
    übernommen, steht sein Inhalt längst in der Geschichte (`known`)."""
    found = list(steps)
    if not any(step.new and step.new not in known for step in found):
        return None
    path = next((step.path for step in found if step.before == anchor), anchor)
    return Version(made, tip, path, branch)


def with_docs(version: Version, docs: Sequence[str]) -> Version:
    return replace(version, made=replace(version.made, docs=tuple(docs)))
