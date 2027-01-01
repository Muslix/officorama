"""Was das Büro in seinen Ordner schreibt und das Board nur liest."""

import json
import time
from pathlib import Path

PATIENCE = 1.0
"""Sekunden: So lange ersetzt das Büro eine Datei höchstens, dann ist sie wieder zu lesen."""


def own_json(path: Path) -> object:
    """`None`, wenn sie nicht zu lesen oder nicht zu verstehen ist."""
    until = time.monotonic() + PATIENCE
    while True:
        try:
            # Der Nutzer darf manche davon von Hand schreiben, und Windows setzt dann gern ein BOM.
            return json.loads(path.read_bytes().decode("utf-8-sig"))
        except PermissionError:  # So meldet Windows eine Datei, die gerade ersetzt wird.
            if time.monotonic() > until:
                return None
            time.sleep(0.02)
        except OSError, ValueError:
            return None
