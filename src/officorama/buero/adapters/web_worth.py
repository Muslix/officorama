"""`…/meeting`: was das letzte Meeting kostete und ob sich die letzten drei lohnten (Spec 6)."""

from fastapi import APIRouter
from pydantic import BaseModel

from officorama.board.domain.worth import Worth
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.weighing import Weighed, Weighing
from officorama.shared.language import Say


class Kept(BaseModel):
    nach: int
    """Die Nummer des letzten der drei, um die es dem Nutzer ging."""


def worth_routes(weighing: Weighing, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/meeting")

    @router.get("")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return _as_json(await weighing.look(office))

    @router.post("/seltener/ablehnen")
    async def keep_pace(office: str, kept: Kept) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return _as_json(await weighing.keep_pace(office, kept.nach))

    return router


def _as_json(found: Weighed) -> Json:
    last = found.last
    return {
        "letztes": last
        and {"nummer": last.number, "gemessen": last.measured, "verbrauch": last.spent},
        "bilanz": _worth(found.worth) | {"seltener": found.rarer and found.rarer.value}
        if found.worth
        else None,
    }


def _worth(worth: Worth) -> Json:
    return {
        "meetings": [each.number for each in worth.rounds],
        "gemessen": worth.is_measured,
        "verbrauch": worth.spent,
        "nicht_messbar": worth.unknown,
        "geholfen": worth.helped,
        "nicht_geholfen": worth.not_helped,
        "offen": worth.open,
    }
