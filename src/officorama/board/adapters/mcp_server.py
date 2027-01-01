"""Der MCP-Server einer Sitzung: nur eine Hülle (docs/adr/0033-board-fuer-sitzungen.md).

    python -I -S mcp_server.py <Ordner des Büros> <Büro> <Person>

Claude Code startet ihn mit der Sitzung, und er läuft so lange wie sie, oft über ein Update des
Büros hinweg. Darum weiß er nichts vom Board: Jede Nachricht reicht er an einen neuen Prozess
weiter, der den Code von jetzt nimmt (`mcp_call.py`). Er selbst braucht nur die Standardbibliothek.

Eine Zeile ist eine Nachricht. Er liest und schreibt Bytes, keinen Text: Unter Windows gälte sonst
dessen Zeichensatz.
"""

import json
import os
import subprocess
import sys
from collections.abc import Sequence
from typing import BinaryIO

LONGEST = 30.0
"""Sekunden für eine Nachricht. Die Datenbank wartet höchstens fünf davon."""
_NO_WINDOW: int = getattr(subprocess, "CREATE_NO_WINDOW", 0)
"""Sonst könnte unter Windows bei jeder Nachricht ein schwarzes Fenster aufblitzen."""
SOURCES = os.path.abspath(os.path.join(os.path.dirname(__file__), *[os.pardir] * 3))
RUN = (
    "import runpy, sys; sys.path.insert(0, sys.argv.pop(1)); "
    "runpy.run_module('officorama.board.adapters.mcp_call', run_name='__main__')"
)

GONE = "Das Board antwortet gerade nicht. Arbeite ohne es weiter und versuch es später noch einmal. Bleibt es so, sag es dem Nutzer."  # noqa: E501 # kein Text: liest nur die Sitzung, auch wenn vom Büro nichts mehr da ist
TOO_SLOW = "Das Board hat zu lange gebraucht. Vielleicht ist deine Änderung trotzdem angekommen: Sieh mit `aufgaben` oder `karte` nach, bevor du sie wiederholst."  # noqa: E501 # kein Text: ebenso


IN_ENGLISH = {
    GONE: "The board is not answering right now. Carry on without it and try again later. If it stays that way, tell the user.",  # noqa: E501
    TOO_SLOW: "The board took too long. Your change may have arrived all the same: check with `aufgaben` or `karte` before you repeat it.",  # noqa: E501  # kein Text: je Sprache.
}


def main(arguments: Sequence[str], stdin: BinaryIO, stdout: BinaryIO) -> int:
    for line in stdin:
        if line.strip() and (answer := handed_on(arguments, line)):
            stdout.write(answer + b"\n")
            stdout.flush()
    return 0


def handed_on(arguments: Sequence[str], line: bytes) -> bytes:
    """Leer, wenn auf diese Nachricht keine Antwort gehört."""
    command = [sys.executable, "-I", "-S", "-c", RUN, SOURCES, *arguments]
    try:
        # Was schiefging, geht an stderr und damit ins Protokoll von Claude Code.
        done = subprocess.run(  # noqa: S603 (Programm und Angaben kommen vom Büro)
            command,
            input=line,
            stdout=subprocess.PIPE,
            timeout=LONGEST,
            check=True,
            creationflags=_NO_WINDOW,
        )
    except subprocess.TimeoutExpired:
        return excuse(line, _spoken(TOO_SLOW, arguments))
    except OSError, subprocess.SubprocessError:
        return excuse(line, _spoken(GONE, arguments))
    return done.stdout


def _spoken(why: str, arguments: Sequence[str]) -> str:
    """In der Sprache, die sich das Büro für diese Person merkte (`role_file.py`)."""
    try:
        own, _, person = arguments
        with open(os.path.join(own, "board", f"{person}.rolle.json"), "rb") as file:
            language = json.load(file)["sprache"]
    except OSError, ValueError, LookupError, TypeError:
        return why
    return IN_ENGLISH[why] if language == "en" else why


def excuse(line: bytes, why: str) -> bytes:
    """Die Sitzung soll einen Satz lesen und weiterarbeiten, statt auf eine Antwort zu warten."""
    try:
        request = json.loads(line)
        identifier, method = request["id"], request["method"]
    except ValueError, LookupError, TypeError:
        return b""
    answer: dict[str, object] = {"jsonrpc": "2.0", "id": identifier}
    if method == "tools/call":
        answer["result"] = {"content": [{"type": "text", "text": why}], "isError": True}
    else:
        answer["error"] = {"code": -32603, "message": why}
    return json.dumps(answer).encode()


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
