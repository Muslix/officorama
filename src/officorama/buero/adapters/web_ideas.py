"""`/api/bueros/<id>/karten/<nr>/idee`: Der Nutzer entscheidet über eine Idee."""

import asyncio

from fastapi import APIRouter
from pydantic import BaseModel

from officorama.board.domain.rules import Decision
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json, card_as_json
from officorama.buero.adapters.wire_exhibits import looking
from officorama.buero.application.deciding import Deciding
from officorama.buero.application.exhibiting import Exhibiting
from officorama.shared.language import Say


class Decided(BaseModel):
    entscheidung: Decision
    satz: str = ""


def idea_routes(deciding: Deciding, say: Say, exhibiting: Exhibiting | None = None) -> APIRouter:
    """Vor `board_routes` einbinden: Dort nimmt ein Pfad jedes letzte Wort."""
    router = APIRouter(prefix="/bueros/{office}/karten/{number}")

    @router.post("/idee")
    async def decide(office: str, number: int, given: Decided) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            card, told = await deciding.decide(office, number, given.entscheidung, given.satz)
        as_json = await asyncio.to_thread(lambda: card_as_json(card, looking(exhibiting, office)))
        return {"karte": as_json, "leitung": told}

    return router
