"""Aus dem Aufruf eines Werkzeugs wird eine Tätigkeit und ein Satz für die Oberfläche."""

import re
from collections.abc import Mapping
from typing import cast

from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.shell import (
    shell_activity,
    shell_program,
    shell_reads,
    shell_tidies,
    shell_works,
)

LONGEST_SENTENCE = 140

_SHELLS = frozenset({"Bash", "PowerShell"})
_WRITING = frozenset(
    {"Write", "Edit", "MultiEdit", "NotebookEdit", "SendMessage", "TodoWrite", "TaskCreate"}
    | {"TaskUpdate"}
)
_CHANGING = frozenset({"Write", "Edit", "MultiEdit", "NotebookEdit"})
_THINKING = frozenset({"Agent", "Task", "EnterPlanMode", "ExitPlanMode", "AskUserQuestion"})
_PLAIN = {
    "TodoWrite": sentence("doing.sorts_tasks"),
    "TaskCreate": sentence("doing.sorts_tasks"),
    "TaskUpdate": sentence("doing.sorts_tasks"),
    "Agent": sentence("doing.instructs_helper"),
    "Task": sentence("doing.instructs_helper"),
    "ExitPlanMode": sentence("doing.presents_plan"),
    "AskUserQuestion": sentence("doing.has_question"),
}
# Werkzeug, Eingabe mit dem Gegenstand, Satz. Der erste Treffer zählt.
_ABOUT = (
    ("Read", "file_path", "doing.reads"),
    ("Write", "file_path", "doing.writes"),
    ("Edit", "file_path", "doing.changes"),
    ("MultiEdit", "file_path", "doing.changes"),
    ("NotebookEdit", "notebook_path", "doing.changes"),
    ("Grep", "pattern", "doing.searches"),
    ("Glob", "pattern", "doing.searches_files"),
    ("WebSearch", "query", "doing.searches_web"),
    ("WebFetch", "url", "doing.reads"),
    ("SendMessage", "to", "doing.writes_to"),
    ("Skill", "skill", "doing.looks_up"),
)


def activity_of(tool: str, given: Mapping[str, object]) -> Activity:
    if tool in _SHELLS:
        return shell_activity(_text(given, "command"))
    if tool in _WRITING:
        return Activity.WRITING
    return Activity.THINKING if tool in _THINKING else Activity.READING


def works(tool: str, given: Mapping[str, object]) -> bool:
    """Ob ein Aufruf Arbeit ist und nicht nur Lesen, Nachdenken oder ein Gruß an die anderen."""
    return shell_works(_text(given, "command")) if tool in _SHELLS else tool in _CHANGING


def tidies(tool: str, given: Mapping[str, object]) -> bool:
    """Ob ein Aufruf Dateien löscht oder Branches wegräumt. Das können nur Befehle."""
    return tool in _SHELLS and shell_tidies(_text(given, "command"))


def files_read(tool: str, given: Mapping[str, object]) -> tuple[str, ...]:
    """Die Dateien, die ein Aufruf liest, so wie die Sitzung sie nennt."""
    if tool in _SHELLS:
        return shell_reads(_text(given, "command"))
    file = _text(given, "file_path") if tool == "Read" else ""
    return (file,) if file else ()


def sentence_of(tool: str, given: Mapping[str, object]) -> str | Sentence:
    """Die Beschreibung, die Claude selbst dazuschreibt, sonst Werkzeug und Gegenstand."""
    return (
        shorten(_text(given, "description"))
        or shorten(next(iter(questions_of(tool, given)), ""))
        or _about(tool, given)
        or _PLAIN.get(tool)
        or sentence("doing.uses", tool=readable(tool))
    )


def shorten(text: str, longest: int = LONGEST_SENTENCE) -> str:
    """Eine Zeile, höchstens so lang, wie auf ein Schild passt."""
    # Erst abschneiden: Eine Nachricht kann viele Seiten lang sein.
    line = " ".join(text[: longest * 4].split())
    return line if len(line) <= longest else line[: longest - 1].rstrip() + "…"


def _about(tool: str, given: Mapping[str, object]) -> Sentence | None:
    if tool in _SHELLS:
        program = shell_program(_text(given, "command"))
        return sentence("doing.runs", program=shorten(program, 80)) if program else None
    for name, key, doing in _ABOUT:
        subject = _text(given, key) if name == tool else ""
        if subject:
            return sentence(doing, what=_short_name(key, subject))
    return None


def _short_name(key: str, subject: str) -> str | Sentence:
    # Eine Adresse sagt dem Nutzer nichts.
    if key == "to" and subject.startswith("uds:"):
        return sentence("doing.another_session")
    if key.endswith("_path"):
        subject = re.split(r"[\\/]", subject.rstrip("\\/"))[-1]
    if key == "url":
        subject = re.sub(r"^\w+://([^/]*).*$", r"\1", subject, flags=re.DOTALL)
    return shorten(subject, 80)


def questions_of(tool: str, given: Mapping[str, object]) -> list[str]:
    """Was eine Rückfrage den Nutzer fragt, unverändert; bei jedem anderen Werkzeug nichts."""
    questions = given.get("questions")
    if tool != "AskUserQuestion" or not isinstance(questions, list):
        return []
    rows = cast("list[object]", questions)
    texts = [
        _text(cast("dict[str, object]", row), "question") for row in rows if isinstance(row, dict)
    ]
    return [text for text in texts if text.strip()]


def readable(tool: str) -> str:
    """`mcp__godot__run_scene` → `run scene (godot)`."""
    parts = tool.split("__", 2)
    if len(parts) == 3 and parts[0] == "mcp":
        return shorten(f"{parts[2].replace('_', ' ')} ({parts[1]})", 80)
    return shorten(tool, 80)


def _text(given: Mapping[str, object], key: str) -> str:
    value = given.get(key)
    return value if isinstance(value, str) else ""
