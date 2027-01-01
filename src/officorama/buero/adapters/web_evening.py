"""Feierabend: anfangen, abblasen, drängen und nach Hause schicken (Spec 8)."""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field, StringConstraints

from officorama.buero.application.convening import Convening
from officorama.buero.application.evening import Choice, Evenings, NotNowError, Plan
from officorama.buero.domain.evening import LEAST, MOST
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence
from officorama.shared.texts import mended
from officorama.steuerung.domain.post import LONGEST_TEXT, NotSteerableError, text_length


def _whole(text: object) -> object:
    return mended(text) if isinstance(text, str) else text


def _not_too_long(text: str) -> str:
    if text_length(text) > LONGEST_TEXT:
        raise ValueError(f"höchstens {LONGEST_TEXT} Zeichen")  # kein Text: Sagt die Seite.
    return text


type Text = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1),
    BeforeValidator(_whole),
    AfterValidator(_not_too_long),
]


class Begins(BaseModel):
    personen: Annotated[list[str], Field(max_length=100)]
    text: Text
    text_leitung: Text
    minuten: int = Field(ge=LEAST, le=MOST)
    nach_hause: bool
    meeting: bool = False

    def plan(self) -> Plan:
        return Plan(
            set(self.personen),
            self.text,
            self.text_leitung,
            self.minuten,
            self.nach_hause,
            self.meeting,
        )


class Chosen(BaseModel):
    art: Choice


def evening_routes(evenings: Evenings, say: Say) -> APIRouter:
    router = APIRouter()

    # Ohne `async`: Merken und Schreiben warten auf die Platte.
    @router.post("/bueros/{office}/feierabend", status_code=204)
    def begin(office: str, begins: Begins) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            evenings.begin(office, begins.plan())

    @router.post("/bueros/{office}/feierabend/ende", status_code=204)
    def call_off(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            evenings.call_off(office)

    @router.post("/bueros/{office}/feierabend/meeting/ausfallen", status_code=204)
    def skip(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            evenings.skip_meeting(office)

    @router.post("/personen/{person}/feierabend", status_code=204)
    def choose(person: str, chosen: Chosen) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            evenings.choose(person, chosen.art)

    @router.post("/personen/{person}/nach-hause", status_code=204)
    def leave(person: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            evenings.leave(person)

    return router


def meeting_routes(convening: Convening, say: Say) -> APIRouter:
    """Ein Meeting ohne Feierabend."""
    router = APIRouter(prefix="/bueros/{office}/meeting")

    @router.post("", status_code=204)
    def convene(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            convening.convene(office)

    @router.post("/abbrechen", status_code=204)
    def call_off(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            convening.call_off(office)

    return router


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except NotNowError as error:
        raise HTTPException(409, say(error.why)) from None
    except UnknownPersonError:
        raise HTTPException(404, say(sentence("fresh.gone"))) from None
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("fresh.no_office"))) from None
    except NotSteerableError:
        raise HTTPException(409, say(sentence("evening.by_hand"))) from None
    except OSError, SourceError:
        raise HTTPException(503, say(sentence("fresh.not_kept"))) from None
