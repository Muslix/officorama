"""`…/sicherungen`, `…/kopie` und `/api/sicherung/ordner`: die Ansicht „Sicherung“."""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_safety import preview_as_json, vaults_as_json
from officorama.buero.application.securing import Securing
from officorama.buero.domain.offices import NoFolderError
from officorama.buero.ports.safety import SafeFolderError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence


class Seen(BaseModel):
    aenderung: int | None
    """Aus der Vorschau, die der Nutzer gesehen hat."""


class Target(BaseModel):
    ordner: str | None
    """`None`: wieder der voreingestellte."""


class Wanted(BaseModel):
    an: bool


def safety_routes(securing: Securing, say: Say) -> APIRouter:
    router = APIRouter()

    @router.get("/bueros/{office}/sicherungen")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return vaults_as_json(await securing.look(office), say)

    @router.get("/bueros/{office}/sicherungen/{backup}")
    async def preview(office: str, backup: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return preview_as_json(await securing.preview(office, backup), securing.name_of)

    @router.post("/bueros/{office}/sicherungen/{backup}/wiederherstellen", status_code=204)
    async def restore(office: str, backup: str, seen: Seen) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            await securing.restore(office, backup, seen.aenderung)

    @router.post("/bueros/{office}/kopie", status_code=204)
    async def copy(office: str, wanted: Wanted) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _not_kept(say):
            await securing.want_copy(office, wanted.an)

    @router.post("/sicherung/ordner", status_code=204)
    async def choose(target: Target) -> None:  # pyright: ignore[reportUnusedFunction]
        with _not_kept(say):
            await securing.choose_folder(target.ordner)

    return router


@contextmanager
def _not_kept(say: Say) -> Generator[None]:
    """Was die Einstellungen betrifft. Es gilt dann nicht."""
    try:
        yield
    except SafeFolderError as error:
        raise HTTPException(422, say(error.why)) from None
    except NoFolderError:
        raise HTTPException(409, say(sentence("backup.no_project"))) from None
    except OSError, SourceError:
        raise HTTPException(503, say(sentence("backup.not_saved"))) from None
