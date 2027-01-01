"""Gibt einer Sitzung ihren Einstieg, sobald ein Gespräch beginnt (docs/adr/0040-einstieg.md).

    entry_call <Ordner des Büros> <Büro> <Person>

Ein Hook startet es beim Start, beim Fortsetzen, nach `/clear` und nach einer Zusammenfassung. Geht
etwas schief, beginnt die Sitzung ohne: Den Einstieg gibt es auch als Werkzeug.
"""

import json
import sys
from collections.abc import Sequence
from typing import BinaryIO

from officorama.board.adapters.mcp_call import desk_of
from officorama.shared.pointer import follow


def main(arguments: Sequence[str], stdout: BinaryIO) -> int:
    folder, office, person = arguments
    if text := desk_of(folder, office, person).unasked():
        said = {"hookEventName": "SessionStart", "additionalContext": text}
        # Nur ASCII, wie in `mcp.py`.
        stdout.write(json.dumps({"hookSpecificOutput": said}).encode())
        stdout.flush()
    return 0


if __name__ == "__main__":
    follow(sys.argv[1], "board.adapters.entry_call")
    raise SystemExit(main(sys.argv[1:], sys.stdout.buffer))
