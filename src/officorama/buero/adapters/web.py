"""`GET /api/stand`, `/api/strom` und `/api/last`, dazu `POST` für alles, was der Nutzer auslöst."""

import asyncio
import json
from collections.abc import AsyncIterator, Callable, Generator, Iterator
from contextlib import contextmanager
from typing import Annotated, Self

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import JSONResponse
from fastapi.sse import EventSourceResponse, ServerSentEvent
from pydantic import (
    AfterValidator,
    BaseModel,
    BeforeValidator,
    Field,
    StringConstraints,
    model_validator,
)
from starlette.requests import ClientDisconnect

from officorama.board.application.guiding import Wanted
from officorama.board.domain.refusals import BoardError
from officorama.buero.adapters.web_board import board_routes
from officorama.buero.adapters.web_board import refusals as board_refusals
from officorama.buero.adapters.web_bringing import bringing_routes
from officorama.buero.adapters.web_catching_up import catching_up_routes
from officorama.buero.adapters.web_commissions import commission_routes
from officorama.buero.adapters.web_day_end import day_end_routes
from officorama.buero.adapters.web_days import day_routes
from officorama.buero.adapters.web_desks import desk_routes
from officorama.buero.adapters.web_diagnosis import diagnosis_routes
from officorama.buero.adapters.web_dispatch import RoleName, dispatch_routes
from officorama.buero.adapters.web_evening import evening_routes, meeting_routes
from officorama.buero.adapters.web_exhibits import exhibit_routes
from officorama.buero.adapters.web_findings import finding_routes
from officorama.buero.adapters.web_first_start import first_start_routes
from officorama.buero.adapters.web_fresh import fresh_routes
from officorama.buero.adapters.web_git import git_routes
from officorama.buero.adapters.web_guidelines import guideline_routes
from officorama.buero.adapters.web_ideas import idea_routes
from officorama.buero.adapters.web_media import media_routes
from officorama.buero.adapters.web_merging import merge_routes
from officorama.buero.adapters.web_moving import moving_routes
from officorama.buero.adapters.web_numbers import number_routes
from officorama.buero.adapters.web_orphans import orphan_routes
from officorama.buero.adapters.web_queue import queue_routes
from officorama.buero.adapters.web_recurring import recurring_routes
from officorama.buero.adapters.web_safety import safety_routes
from officorama.buero.adapters.web_settings import look_as_json, settings_routes
from officorama.buero.adapters.web_slim import slim_routes
from officorama.buero.adapters.web_squads import squad_routes
from officorama.buero.adapters.web_talk import talk_routes
from officorama.buero.adapters.web_templates import template_routes
from officorama.buero.adapters.web_terminals import terminal_routes
from officorama.buero.adapters.web_versions import version_routes
from officorama.buero.adapters.web_worth import worth_routes
from officorama.buero.adapters.wire import (
    event_as_json,
    helper_as_json,
    load_hour_as_json,
    state_as_json,
)
from officorama.buero.application.attaching import Attaching, DialogOpenError, NoDialogError
from officorama.buero.application.building import Building
from officorama.buero.application.casting import Casting
from officorama.buero.application.commands import Commands, Reached
from officorama.buero.application.enlisting import Enlisting
from officorama.buero.application.founding import Founding
from officorama.buero.application.relieving import Relieving
from officorama.buero.application.rolebook import AlreadyFoundedError
from officorama.buero.application.speech import Speech
from officorama.buero.application.starting import Starting
from officorama.buero.domain.enlisting import NotStartableError
from officorama.buero.domain.known_settings import LONGEST_NAME
from officorama.buero.domain.offices import (
    FolderRefusedError,
    NoFolderError,
    UnknownOfficeError,
    name_of,
)
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.recasting import CrewRefusedError
from officorama.buero.domain.relieving import (
    AlreadyAskedError,
    AlreadyRelievedError,
    NotAskedError,
    NotReadyError,
    NotRelievableError,
)
from officorama.buero.domain.starting import (
    NoStartsError,
    RoleStartingError,
    RoleTakenError,
    SwitchingError,
    UnknownRoleError,
    UnknownSessionError,
)
from officorama.buero.domain.state import State
from officorama.buero.domain.templates import TemplateRefusedError
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.buero.ports.roles import UnknownPersonError
from officorama.buero.ports.sources import SourceError
from officorama.git.domain.ground import GroundError
from officorama.shared.language import Language, Sentence, in_words, sentence
from officorama.shared.texts import mended
from officorama.steuerung.domain.enclosures import (
    LARGEST,
    MOST,
    EmptyEnclosureError,
    TooLargeError,
    UnknownEnclosureError,
)
from officorama.steuerung.domain.inquiry import AnsweredError, Reply, UnfitReplyError
from officorama.steuerung.domain.launch import (
    NetworkFolderError,
    NoClaudeError,
    NoWindowError,
    StillRunningError,
    UnclearSessionsError,
    WindowOpenError,
)
from officorama.steuerung.domain.models import (
    ModelChoice,
    UnknownEffortError,
    UnknownModelError,
)
from officorama.steuerung.domain.post import (
    LONGEST_TEXT,
    DeliveredError,
    NotSteerableError,
    UnknownLetterError,
    text_length,
)
from officorama.team.domain.founding import RolesRefusedError
from officorama.team.domain.team import Job


class RoleChoice(BaseModel):
    rolle: RoleName | None


class Model(BaseModel):
    modell: str
    aufwand: str


class ModelOfRole(Model):
    rolle: RoleName | None
    """`None` heißt: für alle in diesem Büro."""


class OutfitOfRole(BaseModel):
    rolle: RoleName
    ausstattung: Outfit | None
    """`None` heißt: ein neutraler Tisch."""


def _not_too_long(text: str) -> str:
    if text_length(text) > LONGEST_TEXT:
        raise ValueError(f"höchstens {LONGEST_TEXT} Zeichen")  # kein Text: Sagt die Seite.
    return text


def _whole(text: object) -> object:
    return mended(text) if isinstance(text, str) else text


class LanguageChoice(BaseModel):
    sprache: Language


class Written(BaseModel):
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True),
        BeforeValidator(_whole),
        AfterValidator(_not_too_long),
    ]
    anhaenge: tuple[str, ...] = Field(default=(), max_length=MOST)
    """Kennungen aus `POST /api/anhaenge`. Mit einem davon darf der Text leer sein."""

    @model_validator(mode="after")
    def _says_something(self) -> Self:
        if not self.text and not self.anhaenge:
            raise ValueError("weder Text noch Anhang")  # kein Text: Die Seite schickt so etwas nie.
        return self


class Answer(BaseModel):
    """Zu einer Frage: die wievielten Antworten, ab 0, und ein eigener Text."""

    gewaehlt: tuple[int, ...] = ()
    text: Annotated[
        str,
        StringConstraints(strip_whitespace=True),
        BeforeValidator(_whole),
        AfterValidator(_not_too_long),
    ] = ""


class Answers(BaseModel):
    antworten: tuple[Answer, ...]


class Folder(BaseModel):
    ordner: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1), BeforeValidator(_whole)
    ]


class OfficeName(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, max_length=LONGEST_NAME),
        BeforeValidator(_whole),
    ]


class ChosenRole(BaseModel):
    name: Annotated[str, BeforeValidator(_whole)]
    aufgabe: Annotated[str, BeforeValidator(_whole)]


class NewRole(ChosenRole):
    mit: Model | None = None
    """Ohne gilt, was für alle im Büro gewählt ist."""
    ausstattung: Outfit | None = None


class NamedRole(BaseModel):
    rolle: str


class ChangedRole(ChosenRole, NamedRole):
    """`rolle` heißt sie bisher."""


class ChosenRoles(BaseModel):
    """Was mit einzelnen Rollen nicht geht, sagt `crew_from` als ganzen Satz."""

    rollen: Annotated[list[ChosenRole], Field(max_length=100)]

    def crew(self) -> list[Job]:
        return [Job(each.name, each.aufgabe) for each in self.rollen]


class FirstRule(BaseModel):
    text: str
    fuer: list[str] = []


class NewTeam(ChosenRoles):
    regeln: Annotated[list[FirstRule], Field(max_length=100)] = []
    """So, wie der Nutzer sie haben will."""

    def rules(self) -> list[Wanted]:
        return [Wanted(each.text, tuple(each.fuer)) for each in self.regeln]


class Anyway(BaseModel):
    trotzdem: bool = False
    """Mit dieser Rolle läuft schon jemand, und der Nutzer will es so."""


class Resumed(Anyway):
    gespraech: str | None = None
    """Eines ihrer früheren Gespräche. Ohne gilt ihr letztes."""


class ForCard(Anyway):
    """Für wen, steht an der Karte."""


class FreshSession(Anyway):
    mit: Model | None = None
    """Ohne gilt, womit die alte Sitzung läuft."""


class NewSession(Anyway):
    rolle: str
    fortsetzen: str | None = None
    """Kennung einer beendeten Sitzung."""
    mit: Model | None = None
    """Gilt nur für diesen Start. Ohne gilt die Wahl der Rolle."""
    auftrag: Annotated[str, BeforeValidator(_whole)] = ""
    """Ihr erster Auftrag. Er kommt als Nachricht an, nie im Befehl (ADR 0021)."""


def routes(building: Building, leave: Callable[[], None] = lambda: None) -> APIRouter:
    """`leave` beendet das Programm."""
    router = APIRouter(prefix="/api")
    if building.versioning:
        router.include_router(version_routes(building.versioning, leave, building.speech.say))
    router.include_router(_people(building))
    router.include_router(talk_routes(building, building.speech.say))
    router.include_router(_steering(building, building.commands, building.speech))
    router.include_router(_steering_many(building.commands, building.speech))
    router.include_router(_inquiries(building.commands, building.speech))
    router.include_router(_enclosing(building.commands, building.speech))
    router.include_router(_alerts(building))
    router.include_router(_starting(building.starting, building.speech))
    router.include_router(_speaking(building))
    for part in _where_possible(building):
        router.include_router(part)

    @router.get("/stand")
    async def state() -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return JSONResponse(_state(building, building.state()))

    @router.get("/last")
    async def load_hour() -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return JSONResponse(load_hour_as_json(building.load_hour()))

    @router.get("/strom", response_class=EventSourceResponse)
    async def stream() -> AsyncIterator[ServerSentEvent]:  # pyright: ignore[reportUnusedFunction]
        async for item in building.follow():
            if isinstance(item, State):
                yield _event("stand", _state(building, item))
            else:
                yield _event("ereignis", event_as_json(item))

    return router


def _state(building: Building, state: State) -> dict[str, object]:
    settings = building.preferences and look_as_json(building.preferences)
    return state_as_json(state, building.speech.say) | {"einstellungen": settings}


def _people(building: Building) -> APIRouter:
    router = APIRouter()

    @router.get("/personen/{person}/texte/{text}")
    async def whole_text(person: str, text: str) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        whole = building.text(person, text)
        if whole is None:
            raise HTTPException(404, building.speech.say(sentence("refusal.rest_gone")))
        return {"text": mended(whole)}

    @router.get("/helfer/{helper}")
    async def about_helper(helper: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        found = building.helper(helper)
        if found is None:
            raise HTTPException(404, building.speech.say(sentence("helper.gone")))
        return helper_as_json(found, building.speech.say)

    # Ohne `async`: Das Speichern wartet auf die Platte und läuft so in einem eigenen Thread.
    @router.post("/personen/{person}/rolle", status_code=204)
    def give_role(person: str, choice: RoleChoice) -> None:  # pyright: ignore[reportUnusedFunction]
        try:
            building.give_role(person, choice.rolle)
        except UnknownPersonError:
            raise HTTPException(404, building.speech.say(sentence("talk.nobody"))) from None
        except OSError:
            why = sentence("refusal.role_not_saved")
            raise HTTPException(503, building.speech.say(why)) from None

    return router


def _where_possible(building: Building) -> Iterator[APIRouter]:
    """Terminals, übergeben, antworten, zurückblicken: Nicht jede Quelle kann das."""
    if building.terminals:
        yield terminal_routes(building.terminals, building.speech.say)
    if building.first_steps:
        yield first_start_routes(building.first_steps, building.speech.say)
    yield from _handing_over(building)
    yield from _arranging(building)
    yield from _with_media(building)
    yield from _on_board(building)
    if building.diagnosing:
        yield diagnosis_routes(building.diagnosing, building.speech)
    if building.branching:
        yield git_routes(building.branching, building.speech.say)
    if building.connecting:
        yield desk_routes(building.connecting, building.speech.say)
    if building.reviewing:
        yield day_routes(building.reviewing, building.speech)


def _handing_over(building: Building) -> Iterator[APIRouter]:
    """Wie jemand ein Gespräch gut zu Ende bringt."""
    if building.enlisting:
        yield _enlisting(building.enlisting, building.speech)
    if building.relieving:
        yield _relieving(building.relieving, building.speech)
    if building.freshening:
        yield fresh_routes(building.freshening, building.speech.say)
    if building.evenings:
        yield evening_routes(building.evenings, building.speech.say)
    if building.convening:
        yield meeting_routes(building.convening, building.speech.say)
    if building.day_ending:
        yield day_end_routes(building.day_ending, building.speech.say)


def _on_board(building: Building) -> Iterator[APIRouter]:
    """Das Board und was mit seinen Karten geschieht."""
    yield from _for_the_lead(building)
    if building.joining:  # Vor den Karten: Die nehmen jedes letzte Wort.
        yield merge_routes(building.joining, building.speech.say)
    if building.catching_up:
        yield catching_up_routes(building.catching_up, building.speech.say)
    if building.queueing:
        yield queue_routes(building.queueing, building.speech.say)
    if building.rehoming:
        yield orphan_routes(building.rehoming, building.dispatch_changed, building.speech.say)
    if building.mending:
        yield finding_routes(building.mending, building.dispatch_changed, building.speech.say)
    if building.boards:
        yield board_routes(building.boards, building.speech.say, building.exhibiting)
        yield guideline_routes(building.boards, building.speech.say)
        yield recurring_routes(building.boards, building.speech.say)
    if building.numbering:
        yield number_routes(building.numbering, building.speech.say)
    if building.weighing:
        yield worth_routes(building.weighing, building.speech.say)
    yield from _onto_board(building)


def _onto_board(building: Building) -> Iterator[APIRouter]:
    """Was aus Sicherungen und aus den Dateien eines Projekts ans Board kommt."""
    if building.securing:
        yield safety_routes(building.securing, building.speech.say)
    if building.moving:
        yield moving_routes(building.moving, building.speech.say)
    if building.bringing:
        yield bringing_routes(building.bringing, building.speech.say)


def _for_the_lead(building: Building) -> Iterator[APIRouter]:
    """Was der Nutzer am Board entscheidet und die Leitung gleich erfährt."""
    if building.deciding:
        yield idea_routes(building.deciding, building.speech.say, building.exhibiting)
    if building.commissioning:
        yield commission_routes(building.commissioning, building.speech.say)


def _arranging(building: Building) -> Iterator[APIRouter]:
    """Was der Nutzer einrichtet, an einem Büro und für alle."""
    if building.attaching:
        yield _attaching(building.attaching, building.speech)
    if building.founding:
        yield _founding(building.founding, building.speech)
    if building.casting:
        yield _casting(building.casting, building.speech)
    if building.squadding:
        yield squad_routes(building.squadding, building.mustering, building.speech)
    if building.templating:
        yield template_routes(building.templating, building.speech)
    if building.slimming:
        yield slim_routes(building.slimming, building.speech.say)
    if building.dispatching:
        yield dispatch_routes(building.dispatching, building.dispatch_changed, building.speech.say)
    if building.preferences:
        yield settings_routes(building.preferences, building.speech.say)


def _with_media(building: Building) -> Iterator[APIRouter]:
    """Bilder, Filme und Klänge: die Mediathek und was davon am Board steht."""
    if building.showing and building.judging:
        yield media_routes(building.showing, building.judging, building.speech.say)
    if building.exhibiting:
        yield exhibit_routes(building.exhibiting, building.speech.say)


def _speaking(building: Building) -> APIRouter:
    router, speech = APIRouter(), building.speech

    @router.post("/sprache")
    async def choose(choice: LanguageChoice) -> dict[str, int | None]:  # pyright: ignore[reportUnusedFunction]
        try:
            await speech.choose(choice.sprache)
        except OSError, SourceError:
            raise HTTPException(503, speech.say(sentence("language.not_kept"))) from None
        # Daran erkennt die Seite einen Stand, der noch vor dem Klick hinausging.
        return {"aenderung": building.preferences and building.preferences.look.change}

    return router


def _steering(building: Building, commands: Commands, speech: Speech) -> APIRouter:
    """Nachricht, Hold und Weiter. Auch hier ohne `async`, denn alles geht auf die Platte."""
    router = APIRouter()

    @router.post("/personen/{person}/nachrichten", status_code=201)
    def write(person: str, message: Written) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech), _refused_enclosures(speech):
            return {"id": commands.write(person, message.text, message.anhaenge)}

    @router.post("/personen/{person}/nachrichten/{letter}/zurueckziehen", status_code=204)
    def withdraw(person: str, letter: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            building.withdraw(person, letter)

    @router.post("/personen/{person}/hold", status_code=204)
    def hold(person: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            commands.hold(person)

    @router.post("/personen/{person}/weiter", status_code=204)
    def release(person: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            commands.release(person)

    @router.post("/personen/{person}/markierung/aufheben", status_code=204)
    def unmark(person: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            commands.unmark(person)

    return router


def _steering_many(commands: Commands, speech: Speech) -> APIRouter:
    """Dasselbe für ein ganzes Büro oder für alle."""
    router = APIRouter()

    @router.post("/bueros/{office}/nachrichten")
    def write_to_office(office: str, message: Written) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech), _refused_enclosures(speech):
            reached = commands.write_to_office(office, message.text, message.anhaenge)
        return {"nachrichten": reached.people, "nicht_erreicht": reached.missed}

    @router.post("/bueros/{office}/hold")
    def hold_office(office: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            return _reached(commands.hold_all(office))

    @router.post("/bueros/{office}/weiter")
    def release_office(office: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            return _reached(commands.release_all(office))

    @router.post("/hold")
    def hold_everyone() -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        return _reached(commands.hold_all())

    @router.post("/weiter")
    def release_everyone() -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        return _reached(commands.release_all())

    return router


def _inquiries(commands: Commands, speech: Speech) -> APIRouter:
    router = APIRouter()

    @router.post("/personen/{person}/rueckfrage/{inquiry}", status_code=204)
    def answer(person: str, inquiry: str, given: Answers) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            replies = [Reply(each.gewaehlt, each.text) for each in given.antworten]
            try:
                commands.answer(person, inquiry, replies)
            except AnsweredError:
                raise HTTPException(409, speech.say(sentence("inquiry.answered"))) from None
            except UnfitReplyError:
                raise HTTPException(422, speech.say(sentence("inquiry.unfit"))) from None

    return router


def _enclosing(commands: Commands, speech: Speech) -> APIRouter:
    router = APIRouter()

    @router.post("/anhaenge", status_code=201)
    async def enclose(name: str, request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech), _refused_enclosures(speech):
            data = await _enclosure(request)
            return {"id": await asyncio.to_thread(commands.enclose, name, data)}

    return router


def _alerts(building: Building) -> APIRouter:
    router = APIRouter()

    @router.post("/warnungen/{alert}/verstanden", status_code=204)
    async def acknowledge(alert: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(building.speech):
            await building.acknowledge(alert)

    return router


def _starting(starting: Starting, speech: Speech) -> APIRouter:
    """Sitzungen starten, fortsetzen und zeigen. Ohne `async`: Protokolle und Fenster brauchen
    Zeit."""
    router = APIRouter()

    @router.get("/bueros/{office}/frueher")
    def earlier(office: str, rolle: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            sessions = starting.earlier(office, rolle)
        return {
            "sitzungen": [
                {
                    "id": each.id,
                    "titel": in_words(each.title, speech.say),
                    "zeit": each.last.isoformat(timespec="seconds"),
                    "modell": each.model or None,
                }
                for each in sessions
            ]
        }

    @router.post("/bueros/{office}/sitzungen", status_code=204)
    def start(office: str, new: NewSession) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech, _NOT_STARTED):
            chosen = _choice(new.mit, speech) if new.mit else None
            starting.start(
                office,
                new.rolle,
                new.fortsetzen,
                chosen,
                anyway=new.trotzdem,
                assignment=new.auftrag,
            )

    @router.post("/personen/{person}/fortsetzen", status_code=204)
    def resume(person: str, how: Resumed) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech, _NOT_STARTED):
            starting.resume(person, how.gespraech, anyway=how.trotzdem)

    @router.post("/personen/{person}/board")
    def board(person: str) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            return {"befehl": starting.board_command(person)}

    @router.post("/personen/{person}/fenster")
    def show(person: str) -> dict[str, str | None]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech, sentence("refusal.window_stays")):
            return {"reiter": starting.show(person)}

    @router.post("/personen/{person}/verstecken", status_code=204)
    def hide(person: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            starting.hide(person)

    return router


def _enlisting(enlisting: Enlisting, speech: Speech) -> APIRouter:
    """„Dafür jemanden starten“. Ohne `async`: Den Ordner anzulegen dauert."""
    router = APIRouter()

    @router.post("/bueros/{office}/karten/{number}/starten", status_code=204)
    def start(office: str, number: int, how: ForCard) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech, _NOT_STARTED):
            try:
                enlisting.start(office, number, anyway=how.trotzdem)
            except NotStartableError:
                raise HTTPException(409, speech.say(sentence("enlist.not_now"))) from None
            except GroundError as error:
                raise HTTPException(409, in_words(error.why, speech.say)) from None

    return router


def _relieving(relieving: Relieving, speech: Speech) -> APIRouter:
    """Übergeben und frisch weitermachen. Ohne `async` wie beim Starten."""
    router = APIRouter()

    @contextmanager
    def refusals(broken: Sentence = _NOT_KEPT) -> Generator[None]:
        try:
            with _refusals(speech, broken), _refused_enclosures(speech):
                yield
        except tuple(_ABOUT_RELIEF) as error:
            raise HTTPException(409, speech.say(_ABOUT_RELIEF[type(error)])) from None
        except NotReadyError as error:
            raise HTTPException(409, speech.say(error.why)) from None

    @router.post("/personen/{person}/uebergeben", status_code=204)
    def ask(person: str, message: Written) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals():
            relieving.ask(person, message.text, message.anhaenge)

    @router.post("/personen/{person}/uebergeben/abbrechen", status_code=204)
    def cancel(person: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals():
            relieving.cancel(person)

    @router.post("/personen/{person}/abloesen", status_code=204)
    def start(person: str, how: FreshSession) -> None:  # pyright: ignore[reportUnusedFunction]
        with refusals(sentence("relief.not_started")):
            chosen = _choice(how.mit, speech) if how.mit else None
            relieving.start(person, chosen, anyway=how.trotzdem)

    return router


def _attaching(attaching: Attaching, speech: Speech) -> APIRouter:
    """Büros eröffnen, umbenennen und schließen, und mit welchem Modell dort jemand startet."""
    router = APIRouter()

    @router.get("/ordner")
    async def folders() -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            recent = await attaching.recent()
        return {
            "dialog": attaching.has_dialog,
            "zuletzt": [
                {
                    "ordner": place.folder,
                    "name": name_of(place.folder),
                    "zeit": place.last.astimezone().isoformat(timespec="seconds"),
                }
                for place in recent
            ],
        }

    @router.post("/ordner/waehlen")
    async def choose() -> dict[str, str | None]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech, sentence("refusal.dialog_failed")):
            return {"ordner": await attaching.choose()}

    @router.post("/bueros")
    async def open_office(folder: Folder) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            return {"id": await attaching.open(folder.ordner)}

    @router.post("/bueros/{office}/name", status_code=204)
    async def rename(office: str, name: OfficeName) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            await attaching.rename(office, name.name)

    @router.post("/bueros/{office}/modell", status_code=204)
    async def choose_model(office: str, model: ModelOfRole) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            await attaching.choose_model(office, model.rolle, _choice(model, speech))

    @router.post("/bueros/{office}/ausstattung", status_code=204)
    async def choose_outfit(office: str, chosen: OutfitOfRole) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            await attaching.choose_outfit(office, chosen.rolle, chosen.ausstattung)

    @router.post("/bueros/{office}/schliessen", status_code=204)
    async def close(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(speech):
            await attaching.close(office)

    return router


async def _enclosure(request: Request) -> bytes:
    """Die Datei steht so, wie sie ist, in der Anfrage.

    Zu Großes wird zu Ende gelesen, aber nicht behalten: Bricht der Server vorher ab, erfährt der
    Browser nicht, warum.
    """
    data, size = bytearray(), 0
    async for part in request.stream():
        size += len(part)
        if size <= LARGEST:
            data += part
    if size > LARGEST:
        raise TooLargeError
    if not data:
        raise EmptyEnclosureError
    return bytes(data)


def _founding(founding: Founding, speech: Speech) -> APIRouter:
    """„Team einrichten“: Vorschlag, erste Regeln, dann beides ans Board."""
    router = APIRouter()

    @router.get("/bueros/{office}/team/vorschlag")
    async def propose(office: str) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech):
            proposal = await founding.propose(office)
        return {
            "art": proposal.kind,
            "weil": proposal.because or None,
            "leer": proposal.empty,
            "arten": [
                {"art": kind, "rollen": roles, "zu_zweit": proposal.first_two[kind]}
                for kind, roles in proposal.teams.items()
            ],
        }

    @router.post("/bueros/{office}/team/vorschau")
    async def preview(office: str, chosen: ChosenRoles) -> dict[str, object]:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech):
            rules = founding.rules(office, chosen.crew())
            places = await founding.places(office, chosen.crew())
        return {
            "plaetze": [desk.value if desk else None for desk in places],
            "regeln": [{"text": each.text, "fuer": each.roles} for each in rules],
        }

    @router.post("/bueros/{office}/team", status_code=204)
    async def found(office: str, chosen: NewTeam) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech), board_refusals(speech.say):
            await founding.found(office, chosen.crew(), chosen.rules())

    return router


def _casting(casting: Casting, speech: Speech) -> APIRouter:
    """Rollen eines Büros, auch wenn sein Team schon läuft."""
    router = APIRouter(prefix="/bueros/{office}/rollen")

    @router.post("")
    async def add(office: str, new: NewRole) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        model = _choice(new.mit, speech) if new.mit else None
        with _refused_roles(speech):
            job = Job(new.name, new.aufgabe)
            return {"rolle": await casting.add(office, job, model, new.ausstattung)}

    @router.post("/aendern", status_code=204)
    async def edit(office: str, new: ChangedRole) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech):
            await casting.edit(office, new.rolle, Job(new.name, new.aufgabe))

    @router.post("/ausblenden", status_code=204)
    async def hide(office: str, which: NamedRole) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech):
            await casting.hide(office, which.rolle)

    @router.post("/zurueckholen", status_code=204)
    async def show(office: str, which: NamedRole) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech):
            await casting.show(office, which.rolle)

    @router.post("/uebernehmen", status_code=204)
    async def take_table(office: str) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refused_roles(speech):
            await casting.take_table(office)

    return router


def _reached(reached: Reached) -> dict[str, object]:
    return {"personen": list(reached.people), "nicht_erreicht": reached.missed}


_NOT_STARTED = sentence("refusal.not_started")
_NOT_SAVED = sentence("backup.not_saved")
_ASKS = 428
"""Die Seite fragt nach und schickt es mit `trotzdem` noch einmal."""

_ANSWERS: dict[type[Exception], tuple[int, Sentence]] = {
    UnknownPersonError: (404, sentence("talk.nobody")),
    UnknownOfficeError: (404, sentence("refusal.no_office")),
    UnknownLetterError: (404, sentence("refusal.letter_gone")),
    UnknownAlertError: (404, sentence("refusal.alert_gone")),
    NoDialogError: (404, sentence("refusal.no_dialog")),
    DeliveredError: (409, sentence("refusal.delivered")),
    NotSteerableError: (409, sentence("refusal.not_ours")),
    DialogOpenError: (409, sentence("refusal.dialog_open")),
    UnknownRoleError: (422, sentence("refusal.no_role")),
    NoFolderError: (409, sentence("backup.no_project")),
    UnknownSessionError: (404, sentence("refusal.session_gone")),
    StillRunningError: (409, sentence("refusal.still_running")),
    WindowOpenError: (409, sentence("refusal.window_open")),
    UnclearSessionsError: (503, sentence("refusal.sessions_unclear")),
    RoleTakenError: (_ASKS, sentence("refusal.role_taken")),
    RoleStartingError: (_ASKS, sentence("refusal.role_starting")),
    NoStartsError: (404, sentence("refusal.no_starts")),
    SwitchingError: (409, sentence("update.switching_now")),
    NoClaudeError: (503, sentence("refusal.no_claude")),
    NetworkFolderError: (503, sentence("refusal.network_folder")),
    NoWindowError: (503, sentence("refusal.no_window")),
}


def _choice(model: Model, speech: Speech) -> ModelChoice:
    try:
        return ModelChoice(model.modell, model.aufwand)
    except UnknownModelError:
        raise HTTPException(422, speech.say(sentence("model.unknown"))) from None
    except UnknownEffortError:
        raise HTTPException(422, speech.say(sentence("model.unknown_effort"))) from None


@contextmanager
def _refusals(speech: Speech, broken: Sentence = _NOT_SAVED) -> Generator[None]:
    """Jede Absage ist ein ganzer Satz, den die Seite so zeigt."""
    try:
        yield
    except tuple(_ANSWERS) as error:
        status, why = _ANSWERS[type(error)]
        raise HTTPException(status, speech.say(why)) from None
    except TemplateRefusedError as error:
        raise HTTPException(409, speech.say(error.why)) from None
    except BoardError as error:
        raise HTTPException(503, f"{speech.say(error.problem)}.") from None
    except FolderRefusedError as error:
        raise HTTPException(422, in_words(error.why, speech.say)) from None
    except SourceError as error:
        why = sentence("refusal.settings", problem=error.hint)
        raise HTTPException(503, speech.say(why)) from None
    except OSError:
        raise HTTPException(503, speech.say(broken)) from None


@contextmanager
def _refused_roles(speech: Speech) -> Generator[None]:
    """Wie `_refusals`, dazu alles, was mit einer Rolle nicht geht."""
    try:
        with _refusals(speech):
            yield
    except AlreadyFoundedError:
        raise HTTPException(409, speech.say(sentence("founding.exists"))) from None
    except CrewRefusedError as error:
        raise HTTPException(409, speech.say(error.why)) from None
    except RolesRefusedError as error:
        raise HTTPException(422, speech.say(error.why)) from None


_ABOUT_ENCLOSURES: dict[type[Exception], tuple[int, Sentence]] = {
    UnknownEnclosureError: (404, sentence("enclosure.gone")),
    TooLargeError: (413, sentence("enclosure.too_large", megabytes=LARGEST // 1024**2)),
    EmptyEnclosureError: (422, sentence("enclosure.empty")),
}


@contextmanager
def _refused_enclosures(speech: Speech) -> Generator[None]:
    """Wie `_refusals`, aber in der Sprache der Oberfläche."""
    try:
        yield
    except tuple(_ABOUT_ENCLOSURES) as error:
        status, why = _ABOUT_ENCLOSURES[type(error)]
        raise HTTPException(status, speech.say(why)) from None
    except ClientDisconnect:
        # Das hört niemand mehr. Es soll nur nicht als Absturz im Protokoll stehen.
        raise HTTPException(400) from None


_NOT_KEPT = sentence("relief.not_kept")
_ABOUT_RELIEF: dict[type[Exception], Sentence] = {
    NotRelievableError: sentence("relief.not_possible"),
    AlreadyAskedError: sentence("relief.already_asked"),
    NotAskedError: sentence("relief.not_asked"),
    AlreadyRelievedError: sentence("relief.already_relieved"),
}


def _event(name: str, data: dict[str, object]) -> ServerSentEvent:
    return ServerSentEvent(
        event=name, raw_data=json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    )
