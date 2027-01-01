"""`/api/funde/<id>/richten`: der Knopf an einem Fund der Wachrunde (docs/adr/0090-wachrunde.md)."""

from collections.abc import Callable

from fastapi import APIRouter, HTTPException

from officorama.board.domain.refusals import BoardError
from officorama.buero.application.mending import Mending
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.shared.language import Say, sentence
from officorama.steuerung.domain.post import NotSteerableError


def finding_routes(mending: Mending, changed: Callable[[], None], say: Say) -> APIRouter:
    router = APIRouter()

    @router.post("/funde/{notice}/richten", status_code=204)
    def fix(notice: str) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            mending.fix(notice)
        except UnknownAlertError:
            raise HTTPException(404, say(sentence("finding.gone_by_now"))) from None
        except NotSteerableError:
            raise HTTPException(409, say(sentence("finding.nobody_there"))) from None
        except OSError:
            raise HTTPException(503, say(sentence("finding.not_remembered"))) from None
        except BoardError as error:
            raise HTTPException(
                503, say(sentence("dispatch.no_board", problem=error.problem))
            ) from None
        changed()

    return router
