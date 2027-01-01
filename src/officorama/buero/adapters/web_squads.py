"""`/api/bueros/<id>/teams`: feste Teams zusammenstellen und mit einem Klick starten.

Ohne `async`: Einstellungen, Protokolle und Verlauf brauchen Zeit.
"""

from collections.abc import Generator
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, BeforeValidator, Field

from officorama.buero.application.mustering import Mustering, SquadComingError
from officorama.buero.application.speech import Speech
from officorama.buero.application.squadding import Squadding
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.squads import Squad, SquadMember, SquadRefusedError
from officorama.buero.domain.starting import NoStartsError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Sentence, in_words, sentence
from officorama.shared.texts import mended
from officorama.steuerung.domain.models import ModelChoice, UnknownEffortError, UnknownModelError

MOST_AT_ONCE = 100


def _whole(text: object) -> object:
    return mended(text) if isinstance(text, str) else text


type Text = Annotated[str, BeforeValidator(_whole)]


class Choice(BaseModel):
    modell: str
    aufwand: str


class Member(BaseModel):
    rolle: Text
    mit: Choice | None = None
    """Ohne gilt, was für die Rolle gewählt ist."""
    fortsetzen: bool = False
    auftrag: Text = ""

    def member(self) -> SquadMember:
        model = ModelChoice(self.mit.modell, self.mit.aufwand) if self.mit else None
        return SquadMember(self.rolle, model, self.fortsetzen, self.auftrag)


class Named(BaseModel):
    name: Text


class Draft(Named):
    """Was mit einzelnen Angaben nicht geht, sagt `checked` als ganzen Satz."""

    mitglieder: Annotated[list[Member], Field(max_length=MOST_AT_ONCE)]
    bisher: str | None = None
    """So heißt es bisher. Ohne ist es ein neues."""

    def squad(self) -> Squad:
        return Squad(self.name, tuple(each.member() for each in self.mitglieder))


class Copied(Named):
    nach: str
    """Kennung des anderen Büros."""


class Chosen(Named):
    rollen: Annotated[list[str], Field(max_length=MOST_AT_ONCE)]
    """Wer heute kommt."""


class OneRole(BaseModel):
    rolle: str


def squad_routes(squadding: Squadding, mustering: Mustering, speech: Speech) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/teams")
    _add_changes(router, squadding, speech)
    _add_starts(router, mustering, speech)

    @router.get("/bedarf")
    def outlook(office: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech, sentence("squad.no_outlook")):
            found = squadding.outlook(office)
        talks = found.talks
        return {
            "ram_mb": {role: round(ram) for role, ram in found.needs.roles.items()},
            "ram_mb_sonst": None if found.needs.usual is None else round(found.needs.usual),
            "gespraeche": None
            if talks is None
            else {
                role: {
                    "titel": in_words(each.title, speech.say),
                    "zeit": each.last.isoformat(timespec="seconds"),
                }
                for role, each in talks.items()
            },
            "macht_weiter": {
                role: each.at.astimezone().isoformat(timespec="seconds")
                for role, each in found.left.items()
                if each.at
            },
            "karten": {role: list(each.cards) for role, each in found.left.items() if each.cards},
        }

    return router


def _add_changes(router: APIRouter, squadding: Squadding, speech: Speech) -> None:
    @router.post("", status_code=204)
    def save(office: str, draft: Draft) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            squadding.save(office, draft.squad(), draft.bisher)

    @router.post("/loeschen", status_code=204)
    def remove(office: str, which: Named) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            squadding.remove(office, which.name)

    @router.post("/standard", status_code=204)
    def prefer(office: str, which: Named) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            squadding.prefer(office, which.name)

    @router.post("/kopieren", status_code=204)
    def copy(office: str, which: Copied) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            squadding.copy(office, which.name, which.nach)


def _add_starts(router: APIRouter, mustering: Mustering, speech: Speech) -> None:
    @router.post("/starten", status_code=204)
    def begin(office: str, chosen: Chosen) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            mustering.begin(office, chosen.name, chosen.rollen)

    @router.post("/abbrechen", status_code=204)
    def cancel(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            mustering.cancel(office)

    @router.post("/nochmal", status_code=204)
    def retry(office: str, which: OneRole) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            mustering.retry(office, which.rolle)

    @router.post("/gesehen", status_code=204)
    def dismiss(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            mustering.dismiss(office)


_WHY: dict[type[Exception], tuple[int, Sentence]] = {
    UnknownOfficeError: (404, sentence("offices.unknown")),
    NoFolderError: (409, sentence("muster.no_folder")),
    NoStartsError: (404, sentence("muster.only_windows")),
    SquadComingError: (409, sentence("squad.coming")),
    UnknownModelError: (422, sentence("model.unknown")),
    UnknownEffortError: (422, sentence("model.unknown_effort")),
}


@contextmanager
def _refusals(speech: Speech, broken: Sentence | None = None) -> Generator[None]:
    """Jede Absage ist ein ganzer Satz, den die Seite so zeigt."""
    try:
        yield
    except SquadRefusedError as error:
        raise HTTPException(409, speech.say(error.why)) from None
    except tuple(_WHY) as error:
        status, why = _WHY[type(error)]
        raise HTTPException(status, speech.say(why)) from None
    except OSError, SourceError:
        raise HTTPException(503, speech.say(broken or sentence("squad.not_saved"))) from None
