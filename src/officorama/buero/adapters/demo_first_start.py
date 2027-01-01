"""Der erste Start in der Vorführung (`--erster-start`): alles da, oder eines fehlt."""

from enum import StrEnum

from officorama.buero.adapters.demo_offices import DemoOffices
from officorama.buero.ports.first_start import FirstStart, Surroundings, System
from officorama.steuerung.domain.readiness import Readiness, SignIn


class Lacks(StrEnum):
    """Was auf dem erfundenen PC noch fehlt."""

    NOTHING = "bereit"
    CLAUDE = "ohne-claude"
    SIGN_IN = "ohne-anmeldung"
    FOLDERS = "ohne-ordner"
    """Claude Code lief hier noch nie, also gibt es nichts vorzuschlagen."""


_THERE = Surroundings(
    System.WINDOWS,
    reads=r"C:\Users\Beispiel\.claude",
    keeps=r"C:\Users\Beispiel\AppData\Local\Officorama",
)


class DemoFirstStart(FirstStart):
    def __init__(self, offices: DemoOffices, lacks: Lacks | None) -> None:
        self._offices = offices
        self._lacks = lacks

    @property
    def surroundings(self) -> Surroundings:
        return _THERE

    def never_opened(self) -> bool:
        return self._offices.never_opened

    def claude(self) -> Readiness:
        missing = self._lacks in (Lacks.CLAUDE, Lacks.SIGN_IN)
        return Readiness(
            self._lacks is not Lacks.CLAUDE, SignIn.MISSING if missing else SignIn.THERE
        )
