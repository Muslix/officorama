"""`/api/bueros/<id>/karten/<nr>/weitergeben`: eine verwaiste Karte jemandem geben, der da ist."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.board.domain.refusals import BoardError
from officorama.buero.application.rehoming import Rehoming
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.orphans import NotOrphanedError
from officorama.shared.language import Say, sentence


class Heir(BaseModel):
    an: str
    """Kennung der Person."""


def orphan_routes(rehoming: Rehoming, changed: Callable[[], None], say: Say) -> APIRouter:
    router = APIRouter()

    @router.post("/bueros/{office}/karten/{number}/weitergeben", status_code=204)
    def give(office: str, number: int, heir: Heir) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            rehoming.give(office, number, heir.an)
        except UnknownOfficeError:
            raise HTTPException(404, say(sentence("dispatch.no_office"))) from None
        except NotOrphanedError:
            raise HTTPException(409, say(sentence("orphan.not_now"))) from None
        except BoardError as error:
            raise HTTPException(
                503, say(sentence("dispatch.no_board", problem=error.problem))
            ) from None
        changed()

    return router
