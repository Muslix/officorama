"""`/api/fassung`: welche Version läuft, was neu ist, aktualisieren und zurückgehen (Spec 12)."""

import secrets
from collections.abc import Callable, Generator
from contextlib import contextmanager

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.versioning import Versioning
from officorama.fassung.application.updating import Versions
from officorama.fassung.domain.updating import Loss, Outcome, Progress, Report, UpdateError
from officorama.shared.language import Say, Sentence, in_words, sentence


class Wanted(BaseModel):
    version: str


_RUN = secrets.token_hex(8)
"""Je Programm eine andere: Nach dem Neustart gilt das Kennzeichen einer offenen Seite nicht mehr,
und daran merkt sie, dass sie sich neu laden muss."""
_FAILED = {
    Outcome.BUSY: sentence("update.failed_busy"),
    Outcome.START: sentence("update.failed_start"),
    Outcome.DATA: sentence("update.failed_data"),
    Outcome.FULL: sentence("update.failed_full"),
}


def version_routes(versioning: Versioning, leave: Callable[[], None], say: Say) -> APIRouter:
    """Alles ohne `async`: Es liest oder schreibt auf der Platte."""
    router = APIRouter()

    @router.get("/fassung")
    def look() -> Json:  # pyright: ignore[reportUnusedFunction]
        return _versions_as_json(versioning.versions(), say)

    @router.get("/fassung/zurueck")
    def losses() -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return {"verloren": [say(_lost(loss)) for loss in versioning.losses()]}

    @router.post("/fassung/nachsehen", status_code=204)
    def ask() -> None:  # pyright: ignore[reportUnusedFunction]
        versioning.look()

    @router.post("/fassung/aktualisieren", status_code=204)
    def update(wanted: Wanted) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            versioning.update(wanted.version, leave)

    @router.post("/fassung/zurueck", status_code=204)
    def back(wanted: Wanted) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            versioning.back(wanted.version, leave)

    @router.post("/fassung/spaeter", status_code=204)
    def later(wanted: Wanted) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            versioning.put_off(wanted.version)

    @router.post("/fassung/verstanden", status_code=204)
    def understood() -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            versioning.understood()

    return router


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except UpdateError as error:
        raise HTTPException(409, in_words(error.why, say)) from None


def _versions_as_json(seen: Versions, say: Say) -> Json:
    news, previous, report = seen.news, seen.notes.previous, seen.notes.report
    return {
        "lauf": _RUN,
        "laeuft": seen.running,
        "neu": news
        and {
            "version": str(news.release.version),
            "zeit": news.release.published.isoformat(),
            "neues": list(news.new),
            "behoben": list(news.fixed),
            "spaeter": seen.put_off,
        },
        "jetzt": seen.now.isoformat(),
        "nachgesehen": seen.looked and seen.looked.isoformat(),
        "sieht_nach": seen.looking,
        "hindernis": None if seen.unseen is None else in_words(seen.unseen, say),
        "arbeit": _progress_as_json(seen.progress, say),
        "ergebnis": report
        and {
            "gelungen": report.problem is None,
            "zurueck": report.back,
            "text": say(_told(report)),
        },
        "vorige": previous and {"version": previous.version, "zeit": previous.saved.isoformat()},
    }


def _progress_as_json(progress: Progress, say: Say) -> Json | None:
    if progress.wanted is None:
        return None
    return {
        "version": progress.wanted,
        "schritt": progress.step and progress.step.value,
        "fehler": None if progress.trouble is None else in_words(progress.trouble, say),
    }


def _told(report: Report) -> Sentence:
    if report.problem is None:
        key = "update.went_back" if report.back else "update.done"
        return sentence(key, version=report.wanted)
    return sentence(
        "update.failed", wanted=report.wanted, why=_FAILED[report.problem], running=report.before
    )


def _lost(loss: Loss) -> Sentence:
    if loss.changes is not None:
        return sentence("update.lost_changes", count=loss.changes)
    if loss.file == "verlauf.db":
        return sentence("update.lost_history")
    return sentence("update.lost_settings")
