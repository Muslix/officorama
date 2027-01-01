"""Eine Sitzung am Board: Sie spricht mit dem Server so, wie Claude Code es tut."""

import json
import os
import subprocess
import sys
from collections.abc import Generator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, BinaryIO, cast

from officorama.board.adapters.access_files import AccessFiles
from officorama.board.domain.access import SERVER
from officorama.board.domain.actors import Actor
from officorama.buero.adapters.own_files import PeopleFile
from officorama.buero.domain.acquaintance import NO_PROCESS, Acquaintance

type Json = dict[str, Any]


class RefusedToolError(AssertionError):
    """Was die Sitzung statt einer Antwort liest."""


@dataclass
class Session:
    stdin: BinaryIO
    stdout: BinaryIO
    sent: int = field(default=0)

    def send(self, line: str | bytes) -> None:
        self.stdin.write((line.encode() if isinstance(line, str) else line) + b"\n")
        self.stdin.flush()

    def receive(self) -> Json:
        line = self.stdout.readline()
        assert line.isascii()
        return json.loads(line)

    def ask(self, method: str, **params: object) -> Any:
        """Schickt Umlaute als UTF-8, wie Claude Code."""
        self.sent += 1
        request = {"jsonrpc": "2.0", "id": self.sent, "method": method, "params": params}
        self.send(json.dumps(request, ensure_ascii=False))
        answer = self.receive()
        assert (answer["jsonrpc"], answer["id"]) == ("2.0", self.sent)
        return answer["result"]

    def use(self, tool: str, **arguments: object) -> str:
        result = self.ask("tools/call", name=tool, arguments=arguments)
        [content] = result["content"]
        assert content["type"] == "text"
        if result.get("isError"):
            raise RefusedToolError(content["text"])
        return content["text"]

    def tools(self) -> list[Json]:
        return self.ask("tools/list")["tools"]

    def welcome(self) -> str:
        return self.ask("initialize", protocolVersion="2025-06-18")["instructions"]


def known(folder: Path, people: Sequence[Actor]) -> None:
    """Schreibt sie so auf, wie das Büro es tut."""
    PeopleFile(folder).save(
        tuple(
            Acquaintance(
                each.id, (), NO_PROCESS, each.name, "hafen", date(2026, 12, 28), None, each.role
            )
            for each in people
        )
    )


def command_of(access: Path) -> list[str]:
    """Der Aufruf, den Claude Code aus der Datei liest."""
    server = json.loads(access.read_text(encoding="utf-8"))["mcpServers"][SERVER]
    return [server["command"], *server["args"]]


@contextmanager
def at_work(
    folder: Path, person: str, office: str = "hafen", server: Path | None = None
) -> Generator[Session]:
    """Mit dem echten Server als eigenem Prozess. `server`: ein anderer als der im Repo."""
    command = command_of(AccessFiles(folder, sys.executable).write(office, person))
    if server:
        command[3] = str(server)
    # Weder Zeichensatz noch Suchpfad der Umgebung dürfen eine Rolle spielen.
    environment = os.environ | {"PYTHONIOENCODING": "cp1252", "PYTHONPATH": str(folder)}
    with subprocess.Popen(
        command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=folder, env=environment
    ) as process:
        yield Session(cast("BinaryIO", process.stdin), cast("BinaryIO", process.stdout))
        assert process.stdin
        process.stdin.close()  # So beendet Claude Code ihn.
        assert process.wait(30) == 0
