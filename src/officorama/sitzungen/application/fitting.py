"""Prüft, ob wir eine neuere Version von Claude Code noch verstehen. Liest nur, ruft nie Claude."""

from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, field

from officorama.shared.language import sentence
from officorama.sitzungen.domain.fit import (
    Finding,
    Fit,
    Part,
    Sample,
    is_newer,
    judge,
    newest,
)
from officorama.sitzungen.domain.session import Session
from officorama.sitzungen.ports.probe import Probe


@dataclass(frozen=True, slots=True)
class Check:
    version: str | None = None
    newer: bool = False
    """Es läuft eine neuere Version, vielleicht nur in fremden Projekten."""
    sessions: tuple[Session, ...] = ()
    """Nur die mit einer neueren Version."""
    samples: Mapping[str, Sample] = field(default_factory=dict[str, Sample])
    findings: tuple[Finding, ...] = ()


class Fitting:
    """Ruft immer derselbe Thread."""

    def __init__(self, probe: Probe) -> None:
        self._probe = probe
        self._before: frozenset[Finding] = frozenset()

    def look(self, sessions: Sequence[Session], ours: Collection[str], complete: bool) -> Check:
        """`ours`: die Kennungen der Sitzungen, die in einem Büro sitzen. Protokolle anderer
        Projekte gehen uns nichts an. `complete`: siehe `Running`."""
        newer = [session for session in sessions if is_newer(session.version)]
        # Ohne Ordner gehört sie in kein Büro, und genau das wäre der Befund.
        checked = tuple(each for each in newer if each.id in ours or not each.folder)
        samples = {
            each.id: sample
            for each in checked
            if each.id in ours and (sample := self._probe.sample(each))
        }
        findings = list(judge(checked, samples))
        if newer and not complete:
            findings.append(Finding(Part.STATES, sentence("fit.entry_unreadable")))
        return Check(newest(sessions), bool(newer), checked, samples, tuple(findings))

    def settle(self, check: Check, more: Sequence[Finding] = ()) -> Fit:
        """Was schon beim vorigen Mal so war. Beim Start einer Sitzung ist vieles noch halb da."""
        found = dict.fromkeys((*check.findings, *more))
        settled = tuple(finding for finding in found if finding in self._before)
        self._before = frozenset(found)
        return Fit(check.version, check.newer, settled, looked=bool(check.sessions))
