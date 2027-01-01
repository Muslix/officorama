"""`GET /api/personen/<id>/gespraech`: was Nutzer und Sitzung einander schrieben, seitenweise."""

from datetime import datetime

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse

from officorama.buero.application.building import Building
from officorama.buero.ports.roles import UnknownPersonError
from officorama.shared.language import Say, in_words, sentence
from officorama.shared.texts import mended
from officorama.sitzungen.domain.talk import Part, TalkPage

type Json = dict[str, object]


def talk_routes(building: Building, say: Say) -> APIRouter:
    router = APIRouter()

    # Ohne `async`: Das Lesen wartet auf die Platte und läuft so in einem eigenen Thread.
    @router.get("/personen/{person}/gespraech")
    def talk(person: str, vor: str | None = None, nach: str | None = None) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        try:
            return JSONResponse(talk_as_json(building.talk(person, vor, nach), say))
        except UnknownPersonError:
            raise HTTPException(404, say(sentence("talk.nobody"))) from None
        except OSError:
            raise HTTPException(503, say(sentence("talk.unreadable"))) from None

    return router


def talk_as_json(page: TalkPage, say: Say) -> Json:
    return {
        "teile": [_part(part, say) for part in page.parts],
        "aelter": page.older,
        "neuer": page.newer,
        "von_vorn": page.afresh,
    }


def _part(part: Part, say: Say) -> Json:
    return {
        "id": part.id,
        "art": part.kind.value,
        "zeit": _time(part.at),
        "bis": _time(part.until),
        "text": mended(in_words(part.text, say)),
        "anzahl": part.count,
    }


def _time(moment: datetime | None) -> str | None:
    return moment.isoformat(timespec="seconds") if moment else None
