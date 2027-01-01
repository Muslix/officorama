"""Schlanke Sitzungen: was eine neue Sitzung nicht laden soll, als Einstellungen für Claude Code
(docs/adr/0038-schlanke-sitzungen.md).

Abschalten lässt sich nur, was hier steht oder das Büro auf dem PC gefunden hat. Lesen, Schreiben,
Befehle, Rückfragen, Nachrichten zwischen Sitzungen, die Suche nach Werkzeugen und das Board stehen
darum in keiner Auswahl: Ohne sie arbeitet niemand im Team.
"""

import re
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum

from officorama.board.domain.access import SERVER as BOARD


class Kind(StrEnum):
    PLUGIN = "plugins"
    SERVER = "server"
    SKILL = "skills"
    TOOL = "werkzeuge"


@dataclass(frozen=True, slots=True, order=True)
class Extra:
    """Etwas, ohne das eine Sitzung auch auskommt."""

    kind: Kind
    name: str
    """So nennt es Claude Code, ein Plugin mit `@` und woher es kommt. Bei `Kind.TOOL` ein Name aus
    `GROUPS`."""


@dataclass(frozen=True, slots=True)
class Stock:
    """Was eine Sitzung in einem Ordner laden würde."""

    extras: frozenset[Extra] = frozenset()
    """Plugins, MCP-Server und Skills. Die Werkzeuge hat jede Sitzung, siehe `TOOLS`."""
    unreadable: tuple[str, ...] = ()
    """Namen von Dateien, die nicht zu lesen waren. Was darin steht, fehlt oben und bleibt an."""


@dataclass(frozen=True, slots=True)
class Group:
    """Werkzeuge, die nur zusammen einen Sinn haben."""

    tools: tuple[str, ...]
    off: Mapping[str, object] = field(default_factory=dict[str, object])
    """Hat Claude Code dafür einen eigenen Schalter, steht er hier. Sonst fehlen die Werkzeuge."""


CONNECTORS = "konnektoren"
BUNDLED = "mitgelieferte_skills"
GROUPS: Mapping[str, Group] = {
    "artefakte": Group(("Artifact",), {"enableArtifact": False}),
    "aufgabenliste": Group(("TaskCreate", "TaskGet", "TaskList", "TaskUpdate")),
    "helfer": Group(("Agent",)),
    "internet": Group(("WebFetch", "WebSearch")),
    CONNECTORS: Group((), {"disableClaudeAiConnectors": True}),
    BUNDLED: Group((), {"disableBundledSkills": True}),
    "mitteilungen": Group(("PushNotification",)),
    "notebooks": Group(("NotebookEdit",)),
    "planmodus": Group(("EnterPlanMode", "ExitPlanMode")),
    "powershell": Group(("PowerShell",), {"env": {"CLAUDE_CODE_USE_POWERSHELL_TOOL": "0"}}),
    "pruefberichte": Group(("ReportFindings",)),
    "ueberwachen": Group(("Monitor",)),
    "workflows": Group(("Workflow",), {"disableWorkflows": True}),
    "worktrees": Group(("EnterWorktree", "ExitWorktree")),
    "zeitplaene": Group(
        ("CronCreate", "CronDelete", "CronList", "RemoteTrigger", "ScheduleWakeup"),
    ),
}
TOOLS = frozenset(Extra(Kind.TOOL, name) for name in GROUPS)
"""Die gibt es in jeder Sitzung."""

_ONLY_BY_HAND = "user-invocable-only"
"""Der Skill steht nicht mehr im Kontext, der Nutzer kann ihn mit `/` weiter aufrufen."""


def slim_settings(there: Iterable[Extra], kept: Collection[Extra]) -> dict[str, object]:
    """Schaltet aus `there` alles ab, was nicht in `kept` steht.

    Was in `kept` steht und fehlt, stört nicht. Unter `permissions` steht nur `deny`.
    """
    off = sorted(each for each in {*there, *TOOLS} if each not in kept and not _needed(each))
    names = {kind: [each.name for each in off if each.kind is kind] for kind in Kind}
    settings: dict[str, object] = {}
    denied: list[str] = []
    for group in (GROUPS[name] for name in names[Kind.TOOL] if name in GROUPS):
        settings |= group.off
        denied += () if group.off else group.tools
    if denied:
        settings["permissions"] = {"deny": denied}
    if plugins := names[Kind.PLUGIN]:
        settings["enabledPlugins"] = dict.fromkeys(plugins, False)
    if servers := names[Kind.SERVER]:
        settings["deniedMcpServers"] = [{"serverName": name} for name in servers]
    if skills := names[Kind.SKILL]:
        settings["skillOverrides"] = dict.fromkeys(skills, _ONLY_BY_HAND)
    return settings


def _needed(extra: Extra) -> bool:
    # Einen leeren Namen lehnt Claude Code ab.
    return not extra.name or extra == Extra(Kind.SERVER, BOARD)


@dataclass(frozen=True, slots=True)
class Call:
    """Ein Werkzeug, das eine Sitzung benutzt hat."""

    tool: str
    which: str = ""
    """Bei einem Skill oder Helfer sein Name, wie die Sitzung ihn nannte."""


def needs(call: Call, there: Collection[Extra]) -> frozenset[Extra]:
    """Was davon an sein muss, damit dieser Aufruf geht. Im Zweifel eines zu viel."""
    found = {each for each in there if each.kind is not Kind.TOOL and _serves(each, call)}
    if call.tool == "Skill" and ":" not in call.which and not found:
        found.add(Extra(Kind.TOOL, BUNDLED))
    if call.tool.startswith("mcp__claude_ai_"):
        found.add(Extra(Kind.TOOL, CONNECTORS))
    found |= {Extra(Kind.TOOL, name) for name, group in GROUPS.items() if call.tool in group.tools}
    return frozenset(found)


def _serves(extra: Extra, call: Call) -> bool:
    match extra.kind:
        case Kind.PLUGIN:
            name = extra.name.partition("@")[0]
            server = f"mcp__plugin_{_in_a_tool(name)}_"
            return call.which.startswith(f"{name}:") or call.tool.startswith(server)
        case Kind.SERVER:
            return call.tool.startswith(f"mcp__{_in_a_tool(extra.name)}__")
        case _:
            # Aus dem Konto übernommene Skills nennt Claude Code mal mit und mal ohne Vorsatz.
            names = (extra.name, f"anthropic-skills:{extra.name}")
            return call.tool == "Skill" and call.which in names


def _in_a_tool(name: str) -> str:
    """So steht ein Name in dem eines Werkzeugs."""
    return re.sub(r"[^A-Za-z0-9_-]", "_", name)
