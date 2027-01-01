"""`/api/bueros/<id>/schlange`: die Merge-Schlange anhalten und weitermachen (Spec 3.4)."""

import asyncio
from collections.abc import Callable

from fastapi import APIRouter, HTTPException

from officorama.buero.application.queueing import Queueing
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence


def queue_routes(queueing: Queueing, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/schlange")

    async def order(what: Callable[[str], None], office: str) -> None:
        try:
            await asyncio.to_thread(what, office)
        except UnknownOfficeError:
            raise HTTPException(404, say(sentence("dispatch.no_office"))) from None
        except OSError, SourceError:
            raise HTTPException(503, say(sentence("dispatch.not_saved"))) from None

    @router.post("/anhalten", status_code=204)
    async def halt(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        await order(queueing.halt, office)

    @router.post("/weiter", status_code=204)
    async def go_on(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        await order(queueing.go_on, office)

    return router
