"""Eine Nachricht des Model Context Protocol und die Antwort darauf.

Von dem Protokoll braucht es nur das Vorstellen, die Liste der Werkzeuge und ihren Aufruf. Namen und
Angaben der Werkzeuge stehen in `tools.json`. Eine Sitzung liest sie nur beim Start: Was es dort
einmal gab, muss weiter gehen (docs/adr/0033-board-fuer-sitzungen.md).
"""

import json
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import replace
from functools import cache
from pathlib import Path
from typing import cast

from officorama.board.adapters.given import Given, UnfitError
from officorama.board.application.board import Arrangement
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import Meant
from officorama.board.domain.card import Column, Effort, Priority, Texts
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.measuring import Measure
from officorama.board.domain.meetings import Conclusion
from officorama.board.domain.observations import ObservationDraft, Way
from officorama.board.domain.order import Spot
from officorama.board.domain.reforms import FEW, Better, ReformDraft
from officorama.board.domain.refusals import BoardError, RefusedError
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.plaetze.domain.limits import MOST
from officorama.shared.language import Language, Say, sentence

type Json = dict[str, object]

TOOLS = Path(__file__).with_name("tools.json")
IN_ENGLISH = Path(__file__).with_name("tools.en.json")
"""Nur die Beschreibungen, je Werkzeug und Feld. Namen und Felder sind in jeder Sprache gleich."""
VERSION = "2025-06-18"
"""Nennt die Sitzung eine andere Fassung des Protokolls, gilt die: Was wir davon benutzen, ist in
allen gleich."""
_NOT_JSON, _NO_REQUEST, _NO_METHOD = -32700, -32600, -32601


def answer(line: bytes, desk: ToolDesk, say: Say, language: Language = Language.GERMAN) -> bytes:
    """Leer, wenn auf diese Nachricht keine Antwort gehört."""
    try:
        message: object = json.loads(line)
    except ValueError:
        return _error(None, _NOT_JSON, "Parse error")
    if not isinstance(message, dict) or "method" not in message:
        return _error(None, _NO_REQUEST, "Invalid Request")
    request = cast("Json", message)
    if "id" not in request:
        return b""
    given = request.get("params")
    params = cast("Json", given) if isinstance(given, dict) else {}
    match request["method"]:
        case "initialize":
            result = _introduced(params, desk)
        case "tools/list":
            result = {
                "tools": offered(
                    language, leads=desk.leads, examines=desk.examines, chairs=desk.chairs
                )
            }
        case "tools/call":
            result = _called(params, desk, say)
        case "ping":
            result = {}
        case _:
            return _error(request["id"], _NO_METHOD, "Method not found")
    return _line({"jsonrpc": "2.0", "id": request["id"], "result": result})


def offered(
    language: Language = Language.GERMAN,
    *,
    leads: bool,
    examines: bool = False,
    chairs: bool = False,
) -> list[Json]:
    """Jede Beschreibung kostet jede Sitzung Tokens. Darum sehen nur Leitung und Prüfer ihre
    eigenen."""
    left_out = {
        "team" if leads else "lead",
        *([] if examines else ["examiner"]),
        *([] if chairs else ["chair"]),
    }
    return [
        {key: value for key, value in tool.items() if key != "for"}
        for tool in _tools(language).values()
        if tool.get("for") not in left_out
    ]


@cache
def _tools(language: Language = Language.GERMAN) -> Mapping[str, Json]:
    tools = cast("list[Json]", json.loads(TOOLS.read_text(encoding="utf-8")))
    if language is Language.ENGLISH:
        english = cast("dict[str, str]", json.loads(IN_ENGLISH.read_text(encoding="utf-8")))
        for tool in tools:
            _describe(tool, english)
    return {str(tool["name"]): tool for tool in tools}


def _describe(tool: Json, texts: Mapping[str, str]) -> None:
    """Setzt die Beschreibungen ein. Fehlt eine, bleibt die deutsche."""
    name = str(tool["name"])
    for key, each in ((name, tool), *_fields(name, cast("Json", tool["inputSchema"]))):
        if key in texts:
            each["description"] = texts[key]


def _fields(name: str, schema: Json) -> Iterator[tuple[str, Json]]:
    """Auch die in einer Liste: `aufgefallen.punkte.art`."""
    for key, each in cast("Mapping[str, Json]", schema.get("properties", {})).items():
        yield f"{name}.{key}", each
        yield from _fields(f"{name}.{key}", cast("Json", each.get("items", {})))


def _introduced(params: Json, desk: ToolDesk) -> Json:
    wanted = params.get("protocolVersion")
    return {
        "protocolVersion": wanted if isinstance(wanted, str) else VERSION,
        "capabilities": {"tools": {}},
        "serverInfo": {"name": "officorama", "version": "1"},
        "instructions": desk.welcome(),
    }


def _called(params: Json, desk: ToolDesk, say: Say) -> Json:
    """Eine Absage ist eine Antwort, kein Fehler des Protokolls: Die Sitzung soll sie lesen."""
    try:
        return _said(_carried_out(params, desk))
    except UnfitError as error:
        return _said(say(error.why), refused=True)
    except RefusedError as error:
        return _said(say(error.sentence), refused=True)
    except BoardError as error:
        return _said(say(sentence("desk.broken", problem=error.problem)), refused=True)


def _carried_out(params: Json, desk: ToolDesk) -> str:
    name = str(params.get("name"))
    arguments: object = params.get("arguments") or {}
    if name not in _DO:
        raise UnfitError(sentence("desk.unknown_tool", name=name))
    if not isinstance(arguments, dict):
        raise UnfitError(sentence("desk.field_wrong", name="arguments"))
    return _DO[name](desk, Given(cast("Json", arguments), _schema(name)))


def _schema(name: str) -> Collection[str]:
    schema = cast("Mapping[str, Json]", _tools()[name]["inputSchema"])
    return schema["properties"].keys()


def _tasks(desk: ToolDesk, given: Given) -> str:
    column = given.one_of(Column, "spalte")
    first = given.number_or_none("ab")
    if given.has("auftrag"):
        return desk.commission(given.number("auftrag"))
    return desk.tasks() if column is None else desk.column(column, first or 1)


def _report(desk: ToolDesk, given: Given) -> str:
    if given.has("aufgeteilt"):
        return desk.split_up(given.number("aufgeteilt"), given.text("text"))
    files = given.texts("dateien")
    if given.flag("uebergabe", otherwise=False):
        return desk.hand_over(given.number_or_none("nummer"), given.text("text"), files)
    return desk.report(given.number("nummer"), given.text("text"), files)


def _submit(desk: ToolDesk, given: Given) -> str:
    number, remark = given.number("nummer"), given.text("bemerkung", "")
    files = given.texts("dateien")
    if given.flag("zurueck", otherwise=False):
        return desk.give_back(number, remark, files)
    return desk.submit(number, remark, files)


def _create(desk: ToolDesk, given: Given) -> str:
    """Vorschlagen und Anlegen: Was nur die Leitung darf, prüft der Kern."""
    needs, only_if = given.needs("braucht")
    texts = Texts(
        given.text("titel"),
        given.text("beschreibung", ""),
        given.text("fertig_wenn", ""),
        given.texts("dateien"),
        needs,
        given.text("nutzen", ""),
        given.one_of(Effort, "aufwand"),
        given.text("erster_schritt", ""),
        only_if,
    )
    role, commission = given.text("fuer", "").strip(), given.number_or_none("auftrag")
    # Was der Nutzer in Auftrag gab, muss er nicht noch einmal als Idee freigeben.
    usual = Column.IDEAS if commission is None else Column.NEXT
    return desk.create(
        Draft(
            texts,
            given.one_of(Column, "spalte") or usual,
            meant_for=Meant(role) if role else None,
            commission=commission,
        )
    )


def _arrange(desk: ToolDesk, given: Given) -> str:
    number = given.number("nummer")
    if not given.has("spalte", "prioritaet", "fuer", "vor", "nach", "braucht", "auftrag"):
        raise UnfitError(sentence("desk.field_missing", name="spalte"))
    needs, only_if = given.needs("braucht")
    return desk.arrange(
        number,
        Arrangement(
            given.one_of(Column, "spalte"),
            given.one_of(Priority, "prioritaet"),
            given.text("fuer") if given.has("fuer") else None,
            Spot(before=given.number_or_none("vor"), after=given.number_or_none("nach")),
            needs if given.has("braucht") else None,
            given.text("grund", ""),
            only_if,
            given.number_or_none("auftrag"),
        ),
    )


def _ask(desk: ToolDesk, given: Given) -> str:
    return desk.ask(
        QuestionDraft(
            given.text("frage"),
            given.texts("antworten"),
            given.text("empfehlung"),
            given.text("hintergrund", ""),
            given.number_or_none("karte"),
            given.texts("dateien"),
            given.text("fuer", ""),
        )
    )


def _reform(desk: ToolDesk, given: Given) -> str:
    """Mit `nummer` kommt nur ein Hinweis zu einer bestehenden."""
    if given.has("nummer"):
        return desk.numbers.hint(given.number("nummer"), given.text("hinweis"))
    since, hint = given.moment_or_none("seit"), given.text("hinweis", "")
    return desk.numbers.propose(replace(_change(given), since=since, hint=hint))


def _change(given: Given) -> ReformDraft:
    wanted = given.text("gemessen_an")
    measure = next((each for each in Measure if each.value == wanted.strip()), None)
    return ReformDraft(
        given.text("was"),
        measure,
        "" if measure else wanted,
        given.text("je", ""),
        given.number("ab_faellen") if given.has("ab_faellen") else FEW,
        given.one_of(Better, "besser") or Better.LESS,
        given.pairs("vorher"),
    )


def _meeting(desk: ToolDesk, given: Given) -> str:
    """Ohne Angaben kommt, was auszuwerten ist."""
    if not given.has(*_schema("meeting")):
        return desk.meeting.agenda()
    return desk.meeting.conclude(
        Conclusion(
            given.text("zusammenfassung"),
            given.text("widersprueche", ""),
            given.text("urteil", ""),
            _change(given) if given.has("was", "gemessen_an") else None,
            _roles(given),
            given.numbers("beitraege"),
        ),
        [
            (each.number("nummer"), each.text("grund"))
            for each in (given.items("schliessen", _CLOSING) if given.has("schliessen") else ())
        ],
    )


def _decide(desk: ToolDesk, given: Given) -> str:
    """Ohne Angaben kommt der Vorschlag, der auf die Leitung wartet."""
    if not given.has(*_schema("regel_entscheiden")):
        return desk.meeting.proposal()
    return desk.meeting.decide(
        given.number("nummer"),
        given.flag("gut"),
        given.text("was", ""),
        _roles(given) if given.has("fuer") else None,
        given.text("grund", ""),
    )


def _case(desk: ToolDesk, given: Given) -> str:
    reform = given.number("aenderung")
    if given.has("nummer"):
        return desk.numbers.leave_out(reform, given.number("nummer"), given.text("zaehlt_nicht"))
    return desk.numbers.add_case(reform, given.text("fall"), given.amount("wert"))


def _knowledge(desk: ToolDesk, given: Given) -> str:
    """Eintragen, wenn ein Titel dabei ist, sonst suchen."""
    old = given.number_or_none("ueberholt")
    if not given.has("titel", "text", "art", "beleg", "fuer"):
        return desk.find(given.text("suche", "")) if old is None else desk.outdate(old)
    title, kind = given.text("titel"), given.one_of(Kind, "art")
    if kind is None:
        raise UnfitError(sentence("desk.field_missing", name="art"))
    text, proof = given.text("text", ""), given.text("beleg", "")
    draft = InsightDraft(kind, title, text, proof, _roles(given), old)
    return desk.note(draft)


def _notice(desk: ToolDesk, given: Given) -> str:
    """Melden, wenn ein Punkt dabei ist, sonst lesen, was fürs Meeting vorgemerkt ist."""
    if not given.has("punkte"):
        return desk.noticed_workflow()
    return desk.notice([_observed(each) for each in given.items("punkte", _POINT)])


def _observed(given: Given) -> ObservationDraft:
    way = given.one_of(Way, "art")
    if way is None:
        raise UnfitError(sentence("desk.field_missing", name="art"))
    return ObservationDraft(way, given.text("text"), given.text("beleg", ""), _roles(given))


def _roles(given: Given) -> tuple[str, ...]:
    return tuple(role.strip() for role in given.text("fuer", "").split(",") if role.strip())


def _slot(desk: ToolDesk, given: Given) -> str:
    program, count = given.text("programm"), given.number_or_none("anzahl")
    if desk.slots is None:
        raise UnfitError(sentence("desk.unknown_tool", name="platz"))
    if given.flag("zurueck", otherwise=False):
        return desk.slots.give_back(program)
    if count is not None and not 1 <= count <= MOST:
        raise UnfitError(sentence("desk.field_wrong", name="anzahl"))
    return desk.slots.ask(program, count or 1)


_CLOSING = ("nummer", "grund")
_POINT = ("art", "text", "beleg", "fuer")
_DO: Mapping[str, Callable[[ToolDesk, Given], str]] = {
    "einstieg": lambda desk, _: desk.begin(),
    "aufgaben": _tasks,
    "karte": lambda desk, given: desk.card(
        given.number("nummer"), everything=given.flag("alles", otherwise=False)
    ),
    "nehmen": lambda desk, given: desk.take(given.number("nummer")),
    "melden": _report,
    "abgeben": _submit,
    "pruefen": lambda desk, given: desk.check(
        given.number("nummer"), given.flag("gut"), given.text("grund", "")
    ),
    "vorschlagen": _create,
    "anlegen": _create,
    "ordnen": _arrange,
    "fragen": _ask,
    "wissen": _knowledge,
    "aufgefallen": _notice,
    "regeln": lambda desk, _: desk.rules(),
    "regel_vorschlagen": lambda desk, given: desk.propose_rule(given.text("text"), _roles(given)),
    "regel_entscheiden": _decide,
    "zahlen": lambda desk, given: desk.numbers.look(given.number_or_none("aenderung")),
    "aenderung": _reform,
    "fall": _case,
    "meeting": _meeting,
    "platz": _slot,
}


def _said(text: str, *, refused: bool = False) -> Json:
    result: Json = {"content": [{"type": "text", "text": text}]}
    return result | {"isError": True} if refused else result


def _error(request: object, code: int, message: str) -> bytes:
    return _line({"jsonrpc": "2.0", "id": request, "error": {"code": code, "message": message}})


def _line(message: Json) -> bytes:
    """Nur ASCII, Umlaute als `\\u00fc`: So kann keine Kodierung von Windows dazwischenkommen."""
    return json.dumps(message, separators=(",", ":")).encode()
