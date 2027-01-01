"""Der Nutzer startet Sitzungen, setzt beendete fort und holt ihr Fenster nach vorn."""

from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from datetime import datetime
from typing import Protocol

from officorama.board.domain.actors import Actor
from officorama.buero.domain.starting import Earlier
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.slim import Extra


class Starts(Protocol):
    def running(self) -> Collection[str]:
        """Kennungen aller Sitzungen, die gerade laufen. Wirft `UnclearSessionsError`, wenn
        vielleicht eine fehlt."""
        ...

    def earlier(self, folder: str, team: Collection[str] = ()) -> Iterable[Earlier]:
        """Was in diesem Ordner und seinen Worktrees schon lief, das Neueste zuerst.

        Auch laufende sind dabei. Es fehlt, wessen Ordner nicht mehr da ist. `team` nennt die
        Rollen des Büros: Auch an ihnen zeigt der Name einer Sitzung, wer sie war.
        """
        ...

    def start(
        self,
        office: str,
        folder: str,
        model: ModelChoice,
        name: str | None = None,
        resume: str | None = None,
        role: str | None = None,
        task: str | None = None,
        assignment: str = "",
        relieves: Sequence[Actor] = (),
        kept: Collection[Extra] | None = None,
        foresee: Callable[[str], None] = lambda _: None,
    ) -> None:
        """Ohne `name` heißt die Sitzung, wie sie heißt. `resume` ist die Kennung einer beendeten.
        Mit `task` beginnt sie gleich zu arbeiten, sonst wartet sie auf eine Eingabe. Wartet am
        Board eine Antwort des Nutzers auf sie oder ihre Rolle, liest sie sie gleich.
        `assignment` hat der Nutzer geschrieben. Es kommt als seine Nachricht an, nie im Befehl.
        Mit `kept` ist es eine schlanke Sitzung, und nur das bleibt an; ohne lädt sie alles.

        An das Board von `office` kommt sie als die Person, der ihr Gespräch gehört. Was alle aus
        `relieves` dort in Arbeit haben, ist dann ihres. `foresee` bekommt vorher ihre Kennung:
        Was dort für ihren Einstieg geschieht, liest sie gleich beim Start.

        Wirft `StillRunningError`, `WindowOpenError`, `UnclearSessionsError`, `NoClaudeError`,
        `NetworkFolderError`, `BoardError` oder `OSError`; dann ist nichts gestartet.
        """
        ...

    def expected(self, office: str, role: str) -> datetime | None:
        """Wann das Büro mit dieser Rolle zuletzt jemanden startete, auch vor seinem Neustart."""
        ...

    def waiting(self, before: datetime) -> Mapping[str, str]:
        """Je Person ihr Ordner: Wer vor `before` in einem gewöhnlichen Fenster neu begann und sich
        noch nie meldete, während es offen ist. Vielleicht wartet dort noch eine Frage."""
        ...

    def board_command(self, office: str, person: str, session: str, role: str | None) -> str:
        """Der Befehl, mit dem diese Sitzung im Terminal weitermacht und das Board dazubekommt.
        Wirft `OSError`, wenn sich der Zugang nicht speichern lässt."""
        ...

    def show(self, session: str) -> bool:
        """`True`, wenn in diesem Fenster noch eine andere Sitzung läuft. Wirft `NoWindowError`."""
        ...
