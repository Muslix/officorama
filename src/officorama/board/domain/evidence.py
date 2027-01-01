"""Was das Büro beim Abgeben nachsieht (docs/adr/0090-abgeben-mit-nachweis.md).

Was fehlt, hält die Karte auf, bis es da ist oder die Sitzung einen Grund nennt. Was das Büro nicht
weiß, hält niemanden auf, steht aber an der Karte.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from enum import StrEnum

from officorama.board.domain.handing_in import HandedIn
from officorama.shared.language import Sentence, sentence

NAMED = 3
"""So viele Dateien oder Befehle nennt ein Satz."""


class Lack(StrEnum):
    """Die Werte stehen so in der Schnittstelle (docs/spec.md, Abschnitt 5) und am Board."""

    COMMIT = "commit"
    UNCOMMITTED = "nicht_committet"
    PUSH = "push"
    COMMAND = "befehl"
    PROOF = "pruefung"


class Doubt(StrEnum):
    """Was sich nicht nachsehen ließ. Die Werte stehen ebenso in der Schnittstelle."""

    GIT = "git"
    SHARED = "geteilt"
    """Im Ordner liegt Uncommittetes, aber dort arbeiten auch andere."""
    COMMANDS = "befehle"
    MERGED = "hereingeholt"
    """Seit sie die Karte nahm, kamen Commits nur per Merge dazu, und niemand weiß, von wem."""


@dataclass(frozen=True, slots=True)
class Made:
    commit: str
    title: str


@dataclass(frozen=True, slots=True)
class Around:
    """Was nur das Büro über eine Sitzung weiß, nicht ihr Werkzeug."""

    commands: tuple[str, ...] = ()
    """Was im Hintergrund noch läuft."""
    shared: bool = False
    """Im selben Ordner arbeitet noch jemand."""


@dataclass(frozen=True, slots=True)
class Seen:
    """Was Git und das Büro über die Arbeit an einer Karte sagen."""

    handed: HandedIn | None = None
    made: tuple[Made, ...] = ()
    """Die neuesten Commits, das Neueste zuerst."""
    commits: int = 0
    files: int = 0
    unpushed: bool = False
    """Ohne Gegenstelle gibt es nichts zu pushen."""
    uncommitted: tuple[str, ...] = ()
    """Nur, was in einem Ordner liegt, in dem allein sie baut."""
    shared: bool = False
    """Uncommittetes liegt auch, wo andere arbeiten: Es kann von ihnen sein."""
    merged: bool = False
    """Die Commits kamen nur per Merge herein, ein eigener ist nicht dabei."""
    silent: bool = False
    """Git antwortete auf mindestens eine Frage nicht."""
    commands: tuple[str, ...] | None = ()
    """`None`: Das Büro ist zu oder hat eben nicht hingesehen."""


@dataclass(frozen=True, slots=True)
class Evidence:
    """Der Nachweis an der Karte, für den, der prüft."""

    proof: str = ""
    """Wie geprüft wurde, in den Worten der Sitzung."""
    reason: str = ""
    """Warum es ohne das geht, was in `lacks` steht."""
    lacks: tuple[Lack, ...] = ()
    doubts: tuple[Doubt, ...] = ()
    made: tuple[Made, ...] = ()
    commits: int = 0
    files: int = 0


def lacks_in(seen: Seen, proof: str, before: HandedIn | None) -> tuple[Lack, ...]:
    """`before` ist, was von der Karte schon abgegeben war. Steht darin ein Commit, gibt es einen
    zu ihr; schwieg Git damals, sagt es nichts."""
    return tuple(_lacks(seen, proof, before))


def _lacks(seen: Seen, proof: str, before: HandedIn | None) -> Iterator[Lack]:
    known = seen.handed or (before and before.tip)
    if not (known or seen.merged or seen.silent):
        yield Lack.COMMIT
    if seen.uncommitted:
        yield Lack.UNCOMMITTED
    if seen.unpushed:
        yield Lack.PUSH
    if seen.commands:
        yield Lack.COMMAND
    if not proof:
        yield Lack.PROOF


def evidence_of(seen: Seen, lacks: tuple[Lack, ...], proof: str, reason: str) -> Evidence:
    """Fehlt nichts, braucht es auch keinen Grund."""
    return Evidence(
        proof,
        reason if lacks else "",
        lacks,
        tuple(_doubts(seen)),
        seen.made,
        seen.commits,
        seen.files,
    )


def _doubts(seen: Seen) -> Iterator[Doubt]:
    if seen.silent:
        yield Doubt.GIT
    if seen.shared:
        yield Doubt.SHARED
    if seen.commands is None:
        yield Doubt.COMMANDS
    if seen.merged:
        yield Doubt.MERGED


_MISSING = {
    Lack.COMMIT: "evidence.miss_commit",
    Lack.PUSH: "evidence.miss_push",
    Lack.PROOF: "evidence.miss_proof",
}


def missing(lack: Lack, seen: Seen) -> Sentence:
    """Genau das, was fehlt, für die Sitzung."""
    if lack is Lack.UNCOMMITTED:
        return sentence("evidence.miss_uncommitted", files=_named(seen.uncommitted))
    if lack is Lack.COMMAND:
        return sentence("evidence.miss_command", commands=_named(seen.commands or ()))
    return sentence(_MISSING[lack])


_WITHOUT = {
    Lack.COMMIT: "evidence.without_commit",
    Lack.UNCOMMITTED: "evidence.without_clean",
    Lack.PUSH: "evidence.without_push",
    Lack.COMMAND: "evidence.without_quiet",
    Lack.PROOF: "evidence.without_proof",
}
_UNSURE = {
    Doubt.GIT: "evidence.unsure_git",
    Doubt.SHARED: "evidence.unsure_shared",
    Doubt.COMMANDS: "evidence.unsure_commands",
    Doubt.MERGED: "evidence.unsure_merged",
}


def shown(evidence: Evidence) -> Iterator[Sentence]:
    """Der Nachweis in Sätzen, für den Prüfer."""
    if evidence.commits:
        yield sentence("evidence.size", commits=evidence.commits, files=evidence.files)
    if evidence.proof:
        yield sentence("evidence.proof", text=evidence.proof)
    for lack in evidence.lacks:
        yield sentence(_WITHOUT[lack])
    if evidence.reason:
        yield sentence("evidence.reason", text=evidence.reason)
    for doubt in evidence.doubts:
        yield sentence(_UNSURE[doubt])


def _named(names: tuple[str, ...]) -> str:
    return ", ".join(names[:NAMED]) + (" …" if len(names) > NAMED else "")
