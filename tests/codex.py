"""Drehbuch für Tests: ein nachgemachtes Codex, das wie das echte ein Protokoll schreibt.

Alles ist erfunden, der Aufbau der Zeilen ist der aus docs/spec.md, 3.12.
"""

import os
from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path

from tests.claude import BEGIN, line

HARBOUR = "D:\\Hafen"


class FakeCodex:
    """Zugleich die Uhr: `at` stellt sie auf eine Sekunde nach dem Beginn."""

    def __init__(self, home: Path) -> None:
        self.sessions = home / ".codex" / "sessions"
        self.now = BEGIN

    def clock(self) -> datetime:
        return self.now

    def at(self, second: float) -> None:
        self.now = BEGIN + timedelta(seconds=second)

    def job(
        self, identifier: str = "c-1", folder: str = HARBOUR, source: object = "exec"
    ) -> FakeJob:
        job = FakeJob(self, identifier)
        job.row("session_meta", {"id": identifier, "cwd": folder, "source": source})
        return job


class FakeJob:
    def __init__(self, codex: FakeCodex, identifier: str) -> None:
        self._codex = codex
        name = f"rollout-{codex.now:%Y-%m-%dT%H-%M-%S}-{identifier}.jsonl"
        self.path = codex.sessions / f"{codex.now:%Y/%m/%d}" / name

    def write(self, data: bytes) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("ab") as file:
            file.write(data)
        written = self._codex.now.timestamp()
        os.utime(self.path, (written, written))

    def row(self, kind: str, payload: Mapping[str, object]) -> None:
        stamp = self._codex.now.isoformat()
        self.write(line({"timestamp": stamp, "type": kind, "payload": payload}))

    def event(self, kind: str, **values: object) -> None:
        self.row("event_msg", {"type": kind} | values)

    def item(self, kind: str, **values: object) -> None:
        self.row("response_item", {"type": kind} | values)

    def begins(self, task: str, model: str = "gpt-5.6-codex", effort: str | None = "high") -> None:
        self.event("task_started", turn_id="t")
        self.row("turn_context", {"model": model, "effort": effort})
        self.event("user_message", message=task)

    def runs(self, call: str, command: str) -> None:
        self.item(
            "function_call",
            name="exec_command",
            arguments=line({"cmd": command}).decode(),
            call_id=call,
        )

    def ends_call(self, call: str) -> None:
        self.item("function_call_output", call_id=call, output="ok")

    def counts(
        self,
        prompt: int,
        cached: int = 0,
        output: int = 0,
        limits: Mapping[str, object] | None = None,
    ) -> None:
        used = {"input_tokens": prompt, "cached_input_tokens": cached, "output_tokens": output}
        self.event("token_count", info={"total_token_usage": used}, rate_limits=limits)

    def finishes(self, answer: str | None = "Fertig.") -> None:
        self.event("task_complete", turn_id="t", last_agent_message=answer)
