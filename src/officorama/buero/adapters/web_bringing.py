"""`…/regeldateien`: die Arbeitsregeln aus den Dateien des Teams aufs Board holen."""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.board.application.guiding import Wanted
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.bringing import Bringing, RulesPreview
from officorama.buero.domain.bringing import Offered
from officorama.buero.domain.offices import NoFolderError
from officorama.shared.language import Say, sentence
from officorama.team.application.sheet import SheetUnreadableError
from officorama.team.domain.rule_files import Beside


class WantedRule(BaseModel):
    text: str
    fuer: list[str] = []


class Accepted(BaseModel):
    pruefsumme: str
    regeln: list[WantedRule]
    """So, wie der Nutzer sie haben will. Was fehlt, ließ er dort."""


def bringing_routes(bringing: Bringing, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/regeldateien")

    @router.get("")
    async def preview(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _files_there(say):
            return _preview_as_json(await bringing.preview(office))

    @router.post("")
    async def take(office: str, accepted: Accepted) -> Json:  # pyright: ignore[reportUnusedFunction]
        wanted = [Wanted(each.text, tuple(each.fuer)) for each in accepted.regeln]
        with refusals(say), _files_there(say):
            return {"neu": await bringing.take(office, accepted.pruefsumme, wanted)}

    return router


@contextmanager
def _files_there(say: Say) -> Generator[None]:
    try:
        yield
    except NoFolderError:
        raise HTTPException(409, say(sentence("backup.no_project"))) from None
    except SheetUnreadableError:
        raise HTTPException(503, say(sentence("bring.unreadable"))) from None


def _preview_as_json(found: RulesPreview) -> Json:
    return {
        "pruefsumme": found.checksum,
        "platz": found.room,
        "absaetze": [_offered(each) for each in found.passages],
        "ausserdem": _beside(found.beside) if found.beside else None,
    }


def _offered(each: Offered) -> Json:
    passage = each.passage
    return {
        "id": passage.key,
        "text": passage.text,
        "stellen": [
            {"datei": place.file, "ueberschriften": place.headings} for place in passage.places
        ],
        "fuer": each.roles,
        "angehakt": each.ticked,
        "regelt_buero": passage.handled and passage.handled.value,
        "am_board": each.there is not None,
        "am_board_fuer": each.there or (),
        "gesehen": each.seen,
        "uebersehen": each.missed,
    }


def _beside(found: Beside) -> Json:
    return {"datei": found.file, "kopf": found.head, "abschnitte": found.sections}
