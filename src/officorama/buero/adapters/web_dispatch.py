"""`/api/bueros/<id>/zustellen` und `/api/personen/<id>/naechste-karte`: Karten zustellen, von
selbst oder auf Knopfdruck."""

import asyncio
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from officorama.board.domain.refusals import BoardError
from officorama.buero.application.dispatching import Dispatching
from officorama.buero.domain.dispatch import MOST_AT_ONCE, OfficeDispatch
from officorama.buero.domain.dispatching import NotFreeError, NothingNextError
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.recasting import CrewRefusedError, with_checking
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence
from officorama.team.domain.founding import LONGEST_ROLE

type RoleName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=LONGEST_ROLE)
]


class Choice(BaseModel):
    """Was fehlt, bleibt, wie es ist."""

    an: bool | None = None
    zugleich: Annotated[int, Field(ge=1, le=MOST_AT_ONCE)] | None = None
    woche: Annotated[int, Field(ge=1, le=100)] | None = None

    def applied(self, before: OfficeDispatch) -> OfficeDispatch:
        return replace(
            before,
            on=before.on if self.an is None else self.an,
            at_once=self.zugleich or before.at_once,
            week=self.woche or before.week,
            # Wer es gerade einschaltet, will nicht mehr auf den nächsten Morgen warten.
            resting=before.resting if self.an is None else None,
        )


class Along(BaseModel):
    """Ob eine Rolle mitprüft, wenn der Tester nicht kann."""

    rolle: RoleName
    an: bool


def dispatch_routes(dispatching: Dispatching, changed: Callable[[], None], say: Say) -> APIRouter:
    router = APIRouter()

    async def choose(office: str, change: Callable[[OfficeDispatch], OfficeDispatch]) -> None:
        with _refusals(say):
            await asyncio.to_thread(dispatching.choose, office, change)
        changed()

    @router.post("/bueros/{office}/zustellen", status_code=204)
    async def adjust(office: str, choice: Choice) -> None:  # pyright: ignore[reportUnusedFunction]
        await choose(office, choice.applied)

    @router.post("/bueros/{office}/mitpruefen", status_code=204)
    async def check_along(office: str, along: Along) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            await asyncio.to_thread(
                dispatching.change,
                office,
                lambda place: with_checking(place, along.rolle, on=along.an),
            )
        changed()

    @router.post("/bueros/{office}/zustellen/weiter", status_code=204)
    async def resume(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            await asyncio.to_thread(dispatching.resume, office)
        changed()

    @router.post("/personen/{person}/naechste-karte")
    async def give(person: str) -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            number = await asyncio.to_thread(dispatching.give, person)
        changed()
        return {"nummer": number}

    return router


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("dispatch.no_office"))) from None
    except UnknownPersonError:
        raise HTTPException(404, say(sentence("dispatch.nobody"))) from None
    except CrewRefusedError as error:
        raise HTTPException(409, say(error.why)) from None
    except NotFreeError:
        raise HTTPException(409, say(sentence("dispatch.not_free"))) from None
    except NothingNextError:
        raise HTTPException(409, say(sentence("dispatch.nothing"))) from None
    except BoardError as error:
        raise HTTPException(
            503, say(sentence("dispatch.no_board", problem=error.problem))
        ) from None
    except OSError, SourceError:
        raise HTTPException(503, say(sentence("dispatch.not_saved"))) from None
