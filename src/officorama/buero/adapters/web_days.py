"""`GET /api/verlauf`, `/api/verlauf/suche`, `/api/verlauf/nachrichten/<id>`, `/api/abwesenheit` und
`/api/bueros/<id>/karten/<nr>/commits`: zurückblicken, nur lesend."""

from collections.abc import Generator
from contextlib import contextmanager
from datetime import date
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import AwareDatetime

from officorama.buero.adapters.wire_days import (
    absence_as_json,
    commits_as_json,
    day_as_json,
    findings_as_json,
)
from officorama.buero.application.reviewing import Reviewing
from officorama.buero.application.speech import Speech
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import sentence
from officorama.shared.texts import mended

LONGEST_SEARCH = 200


def day_routes(reviewing: Reviewing, speech: Speech) -> APIRouter:
    router = APIRouter()

    @router.get("/verlauf")
    async def day(tag: date) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        with _unreadable(speech):
            return JSONResponse(day_as_json(*await reviewing.day(tag)))

    @router.get("/verlauf/suche")
    async def search(  # pyright: ignore[reportUnusedFunction]
        wort: Annotated[str, Query(max_length=LONGEST_SEARCH)],
    ) -> JSONResponse:
        with _unreadable(speech):
            return JSONResponse(findings_as_json(*await reviewing.search(wort)))

    @router.get("/verlauf/nachrichten/{message}")
    async def whole_message(message: str) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        with _unreadable(speech):
            try:
                whole = await reviewing.whole_message(message)
            except OSError:
                raise HTTPException(503, speech.say(sentence("talk.unreadable"))) from None
        if whole is None:
            raise HTTPException(404, speech.say(sentence("history.message_gone")))
        return {"text": mended(whole)}

    @router.get("/abwesenheit")
    async def absence(seit: AwareDatetime) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        with _unreadable(speech):
            return JSONResponse(absence_as_json(await reviewing.absence(seit)))

    @router.get("/bueros/{office}/karten/{number}/commits")
    async def commits(office: str, number: int) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        with _unreadable(speech):
            return JSONResponse(commits_as_json(await reviewing.commits(office, number)))

    return router


@contextmanager
def _unreadable(speech: Speech) -> Generator[None]:
    try:
        yield
    except SourceError as error:
        said = speech.say(sentence("history.unreadable", reason=error.hint))
        raise HTTPException(503, said) from None
    except OverflowError:  # Der letzte Tag, den es gibt, hat keinen nächsten.
        raise HTTPException(422, speech.say(sentence("history.no_such_day"))) from None
