"""`/api/bueros/<id>/board`, `…/karten` und `…/fragen`. Auf der Seite handelt immer der Nutzer."""

import json
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Annotated, Literal
from urllib.parse import quote

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel

from officorama.board.application.board import Board
from officorama.board.application.observing import Fresh
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column, Effort, OnlyIf, Priority, Question, Texts
from officorama.board.domain.insight import Kind as InsightKind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.observations import ObservationDraft, Way
from officorama.board.domain.order import Spot
from officorama.board.domain.refusals import BoardError, Reason, RefusedError, StaleError
from officorama.board.domain.replies import wanted_at
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.wire_board import (
    Json,
    board_as_json,
    card_as_json,
    hits_as_json,
    insight_as_json,
    observation_as_json,
    question_as_json,
)
from officorama.buero.adapters.wire_copy import everything_as_json
from officorama.buero.adapters.wire_exhibits import Shown, looking
from officorama.buero.application.boards import Boards
from officorama.buero.application.exhibiting import Exhibiting
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.shared.language import Say, sentence

LONGEST_SEARCH = 200

_NOT_THERE = {
    Reason.UNKNOWN,
    Reason.NO_CARD,
    Reason.NO_QUESTION,
    Reason.NO_INSIGHT,
    Reason.NOTHING_TO_WAIT_FOR,
    Reason.NO_BACKUP,
    Reason.NO_CHANGE,
    Reason.NO_CASE,
    Reason.NO_OBSERVATION,
    Reason.NO_GUIDELINE,
    Reason.NO_COMMISSION,
    Reason.NO_RECURRING,
}
_NOT_VALID = {
    Reason.MISSING,
    Reason.TOO_LONG,
    Reason.TOO_MANY,
    Reason.START,
    Reason.RECURRING_DAY,
    Reason.NOTHING_BEFORE,
    Reason.ENOUGH,
    Reason.IN_FUTURE,
    Reason.VALUE,
    Reason.ONLY_QUESTIONS,
    Reason.NO_CHOICE,
    Reason.NOT_AN_ANSWER,
}


class MeantFor(BaseModel):
    name: str
    person: str | None = None


class OnlyThese(BaseModel):
    """Eine Frage aus `braucht`, die nur mit diesen Antworten freigibt."""

    nummer: int
    antworten: list[str]

    def only_if(self) -> OnlyIf:
        return OnlyIf(self.nummer, tuple(self.antworten))


class NewCard(BaseModel):
    titel: str
    beschreibung: str = ""
    fertig_wenn: str = ""
    dateien: list[str] = []
    braucht: list[int] = []
    nur_bei: list[OnlyThese] = []
    nutzen: str = ""
    aufwand: Effort | None = None
    erster_schritt: str = ""
    spalte: Column = Column.IDEAS
    prioritaet: Priority = Priority.NORMAL
    fuer: MeantFor | None = None

    def draft(self, meant: Meant | None) -> Draft:
        texts = Texts(
            self.titel,
            self.beschreibung,
            self.fertig_wenn,
            tuple(self.dateien),
            tuple(self.braucht),
            self.nutzen,
            self.aufwand,
            self.erster_schritt,
            tuple(each.only_if() for each in self.nur_bei),
        )
        return Draft(texts, self.spalte, self.prioritaet, meant)


class ChangedTexts(BaseModel):
    """Was fehlt, bleibt, wie es ist."""

    fassung: int
    """Auf der die Änderung beruht."""
    titel: str | None = None
    beschreibung: str | None = None
    fertig_wenn: str | None = None
    dateien: list[str] | None = None
    braucht: list[int] | None = None
    nur_bei: list[OnlyThese] | None = None
    nutzen: str | None = None
    aufwand: Effort | Literal[""] | None = None
    """Leer: keiner angegeben."""
    erster_schritt: str | None = None

    def applied(self, texts: Texts) -> Texts:
        return replace(
            texts,
            title=texts.title if self.titel is None else self.titel,
            description=texts.description if self.beschreibung is None else self.beschreibung,
            done_when=texts.done_when if self.fertig_wenn is None else self.fertig_wenn,
            files=texts.files if self.dateien is None else tuple(self.dateien),
            needs=texts.needs if self.braucht is None else tuple(self.braucht),
            benefit=texts.benefit if self.nutzen is None else self.nutzen,
            effort=texts.effort if self.aufwand is None else self.aufwand or None,
            first_step=texts.first_step if self.erster_schritt is None else self.erster_schritt,
            only_if=texts.only_if
            if self.nur_bei is None
            else tuple(each.only_if() for each in self.nur_bei),
        )


class Goal(BaseModel):
    spalte: Column
    vor: int | None = None
    """Die Karte, vor der sie liegen soll."""
    nach: int | None = None
    """Die Karte, hinter der sie liegen soll. Ohne beide kommt sie an den Platz, der ihr zusteht."""
    grund: str = ""

    def spot(self) -> Spot:
        return Spot(before=self.vor, after=self.nach)


class Urgency(BaseModel):
    prioritaet: Priority


class Assigned(BaseModel):
    fuer: MeantFor | None


class Remark(BaseModel):
    text: str


class Answer(BaseModel):
    antwort: str
    fassung: int
    festhalten: bool = False
    """Ob daraus eine Entscheidung im Wissen wird."""
    grund: str = ""


class NewInsight(BaseModel):
    art: InsightKind
    titel: str
    text: str = ""
    beleg: str = ""
    fuer: list[str] = []
    ersetzt: int | None = None

    def draft(self) -> InsightDraft:
        roles = tuple(self.fuer)
        return InsightDraft(self.art, self.titel, self.text, self.beleg, roles, self.ersetzt)


class NewObservation(BaseModel):
    art: Way
    text: str
    beleg: str = ""
    fuer: list[str] = []

    def draft(self) -> ObservationDraft:
        return ObservationDraft(self.art, self.text, self.beleg, tuple(self.fuer))


class Closed(BaseModel):
    grund: str


class Validity(StrEnum):
    OUTDATED = "ueberholt"
    VALID = "gilt"


class Hiding(StrEnum):
    HIDE = "ausblenden"
    SHOW = "einblenden"


@dataclass(frozen=True, slots=True)
class _Desk:
    """Reicht alles an das Board weiter. Absagen sprechen die Sprache der Oberfläche."""

    boards: Boards
    say: Say
    exhibiting: Exhibiting | None = None

    def shown(self, office: str) -> Shown:
        """Sieht auf der Platte nach: nur dort, wo auch das Board gelesen wird."""
        return looking(self.exhibiting, office)

    def meant(self, wanted: MeantFor | None) -> Meant | None:
        return self.boards.meant(wanted.name, wanted.person) if wanted else None

    def question(self, board: Board, office: str, number: int) -> Json:
        question, contents = board.question(office, number), board.look(office).contents
        return question_as_json(question, wanted_at(question, contents), self.shown(office))

    async def look[T](self, office: str, view: Callable[[Board], T]) -> T:
        with refusals(self.say):
            return await self.boards.look(office, view)

    async def change[T](self, office: str, step: Callable[[Board], T]) -> T:
        with refusals(self.say):
            return await self.boards.change(office, step)

    async def answer(self, office: str, number: int, given: Answer) -> Question:
        with refusals(self.say):
            reason = given.grund if given.festhalten else None
            return await self.boards.answer(office, number, given.antwort, given.fassung, reason)

    async def change_card(self, office: str, number: int, step: Callable[[Board], None]) -> Json:
        def then_look(board: Board) -> Json:
            step(board)
            return card_as_json(board.card(office, number), self.shown(office))

        return await self.change(office, then_look)

    def stale(self, error: StaleError, **current: Json) -> JSONResponse:
        return JSONResponse({"detail": self.say(error.sentence), **current}, status_code=409)


@contextmanager
def refusals(say: Say) -> Generator[None]:
    """Jede Absage ist ein ganzer Satz, den die Seite so zeigt. `StaleError` geht weiter: Dazu
    gehört die neue Fassung."""
    try:
        yield
    except StaleError:
        raise
    except RefusedError as error:
        status = 404 if error.reason in _NOT_THERE else 422 if error.reason in _NOT_VALID else 409
        raise HTTPException(status, say(error.sentence)) from None
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("offices.unknown"))) from None
    except BoardError as error:
        raise HTTPException(503, f"{say(error.problem)}.") from None


class Kind(StrEnum):
    MARKDOWN = "md"
    JSON = "json"


def board_routes(boards: Boards, say: Say, exhibiting: Exhibiting | None = None) -> APIRouter:
    desk = _Desk(boards, say, exhibiting)
    router = APIRouter(prefix="/bueros/{office}")

    @router.get("/board")
    async def board(office: str, ausgeblendet: bool = False) -> Json:  # pyright: ignore[reportUnusedFunction]
        def looked(board: Board) -> Json:
            overview = board.look(office)
            return board_as_json(overview, hidden=ausgeblendet, shown=desk.shown(office))

        return await desk.look(office, looked)

    @router.get("/board/suche")
    async def search(  # pyright: ignore[reportUnusedFunction]
        office: str, wort: Annotated[str, Query(max_length=LONGEST_SEARCH)]
    ) -> JSONResponse:
        found = await desk.look(office, lambda board: board.search(office, wort))
        return JSONResponse(hits_as_json(found))

    @router.get("/board/kopie")
    async def copy(office: str, art: Kind) -> Response:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            name = boards.name_of(office)
        if art is Kind.MARKDOWN:
            text = await desk.look(office, lambda board: board.as_markdown(office, name, say))
            return _file(f"{name}.md", "text/markdown", text)
        everything = await desk.look(office, lambda board: board.everything(office))
        text = json.dumps(everything_as_json(name, everything), ensure_ascii=False, indent=2)
        return _file(f"{name}.json", "application/json", text)

    router.include_router(_cards(desk))
    router.include_router(_steps(desk))
    router.include_router(_questions(desk))
    router.include_router(_knowledge(desk))
    router.include_router(_observations(desk))
    return router


def _file(name: str, kind: str, text: str) -> Response:
    """Der Browser legt es unter diesem Namen ab, statt es zu zeigen."""
    return Response(
        text,
        media_type=kind,
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}"},
    )


def _cards(desk: _Desk) -> APIRouter:
    """Lesen und schreiben. Jede Antwort ist die ganze Karte, wie sie danach aussieht."""
    router = APIRouter(prefix="/karten")

    @router.get("/{number}")
    async def card(office: str, number: int) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await desk.look(
            office, lambda board: card_as_json(board.card(office, number), desk.shown(office))
        )

    @router.post("", status_code=201)
    async def create(office: str, new: NewCard) -> Json:  # pyright: ignore[reportUnusedFunction]
        def created(board: Board) -> Json:
            number = board.create(office, new.draft(desk.meant(new.fuer)), USER)
            return card_as_json(board.card(office, number), desk.shown(office))

        return await desk.change(office, created)

    @router.post("/{number}", response_model=None)
    async def edit(office: str, number: int, texts: ChangedTexts) -> Json | JSONResponse:  # pyright: ignore[reportUnusedFunction]
        def edited(board: Board) -> None:
            board.edit(office, number, texts.applied, texts.fassung, USER)

        try:
            return await desk.change_card(office, number, edited)
        except StaleError as error:
            return desk.stale(error, karte=await card(office, number))

    @router.post("/{number}/kommentare")
    async def comment(office: str, number: int, remark: Remark) -> Json:  # pyright: ignore[reportUnusedFunction]
        def commented(board: Board) -> None:
            board.comment(office, number, remark.text, USER)

        return await desk.change_card(office, number, commented)

    return router


def _steps(desk: _Desk) -> APIRouter:
    """Ziehen, ordnen, verteilen und ausblenden."""
    router = APIRouter(prefix="/karten/{number}")

    @router.post("/verschieben")
    async def move(office: str, number: int, goal: Goal) -> Json:  # pyright: ignore[reportUnusedFunction]
        def moved(board: Board) -> None:
            board.move(office, number, goal.spalte, USER, spot=goal.spot(), reason=goal.grund)

        return await desk.change_card(office, number, moved)

    @router.post("/prioritaet")
    async def prioritise(office: str, number: int, urgency: Urgency) -> Json:  # pyright: ignore[reportUnusedFunction]
        def prioritised(board: Board) -> None:
            board.prioritise(office, number, urgency.prioritaet, USER)

        return await desk.change_card(office, number, prioritised)

    @router.post("/fuer")
    async def assign(office: str, number: int, assigned: Assigned) -> Json:  # pyright: ignore[reportUnusedFunction]
        def given(board: Board) -> None:
            board.assign(office, number, desk.meant(assigned.fuer), USER)

        return await desk.change_card(office, number, given)

    @router.post("/{action}")
    async def hide(office: str, number: int, action: Hiding) -> Json:  # pyright: ignore[reportUnusedFunction]
        def done(board: Board) -> None:
            board.hide_card(office, number, USER, hidden=action is Hiding.HIDE)

        return await desk.change_card(office, number, done)

    return router


def _questions(desk: _Desk) -> APIRouter:
    router = APIRouter(prefix="/fragen/{number}")

    async def changed(office: str, number: int, step: Callable[[Board], None]) -> Json:
        def then_look(board: Board) -> Json:
            step(board)
            return desk.question(board, office, number)

        return await desk.change(office, then_look)

    @router.post("/antwort", response_model=None)
    async def answer(office: str, number: int, given: Answer) -> Json | JSONResponse:  # pyright: ignore[reportUnusedFunction]
        try:
            await desk.answer(office, number, given)
            return await desk.look(office, lambda board: desk.question(board, office, number))
        except StaleError as error:
            return desk.stale(error, frage=await changed(office, number, lambda _: None))

    @router.post("/{action}")
    async def hide(office: str, number: int, action: Hiding) -> Json:  # pyright: ignore[reportUnusedFunction]
        def done(board: Board) -> None:
            board.hide_question(office, number, USER, hidden=action is Hiding.HIDE)

        return await changed(office, number, done)

    return router


def _observations(desk: _Desk) -> APIRouter:
    """Jede Antwort ist der ganze Beitrag, wie er danach aussieht."""
    router = APIRouter(prefix="/beitraege")

    @router.post("")
    async def notice(office: str, new: NewObservation) -> Json:  # pyright: ignore[reportUnusedFunction]
        def noticed(board: Board) -> Json:
            [found] = board.observing.notice(office, (new.draft(),), USER)
            observations = board.observing.every(office)
            known = next((each for each in observations if each.number == found.number), None)
            return {
                "neu": found.fresh is Fresh.NEW,
                "wissen": found.insight,
                "beitrag": observation_as_json(known) if known else None,
            }

        return await desk.change(office, noticed)

    @router.post("/{number}/schliessen")
    async def close(office: str, number: int, closed: Closed) -> Json:  # pyright: ignore[reportUnusedFunction]
        return await desk.change(
            office,
            lambda board: observation_as_json(
                board.observing.close(office, number, closed.grund, USER)
            ),
        )

    return router


def _knowledge(desk: _Desk) -> APIRouter:
    router = APIRouter(prefix="/wissen")

    @router.post("", status_code=201)
    async def note(office: str, new: NewInsight) -> Json:  # pyright: ignore[reportUnusedFunction]
        def noted(board: Board) -> Json:
            number = board.knowledge.note(office, new.draft(), USER)
            return insight_as_json(board.knowledge.look(office, number))

        return await desk.change(office, noted)

    @router.post("/uebernehmen")
    async def take_over(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(desk.say):
            taken = await desk.boards.take_over(office)
        return {"uebernommen": taken.count, "bleibt": list(taken.left)}

    @router.post("/{number}/{validity}")
    async def judge(office: str, number: int, validity: Validity) -> Json:  # pyright: ignore[reportUnusedFunction]
        def judged(board: Board) -> Json:
            if validity is Validity.OUTDATED:
                board.knowledge.outdate(office, number, USER)
            else:
                board.knowledge.confirm(office, number, USER)
            return insight_as_json(board.knowledge.look(office, number))

        return await desk.change(office, judged)

    return router
