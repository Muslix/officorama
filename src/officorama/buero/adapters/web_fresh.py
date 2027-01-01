"""Nach der Karte weitermachen: der Knopf an der Person und die Wahl je Büro (Spec 8)."""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from officorama.buero.application.freshening import Freshening
from officorama.buero.domain.freshening import NotFreshableError
from officorama.buero.domain.freshness import LEAST, MOST, Mode, OfficeFreshness
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence
from officorama.steuerung.domain.post import NotSteerableError


class GoesOn(BaseModel):
    frisch: bool


class Choice(BaseModel):
    art: Mode
    unter: int = Field(ge=LEAST, le=MOST)


def fresh_routes(freshening: Freshening, say: Say) -> APIRouter:
    router = APIRouter()

    # Ohne `async`: Merken und Schreiben warten auf die Platte.
    @router.post("/personen/{person}/weitermachen", status_code=204)
    def go_on(person: str, how: GoesOn) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            freshening.go_on(person, fresh=how.frisch)

    @router.post("/bueros/{office}/nach-der-karte", status_code=204)
    async def choose(office: str, choice: Choice) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            await freshening.choose(office, OfficeFreshness(choice.art, choice.unter))

    return router


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except NotFreshableError as error:
        raise HTTPException(409, say(error.why)) from None
    except UnknownPersonError:
        raise HTTPException(404, say(sentence("fresh.gone"))) from None
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("fresh.no_office"))) from None
    except NotSteerableError:
        raise HTTPException(409, say(sentence("fresh.not_now"))) from None
    except OSError, SourceError:
        raise HTTPException(503, say(sentence("fresh.not_kept"))) from None
