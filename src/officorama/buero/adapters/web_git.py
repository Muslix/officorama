"""`GET /api/bueros/<id>/git` und was ein Commit ändert. Nur lesend."""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import Response

from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_git import (
    change_as_json,
    commit_as_json,
    git_as_json,
    picture_type,
)
from officorama.buero.application.branching import Branching
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.git.domain.branches import RepositoryError, UnknownCommitError
from officorama.shared.language import Say, in_words, sentence


def git_routes(branching: Branching, say: Say) -> APIRouter:
    router = APIRouter()

    @router.get("/bueros/{office}/git")
    async def look(office: str, anzahl: Annotated[int, Query(ge=1, le=5000)] = 200) -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return git_as_json(await branching.look(office, anzahl))

    @router.get("/bueros/{office}/git/commits/{commit}")
    async def content(office: str, commit: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return commit_as_json(*await branching.commit(office, commit))

    @router.get("/bueros/{office}/git/commits/{commit}/aenderung")
    async def change(office: str, commit: str, datei: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return change_as_json(await branching.change(office, commit, datei))

    @router.get("/bueros/{office}/git/commits/{commit}/bild", response_model=None)
    async def picture(office: str, commit: str, datei: str) -> Response:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            kind = picture_type(datei)
            if kind is None:
                raise UnknownCommitError(sentence("git.no_picture"))
            return Response(await branching.picture(office, commit, datei), media_type=kind)

    return router


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("offices.unknown"))) from None
    except UnknownCommitError as error:
        raise HTTPException(404, in_words(error.why, say)) from None
    except RepositoryError as error:
        raise HTTPException(
            503, say(sentence("git.unreadable", trouble=in_words(error.why, say)))
        ) from None
