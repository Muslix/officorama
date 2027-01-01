"""Eine Zeile aus einem Protokoll von Claude Code, übersetzt in Einträge.

Der Aufbau ist nicht dokumentiert und kann sich ändern (docs/spec.md, 3.2). Deshalb verlässt sich
hier nichts auf ein Feld: Was fehlt oder anders aussieht, macht die Zeile höchstens unverständlich.
"""

import json
import re
from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from datetime import datetime
from typing import cast

from officorama.sitzungen.domain.beginning import Asked, Called, Got, Step
from officorama.sitzungen.domain.commands import over_in
from officorama.sitzungen.domain.events import (
    Answered,
    Compacted,
    EffortSet,
    Ending,
    Entry,
    MessageReceived,
    MessageSent,
    Said,
    Spent,
    Titled,
    Told,
    ToolFinished,
    ToolStarted,
    TurnEnded,
    UserWrote,
    Woken,
)
from officorama.sitzungen.domain.helper import HelperEntry
from officorama.sitzungen.domain.helper import Told as Tasked
from officorama.sitzungen.domain.tokens import Tokens
from officorama.sitzungen.domain.tools import (
    activity_of,
    files_read,
    questions_of,
    sentence_of,
    shorten,
    tidies,
    works,
)

type Row = Mapping[str, object]

# Die meisten Bytes stehen in Zeilen, die uns nichts angehen. Ein Blick auf ihre Art genügt.
_OF_INTEREST = re.compile(
    rb'"type":\s*"(?:call-started|assistant|user|system|api-request|ai-title|custom-title'
    rb'|queued_command|hook_additional_context)"'
)
_ANSWER_OR_RESULT = re.compile(rb'"type":\s*"(?:assistant|tool_result)"')
_ANSWER_OR_INPUT = re.compile(rb'"type":\s*"(?:assistant|user)"')
_LAST_WORDS = ("end_turn", "stop_sequence", "max_tokens", "refusal")
"""Mit diesen `stop_reason` hört ein Helfer auf. Bei jedem anderen macht er weiter."""
_INTERRUPTED = "[Request interrupted by user"
_MADE_UP = "<synthetic>"
"""Diese Antwort kommt nicht vom Modell, sondern von Claude Code: meist ein Fehler der API."""
_NOTHING_TO_SAY = "No response requested."
# Zeilen vom Typ `user`, die Claude Code selbst schreibt und die keinen Zug beginnen.
_NO_INPUT = ("isCompactSummary", "isVisibleInTranscriptOnly")
_NO_INPUT_TEXT = ("<local-command-", "<command-name>", "<command-message>", "<bash-")
# In welchem Feld der Eingabe steht, welcher Skill oder Helfer gemeint ist.
_WHICH = {"Skill": "skill", "Agent": "subagent_type", "Task": "subagent_type"}
_REFUSED = ("The user doesn't want to", _INTERRUPTED)
_LONGEST_ERROR = 300


def entries(line: bytes, helper: str | None = None) -> tuple[Entry, ...] | None:
    """`None`, wenn die Zeile kaputt ist, anders aussieht als erwartet oder uns nichts angeht."""
    if not _OF_INTEREST.search(line):
        return None
    try:
        row: object = json.loads(line)
    except ValueError, RecursionError:
        return None
    if not isinstance(row, dict):
        return None
    try:
        return tuple(_read(cast("Row", row), helper))
    except _UnknownShapeError:
        return None


def moment_of(line: bytes) -> datetime | None:
    """Wann die Zeile geschrieben wurde, auch wenn uns sonst nichts an ihr angeht. `None`, wenn sie
    es nicht sagt oder nur ein Stück einer Zeile ist."""
    if b'"timestamp"' not in line:
        return None
    try:
        row: object = json.loads(line)
        return _at(cast("Row", row)) if isinstance(row, dict) else None
    except ValueError, RecursionError, _UnknownShapeError:
        return None


def steps(line: bytes) -> tuple[Step, ...]:
    """Was die Zeile über den Anfang der Sitzung sagt. Helfer haben ihren eigenen Kontext."""
    if not _ANSWER_OR_RESULT.search(line):
        return ()
    try:
        row: object = json.loads(line)
        return tuple(_steps(cast("Row", row))) if isinstance(row, dict) else ()
    except ValueError, RecursionError, _UnknownShapeError:
        return ()


def helper_entries(line: bytes) -> tuple[HelperEntry, ...]:
    """Was die Zeile aus dem Protokoll eines Helfers über ihn selbst sagt. `entries` erzählt aus ihr
    nur, was seine Sitzung betrifft."""
    if not _ANSWER_OR_INPUT.search(line):
        return ()
    try:
        row: object = json.loads(line)
        return tuple(_of_helper(cast("Row", row))) if isinstance(row, dict) else ()
    except ValueError, RecursionError, _UnknownShapeError:
        return ()


def _of_helper(row: Row) -> Iterator[HelperEntry]:
    message = _part(row, "message")
    if row.get("type") == "user":
        yield from (each for each in _user(row, "") if isinstance(each, ToolFinished))
        text = _joined(_blocks(message))
        if text.startswith(_INTERRUPTED):
            yield TurnEnded(_at(row), Ending.INTERRUPTED)
        elif text and not _is_no_input(row, text):
            yield Tasked(_at(row), text)
    elif row.get("type") == "assistant":
        at, text = _at(row), _joined(_blocks(message))
        if message.get("model") == _MADE_UP:
            yield _without_model(row, text, at)
            return
        yield from (each for each in _assistant(row, "") if isinstance(each, Spent | ToolStarted))
        if text.strip():
            yield Said(at, text)
        if _text(message, "stop_reason") in _LAST_WORDS:
            yield TurnEnded(at, Ending.DONE)


def _steps(row: Row) -> Iterator[Step]:
    message = _part(row, "message")
    if row.get("isSidechain") is True or message.get("model") == _MADE_UP:
        return
    answer, usage = _text(message, "id"), _part(message, "usage")
    if answer and usage:
        yield Asked(answer, _tokens(usage).prompt)
    for block in _blocks(message):
        if block.get("type") == "tool_use":
            tool, given = _required(block, "name"), _part(block, "input")
            yield Called(_required(block, "id"), files_read(tool, given), works(tool, given))
        elif block.get("type") == "tool_result":
            said = _joined(_blocks(block)) if "content" in block else ""
            yield Got(_required(block, "tool_use_id"), len(said))


class _UnknownShapeError(Exception):
    """Die Zeile hat nicht den Aufbau, den wir kennen."""


def _read(row: Row, helper: str | None) -> Iterator[Entry]:
    reader = _READERS.get(_text(row, "type"))
    if reader is None:
        raise _UnknownShapeError
    if row.get("isSidechain") is True:
        helper = helper or _text(row, "agentId") or "unbekannt"
    return reader(row, helper)


def _call_started(row: Row, helper: str | None) -> Iterator[Entry]:
    yield _started(row, _required(row, "toolUseId"), _at(row), helper)


def _request(row: Row, helper: str | None) -> Iterator[Entry]:
    effort = _text(_part(_part(row, "params"), "output_config"), "effort")
    if helper is None:
        yield EffortSet(effort or None)


def _title(row: Row, _helper: str | None) -> Iterator[Entry]:
    if row.get("type") == "custom-title":
        yield Titled(_required(row, "customTitle"), chosen=True)
    else:
        yield Titled(_required(row, "aiTitle"), chosen=False)


def _assistant(row: Row, helper: str | None) -> Iterator[Entry]:
    message, at = _part(row, "message"), _at(row)
    blocks, answer = _blocks(message), _text(message, "id") or None
    if message.get("model") == _MADE_UP:
        if helper is None:
            yield _without_model(row, _joined(blocks), at)
        return
    if helper is None and answer:
        yield Answered(at, answer)
    if helper is None and (text := _joined(blocks)).strip():
        yield Said(at, text)
    usage = _part(message, "usage")
    if answer and usage:
        yield Spent(at, answer, _text(message, "model"), _tokens(usage), helper)
    for block in blocks:
        if block.get("type") == "tool_use":
            call, given = _required(block, "id"), _part(block, "input")
            if block.get("name") == "SendMessage":
                yield _sent(call, given, at)
            yield _started(block, call, at, helper, answer)


def _without_model(row: Row, text: str, at: datetime) -> TurnEnded:
    if row.get("isApiErrorMessage") is False or text.strip() == _NOTHING_TO_SAY:
        return TurnEnded(at, Ending.DONE)
    return TurnEnded(at, Ending.BROKEN, reason=shorten(text), code=_text(row, "error"))


def _tokens(usage: Row) -> Tokens:
    created = _number(usage, "cache_creation_input_tokens") or 0
    for_an_hour = _number(_part(usage, "cache_creation"), "ephemeral_1h_input_tokens") or 0
    return Tokens(
        input=_number(usage, "input_tokens") or 0,
        cache_write_5m=max(0, created - for_an_hour),
        cache_write_1h=for_an_hour,
        cache_read=_number(usage, "cache_read_input_tokens") or 0,
        output=_number(usage, "output_tokens") or 0,
    )


def _started(
    source: Row, call: str, at: datetime, helper: str | None, answer: str | None = None
) -> ToolStarted:
    """`call-started` und `tool_use` nennen Werkzeug und Eingabe gleich."""
    tool, given = _required(source, "name"), _part(source, "input")
    return ToolStarted(
        at,
        call,
        tool,
        activity_of(tool, given),
        sentence_of(tool, given),
        helper,
        answer,
        asks="\n\n".join(questions_of(tool, given)),
        which=_text(given, _WHICH.get(tool, "")),
        tidies=tidies(tool, given),
        given=hash(repr(given)),
    )


def _sent(call: str, given: Row, at: datetime) -> MessageSent:
    # `message` kann auch ein Objekt sein: eine Meldung zwischen Programmen, kein Gespräch.
    return MessageSent(
        at, call, _text(given, "to"), _text(given, "summary"), _text(given, "message")
    )


def _user(row: Row, helper: str | None) -> Iterator[Entry]:
    at, blocks = _at(row), _blocks(_part(row, "message"))
    results = [block for block in blocks if block.get("type") == "tool_result"]
    for block in results:
        yield _finished(row, block, at)
    text = _joined(blocks)
    if helper is not None:
        return  # Der Auftrag an einen Helfer kommt von der Sitzung, nicht vom Nutzer.
    if text.startswith(_INTERRUPTED):
        yield TurnEnded(at, Ending.INTERRUPTED)
    elif not (results or _is_no_input(row, text)):
        yield _input(_part(row, "origin"), text, at) or Woken(at, text)


def _is_no_input(row: Row, text: str) -> bool:
    # `isMeta` heißt nur „im Terminal nicht zeigen“. Mit einem Absender beginnt trotzdem ein Zug.
    hidden = row.get("isMeta") is True and not _part(row, "origin")
    marked = any(row.get(key) is True for key in _NO_INPUT)
    return hidden or marked or text.startswith(_NO_INPUT_TEXT)


def _finished(row: Row, block: Row, at: datetime) -> ToolFinished:
    said = _joined(_blocks(block)) if "content" in block else ""
    result = _part(row, "toolUseResult")
    cancelled = (
        row.get("toolDenialKind") == "user-rejected"
        or result.get("interrupted") is True
        or said.startswith(_REFUSED)
    )
    failed = block.get("is_error") is True and not cancelled
    error = shorten(said, _LONGEST_ERROR) if failed else ""
    # `TaskStop` und `KillShell` nennen nur, wen sie beendet haben.
    stopped = () if failed else (_text(result, "task_id"), _text(result, "shell_id"))
    return ToolFinished(
        at,
        _required(block, "tool_use_id"),
        failed,
        cancelled,
        error,
        task=_text(result, "backgroundTaskId"),
        over=(*filter(None, stopped), *over_in(said)),
    )


def _input(origin: Row, text: str, at: datetime) -> Entry | None:
    match origin.get("kind"):
        case "human":
            return UserWrote(at, text)
        case "peer":
            return MessageReceived(
                at, _text(origin, "name"), _text(origin, "from"), _text(origin, "body") or text
            )
        case _:
            return None


def _attached(row: Row, helper: str | None) -> Iterator[Entry]:
    """Was jemand schreibt, während der Zug läuft, bekommt die Sitzung als Anhang."""
    attachment = _part(row, "attachment")
    if helper is not None:
        return
    if attachment.get("type") == "queued_command":
        yield from _queued(row, attachment)
    elif attachment.get("type") == "hook_additional_context":
        for text in _texts(attachment, "content"):
            yield Told(_at(row), text)


def _queued(row: Row, queued: Row) -> Iterator[Entry]:
    origin = _part(queued, "origin")
    if not origin and queued.get("commandMode") == "prompt":
        origin = {"kind": "human"}
    text = _joined(_blocks({"content": queued.get("prompt")}))
    entry = _input(origin, text, _at(row)) or Told(_at(row), text)
    yield replace(entry, meanwhile=True) if isinstance(entry, UserWrote) else entry


def _system(row: Row, helper: str | None) -> Iterator[Entry]:
    if helper is not None:
        return  # Zug und Kontext eines Helfers sind nicht die der Sitzung.
    if row.get("subtype") == "compact_boundary":
        yield Compacted(_at(row), _number(_part(row, "compactMetadata"), "preTokens"))
    elif row.get("subtype") == "turn_duration":
        yield TurnEnded(_at(row), Ending.DONE, _number(row, "pendingBackgroundAgentCount") or 0)


_READERS: Mapping[str, Callable[[Row, str | None], Iterator[Entry]]] = {
    "call-started": _call_started,
    "assistant": _assistant,
    "user": _user,
    "attachment": _attached,
    "system": _system,
    "api-request": _request,
    "ai-title": _title,
    "custom-title": _title,
}


def _at(row: Row) -> datetime:
    try:
        at = datetime.fromisoformat(_required(row, "timestamp"))
    except ValueError:
        raise _UnknownShapeError from None
    if at.tzinfo is None:  # Ohne Zeitzone ließe er sich mit keinem anderen vergleichen.
        raise _UnknownShapeError
    return at


def _blocks(message: Row) -> list[Row]:
    """Der Inhalt ist mal ein Text und mal eine Liste von Blöcken."""
    content = message.get("content")
    if isinstance(content, str):
        return [{"type": "text", "text": content}]
    if not isinstance(content, list):
        raise _UnknownShapeError
    return [
        cast("Row", block) for block in cast("list[object]", content) if isinstance(block, dict)
    ]


def _joined(blocks: list[Row]) -> str:
    return "\n".join(_text(block, "text") for block in blocks if block.get("type") == "text")


def _part(row: Row, key: str) -> Row:
    value = row.get(key)
    return cast("Row", value) if isinstance(value, dict) else {}


def _text(row: Row, key: str) -> str:
    value = row.get(key)
    return value if isinstance(value, str) else ""


def _texts(row: Row, key: str) -> list[str]:
    value = row.get(key)
    texts = cast("list[object]", value) if isinstance(value, list) else [value]
    return [text for text in texts if isinstance(text, str)]


def _number(row: Row, key: str) -> int | None:
    value = row.get(key)
    return value if isinstance(value, int) else None


def _required(row: Row, key: str) -> str:
    if value := _text(row, key):
        return value
    raise _UnknownShapeError
