"""`/api/bueros/<id>/git/aufholen`: alte Branches aufholen lassen, einen nach dem anderen."""

from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from officorama.buero.adapters.web_board import refusals
from officorama.buero.application.catching_up import CatchingUp, NothingBehindError
from officorama.git.domain.branches import RepositoryError
from officorama.shared.language import Say, in_words, sentence


class Wanted(BaseModel):
    branches: Annotated[list[str], Field(max_length=1000)] = []
    """Leer heißt: alle, die es nötig haben."""


def catching_up_routes(catching_up: CatchingUp, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/git/aufholen")

    @router.post("", status_code=204)
    async def ask(office: str, wanted: Wanted) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            try:
                await catching_up.ask(office, wanted.branches)
            except NothingBehindError as error:
                raise HTTPException(409, in_words(error.why, say)) from None
            except RepositoryError as error:
                trouble = sentence("git.unreadable", trouble=in_words(error.why, say))
                raise HTTPException(503, say(trouble)) from None

    @router.post("/abbrechen", status_code=204)
    def stop(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            catching_up.stop(office)

    return router
