"""`/api/terminals`: alle Fenster im Hintergrund auf einmal, und ob neue dort beginnen.

Ohne `async`: Fenster und Einstellungen brauchen Zeit. Das Fenster einer Person: `web.py`.
"""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.buero.ports.sources import SourceError
from officorama.buero.ports.terminals import TerminalRoom
from officorama.shared.language import Say, sentence


class Wanted(BaseModel):
    hintergrund: bool


def terminal_routes(terminals: TerminalRoom, say: Say) -> APIRouter:
    router = APIRouter(prefix="/terminals")

    @router.get("")
    def look() -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        return {"hintergrund": terminals.in_background(), "versteckt": terminals.hidden()}

    @router.post("", status_code=204)
    def choose(wanted: Wanted) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            terminals.start_in_background(wanted.hintergrund)
        except OSError, SourceError:
            raise HTTPException(503, say(sentence("terminal.not_saved"))) from None

    @router.post("/zeigen")
    def show_all() -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        return {"anzahl": terminals.show_all()}

    @router.post("/verstecken")
    def hide_all() -> dict[str, int]:  # pyright: ignore[reportUnusedFunction]
        return {"anzahl": terminals.hide_all()}

    return router
