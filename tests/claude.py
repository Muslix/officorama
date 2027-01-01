"""Drehbuch für Tests: ein nachgemachtes Claude, das zu festen Zeiten Protokollzeilen schreibt.

Alles ist erfunden, der Aufbau der Zeilen ist der aus docs/spec.md, 3.1 und 3.2. Die Zeit ist
gestellt: `play` schreibt alles, was bis zu einer Sekunde geschieht, und wartet dabei nicht.

    claude = FakeClaude(tmp_path)
    grafik = claude.session("s-1", "Grafik")
    claude.script = [
        (0, lambda: grafik.user("Bau ein Tor")),
        (5, lambda: grafik.starts("a", "Read", file_path="tor.gd")),
    ]
    claude.play(until=3)
"""

import json
import os
from collections.abc import Callable, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path

from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.adapters.transcript_files import folder_name
from officorama.sitzungen.domain.session import Session

BEGIN = datetime.fromisoformat("2026-12-28T10:00:00+01:00")
PROJECT = "E:\\Beispiel\\Mein Spiel"

FIRST_PID = 101

type Step = tuple[float, Callable[[], object]]


def line(row: Mapping[str, object]) -> bytes:
    """So wie Claude Code sie schreibt: ohne Leerzeichen, Umlaute unverändert."""
    return json.dumps(row, ensure_ascii=False, separators=(",", ":")).encode() + b"\n"


def filetime(moment: datetime) -> int:
    return (moment - datetime(1601, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1) * 10


class FakeClaude:
    """Zugleich der Rechner, auf dem die Sitzungen laufen: `processes` nennt, wer lebt."""

    def __init__(self, home: Path) -> None:
        self.projects = home / "projects"
        self.registry = home / "sessions"
        self.projects.mkdir()
        self.registry.mkdir()
        self.now = BEGIN
        self.script: list[Step] = []
        self.processes: dict[int, int] = {}
        """Nummer und Startzeit jedes Prozesses, der gerade lebt."""
        self._next_pid = FIRST_PID

    def started(self, pid: int) -> int | None:
        return self.processes.get(pid)

    def new_process(self) -> int:
        pid, self._next_pid = self._next_pid, self._next_pid + 1
        self.processes[pid] = filetime(self.now)
        return pid

    def session(self, identifier: str, name: str, folder: str = PROJECT) -> FakeSession:
        return FakeSession(self, identifier, name, folder)

    def running(self) -> list[Session]:
        return RegistryFiles(self.registry).sessions()

    def clock(self) -> datetime:
        return self.now

    def play(self, until: float) -> None:
        """Spielt das Drehbuch bis zu dieser Sekunde nach dem Beginn."""
        while self.script and self.script[0][0] <= until:
            second, action = self.script.pop(0)
            self.now = BEGIN + timedelta(seconds=second)
            action()
        self.now = BEGIN + timedelta(seconds=until)


class _Author:
    """Wer in ein Protokoll schreibt: eine Sitzung oder einer ihrer Helfer."""

    agent: str | None = None

    def __init__(self, claude: FakeClaude) -> None:
        self._claude = claude
        self._answers = 0

    @property
    def path(self) -> Path:
        raise NotImplementedError

    def write(self, data: bytes) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("ab") as file:
            file.write(data)
        written = self._claude.now.timestamp()
        os.utime(self.path, (written, written))  # Auch die Datei lebt in der gestellten Zeit.

    def row(self, kind: str, **values: object) -> dict[str, object]:
        common: dict[str, object] = {"isSidechain": self.agent is not None, "type": kind}
        if self.agent:
            common["agentId"] = self.agent
        return common | {"timestamp": self.stamp()} | values

    def stamp(self) -> str:
        return self._claude.now.isoformat()

    def answers(
        self,
        *blocks: Mapping[str, object],
        model: str = "claude-opus-5-6",
        usage: Mapping[str, object] | None = None,
        **row: object,
    ) -> None:
        """Eine Antwort des Modells, für jeden Block eine Zeile, alle mit derselben Kennung."""
        self._answers += 1
        answer = f"msg_{self.path.stem}_{self._answers}"
        for block in blocks:
            message: dict[str, object] = {"id": answer, "model": model, "content": [block]}
            if usage:
                message["usage"] = usage
            self.write(line(self.row("assistant", message=message, **row)))

    def says(self, text: str) -> None:
        self.answers({"type": "text", "text": text})

    def calls(self, call: str, tool: str, **given: object) -> None:
        """Nur die Zeile der Antwort. Für kurze Lesebefehle schreibt Claude Code keine andere."""
        self.answers({"type": "tool_use", "id": call, "name": tool, "input": given})

    def starts(self, call: str, tool: str, **given: object) -> None:
        """Beide Zeilen; `call-started` steht manchmal vor der Antwort."""
        row = {"type": "call-started", "toolUseId": call, "name": tool, "input": given}
        self.write(line(row | {"timestamp": self.stamp()}))
        self.calls(call, tool, **given)

    def ends(self, call: str, text: str = "ok", *, failed: bool = False, **row: object) -> None:
        result = {
            "type": "tool_result",
            "tool_use_id": call,
            "is_error": failed,
            "content": text,
        }
        message = {"role": "user", "content": [result]}
        self.write(line(self.row("user", message=message, **row)))

    def input(self, text: str, **row: object) -> None:
        self.write(line(self.row("user", message={"role": "user", "content": text}, **row)))


class FakeSession(_Author):
    def __init__(self, claude: FakeClaude, identifier: str, name: str, folder: str) -> None:
        super().__init__(claude)
        self.id = identifier
        self.name = name
        self.folder = folder
        self.address = f"\\\\.\\pipe\\LOCAL\\cc-msg-{identifier}"
        self.pid = claude.new_process()
        self.register()

    @property
    def path(self) -> Path:
        return self._claude.projects / folder_name(self.folder) / f"{self.id}.jsonl"

    @property
    def entry(self) -> Path:
        return self._claude.registry / f"{self.pid}.json"

    def register(self, status: str | None = "busy", **more: object) -> None:
        """Der Eintrag in der Sitzungsliste, je Prozess einer."""
        entry = {
            "pid": self.pid,
            "sessionId": self.id,
            "procStart": str(self._claude.processes.get(self.pid, 0)),
            "name": self.name,
            "cwd": self.folder,
            "status": status,
            "messagingSocketPath": self.address,
            "updatedAt": int(self._claude.now.timestamp() * 1000),
        }
        self.entry.write_text(json.dumps(entry | more), encoding="utf-8")

    def garbles(self, text: str = "{") -> None:
        """Ihr Eintrag wird gerade geschrieben, oder eine neue Version schreibt ihn anders."""
        self.entry.write_text(text, encoding="utf-8")
        written = self._claude.now.timestamp()
        os.utime(self.entry, (written, written))

    def clears(self, identifier: str) -> None:
        """`/clear`: Der Prozess und seine Adresse bleiben, Kennung und Protokoll sind neu."""
        self.id = identifier
        self.register("idle")

    def renamed(self, name: str) -> None:
        self.name = name
        self.register()

    def quits(self) -> None:
        """Der Prozess endet, sein Eintrag bleibt liegen."""
        del self._claude.processes[self.pid]

    def resumes(self) -> None:
        """Dasselbe Gespräch in einem neuen Prozess."""
        self.pid = self._claude.new_process()
        self.register("idle")

    def moves_to(self, folder: str) -> None:
        """Die Sitzung wechselt in einen Worktree: Ihr ganzes Protokoll zieht mit um."""
        old = self.path
        self.folder = folder
        self.path.parent.mkdir(parents=True, exist_ok=True)
        old.rename(self.path)
        if old.with_suffix("").exists():
            old.with_suffix("").rename(self.path.with_suffix(""))

    def user(self, text: str) -> None:
        self.input(text, origin={"kind": "human"})

    def hears(self, sender: FakeSession, text: str) -> None:
        origin = {"kind": "peer", "name": sender.name, "from": f"uds:{sender.address}"}
        self.input(f"<peer>{text}</peer>", origin=origin | {"body": text})

    def told(self, text: str) -> None:
        """Ein Hook gibt ihr etwas mit, während sie arbeitet."""
        about = {"type": "hook_additional_context", "content": [text], "hookEvent": "PostToolUse"}
        self.write(line(self.row("attachment", attachment=about)))

    def woken(self, text: str) -> None:
        """Ein Hook weckt sie mit Code 2."""
        self.input(
            "<task-notification>\n<summary>Stop hook feedback</summary>\n</task-notification>\n"
            f'<system-reminder>\nStop hook blocking error from command "Stop": {text}\n\n'
            "</system-reminder>",
            origin={"kind": "task-notification", "producer": "session-task"},
        )

    def sends(self, call: str, to: str, message: object, summary: str = "Kurz gesagt") -> None:
        self.calls(call, "SendMessage", to=to, summary=summary, message=message)

    def compacts(self, tokens: int) -> None:
        about = {"trigger": "auto", "preTokens": tokens}
        self.write(line(self.row("system", subtype="compact_boundary", compactMetadata=about)))
        self.input("Zusammenfassung des Gesprächs …", isCompactSummary=True)

    def finishes(self, helpers: int = 0) -> None:
        row = self.row("system", subtype="turn_duration", durationMs=1000)
        self.write(line(row | ({"pendingBackgroundAgentCount": helpers} if helpers else {})))

    def interrupted(self) -> None:
        text = {"type": "text", "text": "[Request interrupted by user]"}
        self.write(line(self.row("user", message={"role": "user", "content": [text]})))

    def api_error(self, text: str, *, code: str = "", real: bool = True) -> None:
        said = {"type": "text", "text": text}
        self.answers(said, model="<synthetic>", error=code, isApiErrorMessage=real)

    def helper(self, identifier: str) -> FakeHelper:
        return FakeHelper(self._claude, self, identifier)


class FakeHelper(_Author):
    def __init__(self, claude: FakeClaude, session: FakeSession, identifier: str) -> None:
        super().__init__(claude)
        self._session = session
        self.agent = identifier

    @property
    def path(self) -> Path:
        folder = self._session.path.with_suffix("") / "subagents"
        return folder / f"agent-{self.agent}.jsonl"
