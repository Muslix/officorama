"""`/api/bueros/<id>/mediathek`: Liste, Angaben, Dateien und Vorschaubilder (docs/adr/0039).

Die Seite nennt Kennungen aus der Liste. Einen Pfad nimmt nur `…/ordner` an, und der ist danach ein
Ordner, den der Nutzer selbst dazugenommen hat.
"""

import asyncio
import re
from collections.abc import AsyncGenerator
from typing import Annotated, BinaryIO

from fastapi import APIRouter, Header
from fastapi.responses import JSONResponse, Response, StreamingResponse
from pydantic import BaseModel, StringConstraints

from officorama.buero.adapters.media_refusals import kept, refusals
from officorama.buero.adapters.web_verdicts import verdict_routes
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_media import (
    former_as_json,
    glance_as_json,
    library_as_json,
    look_as_json,
    mark_of,
    sprite_as_json,
)
from officorama.buero.adapters.wire_tidying import survey_as_json
from officorama.buero.application.judging import Judging
from officorama.buero.application.showing import Showing
from officorama.mediathek.domain.media import SVG
from officorama.mediathek.domain.order import LONGEST_NAME
from officorama.shared.language import Say

CHUNK = 262_144
_RANGE = re.compile(r"bytes=(\d{0,18})-(\d{0,18})")


class AddedFolder(BaseModel):
    ordner: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Shown(BaseModel):
    datei: str
    """Kennung der Datei, die der Explorer markiert."""


class GroupName(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=LONGEST_NAME)]
    """Leer: wieder der Name des Ordners."""


def media_routes(showing: Showing, judging: Judging, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/mediathek")

    @router.get("", response_model=None)
    async def library(office: str, stand: str | None = None) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            found, memo = await judging.library(office, known=stand is not None)
        if mark_of(found, memo) == stand:
            return Response(status_code=204)
        # Bei tausenden Dateien dauert auch das Schreiben, und der Strom soll weiterlaufen.
        return await asyncio.to_thread(lambda: JSONResponse(library_as_json(found, memo, say)))

    @router.get("/eintraege/{entry}")
    async def details(office: str, entry: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            look = await showing.details(office, entry)
            return look_as_json(look, await judging.earlier(office, entry), say)

    @router.get("/eintraege/{entry}/aufbau", response_model=None)
    async def sprite(office: str, entry: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            found = await showing.sprite(office, entry)
        # Tausende Ausschnitte: Auch das Schreiben soll den Strom nicht aufhalten.
        return await asyncio.to_thread(lambda: JSONResponse(sprite_as_json(found, say)))

    @router.get("/eintraege/{entry}/vorschau", response_model=None)
    async def sprite_preview(office: str, entry: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return Response(await showing.sprite_preview(office, entry), media_type="image/webp")

    @router.get("/regal", response_model=None)
    async def shelf(office: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        found = await showing.glance(office)
        return JSONResponse(glance_as_json(found)) if found else Response(status_code=204)

    @router.post("/eintraege/{entry}/zeigen", status_code=204)
    async def reveal(office: str, entry: str, wanted: Shown) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            await showing.reveal(office, entry, wanted.datei)

    @router.get("/dateien/{file}", response_model=None)
    async def content(  # pyright: ignore[reportUnusedFunction]
        office: str, file: str, range: Annotated[str | None, Header()] = None
    ) -> Response:
        with refusals(say):
            _, kind, opened = await showing.file(office, file)
        return sent(opened.data, opened.size, kind, range)

    @router.get("/dateien/{file}/vorschau", response_model=None)
    async def preview(office: str, file: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return Response(await showing.preview(office, file), media_type="image/webp")

    router.include_router(_comparing(showing, say))
    router.include_router(_arranging(showing, say))
    router.include_router(_tidying(showing, say))
    router.include_router(verdict_routes(judging, say))
    return router


def _comparing(showing: Showing, say: Say) -> APIRouter:
    """Frühere Fassungen. Was hier einen Commit nennt, geht nur, wenn er vorher angeboten wurde."""
    router = APIRouter()

    @router.get("/eintraege/{entry}/fassungen")
    async def past(office: str, entry: str, datei: str | None = None) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            found = await showing.past(office, entry, datei)
        return {"fassungen": [former_as_json(each) for each in found]}

    @router.get("/eintraege/{entry}/fassungen/{commit}/aufbau", response_model=None)
    async def sprite(office: str, entry: str, commit: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            found = await showing.earlier_sprite(office, entry, commit)
        return await asyncio.to_thread(
            lambda: JSONResponse(sprite_as_json(found.sprite, say, found.entry.members))
        )

    @router.get("/fassungen/{commit}/dateien/{file}", response_model=None)
    async def content(  # pyright: ignore[reportUnusedFunction]
        office: str, commit: str, file: str, range: Annotated[str | None, Header()] = None
    ) -> Response:
        with refusals(say):
            kind, opened = await showing.earlier_file(office, commit, file)
        return sent(opened.data, opened.size, kind, range)

    return router


def _tidying(showing: Showing, say: Say) -> APIRouter:
    """Findet, was aufzuräumen wäre. Aufräumen lässt es der Nutzer von einer Sitzung."""
    router = APIRouter(prefix="/aufraeumen")

    @router.get("", response_model=None)
    async def survey(office: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            found, order = await showing.survey(office)
        return await asyncio.to_thread(lambda: JSONResponse(survey_as_json(found, order)))

    @router.post("/{finding}/in-ordnung", status_code=204)
    async def settle(office: str, finding: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.settle(office, finding)

    @router.post("/{finding}/wieder", status_code=204)
    async def unsettle(office: str, finding: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.unsettle(office, finding)

    return router


def _arranging(showing: Showing, say: Say) -> APIRouter:
    """Was der Nutzer an seiner Mediathek ordnet. Im Projekt ändert sich davon nichts."""
    router = APIRouter()

    @router.post("/ordner", status_code=204)
    async def add(office: str, folder: AddedFolder) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.add(office, folder.ordner)

    @router.post("/gruppen/{group}/name", status_code=204)
    async def rename(office: str, group: str, wanted: GroupName) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.rename(office, group, wanted.name)

    @router.post("/gruppen/{group}/ausblenden", status_code=204)
    async def hide(office: str, group: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.hide(office, group)

    @router.post("/gruppen/{group}/einblenden", status_code=204)
    async def show(office: str, group: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.show(office, group)

    @router.post("/gruppen/{group}/entfernen", status_code=204)
    async def remove(office: str, group: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await showing.remove(office, group)

    return router


def sent(data: BinaryIO, size: int, kind: str, wanted: str | None) -> Response:
    """Ganz oder ein Stück davon: Ohne Stücke kann der Browser in Klängen und Filmen nicht
    springen."""
    headers = {"Accept-Ranges": "bytes"}
    if kind == SVG:
        # In einem `<img>` ist es ein Bild. Wer die Adresse öffnet, bekäme sonst eine Seite, in der
        # Skripte laufen dürfen.
        headers["Content-Disposition"] = "attachment"
    first, last, status = 0, size - 1, 200
    found = _RANGE.fullmatch(wanted or "")
    if found and (found[1] or found[2]):
        first = int(found[1]) if found[1] else max(0, size - int(found[2]))
        last = min(int(found[2]), last) if found[1] and found[2] else last
        if first > last:
            data.close()
            return Response(status_code=416, headers={"Content-Range": f"bytes */{size}"})
        headers["Content-Range"], status = f"bytes {first}-{last}/{size}", 206
    length = last - first + 1
    headers["Content-Length"] = str(length)
    return StreamingResponse(_chunks(data, first, length), status, headers, media_type=kind)


async def _chunks(data: BinaryIO, first: int, left: int) -> AsyncGenerator[bytes]:
    """Wird die Datei währenddessen kürzer, bricht die Antwort ab: Ein halbes Bild gilt nicht."""
    with data:
        await asyncio.to_thread(data.seek, first)
        while left and (chunk := await asyncio.to_thread(data.read, min(CHUNK, left))):
            left -= len(chunk)
            yield chunk
