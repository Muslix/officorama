"""`…/karten/<nr>/zusammenfuehren`: ansehen, beginnen, abbrechen (Spec 3.4)."""

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_git import MOST_FILES
from officorama.buero.application.joining import (
    Joining,
    NotReadyError,
    Offer,
    Run,
    UncheckedError,
)
from officorama.git.domain.merging import Merged, MergeError
from officorama.shared.language import Say, in_words
from officorama.shared.texts import mended


class Begin(BaseModel):
    trotzdem: bool = False
    """Auch ohne Prüfbefehl."""


def merge_routes(joining: Joining, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/karten/{number}/zusammenfuehren")

    @router.get("")
    async def look(office: str, number: int) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return _offer_as_json(await joining.look(office, number), say)

    @router.post("", status_code=204)
    async def begin(office: str, number: int, wanted: Begin) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            try:
                await joining.begin(office, number, unchecked=wanted.trotzdem)
            except UncheckedError as error:
                raise HTTPException(428, in_words(error.why, say)) from None
            except NotReadyError as error:
                raise HTTPException(409, in_words(error.why, say)) from None

    @router.post("/abbrechen", status_code=204)
    def cancel(office: str, number: int) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            joining.cancel(office, number)
        except NotReadyError as error:
            raise HTTPException(409, in_words(error.why, say)) from None

    return router


def _offer_as_json(offer: Offer, say: Say) -> Json:
    return {
        "branch": offer.branch,
        "fehlt": offer.missing and say(offer.missing),
        "seite": offer.page,
        "pruefbefehl": offer.check or None,
        "commit": offer.commit,
        "lauf": offer.run and _run_as_json(offer.run, say),
    }


def _run_as_json(run: Run, say: Say) -> Json:
    result, course = run.result, run.course
    failed = result if isinstance(result, MergeError) else None
    done = result if isinstance(result, Merged) else None
    files = failed.files if failed else ()
    return {
        "branch": run.branch,
        "schritt": None if result else course.stage.value,
        "versuch": course.attempt,
        "ergebnis": failed.failure.value if failed else "fertig" if done else None,
        "satz": in_words(failed.why, say) if failed else None,
        "dateien": [mended(path) for path in files[:MOST_FILES]],
        "weitere": max(0, len(files) - MOST_FILES),
        "ausgabe": mended(failed.output if failed and failed.output else course.output),
        "hauptordner": say(done.behind) if done and done.behind else None,
    }
