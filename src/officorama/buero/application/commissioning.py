"""Der Nutzer gibt etwas in Auftrag, und die Leitung erfährt davon
(docs/adr/0082-auftraege.md)."""

from collections.abc import Callable
from threading import Lock

from officorama.board.application.answers import commission_back_letter, commission_letter
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER
from officorama.board.domain.commission import Progress
from officorama.buero.application.boards import Boards
from officorama.buero.application.commands import Commands
from officorama.buero.application.lead_post import LeadPost, Told
from officorama.buero.domain.readings import People


class Commissioning:
    def __init__(self, boards: Boards, commands: Commands, people: Callable[[], People]) -> None:
        self._boards = boards
        self._post = LeadPost(commands, people, boards.language_of)
        self._one_by_one = Lock()
        """Abschicken und gleich zurückziehen: Der zweite Schritt muss den Brief kennen."""

    async def write(self, office: str, text: str) -> tuple[Progress, Told]:
        """Er gilt immer. Ist die Leitung nicht zu erreichen, liest sie ihn im Einstieg und unter
        ihren Aufgaben."""

        def written(board: Board) -> tuple[Progress, Told]:
            with self._one_by_one:
                number = board.commissions.write(office, text, USER)
                progress = board.commissions.look(office, number)
                return progress, self._tell(office, progress)

        return await self._boards.change(office, written)

    async def hide(self, office: str, number: int, *, hidden: bool) -> tuple[Progress, Told | None]:
        """`None`: Die Leitung geht es nichts an, denn sie hat ihn schon aufgeteilt, oder sie hatte
        noch nichts davon gelesen."""

        def done(board: Board) -> tuple[Progress, Told | None]:
            with self._one_by_one:
                is_new = board.commissions.hide(office, number, USER, hidden=hidden)
                progress = board.commissions.look(office, number)
                if not is_new or progress.commission.split is not None:
                    return progress, None
                if not hidden:
                    return progress, self._tell(office, progress)
                if self._post.took_back(office, number):
                    return progress, None
                return progress, self._post.write(office, number, commission_back_letter(number))

        return await self._boards.change(office, done)

    def _tell(self, office: str, progress: Progress) -> Told:
        commission = progress.commission
        return self._post.write(office, commission.number, commission_letter(commission))
