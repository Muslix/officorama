"""„Dafür jemanden starten“: eine frische Sitzung für eine Karte, in ihrem eigenen Ordner
(docs/adr/0083-eigener-ordner-je-karte.md)."""

from collections.abc import Callable, Generator
from contextlib import contextmanager, suppress

from officorama.board.application.delivering import Delivering
from officorama.board.domain.actors import Actor
from officorama.board.domain.dispatch import Ready
from officorama.board.domain.refusals import BoardError
from officorama.buero.application.starting import Starting
from officorama.buero.domain.commits import card_of_branch
from officorama.buero.domain.dispatching import crew_in
from officorama.buero.domain.enlisting import NotStartableError, branch_for
from officorama.buero.domain.offers import crew_of
from officorama.buero.domain.readings import Office, People, Teams
from officorama.buero.ports.grounds import Grounds
from officorama.git.domain.ground import Ground
from officorama.shared.language import sentence, speaking
from officorama.shared.roles import as_here, is_examiner


class Enlisting:
    """Aus jedem Thread."""

    def __init__(
        self,
        starting: Starting,
        delivering: Delivering,
        grounds: Grounds,
        people: Callable[[], People],
        teams: Callable[[], Teams],
        changed: Callable[[], None],
    ) -> None:
        self._starting = starting
        self._delivering = delivering
        self._grounds = grounds
        self._people = people
        self._teams = teams
        self._changed = changed

    def start(self, office: str, number: int, *, anyway: bool = False) -> None:
        """Wirft, was `Starting.start` wirft, dazu `NotStartableError` und `GroundError`. Dann ist
        niemand gestartet, und die Karte ist so frei wie vorher."""
        place = self._starting.place(office)
        card = self._card(office, number)
        role = self._role(place, card)
        # Vor dem Anlegen: Will der Nutzer es doch nicht, soll nichts davon übrig sein.
        self._starting.ask_first(office, role, anyway=anyway)
        given: list[str] = []
        try:
            with self._ground(place, card) as ground:

                def give(person: str, name: str) -> None:
                    # Erst der Eintrag, dann die Nachricht (ADR 0050).
                    me = Actor(person, name, role)
                    crew = (*crew_in(office, self._people()), me)
                    if not self._delivering.deliver(office, number, me, crew):
                        raise NotStartableError
                    given.append(person)

                self._starting.start_apart(
                    office, role, ground.begins, _task(place, card, ground), give, anyway=anyway
                )
        except Exception:
            for person in given:
                with suppress(BoardError):  # Dann holt sie das Zustellen nach zwei Minuten zurück.
                    self._delivering.withdrawn(office, number, person)
            raise
        finally:
            self._changed()

    def _card(self, office: str, number: int) -> Ready:
        ready = self._delivering.look(office).ready
        card = next((each for each in ready if each.number == number), None)
        if card is None or card.checking:
            raise NotStartableError
        return card

    def _role(self, office: Office, card: Ready) -> str:
        """Für wen die Karte ist, so wie die Rolle in diesem Büro heißt."""
        meant = card.meant_for
        if meant is None or meant.person is not None or is_examiner(meant.name):
            raise NotStartableError
        crew = crew_of(office, self._teams().get(office.id))
        # Ihr Name kann aus einem Büro mit der anderen Sprache sein.
        return as_here(meant.name, [row.role for row in crew.rows]) or meant.name

    @contextmanager
    def _ground(self, office: Office, card: Ready) -> Generator[Ground]:
        def mine(branch: str) -> bool:
            return card_of_branch(branch) == card.number

        used = self._starting.used_folders()
        ground = self._grounds.lay(office.folder, branch_for(card.number, card.title), mine, used)
        try:
            yield ground
        except Exception:
            self._grounds.clear(ground)
            raise


def _task(office: Office, card: Ready, ground: Ground) -> str:
    say = speaking(office.language)
    build = sentence("dispatch.to_build", number=str(card.number), title=card.title)
    apart = sentence("enlist.own_folder", branch=ground.branch)
    return f"{say(build)}\n\n{say(apart)}"
