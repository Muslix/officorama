"""Eine Zeile aus einem Protokoll von Codex, übersetzt in Einträge.

Der Aufbau ist nicht versprochen (nachgelesen am 29.12.2026 in `codex-rs/protocol`). Darum verlässt
sich hier nichts auf ein Feld: Was fehlt oder anders aussieht, macht die Zeile höchstens
unverständlich.
"""

import json
import re
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime, timedelta
from typing import cast

from officorama.codex.domain.entries import (
    CallBegan,
    CallEnded,
    Counted,
    Entry,
    Equipped,
    Level,
    Limits,
    Opened,
    Said,
    Tasked,
    Tokens,
    TurnBegan,
    TurnEnded,
)
from officorama.codex.domain.job import THINKS
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.helper import Does, Stage, does_in_shell
from officorama.sitzungen.domain.shell import shell_program
from officorama.sitzungen.domain.tools import readable, shorten

type Row = Mapping[str, object]

# Die meisten Bytes stehen in Zeilen, die uns nichts angehen. Ein Blick auf ihre Art genügt.
_OF_INTEREST = re.compile(
    rb'"type":\s*"(?:session_meta|turn_context|(?:task|turn)_(?:started|complete|aborted)'
    rb"|user_message|UserMessage|token_count|message|local_shell_call"
    rb'|(?:function|custom_tool)_call(?:_output)?)"'
)
_COMPACTED = re.compile(rb'"type":\s*"compacted"')
"""Eine Zusammenfassung enthält das alte Gespräch noch einmal, oft viele Megabytes."""
_KIND_IS_WITHIN = 200
"""So weit vorn in der Zeile steht ihre Art."""
_TOKENS = re.compile(rb'"type":\s*"token_count"')
_CHANGED_FILE = re.compile(r"^\*\*\* (?:Add|Update|Delete) File: (.+)$", re.MULTILINE)
_THINKING = frozenset({"update_plan", "wait_agent", "wait", "spawn_agent", "request_user_input"})
_READING = frozenset({"view_image", "read_file", "list_dir", "grep_files", "tool_search"})
_FIVE_HOURS = timedelta(hours=5)
_OWN_LIMIT = ("", "codex")
"""Daneben gibt es eigene Limits für einzelne Modelle."""


def tells_tokens(line: bytes) -> bool:
    return bool(_TOKENS.search(line))


def entries(line: bytes) -> tuple[Entry, ...]:
    """Leer, wenn die Zeile kaputt ist, anders aussieht als erwartet oder uns nichts angeht."""
    if not _OF_INTEREST.search(line) or _COMPACTED.search(line, 0, _KIND_IS_WITHIN):
        return ()
    try:
        row: object = json.loads(line)
        return tuple(_read(cast("Row", row))) if isinstance(row, dict) else ()
    except ValueError, RecursionError, OverflowError, _UnknownShapeError:
        return ()


class _UnknownShapeError(Exception):
    """Die Zeile hat nicht den Aufbau, den wir kennen."""


def _read(row: Row) -> Iterator[Entry]:
    kind, payload = _text(row, "type"), _part(row, "payload")
    if kind in ("event_msg", "response_item"):
        kind = _text(payload, "type")
    reader = _READERS.get(kind)
    return reader(payload, _at(row)) if reader else iter(())


def _opened(payload: Row, at: datetime) -> Iterator[Entry]:
    source = payload.get("source")
    nested = isinstance(source, dict) and not {"subagent", "internal"}.isdisjoint(
        cast("dict[str, object]", source)
    )
    yield Opened(at, _required(payload, "id"), _required(payload, "cwd"), source == "exec", nested)


def _equipped(payload: Row, at: datetime) -> Iterator[Entry]:
    yield Equipped(at, _required(payload, "model"), _text(payload, "effort") or None)


def _turn_began(_payload: Row, at: datetime) -> Iterator[Entry]:
    yield TurnBegan(at)


def _turn_complete(payload: Row, at: datetime) -> Iterator[Entry]:
    if error := _part(payload, "error"):
        yield TurnEnded(at, Stage.FAILED, _text(error, "message"))
    else:
        yield TurnEnded(at, Stage.DONE, _text(payload, "last_agent_message"))


def _turn_aborted(payload: Row, at: datetime) -> Iterator[Entry]:
    yield TurnEnded(at, Stage.ABORTED, _text(_part(payload, "error"), "message"))


def _user_message(payload: Row, at: datetime) -> Iterator[Entry]:
    if text := _text(payload, "message").strip():
        yield Tasked(at, text)


def _item_completed(payload: Row, at: datetime) -> Iterator[Entry]:
    """So steht der Auftrag in neueren Protokollen. Alles andere kennen wir schon aus den Zeilen
    vom Typ `response_item`."""
    item = _part(payload, "item")
    if item.get("type") == "UserMessage" and (text := _joined(item).strip()):
        yield Tasked(at, text)


def _message(payload: Row, at: datetime) -> Iterator[Entry]:
    """Mit der Rolle `user` steht hier auch, was Codex selbst dazuschreibt."""
    if payload.get("role") == "assistant" and (text := _joined(payload).strip()):
        yield Said(at, text)


def _token_count(payload: Row, at: datetime) -> Iterator[Entry]:
    used = _part(_part(payload, "info"), "total_token_usage")
    tokens = Tokens(
        _number(used, "input_tokens"),
        _number(used, "cached_input_tokens"),
        _number(used, "output_tokens"),
    )
    yield Counted(at, tokens if used else None, _limits(_part(payload, "rate_limits"), at))


def _limits(row: Row, at: datetime) -> Limits | None:
    if _text(row, "limit_id") not in _OWN_LIMIT:
        return None
    week = five_hours = None
    for key in ("primary", "secondary"):
        window = _part(row, key)
        percent, resets = window.get("used_percent"), window.get("resets_at")
        if not isinstance(percent, int | float) or not isinstance(resets, int | float):
            continue
        level = Level(percent, datetime.fromtimestamp(resets, UTC))
        minutes = _number(window, "window_minutes")
        length = timedelta(minutes=minutes) if minutes else level.resets_at - at
        if length > _FIVE_HOURS:
            week = level
        else:
            five_hours = level
    return Limits(week, five_hours, at) if week or five_hours else None


def _function_call(payload: Row, at: datetime) -> Iterator[Entry]:
    tool = _required(payload, "name")
    try:
        read: object = json.loads(_text(payload, "arguments"))
    except ValueError, RecursionError:
        read = None
    given: Row = cast("Row", read) if isinstance(read, dict) else {}
    command = _command(given.get("cmd") or given.get("command"))
    does, words = _in_shell(command) if command else _with_tool(tool, "")
    yield CallBegan(at, _required(payload, "call_id"), does, words)


def _custom_call(payload: Row, at: datetime) -> Iterator[Entry]:
    does, words = _with_tool(_required(payload, "name"), _text(payload, "input"))
    yield CallBegan(at, _required(payload, "call_id"), does, words)


def _shell_call(payload: Row, at: datetime) -> Iterator[Entry]:
    does, words = _in_shell(_command(_part(payload, "action").get("command")))
    yield CallBegan(at, _required(payload, "call_id"), does, words)


def _output(payload: Row, at: datetime) -> Iterator[Entry]:
    yield CallEnded(at, _required(payload, "call_id"))


_READERS: Mapping[str, Callable[[Row, datetime], Iterator[Entry]]] = {
    "session_meta": _opened,
    "turn_context": _equipped,
    "task_started": _turn_began,
    "turn_started": _turn_began,
    "task_complete": _turn_complete,
    "turn_complete": _turn_complete,
    "turn_aborted": _turn_aborted,
    "user_message": _user_message,
    "item_completed": _item_completed,
    "message": _message,
    "token_count": _token_count,
    "function_call": _function_call,
    "custom_tool_call": _custom_call,
    "local_shell_call": _shell_call,
    "function_call_output": _output,
    "custom_tool_call_output": _output,
}


def _command(given: object) -> str:
    """Mal ein Text, mal eine Liste wie `["powershell.exe", "-Command", "…"]`."""
    if isinstance(given, str):
        return given
    words = cast("list[object]", given) if isinstance(given, list) else []
    texts = [word for word in words if isinstance(word, str)]
    wrapped = len(texts) > 2 and texts[-2].lower() in ("-command", "-c", "-lc", "/c")
    return texts[-1] if wrapped else " ".join(texts)


def _in_shell(command: str) -> tuple[Does, Sentence]:
    program = shorten(shell_program(command), 80)
    if not program:
        return Does.RUNS, sentence("doing.runs_command")
    does = does_in_shell(command)
    if does is Does.READS:
        return does, sentence("helper.reads", program=program)
    return does, sentence("doing.runs", program=program)


def _with_tool(tool: str, given: str) -> tuple[Does, Sentence]:
    if tool == "apply_patch":
        files = [re.split(r"[\\/]", name.strip())[-1] for name in _CHANGED_FILE.findall(given)]
        if not files:
            return Does.WRITES, sentence("helper.changes_something")
        return Does.WRITES, sentence("doing.changes", what=shorten(files[0], 80))
    if tool in _THINKING:
        return Does.THINKS, THINKS
    does = Does.READS if tool in _READING else Does.RUNS
    return does, sentence("doing.uses", tool=readable(tool))


def _joined(row: Row) -> str:
    content = row.get("content")
    blocks = cast("list[object]", content) if isinstance(content, list) else []
    return "\n".join(
        text
        for each in blocks
        if isinstance(each, dict)
        if (text := _text(cast("Row", each), "text"))
    )


def _at(row: Row) -> datetime:
    at = datetime.fromisoformat(_required(row, "timestamp"))
    if at.tzinfo is None:  # Ohne Zeitzone ließe er sich mit keinem anderen vergleichen.
        raise _UnknownShapeError
    return at


def _part(row: Row, key: str) -> Row:
    value = row.get(key)
    return cast("Row", value) if isinstance(value, dict) else {}


def _text(row: Row, key: str) -> str:
    value = row.get(key)
    return value if isinstance(value, str) else ""


def _number(row: Row, key: str) -> int:
    value = row.get(key)
    return value if isinstance(value, int) else 0


def _required(row: Row, key: str) -> str:
    if value := _text(row, key):
        return value
    raise _UnknownShapeError
