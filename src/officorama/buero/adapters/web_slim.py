"""`/api/bueros/<id>/schlank`: die Ansicht „Schlanke Sitzungen“."""

from collections.abc import Generator, Iterable, Mapping
from contextlib import contextmanager
from typing import Annotated

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field, StringConstraints

from officorama.buero.adapters.extras_json import extras_as_json
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.slimming import Outlook, Slimming
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.buero.domain.slimming import OfficeSlim, Used
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, sentence
from officorama.steuerung.domain.slim import Extra, Kind

type Name = Annotated[str, StringConstraints(min_length=1, max_length=300)]
type Names = Annotated[tuple[Name, ...], Field(max_length=2000)]


class Kept(BaseModel):
    plugins: Names = ()
    server: Names = ()
    skills: Names = ()
    werkzeuge: Names = ()

    def extras(self) -> frozenset[Extra]:
        lists = {
            Kind.PLUGIN: self.plugins,
            Kind.SERVER: self.server,
            Kind.SKILL: self.skills,
            Kind.TOOL: self.werkzeuge,
        }
        return frozenset(Extra(kind, name) for kind, names in lists.items() for name in names)


class KeptByRole(BaseModel):
    rolle: Annotated[str, StringConstraints(min_length=1, max_length=40)]
    bleibt: Kept


class Choice(BaseModel):
    an: bool
    bleibt: Kept
    rollen: Annotated[tuple[KeptByRole, ...], Field(max_length=100)] = ()

    def slim(self) -> OfficeSlim:
        roles = {row.rolle: extras for row in self.rollen if (extras := row.bleibt.extras())}
        return OfficeSlim(self.an, self.bleibt.extras(), roles)


def slim_routes(slimming: Slimming, say: Say) -> APIRouter:
    router = APIRouter(prefix="/bueros/{office}/schlank")

    @router.get("")
    async def look(office: str) -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return _outlook_as_json(await slimming.look(office))

    @router.post("", status_code=204)
    async def choose(office: str, choice: Choice) -> None:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            await slimming.choose(office, choice.slim())

    return router


def _outlook_as_json(outlook: Outlook) -> Json:
    choice, proposed = outlook.choice, outlook.proposed
    return {
        "an": choice.on,
        "gewaehlt": choice.chosen,
        **_kept(choice),
        "vorhanden": [_extra(each, outlook.usage) for each in sorted(outlook.there)],
        "seit": outlook.since.isoformat(timespec="seconds") if outlook.since else None,
        "vorschlag": _kept(proposed) if proposed else None,
        "unlesbar": list(outlook.unreadable),
    }


def _kept(slim: OfficeSlim) -> Json:
    return {
        "bleibt": _every_kind(slim.kept),
        "rollen": [
            {"rolle": role, "bleibt": _every_kind(extras)} for role, extras in slim.roles.items()
        ],
    }


def _every_kind(extras: Iterable[Extra]) -> Json:
    return {**{kind.value: [] for kind in Kind}, **extras_as_json(extras)}


def _extra(extra: Extra, usage: Mapping[Extra, Used]) -> Json:
    return {
        "art": extra.kind.value,
        "name": extra.name,
        "benutzt": usage.get(extra, Used()).times,
    }


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    try:
        yield
    except UnknownOfficeError:
        raise HTTPException(404, say(sentence("slim.no_office"))) from None
    except NoFolderError:
        raise HTTPException(409, say(sentence("slim.no_folder"))) from None
    except OSError, SourceError:
        raise HTTPException(503, say(sentence("slim.not_saved"))) from None
