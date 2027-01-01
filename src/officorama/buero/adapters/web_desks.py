"""`/api/bueros/<id>/pull-requests` und `/verbindung`: was GitHub oder Forgejo sagt.

Alles daran liest nur. Das Token kommt hier herein und geht nie wieder hinaus, auch nicht in einer
Fehlermeldung.
"""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_desks import desk_as_json
from officorama.buero.application.connecting import Connecting, NotConnectedError
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.ports.sources import SourceError
from officorama.git.domain.branches import RepositoryError
from officorama.git.domain.refusals import KeyringError
from officorama.shared.language import Say, in_words, sentence


class Server(BaseModel):
    adresse: str | None
    """`None`: wieder aus."""


class Token(BaseModel):
    token: object
    """Von Hand geprüft: Sonst stünde es in der Antwort, die FastAPI bei einem Fehler gibt."""


def desk_routes(connecting: Connecting, say: Say) -> APIRouter:
    router = APIRouter()

    @router.get("/bueros/{office}/pull-requests")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return desk_as_json(await connecting.look(office), say)

    @router.post("/bueros/{office}/verbindung", status_code=204)
    async def connect(office: str, server: Server) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            if server.adresse is None:
                await connecting.disconnect(office)
            else:
                await connecting.connect(office, server.adresse)

    @router.post("/bueros/{office}/verbindung/token", status_code=204)
    async def sign_in(office: str, given: Token) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            await connecting.sign_in(office, given.token if isinstance(given.token, str) else "")

    return router


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("offices.unknown"))) from None
    except NotConnectedError as error:
        raise HTTPException(409, in_words(error.why, say)) from None
    except RepositoryError as error:
        raise HTTPException(
            503, say(sentence("git.unreadable", trouble=in_words(error.why, say)))
        ) from None
    except KeyringError as error:
        raise HTTPException(503, in_words(error.why, say)) from None
    except OSError, SourceError:
        raise HTTPException(503, say(sentence("backup.not_saved"))) from None
