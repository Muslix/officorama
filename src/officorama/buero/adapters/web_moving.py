"""`…/umzug`: aufs Board holen, was in `AUFGABEN.md` und `BRETT.md` steht."""

from collections.abc import Generator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.board.domain.card import Column
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_moving import move_as_json, moved_in_as_json, prepared_as_json
from officorama.buero.application.moving import Moving, Seen
from officorama.buero.domain.moving import Wish, Wishes
from officorama.buero.domain.offices import NoFolderError
from officorama.shared.language import Say, sentence
from officorama.team.application.sheet import SheetUnreadableError


class ChangedCard(BaseModel):
    """Was fehlt, bleibt wie vorgeschlagen."""

    spalte: Column | None = None
    fuer: str | None = None
    braucht: str | None = None


class Changes(BaseModel):
    karten: dict[str, ChangedCard] = {}
    absaetze: dict[str, str] = {}
    """Wohin ein Absatz soll: „datei“, „idee“ oder die Kennung einer Karte."""

    def wishes(self) -> Wishes:
        cards = {
            key: Wish(each.spalte, each.fuer, each.braucht) for key, each in self.karten.items()
        }
        return Wishes(cards, self.absaetze)


class Accepted(Changes):
    pruefsumme: str
    aenderung: int


def moving_routes(moving: Moving, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}")

    @router.post("/umzug/vorschau")
    async def preview(office: str, changes: Changes) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _sheet_there(say):
            return move_as_json(await moving.preview(office, changes.wishes()), say)

    @router.post("/umzug")
    async def move_in(office: str, accepted: Accepted) -> Json:  # pyright: ignore[reportUnusedFunction]
        seen = Seen(accepted.pruefsumme, accepted.aenderung)
        with refusals(say), _sheet_there(say):
            return moved_in_as_json(await moving.move_in(office, accepted.wishes(), seen), say)

    @router.get("/umzug/nachricht")
    async def letter(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _sheet_there(say):
            return prepared_as_json(await moving.letter(office))

    return router


@contextmanager
def _sheet_there(say: Say) -> Generator[None]:
    try:
        yield
    except NoFolderError:
        raise HTTPException(409, say(sentence("backup.no_project"))) from None
    except SheetUnreadableError:
        raise HTTPException(503, say(sentence("move.unreadable"))) from None
