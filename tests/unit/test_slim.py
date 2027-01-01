"""Schlanke Sitzungen: was in der Datei für `claude --settings` steht, was auf dem PC gefunden wird
und was das Büro vorschlägt."""

import json
from collections.abc import Mapping
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.board.domain.access import SERVER
from officorama.buero.domain.slimming import OfficeSlim, Used, proposal, used
from officorama.steuerung.adapters.claude_shelf import ClaudeShelf
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.domain.slim import (
    BUNDLED,
    CONNECTORS,
    GROUPS,
    TOOLS,
    Call,
    Extra,
    Kind,
    Stock,
    needs,
    slim_settings,
)


def plugin(name: str) -> Extra:
    return Extra(Kind.PLUGIN, name)


def server(name: str) -> Extra:
    return Extra(Kind.SERVER, name)


def skill(name: str) -> Extra:
    return Extra(Kind.SKILL, name)


def tool(name: str) -> Extra:
    return Extra(Kind.TOOL, name)


BLENDER, NOTES = server("blender"), server("notizen")
KIT, ADS = plugin("baukasten@laden"), plugin("werbung@synced")
STYLE = skill("kartenstil")
THERE = frozenset({BLENDER, NOTES, KIT, ADS, STYLE})


def written(folder: Path, slim: Mapping[str, object]) -> dict[str, object]:
    return json.loads(MailboxFolders(folder).create("k-1", "geheim", slim).read_text("utf-8"))


def test_without_the_switch_the_file_is_as_before(tmp_path: Path) -> None:
    assert written(tmp_path, {}).keys() == {"hooks", "permissions"}


def test_with_the_switch_everything_is_off_that_nobody_keeps(tmp_path: Path) -> None:
    before = written(tmp_path / "ohne", {})
    after = written(tmp_path / "mit", slim_settings(THERE, {KIT, tool("helfer")}))
    # Hooks und Board bleiben, wie sie sind.
    assert after["hooks"].keys() == before["hooks"].keys()  # pyright: ignore
    permissions = after.pop("permissions")
    assert permissions == {
        "allow": before["permissions"]["allow"],  # pyright: ignore
        "deny": [
            "TaskCreate", "TaskGet", "TaskList", "TaskUpdate",
            "WebFetch", "WebSearch",
            "PushNotification",
            "NotebookEdit",
            "EnterPlanMode", "ExitPlanMode",
            "ReportFindings",
            "Monitor",
            "EnterWorktree", "ExitWorktree",
            "CronCreate", "CronDelete", "CronList", "RemoteTrigger", "ScheduleWakeup",
        ],
    }  # fmt: skip
    del after["hooks"]
    assert after == {
        "enabledPlugins": {"werbung@synced": False},
        "deniedMcpServers": [{"serverName": "blender"}, {"serverName": "notizen"}],
        "skillOverrides": {"kartenstil": "user-invocable-only"},
        "enableArtifact": False,
        "disableClaudeAiConnectors": True,
        "disableBundledSkills": True,
        "disableWorkflows": True,
        "env": {"CLAUDE_CODE_USE_POWERSHELL_TOOL": "0"},
    }


def test_a_role_may_keep_more_than_the_others() -> None:
    office = OfficeSlim(True, TOOLS | {KIT}, {"Grafik": frozenset({BLENDER})})
    off = {
        "enabledPlugins": {"werbung@synced": False},
        "skillOverrides": {"kartenstil": "user-invocable-only"},
    }
    everybody = ["blender", "notizen"]
    for role, denied in (("Grafik", ["notizen"]), ("Spiel", everybody), (None, everybody)):
        kept = office.of(role)
        assert kept is not None
        servers = [{"serverName": name} for name in denied]
        assert slim_settings(THERE, kept) == {**off, "deniedMcpServers": servers}


def test_an_unknown_name_stops_no_start() -> None:
    kept = {plugin("gibt-es-nicht@laden"), tool("abgeschafft"), *TOOLS, *THERE}
    assert slim_settings(THERE, kept) == {}
    # Auch ein Werkzeug, das eine frühere Fassung des Büros kannte, schaltet nichts ab.
    assert slim_settings({tool("abgeschafft")}, TOOLS) == {}


def test_what_the_office_needs_cannot_be_switched_off() -> None:
    settings = slim_settings({server(SERVER), server("")}, ())
    assert "deniedMcpServers" not in settings
    denied = {name for group in GROUPS.values() for name in group.tools}
    needed = {"Read", "Edit", "Write", "Bash", "Glob", "Grep", "AskUserQuestion", "SendMessage"}
    assert not denied & (needed | {"ListAgents", "ToolSearch", "Skill", "TaskStop"})


@pytest.mark.parametrize(
    ("call", "needed"),
    [
        (Call("Read"), set[Extra]()),
        (Call("WebSearch"), {tool("internet")}),
        (Call("Agent", "Explore"), {tool("helfer")}),
        (Call("Agent", "baukasten:pruefer"), {tool("helfer"), KIT}),
        (Call("Skill", "baukasten:plan"), {KIT}),
        (Call("Skill", "fehlt:plan"), set[Extra]()),
        (Call("Skill", "kartenstil"), {STYLE}),
        (Call("Skill", "anthropic-skills:kartenstil"), {STYLE}),
        (Call("Skill", "simplify"), {tool(BUNDLED)}),
        (Call("mcp__blender__render"), {BLENDER}),
        (Call("mcp__plugin_baukasten_suche__finde"), {KIT}),
        (Call("mcp__claude_ai_Kalender__lies"), {tool(CONNECTORS)}),
    ],
)
def test_a_call_needs_what_it_comes_from(call: Call, needed: set[Extra]) -> None:
    assert needs(call, THERE | TOOLS) == needed


def test_a_name_with_signs_is_found_in_its_tool() -> None:
    strange = server("Mein Server.2")
    assert needs(Call("mcp__Mein_Server_2__los"), {strange}) == {strange}


def test_the_proposal_keeps_what_was_used() -> None:
    """Aus dem Beispiel: Blender nur Grafik, der Baukasten zwei, die Notizen jemand ohne Rolle."""
    calls = {
        "s-1": {Call("mcp__blender__render"): 40, Call("Skill", "baukasten:plan"): 2},
        "s-2": {Call("Skill", "baukasten:plan"): 1, Call("WebFetch"): 3, Call("Read"): 900},
        "s-3": {Call("mcp__notizen__neu"): 1},
        "s-4": {Call("Skill", "kartenstil"): 1},
        "s-5": {Call("mcp__blender__render"): 2},
    }
    roles = {"s-1": "Grafik", "s-2": "Spiel", "s-3": None, "s-4": "Früher", "s-5": "Grafik"}
    usage = used(THERE | TOOLS, calls, roles)
    assert usage == {
        BLENDER: Used(42, frozenset({"Grafik"})),
        KIT: Used(3, frozenset({"Grafik", "Spiel"})),
        tool("internet"): Used(3, frozenset({"Spiel"})),
        NOTES: Used(1, frozenset({None})),
        STYLE: Used(1, frozenset({"Früher"})),
    }
    # Die Rolle „Früher“ gibt es nicht mehr. Ihren Skill behalten darum alle.
    assert proposal(usage, ["Grafik", "Spiel"]) == OfficeSlim(
        True, frozenset({KIT, NOTES, STYLE, tool("internet")}), {"Grafik": frozenset({BLENDER})}
    )


class Pc:
    """Ein erfundener Ordner des Nutzers und ein Projekt darin."""

    def __init__(self, folder: Path) -> None:
        self.home = folder / "ich"
        self.project = folder / "Projekte" / "Hafen"
        self.worktree = self.project / ".claude" / "worktrees" / "kran"
        self.worktree.mkdir(parents=True)
        self.locked: set[str] = set()

    def write(self, path: Path, content: object) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(content), encoding="utf-8")

    def look(self, folder: Path | None = None) -> Stock:
        def open_file(path: Path) -> BinaryIO:
            if path.name in self.locked:
                raise PermissionError
            return path.open("rb")

        return ClaudeShelf(self.home, open_file).look(str(folder or self.project))


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def test_plugins_come_from_the_account_and_from_all_settings(pc: Pc) -> None:
    claude = pc.home / ".claude"
    pc.write(
        claude / "plugins/synced/konto/werbung/.claude-plugin/plugin.json", {"name": "werbung"}
    )
    pc.write(claude / "plugins/synced/konto/leer/.claude-plugin/plugin.json", {})
    everywhere = {"baukasten@laden": True, "alt@laden": False, "hier-aus@laden": True}
    pc.write(claude / "settings.json", {"enabledPlugins": everywhere})
    pc.write(pc.project / ".claude/settings.json", {"enabledPlugins": {"karten@laden": ["1.x"]}})
    pc.write(
        pc.project / ".claude/settings.local.json", {"enabledPlugins": {"hier-aus@laden": False}}
    )
    names = {"werbung@synced", "baukasten@laden", "karten@laden"}
    # Ein Worktree liegt im Projekt und bekommt dasselbe.
    for folder in (pc.project, pc.worktree):
        assert pc.look(folder) == Stock(frozenset(map(plugin, names)))


def test_a_moved_folder_of_claude_code_is_looked_into_instead(pc: Pc, tmp_path: Path) -> None:
    """`CLAUDE_CONFIG_DIR`: Auch `.claude.json` liegt dann dort."""
    moved = tmp_path / "Woanders"
    pc.write(moved / "settings.json", {"enabledPlugins": {"baukasten@laden": True}})
    pc.write(moved / ".claude.json", {"mcpServers": {"blender": {}}})
    pc.write(moved / "skills/stil/SKILL.md", "")
    pc.write(pc.home / ".claude.json", {"mcpServers": {"alt": {}}})
    shelf = ClaudeShelf(pc.home, lambda path: path.open("rb"), str(moved))
    assert shelf.look(str(pc.project)).extras == {KIT, BLENDER, skill("stil")}


def test_servers_come_from_the_user_and_from_the_project(pc: Pc) -> None:
    pc.write(
        pc.home / ".claude.json",
        {
            "oauthAccount": "geht niemanden etwas an",
            "mcpServers": {"blender": {"command": "x"}},
            "projects": {
                str(pc.project): {"mcpServers": {"notizen": {}}},
                "D:/Anderes": {"mcpServers": {"fremd": {}}},
                "kaputt": 5,
                str(pc.project.parent): 5,
            },
        },
    )
    pc.write(pc.project / ".mcp.json", {"mcpServers": {"karten": {}}})
    assert pc.look().extras == {server("blender"), server("notizen"), server("karten")}


def test_skills_come_from_the_user_the_account_and_the_project(pc: Pc) -> None:
    for folder in (
        pc.home / ".claude/skills/stil",
        pc.home / ".claude/skills/synced/konto/tabellen",
        pc.project / ".claude/skills/kran",
    ):
        folder.mkdir(parents=True)
        (folder / "SKILL.md").write_text("---\n---\n", encoding="utf-8")
    (pc.home / ".claude/skills/leer").mkdir()
    assert pc.look(pc.worktree).extras == {skill("stil"), skill("tabellen"), skill("kran")}


@pytest.mark.parametrize("content", ["kaputt", "[" * 100_000, "\xff"])
def test_a_file_nobody_can_read_is_named_and_stops_nothing(pc: Pc, content: str) -> None:
    pc.write(pc.project / ".mcp.json", {"mcpServers": {"karten": {}}})
    settings = pc.home / ".claude/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text(content, encoding="latin-1")
    pc.write(pc.home / ".claude.json", {})
    pc.locked.add(".claude.json")
    look = pc.look()
    assert look == Stock(frozenset({server("karten")}), ("settings.json", ".claude.json"))


def test_a_file_that_says_something_else_counts_as_empty(pc: Pc) -> None:
    pc.write(pc.home / ".claude/settings.json", ["enabledPlugins"])
    pc.write(pc.project / ".mcp.json", {"mcpServers": ["blender"]})
    assert pc.look() == Stock()
