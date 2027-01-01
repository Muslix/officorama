"""`/api/bueros/<id>/vorlagen`: eigene Vorlagen für den ersten Auftrag speichern und löschen.

Ohne `async`: Das Speichern wartet auf die Platte.
"""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, BeforeValidator

from officorama.buero.application.speech import Speech
from officorama.buero.application.templating import Templating
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.templates import Template, TemplateRefusedError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Sentence, sentence
from officorama.shared.texts import mended
from officorama.steuerung.domain.models import ModelChoice, UnknownEffortError, UnknownModelError


def _whole(text: object) -> object:
    return mended(text) if isinstance(text, str) else text


type Text = Annotated[str, BeforeValidator(_whole)]


class Choice(BaseModel):
    modell: str
    aufwand: str


class Named(BaseModel):
    name: Text


class Draft(Named):
    """Was mit einzelnen Angaben nicht geht, sagt `kept` als ganzen Satz."""

    rolle: Text
    mit: Choice
    auftrag: Text
    bisher: str | None = None
    """So heißt sie bisher. Ohne ist es eine neue."""

    def template(self) -> Template:
        model = ModelChoice(self.mit.modell, self.mit.aufwand)
        return Template(self.name, self.rolle, model, self.auftrag)


def template_routes(templating: Templating, speech: Speech) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/vorlagen")

    @router.post("", status_code=204)
    def save(office: str, draft: Draft) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            templating.save(office, draft.template(), draft.bisher)

    @router.post("/loeschen", status_code=204)
    def remove(office: str, which: Named) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            templating.remove(office, which.name)

    return router


_WHY: dict[type[Exception], tuple[int, Sentence]] = {
    UnknownOfficeError: (404, sentence("offices.unknown")),
    UnknownModelError: (422, sentence("model.unknown")),
    UnknownEffortError: (422, sentence("model.unknown_effort")),
}


@contextmanager
def _refusals(speech: Speech) -> Generator[None]:
    """Jede Absage ist ein ganzer Satz, den die Seite so zeigt."""
    try:
        yield
    except TemplateRefusedError as error:
        raise HTTPException(409, speech.say(error.why)) from None
    except tuple(_WHY) as error:
        status, why = _WHY[type(error)]
        raise HTTPException(status, speech.say(why)) from None
    except OSError, SourceError:
        raise HTTPException(503, speech.say(sentence("squad.not_saved"))) from None
