"""`…/ablauf`: die Ansicht „Zahlen“. Jede Antwort ist alles, wie es danach dasteht."""

from datetime import datetime

from fastapi import APIRouter
from pydantic import AwareDatetime, BaseModel

from officorama.board.application.measuring import Measuring
from officorama.board.application.meeting import Meetings
from officorama.board.domain.actors import USER
from officorama.board.domain.measuring import Measure
from officorama.board.domain.reforms import FEW, Better, ReformDraft
from officorama.board.domain.rule import Decision
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.adapters.wire_numbers import numbers_as_json
from officorama.buero.application.numbering import Numbering
from officorama.shared.language import Say


class NewCase(BaseModel):
    text: str
    wert: float


class NewReform(BaseModel):
    was: str
    mass: Measure | None = None
    gezaehlt: str = ""
    je: str = ""
    genug: int = FEW
    besser: Better = Better.LESS
    vorher: list[NewCase] = []
    seit: AwareDatetime | None = None
    """Ohne: ab jetzt."""
    hinweis: str = ""

    def draft(self) -> ReformDraft:
        since: datetime | None = self.seit
        return ReformDraft(
            change=self.was,
            measure=self.mass,
            own=self.gezaehlt,
            per=self.je,
            enough=self.genug,
            better=self.besser,
            before=tuple((case.text, case.wert) for case in self.vorher),
            since=since,
            hint=self.hinweis,
        )


class Reason(BaseModel):
    grund: str = ""
    """Warum er nicht zählt; leer: Er zählt wieder."""


class Decided(BaseModel):
    art: Decision
    was: str = ""
    """Leer: so, wie sie vorgeschlagen ist."""
    fuer: list[str] | None = None
    """Für welche Rollen, leer: für alle. Ohne: wie vorgeschlagen."""
    grund: str = ""


class Remark(BaseModel):
    text: str


def number_routes(numbering: Numbering, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/ablauf")

    @router.get("")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return numbers_as_json(await numbering.look(office), say)

    @router.post("", status_code=201)
    async def propose(office: str, new: NewReform) -> Json:  # pyright: ignore[reportUnusedFunction]
        def step(numbers: Measuring) -> None:
            numbers.propose(office, new.draft(), USER)

        with refusals(say):
            return numbers_as_json(await numbering.change(office, step), say)

    @router.post("/uebernehmen")
    async def take_over(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say):
            return numbers_as_json(await numbering.take_over(office), say)

    router.include_router(_one(numbering, say))
    return router


def _one(numbering: Numbering, say: Say) -> APIRouter:
    """Was zu einer Änderung dazukommt."""
    router = APIRouter(prefix="/{number}")

    @router.post("/faelle")
    async def add_case(office: str, number: int, new: NewCase) -> Json:  # pyright: ignore[reportUnusedFunction]
        def step(numbers: Measuring) -> None:
            numbers.add_case(office, number, new.text, new.wert, USER)

        with refusals(say):
            return numbers_as_json(await numbering.change(office, step), say)

    @router.post("/faelle/{case}/zaehlt")
    async def leave_out(office: str, number: int, case: int, reason: Reason) -> Json:  # pyright: ignore[reportUnusedFunction]
        def step(numbers: Measuring) -> None:
            numbers.leave_out(office, number, case, reason.grund, USER)

        with refusals(say):
            return numbers_as_json(await numbering.change(office, step), say)

    @router.post("/entscheidung")
    async def decide(office: str, number: int, decided: Decided) -> Json:  # pyright: ignore[reportUnusedFunction]
        def step(meetings: Meetings) -> None:
            meetings.decide(
                office,
                number,
                decided.art,
                USER,
                change=decided.was,
                roles=decided.fuer,
                reason=decided.grund,
            )

        with refusals(say):
            return numbers_as_json(await numbering.decide(office, step), say)

    @router.post("/hinweise")
    async def hint(office: str, number: int, remark: Remark) -> Json:  # pyright: ignore[reportUnusedFunction]
        def step(numbers: Measuring) -> None:
            numbers.hint(office, number, remark.text, USER)

        with refusals(say):
            return numbers_as_json(await numbering.change(office, step), say)

    return router
