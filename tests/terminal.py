"""Eine nachgemachte Claude-Sitzung mit Hooks: liest die Hook-Datei und startet, was darin steht.

So wie Claude Code (docs/adr/0003-briefkasten.md): Passende Hooks eines Ereignisses starten
zugleich, `asyncRewake` läuft nebenher weiter und weckt die Sitzung mit Code 2.

`as_process` startet das echte Skript als eigenen Prozess. `as_thread` ruft es in diesem auf, nur so
sieht die Messung der Abdeckung hinein.
"""

import io
import json
import subprocess
import time
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import cast

from officorama.steuerung.adapters import hook

ASKING = "AskUserQuestion"
PATIENCE = 15.0
"""So lange warten wir höchstens auf einen Hook. Nur, damit ein Fehler den Test nicht aufhält."""


@dataclass(frozen=True, slots=True)
class Answer:
    code: int
    out: str
    err: str


type Hook = Future[Answer]
type Runner = Callable[[list[str], bytes, Path], Hook]

_threads = ThreadPoolExecutor(64)


def as_process(command: list[str], given: bytes, folder: Path) -> Hook:
    def run() -> Answer:
        done = subprocess.run(command, input=given, capture_output=True, cwd=folder, check=False)
        return Answer(done.returncode, done.stdout.decode(), done.stderr.decode())

    return _threads.submit(run)


def as_thread(command: list[str], given: bytes, _folder: Path) -> Hook:
    def run() -> Answer:
        out, err = io.BytesIO(), io.BytesIO()
        code = hook.main(command[-2:], io.BytesIO(given), out, err)
        return Answer(code, out.getvalue().decode(), err.getvalue().decode())

    return _threads.submit(run)


class Terminal:
    def __init__(self, settings: Path, runner: Runner, project: Path) -> None:
        file = json.loads(settings.read_text(encoding="utf-8"))
        self._hooks = cast("dict[str, list[dict[str, object]]]", file["hooks"])
        self._runner = runner
        self._project = project
        self.session = "s-1"
        self.watchers: list[Hook] = []
        """Alle, die je liefen, der jüngste zuletzt."""
        self._heard: list[Hook] = []
        self._asked: dict[str, object] = {}

    def fires(self, event: str, kind: str = "", **given: object) -> list[Hook]:
        """Startet alle Hooks dieses Ereignisses und liefert die, auf die Claude Code wartet."""
        about = {"session_id": self.session, "hook_event_name": event, **given}
        waited_for: list[Hook] = []
        for group in self._hooks.get(event, []):
            only = str(group.get("matcher", ""))
            if only and kind not in only.split("|"):
                continue
            for handler in cast("list[dict[str, object]]", group["hooks"]):
                command = [str(handler["command"]), *cast("list[str]", handler["args"])]
                run = self._runner(command, json.dumps(about).encode(), self._project)
                (self.watchers if handler.get("asyncRewake") else waited_for).append(run)
        return waited_for

    def does(self, event: str, kind: str = "", **given: object) -> str:
        """Was dabei ins Gespräch kommt. Keiner dieser Hooks hält je auf oder entscheidet etwas.

        Das tut nur der für Rückfragen, siehe `asks`.
        """
        return "\n\n".join(filter(None, map(context, self.fires(event, kind, **given))))

    def begins(self, source: str = "startup") -> str:
        """Was sie dabei erfährt."""
        return self.does("SessionStart", source, source=source)

    def notifies(self, kind: str) -> None:
        self.does("Notification", kind, notification_type=kind, message="Claude wartet")

    def woken(self) -> str:
        """Wartet, bis ein Wächter die Sitzung weckt, und liefert, was er ihr sagt.

        Welcher, ist Claude Code gleich. Meist ist es der jüngste. Kommt der langsam in Gang, war
        der vorige schneller, oder er trug sich erst nach ihm ein und bleibt an seiner Stelle.
        """

        def calls() -> list[Hook]:
            done = [each for each in self.watchers if each.done() and each not in self._heard]
            return [each for each in done if each.result() != Answer(0, "", "")]

        eventually(calls)
        [call] = calls()
        self._heard.append(call)
        answer = call.result()
        assert (answer.code, answer.out) == (2, "")
        # Danach beginnt ein Zug, so wie nach einer Eingabe.
        self.does("UserPromptSubmit")
        return answer.err

    def asks(self, *questions: dict[str, object]) -> Hook:
        """Stellt dem Nutzer Fragen und liefert den Hook, der auf das Büro wartet.

        Das Terminal zeigt sie zugleich. Antwortet der Nutzer dort, folgt `goes_on`.
        """
        self._asked = {"questions": list(questions)}
        about: dict[str, object] = {"tool_name": ASKING, "tool_input": self._asked}
        assert self.does("PreToolUse", ASKING, **about) == ""
        [waits] = self.fires("PermissionRequest", ASKING, **about)
        return waits

    def goes_on(self) -> None:
        """Die Frage ist beantwortet, egal wo."""
        about: dict[str, object] = {"tool_name": ASKING, "tool_input": self._asked}
        assert self.does("PostToolUse", ASKING, **about) == ""

    def hears(self, waits: Hook) -> dict[str, str]:
        """Prüft, was der Hook zu den Fragen sagt, und liefert die Antworten."""
        answer = waits.result(PATIENCE)
        assert (answer.code, answer.err) == (0, "")
        said = json.loads(answer.out)["hookSpecificOutput"]
        assert said.keys() == {"hookEventName", "decision"}
        assert said["hookEventName"] == "PermissionRequest"
        assert said["decision"]["behavior"] == "allow"
        given = said["decision"]["updatedInput"]
        # Claude Code nimmt nur die ganze Eingabe, und jede Frage braucht ihre Antwort.
        assert given == {**self._asked, "answers": given["answers"]}
        self.goes_on()
        return given["answers"]


def context(run: Hook) -> str:
    answer = run.result(PATIENCE)
    assert (answer.code, answer.err) == (0, "")
    if not answer.out:
        return ""
    said = json.loads(answer.out)
    assert said.keys() == {"hookSpecificOutput"}
    assert said["hookSpecificOutput"].keys() == {"hookEventName", "additionalContext"}
    return str(said["hookSpecificOutput"]["additionalContext"])


def eventually(true: Callable[[], object]) -> None:
    end = time.monotonic() + PATIENCE
    while not true():
        assert time.monotonic() < end, "kam nicht"
        time.sleep(0.01)
