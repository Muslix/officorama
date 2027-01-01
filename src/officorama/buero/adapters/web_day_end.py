"""`/api/bueros/<id>/tagesabschluss` nachlesen und am nächsten Tag weitermachen (Spec 8)."""

from datetime import date

from fastapi import APIRouter, HTTPException

from officorama.buero.application.day_ending import DayEnding
from officorama.buero.application.evening import NotNowError
from officorama.buero.application.mustering import SquadComingError
from officorama.buero.domain.day_end import DayEnd
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.starting import NoStartsError
from officorama.shared.language import Say, Sentence, sentence

type Json = dict[str, object]

_WHY: dict[type[Exception], tuple[int, Sentence]] = {
    UnknownOfficeError: (404, sentence("offices.unknown")),
    NoFolderError: (409, sentence("muster.no_folder")),
    NoStartsError: (404, sentence("muster.only_windows")),
    SquadComingError: (409, sentence("squad.coming")),
}


def day_end_routes(ending: DayEnding, say: Say) -> APIRouter:
    router = APIRouter()

    # Ohne `async`: Lesen, Starten und Merken warten auf die Platte.
    @router.get("/bueros/{office}/tagesabschluss")
    def read(office: str, tag: date | None = None) -> Json:  # pyright: ignore[reportUnusedFunction]
        try:
            end, days = ending.of(office, tag)
        except OSError:
            raise HTTPException(503, say(sentence("day.not_readable"))) from None
        return {
            "tage": [each.isoformat() for each in days],
            "abschluss": _as_json(end) if end else None,
        }

    @router.post("/bueros/{office}/weitermachen", status_code=204)
    def carry_on(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            ending.carry_on(office)
        except NotNowError as error:
            raise HTTPException(409, say(error.why)) from None
        except tuple(_WHY) as error:
            status, why = _WHY[type(error)]
            raise HTTPException(status, say(why)) from None
        except OSError:
            raise HTTPException(503, say(sentence("fresh.not_kept"))) from None

    return router


def _as_json(end: DayEnd) -> Json:
    return {
        "tag": end.day.isoformat(),
        "seit": end.begun.isoformat(),
        "stand": end.at.isoformat(),
        "fertig": end.complete,
        "geschafft": None
        if end.done is None
        else [
            {"zeit": each.at.isoformat(), "text": each.text, "wer": each.who} for each in end.done
        ],
        "weiter": [
            {
                "person": each.person,
                "name": each.name,
                "rolle": each.role,
                "aufgabe": each.task or None,
                "schritt": each.text or None,
                "uebergabe": each.written.isoformat() if each.written else None,
                "fehlt": each.owes,
            }
            for each in end.steps
            if not each.hired
        ],
        "fragen": list(end.questions),
        "meeting": {
            "stufe": end.meeting.value,
            "aenderung": end.change or None,
            "warum": end.why or None,
        }
        if end.meeting
        else None,
        "pc_kann_aus": end.ready,
        "laeuft": list(end.running),
        "verbrauch": end.spent,
    }
