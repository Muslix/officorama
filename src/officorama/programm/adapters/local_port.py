"""Der Port ist das Schloss: Wer ihn hat, ist das Büro. So gibt es nie zwei."""

import errno
import http.client
import json
import socket

from officorama.programm.domain.health import HEALTHY

SHORT = 1.0
"""Sekunden. Ein laufendes Büro antwortet sofort."""


def claim(host: str, port: int) -> socket.socket | None:
    """Belegt den Port, noch ohne zu antworten. `None`, wenn er nicht zu haben ist.

    Ohne `SO_REUSEADDR`: Unter Windows dürften ihn damit zwei haben.
    """
    claimed = socket.socket()
    try:
        claimed.bind((host, port))
    except OSError as error:
        claimed.close()
        # `EACCES`: Windows hält Bereiche für WSL und Hyper-V frei.
        if error.errno in (errno.EADDRINUSE, errno.EACCES):
            return None
        raise
    return claimed


def is_open(host: str, port: int) -> bool:
    """Ob dort ein Officorama antwortet."""
    connection = http.client.HTTPConnection(host, port, timeout=SHORT)
    try:
        connection.request("GET", "/health")
        return json.loads(connection.getresponse().read(1000)) == HEALTHY
    except OSError, http.client.HTTPException, ValueError:
        return False
    finally:
        connection.close()
