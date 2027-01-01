"""Der Hook läuft vor und nach jedem Werkzeug: Auf Windows muss er schnell da sein.

Was er tut, prüft `tests/unit/test_hook.py`, auf dem PC mit demselben echten Skript.
"""

import json
import statistics
import subprocess
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import cast

import pytest

from officorama.steuerung.adapters.mailbox_folders import MailboxFolders

pytestmark = pytest.mark.windows

LONGEST_START = 0.3


@pytest.mark.parametrize("event", ["PreToolUse", "PostToolUse"])
def test_the_hook_is_done_before_anybody_notices(tmp_path: Path, event: str) -> None:
    folders = MailboxFolders(tmp_path / "Büro mit Leerzeichen")
    settings = json.loads(folders.create("k-1", "geheim", {}).read_text(encoding="utf-8"))
    handler = cast("dict[str, object]", settings["hooks"][event][0]["hooks"][0])
    command = [str(handler["command"]), *cast("list[str]", handler["args"])]
    about = {"session_id": "s-1", "hook_event_name": event, "tool_input": {"content": "a" * 10**6}}
    given = json.dumps(about).encode()

    def seconds() -> float:
        begin = time.perf_counter()
        done = subprocess.run(command, input=given, capture_output=True, check=True)
        assert (done.stdout, done.stderr) == (b"", b"")
        return time.perf_counter() - begin

    seconds()  # Beim ersten Mal sieht der Virenschutz nach.
    assert statistics.median(seconds() for _ in range(9)) < LONGEST_START


def test_a_message_comes_out_of_the_real_script(tmp_path: Path) -> None:
    folders = MailboxFolders(tmp_path)
    settings = json.loads(folders.create("k-1", "geheim", {}).read_text(encoding="utf-8"))
    handler = cast("dict[str, object]", settings["hooks"]["PostToolUse"][0]["hooks"][0])
    command = [str(handler["command"]), *cast("list[str]", handler["args"])]
    folders.write("k-1", "Größe → 5 €", datetime.now(UTC))
    given = json.dumps({"session_id": "s-1", "hook_event_name": "PostToolUse"}).encode()
    done = subprocess.run(command, input=given, capture_output=True, check=True)
    said = json.loads(done.stdout)["hookSpecificOutput"]["additionalContext"]
    assert said == "[Büro geheim] Größe → 5 €"
