"""`/api/bueros/<id>/auftraege`: Der Nutzer gibt etwas in Auftrag und zieht es zurück."""

from fastapi import APIRouter
from pydantic import BaseModel

from officorama.buero.adapters.web_board import Hiding, refusals
from officorama.buero.adapters.wire_board import Json, commission_as_json
from officorama.buero.application.commissioning import Commissioning
from officorama.shared.language import Say


class NewCommission(BaseModel):
    text: str


def commission_routes(commissioning: Commissioning, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/auftraege")

    @router.post("", status_code=201)
    async def write(office: str, new: NewCommission) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            progress, told = await commissioning.write(office, new.text)
        return {"auftrag": commission_as_json(progress), "leitung": told}

    @router.post("/{number}/{action}")
    async def hide(office: str, number: int, action: Hiding) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            hidden = action is Hiding.HIDE
            progress, told = await commissioning.hide(office, number, hidden=hidden)
        return {"auftrag": commission_as_json(progress), "leitung": told}

    return router
