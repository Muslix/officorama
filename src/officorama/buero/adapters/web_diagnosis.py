"""`/api/diagnose`: die Ansicht „Diagnose“, ihr Bericht und die Fehler, die die Seite meldet."""

import asyncio
from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, Field

from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_diagnosis import diagnosis_as_json
from officorama.buero.application.diagnosing import Diagnosing
from officorama.buero.application.speech import Speech


class PageFault(BaseModel):
    art: Annotated[str, Field(max_length=100)]
    meldung: Annotated[str, Field(max_length=1000)]
    stapel: Annotated[str, Field(max_length=5000)]


def diagnosis_routes(diagnosing: Diagnosing, speech: Speech) -> APIRouter:
    router = APIRouter()

    @router.get("/diagnose")
    async def look() -> Json:  # pyright: ignore[reportUnusedFunction]
        seen = await asyncio.to_thread(diagnosing.look, diagnosing.pulses())
        return diagnosis_as_json(seen, speech.say)

    @router.get("/diagnose/bericht")
    async def report() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        pulses = diagnosing.pulses()
        text = await asyncio.to_thread(diagnosing.report, pulses, speech.language, speech.say)
        return {"text": text}

    # Ohne `async`: Das Protokoll liegt auf der Platte.
    @router.post("/diagnose/fehler", status_code=204)
    def page_failed(fault: PageFault) -> None:  # pyright: ignore[reportUnusedFunction]
        diagnosing.page_failed(fault.art, fault.meldung, fault.stapel)

    return router
