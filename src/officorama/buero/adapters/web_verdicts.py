"""`/api/bueros/<id>/mediathek/…`: was neu ist, ist gesehen, und was der Nutzer davon hält."""

import binascii
from base64 import b64decode
from collections.abc import Generator
from contextlib import contextmanager
from datetime import datetime
from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, BeforeValidator, Field, StringConstraints

from officorama.buero.adapters.media_refusals import kept, refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.judging import Judging
from officorama.buero.ports.roles import UnknownPersonError
from officorama.mediathek.domain.verdicts import (
    LARGEST_SPOT,
    LONGEST_WORDS,
    NotOpenError,
    Opinion,
    Spot,
    StaleError,
    UnfitVerdictError,
    Verdict,
)
from officorama.shared.language import Say, sentence
from officorama.shared.texts import mended
from officorama.steuerung.domain.post import NotSteerableError

MOST_AT_ONCE = 500
_PNG = b"\x89PNG\r\n\x1a\n"
_FURTHEST = 100_000


def _whole(text: object) -> object:
    return mended(text) if isinstance(text, str) else text


def _decoded(raw: object) -> bytes:
    """Nur ein PNG: Es landet als Anhang bei einer Sitzung."""
    try:
        data = b64decode(str(raw), validate=True)
    except binascii.Error, ValueError:
        data = b""
    if not data.startswith(_PNG):
        raise ValueError("kein PNG")  # kein Text: Die Seite schickt so etwas nie.
    return data


class MarkedSpot(BaseModel):
    datei: str
    x: int = Field(ge=0, le=_FURTHEST)
    y: int = Field(ge=0, le=_FURTHEST)
    bild: Annotated[bytes, BeforeValidator(_decoded), Field(max_length=LARGEST_SPOT)] = b""
    """Fehlt es, bleibt der Ausschnitt, der zu dieser Stelle schon gemerkt ist."""


class GivenVerdict(BaseModel):
    stempel: str
    """Woran der Nutzer sah, was er beurteilt."""
    art: Opinion | Literal["offen"]
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=LONGEST_WORDS),
        BeforeValidator(_whole),
    ] = ""
    stelle: MarkedSpot | None = None

    def verdict(self, at: datetime) -> Verdict | None:
        if self.art == "offen":
            return None
        if self.art is Opinion.LIKED:
            return Verdict(self.art, at, self.text)
        spot = self.stelle
        marked = spot and Spot(spot.datei, spot.x, spot.y, spot.bild)
        return Verdict(self.art, at, self.text, marked)


class SeenEntries(BaseModel):
    eintraege: dict[str, str]
    """Je Kennung der Stempel, den der Nutzer vor sich hatte."""


class ChosenVerdicts(BaseModel):
    eintraege: dict[str, str] = Field(min_length=1, max_length=MOST_AT_ONCE)
    """Je Kennung die Marke des Urteils, das der Nutzer vor sich hat."""


def verdict_routes(judging: Judging, say: Say) -> APIRouter:
    router = APIRouter()

    @router.post("/gesehen", status_code=204)
    async def seen(office: str, given: SeenEntries) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say):
            await judging.seen(office, given.eintraege)

    @router.post("/eintraege/{entry}/urteil", status_code=204)
    async def judge(office: str, entry: str, given: GivenVerdict) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say), _refused(say):
            await judging.judge(office, entry, given.stempel, given.verdict)

    @router.post("/urteile/abschicken")
    async def send(office: str, chosen: ChosenVerdicts) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _refused(say), _undelivered(say):
            done = await judging.send(office, chosen.eintraege)
        return {"abgeschickt": list(done.sent), "offen": list(done.left)}

    @router.post("/urteile/text")
    async def text(office: str, chosen: ChosenVerdicts) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _refused(say):
            words, person = await judging.text(office, chosen.eintraege)
        return {"text": words, "person": person}

    @router.post("/urteile/abhaken", status_code=204)
    async def tick_off(office: str, chosen: ChosenVerdicts) -> None:  # pyright: ignore[reportUnusedFunction]
        with kept(say), _refused(say):
            await judging.tick_off(office, chosen.eintraege)

    return router


@contextmanager
def _refused(say: Say) -> Generator[None]:
    try:
        yield
    except StaleError:
        raise HTTPException(409, say(sentence("verdict.stale"))) from None
    except NotOpenError:
        raise HTTPException(409, say(sentence("verdict.not_open"))) from None
    except UnfitVerdictError:
        raise HTTPException(422, say(sentence("verdict.unfit"))) from None


@contextmanager
def _undelivered(say: Say) -> Generator[None]:
    try:
        yield
    except UnknownPersonError:  # Zwischen dem letzten Stand und dem Klick gegangen.
        raise HTTPException(409, say(sentence("answers.no_lead"))) from None
    except NotSteerableError:
        raise HTTPException(409, say(sentence("verdict.not_steerable"))) from None
    except OSError:
        raise HTTPException(503, say(sentence("verdict.not_sent"))) from None
