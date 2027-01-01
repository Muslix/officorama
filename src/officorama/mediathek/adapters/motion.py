"""Ob sich ein GIF, WebP oder PNG bewegt, gelesen aus dem Anfang der Datei (docs/adr/0062).

Pillow läse dafür ein WebP ganz. Hier geht es von Abschnitt zu Abschnitt, und was darin steht, wird
übersprungen."""

from io import SEEK_CUR
from typing import BinaryIO

MOST_CHUNKS = 100
"""So viele Abschnitte weit sieht das Büro in ein WebP oder PNG. Üblich sind weniger als zehn."""
FARTHEST = 1_000_000
"""So viele Bytes weit geht es in ein GIF: Dort sagt nur das erste Bild selbst, wo es endet."""

_LOOPS = (b"NETSCAPE2.0", b"ANIMEXTS1.0")


def moves(data: BinaryIO) -> bool:
    """`True` ab zwei Bildern. Bricht die Datei ab, bevor das zu erkennen ist, steht sie still."""
    start = data.read(12)
    if start.startswith(b"RIFF") and start.endswith(b"WEBP"):
        return _webp(data)
    if start.startswith(b"\x89PNG\r\n\x1a\n"):
        data.seek(8)
        return _png(data)
    if start.startswith((b"GIF87a", b"GIF89a")):
        data.seek(6)
        return _gif(data)
    return False


def _webp(data: BinaryIO) -> bool:
    frames = 0
    for _ in range(MOST_CHUNKS):
        head = data.read(8)
        # Ohne `VP8X` am Anfang ist es ein einziges Bild.
        if len(head) < 8 or head[:4] in (b"VP8 ", b"VP8L"):
            return False
        frames += head[:4] == b"ANMF"
        if frames == 2:
            return True
        size = int.from_bytes(head[4:], "little")
        data.seek(size + size % 2, SEEK_CUR)
    return False


def _png(data: BinaryIO) -> bool:
    for _ in range(MOST_CHUNKS):
        head = data.read(8)
        # Wie viele Bilder es sind, steht vor dem ersten.
        if len(head) < 8 or head[4:] == b"IDAT":
            return False
        if head[4:] == b"acTL":
            return int.from_bytes(data.read(4), "big") > 1
        data.seek(int.from_bytes(head[:4], "big") + 4, SEEK_CUR)
    return False


def _gif(data: BinaryIO) -> bool:
    screen = data.read(7)
    if len(screen) < 7:
        return False
    data.seek(_colours(screen[4]), SEEK_CUR)
    frames, hinted = 0, False
    while data.tell() < FARTHEST:
        match data.read(1):
            case b",":
                frames += 1
                if frames == 2:
                    return True
                about = data.read(9)
                if len(about) < 9:
                    return False
                data.seek(_colours(about[8]) + 1, SEEK_CUR)
                _blocks(data)
            case b"!":
                label, first = data.read(1), _blocks(data)
                # Eine Schleife oder eine Dauer hat fast nur, was sich bewegt.
                hinted |= first in _LOOPS or (label == b"\xf9" and any(first[1:3]))
            case _:
                return False
    return hinted


def _colours(flags: int) -> int:
    """So viele Bytes hat die Farbtabelle."""
    return 3 * 2 ** (flags % 8 + 1) if flags & 0x80 else 0


def _blocks(data: BinaryIO) -> bytes:
    """Überspringt eine Reihe von Stücken und gibt das erste zurück."""
    first = b""
    while data.tell() < FARTHEST and (size := data.read(1)) and size[0]:
        if first:
            data.seek(size[0], SEEK_CUR)
        else:
            first = data.read(size[0])
    return first
