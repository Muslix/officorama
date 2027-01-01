"""`…/wiederkehrend`: Karten, die nach einem Zeitplan ans Board kommen. Jede Antwort ist alles,
wie es danach dasteht (docs/adr/0080-wiederkehrende-karten.md)."""

from collections.abc import Callable
from datetime import time

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel, Field

from officorama.board.application.board import Board
from officorama.board.domain.card import Priority
from officorama.board.domain.recurring import Every, Schedule, Seen, Wanted
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_recurring import shown_as_json
from officorama.buero.application.boards import Boards
from officorama.shared.language import Say


class NewRecurring(BaseModel):
    titel: str
    beschreibung: str = ""
    fertig_wenn: str = ""
    rolle: str | None = None
    prioritaet: Priority = Priority.NORMAL
    jeden: Every
    tag: int | None = None
    """Der Wochentag, Montag ist 1, oder der Tag im Monat."""
    um: str = Field(default="08:00", pattern=r"^([01]\d|2[0-3]):[0-5]\d$")

    def wanted(self) -> Wanted:
        # An einem Tag, den es nicht gibt, scheitert es mit einem ganzen Satz.
        schedule = Schedule(self.jeden, self.tag or 0, time.fromisoformat(self.um))
        return Wanted(
            self.titel,
            schedule,
            self.beschreibung,
            self.fertig_wenn,
            self.rolle or "",
            self.prioritaet,
        )


class Clicked(BaseModel):
    """Welche in dem Fenster stand, aus dem der Klick kommt."""

    seit: AwareDatetime
    fassung: int

    def seen(self, number: int) -> Seen:
        return Seen(number, self.seit, self.fassung)


class ChangedRecurring(NewRecurring, Clicked):
    pass


class Pause(Clicked):
    an: bool


def recurring_routes(boards: Boards, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/wiederkehrend")

    async def change(office: str, step: Callable[[Board], object]) -> Json:
        def then_look(board: Board) -> Json:
            step(board)
            return shown_as_json(board.recurring.look(office))

        with refusals(say):
            return await boards.change(office, then_look)

    @router.get("")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return shown_as_json(
                await boards.look(office, lambda board: board.recurring.look(office))
            )

    @router.post("", status_code=201)
    async def add(office: str, new: NewRecurring) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(office, lambda board: board.recurring.add(office, new.wanted()))

    @router.post("/{number}")
    async def edit(office: str, number: int, new: ChangedRecurring) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office,
            lambda board: board.recurring.change(office, new.seen(number), new.wanted()),
        )

    @router.post("/{number}/anhalten")
    async def pause(office: str, number: int, wanted: Pause) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office, lambda board: board.recurring.pause(office, wanted.seen(number), wanted.an)
        )

    @router.post("/{number}/entfernen")
    async def remove(office: str, number: int, clicked: Clicked) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await change(
            office, lambda board: board.recurring.remove(office, clicked.seen(number))
        )

    return router
