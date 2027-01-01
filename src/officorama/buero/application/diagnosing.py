"""Die Ansicht „Diagnose“: was nicht stimmt, warum, und ein Bericht zum Weitergeben (ADR 0045)."""

from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime

from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.source_names import source_name
from officorama.buero.domain.state import Pulse
from officorama.diagnose.application.diagnostics import Diagnostics
from officorama.diagnose.domain.discretion import without_user
from officorama.diagnose.domain.report import Fact, Report, SourceRow
from officorama.diagnose.domain.trouble import Crash, Trouble
from officorama.diagnose.domain.use import OwnUse
from officorama.shared.language import Language, Say, Sentence, sentence
from officorama.sitzungen.domain.fit import TESTED, Fit


@dataclass(frozen=True, slots=True)
class Diagnosis:
    at: datetime
    own_version: str
    fit: Fit
    use: OwnUse
    crash: Crash | None
    pulses: tuple[Pulse, ...]
    troubles: tuple[Trouble, ...]


class Diagnosing:
    """Alles hier fragt Windows oder Git und wartet: nur aus einem eigenen Thread."""

    def __init__(
        self,
        diagnostics: Diagnostics,
        version: Callable[[], str],
        offices: Callable[[], Offices],
        fit: Callable[[], Fit],
        pulses: Callable[[], tuple[Pulse, ...]],
        in_background: Callable[[], bool] | None,
        now: Callable[[], datetime],
    ) -> None:
        self._diagnostics = diagnostics
        self._version = version
        self._offices = offices
        self._fit = fit
        self._pulses = pulses
        self._in_background = in_background
        self._now = now

    def look(self, pulses: tuple[Pulse, ...]) -> Diagnosis:
        return Diagnosis(
            at=self._now(),
            own_version=self._version(),
            fit=self._fit(),
            use=self._diagnostics.use(),
            crash=self._diagnostics.crash,
            pulses=pulses,
            troubles=self._diagnostics.troubles(),
        )

    def pulses(self) -> tuple[Pulse, ...]:
        """Nur aus der Schleife, in der die Quellen laufen: Sie misst mit deren Uhr."""
        return self._pulses()

    def report(self, pulses: tuple[Pulse, ...], language: Language, say: Say) -> str:
        seen = self.look(pulses)
        report = Report(
            at=seen.at,
            own_version=seen.own_version,
            claude_version=seen.fit.version or "–",
            tested=TESTED,
            system=self._diagnostics.system,
            use=seen.use,
            findings=tuple(finding.what for finding in seen.fit.findings),
            crash=seen.crash,
            sources=tuple(
                SourceRow(source_name(each.status.name), each.status.hint, each.read, each.seconds)
                for each in seen.pulses
            ),
            troubles=seen.troubles,
            settings=tuple(self._settings(language)),
        )
        return report.written(say, self._diagnostics.user)

    def page_failed(self, kind: str, message: str, stack: str) -> None:
        self._diagnostics.page_failed(kind, message, stack)

    def _settings(self, language: Language) -> Iterator[Fact]:
        yield Fact(sentence("report.language"), language.value)
        if self._in_background:
            yield Fact(sentence("report.in_background"), _yes(self._in_background()))
        for office in self._offices():
            yield Fact(sentence("report.office"), _office(office, self._diagnostics.user))


def _yes(value: bool) -> Sentence:
    return sentence("report.yes") if value else sentence("report.no")


def _office(office: Office, user: str) -> Sentence:
    """Zahlen und Schalter. Namen von Rollen und ihre Aufgaben schrieb jemand selbst. Aus dem Ordner
    geht der Nutzer schon hier: Im fertigen Satz ist nicht mehr zu sehen, wo ein Name endet."""
    everyone = office.models.everyone
    return sentence(
        "report.office_facts",
        folder=without_user(office.folder, user),
        found=_yes(office.found),
        model=f"{everyone.model}/{everyone.effort}",
        models=len(office.models.roles),
        slim=_yes(office.slim.on),
        copy=_yes(office.copy),
        squads=len(office.squads),
        roles=len(office.roles.own),
    )
