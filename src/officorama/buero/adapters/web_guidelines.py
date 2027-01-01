"""`…/regeln`: die Arbeitsregeln in der Ansicht „Team“. Jede Antwort ist alles, wie es danach
dasteht (docs/adr/0078-arbeitsregeln-am-board.md)."""

from collections.abc import Callable

from fastapi import APIRouter
from pydantic import BaseModel

from officorama.board.application.board import Board
from officorama.board.domain.actors import USER
from officorama.board.domain.rule import Decision
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_guidelines import rulebook_as_json, story_as_json
from officorama.buero.application.boards import Boards
from officorama.shared.language import Say


class NewRule(BaseModel):
    text: str
    fuer: list[str] = []
    """Für welche Rollen, leer: für alle."""


class ChangedRule(NewRule):
    fassung: int


class DecidedRule(BaseModel):
    art: Decision
    was: str = ""
    """Leer: so, wie sie vorgeschlagen ist."""
    fuer: list[str] | None = None
    """Ohne: wie vorgeschlagen."""
    grund: str = ""


class Order(BaseModel):
    reihenfolge: list[str]


def guideline_routes(boards: Boards, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/regeln")

    def seen(board: Board, office: str) -> Json:
        book, roster = board.guidelines.look(office), board.roles.look(office).roster
        return rulebook_as_json(book, roster, say)

    async def change(office: str, step: Callable[[Board], object]) -> Json:
        def then_look(board: Board) -> Json:
            step(board)
            return seen(board, office)

        with refusals(say):
            return await boards.change(office, then_look)

    @router.get("")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return await boards.look(office, lambda board: seen(board, office))

    @router.post("", status_code=201)
    async def add(office: str, new: NewRule) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office, lambda board: board.guidelines.add(office, new.text, new.fuer, USER)
        )

    @router.post("/ordnen")
    async def order(office: str, wanted: Order) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office, lambda board: board.guidelines.order(office, wanted.reihenfolge, USER)
        )

    @router.post("/{number}")
    async def edit(office: str, number: int, new: ChangedRule) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office,
            lambda board: board.guidelines.change(
                office, number, new.text, new.fuer, new.fassung, USER
            ),
        )

    @router.post("/{number}/entscheidung")
    async def decide(office: str, number: int, decided: DecidedRule) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office,
            lambda board: board.guidelines.decide(
                office,
                number,
                decided.art,
                USER,
                text=decided.was,
                roles=decided.fuer,
                reason=decided.grund,
            ),
        )

    @router.get("/{number}/verlauf")
    async def history(office: str, number: int) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            found = await boards.look(
                office, lambda board: board.guidelines.history(office, number)
            )
        return {"verlauf": story_as_json(found)}

    return router
