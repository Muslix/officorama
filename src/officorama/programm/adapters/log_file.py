"""Das Protokoll des Programms, wenn es ohne Konsole läuft."""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path

NAME = "programm.log"
LARGEST = 2_400_000
"""Bytes je Datei. Es gibt höchstens zwei, `programm.log` und `programm.log.1`: unter 5 MB."""


def keep_log(folder: Path) -> logging.Handler:
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(
        folder / NAME, maxBytes=LARGEST, backupCount=1, encoding="utf-8", delay=True
    )
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    root = logging.getLogger()
    root.addHandler(handler)
    root.setLevel(logging.INFO)
    return handler
