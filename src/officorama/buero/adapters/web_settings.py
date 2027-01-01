"""`/api/einstellungen`: die Ansicht „Einstellungen“, und die Datei zum Mitnehmen."""

import json
from collections.abc import Generator, Mapping
from contextlib import contextmanager
from html import escape
from typing import cast

from fastapi import APIRouter, HTTPException
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from officorama.buero.adapters.brought_offices import brought_from
from officorama.buero.adapters.office_entries import (
    UnclearOfficesError,
    offices_as_json,
)
from officorama.buero.adapters.own_files import LAYOUT
from officorama.buero.adapters.web_board import refusals
from officorama.buero.adapters.wire_board import Json
from officorama.buero.application.preferences import Overview, Preferences
from officorama.buero.domain.offices import NoFolderError
from officorama.buero.domain.settings import (
    Area,
    Choice,
    Elsewhere,
    Folder,
    Held,
    Kind,
    Line,
    Lines,
    Number,
    Switch,
    UnfitValueError,
    UnknownSettingError,
)
from officorama.buero.ports.safety import SafeFolderError
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Say, Sentence, in_words, sentence

FILE = "officorama-einstellungen.json"
_MARK, _MARK_BEFORE = "officorama", "teambuero"
"""Daran erkennt das Büro seine Datei, auch eine von vor der Umbenennung (ADR 0085)."""
_KINDS: dict[type[Kind], str] = {
    Switch: "schalter",
    Choice: "auswahl",
    Number: "zahl",
    Line: "text",
    Lines: "liste",
    Folder: "ordner",
    Elsewhere: "ansicht",
}


class Chosen(BaseModel):
    wert: object
    """`None`: wieder die Voreinstellung."""


def settings_routes(preferences: Preferences, say: Say) -> APIRouter:
    router = APIRouter()

    @router.get("/einstellungen")
    async def look() -> Json:  # pyright: ignore[reportUnusedFunction]
        return _overview_as_json(await preferences.overview(), say)

    @router.get("/einstellungen/datei")
    async def take_along() -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        # Nur was angemeldet ist: Stünde in der Datei ein Schlüssel, bliebe er dort.
        with _refusals(say):
            offices = offices_as_json(preferences.offices())
        for office in offices:
            office.pop("kopie_ins_projekt", None)
        content = {
            _MARK: "einstellungen",
            "fassung": LAYOUT,
            "allgemein": dict(await preferences.values()),
            "bueros": offices,
        }
        return JSONResponse(
            content, headers={"Content-Disposition": f'attachment; filename="{FILE}"'}
        )

    @router.post("/einstellungen/einlesen")
    async def read_in(content: dict[str, object]) -> Json:  # pyright: ignore[reportUnusedFunction]
        values, rows = _contents(content, say)
        try:
            offices = brought_from(rows)
        except UnclearOfficesError:
            raise HTTPException(422, say(sentence("setting.not_ours"))) from None
        with _refusals(say):
            left = await preferences.read_in(values, offices)
        return {
            "ausgelassen": [
                {"was": in_words(each.what, say), "warum": in_words(each.why, say)} for each in left
            ]
        }

    @router.post("/einstellungen/{key}")
    async def choose(key: str, chosen: Chosen) -> Json:  # pyright: ignore[reportUnusedFunction]
        with _refusals(say):
            return {"aenderung": await preferences.choose(key, chosen.wert)}

    @router.post("/bueros/{office}/einstellungen/{key}")
    async def choose_for(office: str, key: str, chosen: Chosen) -> Json:  # pyright: ignore[reportUnusedFunction]
        with refusals(say), _refusals(say):
            return {"aenderung": await preferences.choose_for(office, key, chosen.wert)}

    return router


def look_as_json(preferences: Preferences) -> Json:
    look = preferences.look
    return {
        "aenderung": look.change,
        "sprache": look.language,
        "helligkeit": look.brightness,
        "bewegung": look.motion,
        "ton": look.sound,
        "lautstaerke": look.volume,
        "mitteilungen": look.notices,
    }


def look_in_page(preferences: Preferences | None) -> str:
    """Für `index.html`, damit die Seite nicht erst hell und dann dunkel erscheint."""
    if preferences is None:
        return "{}"
    preferences.look_again()
    return escape(json.dumps(look_as_json(preferences) | {"umzug": preferences.adopts}))


def _contents(content: Mapping[str, object], say: Say) -> tuple[Mapping[str, object], object]:
    """Eine andere Datei ändert nichts, auch keine von einem neueren Officorama."""
    layout, values = content.get("fassung"), content.get("allgemein")
    marks = (content.get(_MARK), content.get(_MARK_BEFORE))
    if "einstellungen" not in marks or not isinstance(values, dict):
        raise HTTPException(422, say(sentence("setting.not_ours")))
    if not isinstance(layout, int) or layout > LAYOUT:
        raise HTTPException(422, say(sentence("setting.newer")))
    return cast("dict[str, object]", values), content.get("bueros", [])


def _overview_as_json(overview: Overview, say: Say) -> Json:
    def of(area: Area) -> list[Json]:
        return [_held_as_json(each, say) for each in overview.general if each.setting.area is area]

    return {
        "gesperrt": None if overview.locked is None else in_words(overview.locked, say),
        "datei": overview.place,
        "version": overview.version,
        "allgemein": of(Area.GENERAL),
        "daten": of(Area.DATA),
        "ueber": of(Area.ABOUT),
        "bueros": [
            {
                "id": office.id,
                "name": office.name,
                "einstellungen": [_held_as_json(each, say) for each in held],
            }
            for office, held in overview.offices
        ],
    }


def _held_as_json(held: Held, say: Say) -> Json:
    setting, kind = held.setting, held.setting.kind
    options: list[tuple[str, str | Sentence]] = []
    if isinstance(kind, Choice):
        options = [(option.value, option.name) for option in kind.options]
        if held.value not in dict(options):  # Eine genaue Kennung steht in keiner Liste.
            options.append((str(held.value), str(held.value)))
    return {
        "schluessel": setting.key,
        "name": say(setting.name),
        "erklaerung": say(setting.explains),
        "art": _KINDS[type(kind)],
        "wert": held.value,
        "voreinstellung": held.default,
        "abweichend": held.differs,
        "hinweis": None if held.note is None else in_words(held.note, say),
        "auswahl": [{"wert": value, "name": in_words(name, say)} for value, name in options],
        "grenzen": (
            {"von": kind.least, "bis": kind.most, "einheit": say(kind.unit)}
            if isinstance(kind, Number)
            else None
        ),
        "laengstens": kind.longest if isinstance(kind, Line) else None,
        "ansicht": kind.view if isinstance(kind, Elsewhere) else None,
        "neu": say(kind.adds) if isinstance(kind, Elsewhere) and kind.adds else None,
    }


@contextmanager
def _refusals(say: Say) -> Generator[None]:
    """Jede Absage ist ein ganzer Satz. Es gilt dann nicht."""
    try:
        yield
    except UnknownSettingError:
        raise HTTPException(404, say(sentence("setting.unknown"))) from None
    except (UnfitValueError, SafeFolderError) as error:
        raise HTTPException(422, in_words(error.why, say)) from None
    except NoFolderError:
        raise HTTPException(409, say(sentence("backup.no_project"))) from None
    except SourceError as error:
        raise HTTPException(503, say(sentence("refusal.settings", problem=error.hint))) from None
    except OSError:
        raise HTTPException(503, say(sentence("backup.not_saved"))) from None
