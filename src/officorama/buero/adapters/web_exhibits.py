"""`/api/bueros/<id>/genannt`: Bilder, Filme und Klänge, die am Board stehen (docs/adr/0067).

Die Seite nennt Kennungen, die sie mit einer Karte oder Frage bekam. Einen Pfad nimmt hier nichts
an.
"""

from typing import Annotated

from fastapi import APIRouter, Header
from fastapi.responses import Response

from officorama.buero.adapters.media_refusals import kept, refusals
from officorama.buero.adapters.web_media import sent
from officorama.buero.adapters.wire_exhibits import Json, mentions_as_json, standing_as_json
from officorama.buero.application.exhibiting import Exhibiting
from officorama.shared.language import Say


def exhibit_routes(exhibiting: Exhibiting, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}")

    @router.get("/genannt/{file}", response_model=None)
    async def content(  # pyright: ignore[reportUnusedFunction]
        office: str, file: str, range: Annotated[str | None, Header()] = None
    ) -> Response:
        with refusals(say):
            _, kind, opened = await exhibiting.file(office, file)
        return sent(opened.data, opened.size, kind, range)

    @router.get("/genannt/{file}/vorschau", response_model=None)
    async def preview(office: str, file: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return Response(await exhibiting.preview(office, file), media_type="image/webp")

    @router.get("/genannt/{file}/stand")
    async def standing(office: str, file: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return standing_as_json(await exhibiting.standing(office, file))

    @router.post("/genannt/{file}/aufnehmen")
    async def join(office: str, file: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            return standing_as_json(await exhibiting.join(office, file))

    @router.get("/mediathek/eintraege/{entry}/genannt")
    async def mentions(office: str, entry: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return mentions_as_json(await exhibiting.mentions(office, entry))

    return router
