"""Der Nutzer entscheidet über Ideen, und die Leitung erfährt, was daraus wird
(docs/adr/0051-ideen-entscheiden.md)."""

from collections.abc import Callable
from threading import Lock

from officorama.board.application.answers import idea_back_letter, idea_letter
from officorama.board.application.board import Board, CardDetail
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Card, Column
from officorama.board.domain.rules import Decision
from officorama.buero.application.boards import Boards
from officorama.buero.application.commands import Commands
from officorama.buero.application.lead_post import LeadPost, Told
from officorama.buero.domain.readings import People


class Deciding:
    def __init__(self, boards: Boards, commands: Commands, people: Callable[[], People]) -> None:
        self._boards = boards
        self._post = LeadPost(commands, people, boards.language_of)
        self._one_by_one = Lock()
        """„Machen“ und gleich zurück: Der zweite Schritt muss den Brief des ersten kennen."""

    async def decide(
        self, office: str, number: int, decision: Decision, remark: str
    ) -> tuple[CardDetail, Told | None]:
        """`None`: Die Leitung geht es nichts an. Die Entscheidung gilt immer, auch wenn die Leitung
        nicht zu erreichen ist: Dann liegt die Karte bei ihr unter „Noch nicht verteilt“."""

        def decided(board: Board) -> tuple[CardDetail, Told | None]:
            with self._one_by_one:
                before = board.card(office, number).card
                is_new = board.decide(office, number, decision, remark, USER)
                detail = board.card(office, number)
                if not is_new:
                    return detail, None
                return detail, self._tell(office, before, detail.card, remark)

        return await self._boards.change(office, decided)

    def _tell(self, office: str, before: Card, card: Card, remark: str) -> Told | None:
        if card.column is Column.NEXT:
            return self._post.write(office, card.number, idea_letter(card, remark))
        if before.column is not Column.NEXT or self._post.took_back(office, card.number):
            return None
        return self._post.write(office, card.number, idea_back_letter(card))
