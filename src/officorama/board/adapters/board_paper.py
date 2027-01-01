"""`docs/team/BOARD.md`. Eine fremde Datei fasst hier niemand an (docs/adr/0034-sicherung.md)."""

import contextlib
import errno
import hashlib
import os
import re
import secrets
from dataclasses import dataclass
from pathlib import Path

from officorama.board.domain.refusals import BoardError
from officorama.board.ports.paper import Paper
from officorama.shared.language import sentence

PLACE = "docs/team/BOARD.md"
_NAMES = ("officorama", "teambuero")
"""Womit die erste Zeile beginnt, und womit sie vor der Umbenennung begann (ADR 0085)."""
_FIRST_LINE = re.compile(rf"<!-- ({'|'.join(_NAMES)}) ([0-9a-f]{{16}}): .* -->")


class BoardPaper(Paper):
    """Ob eine Datei von uns ist, sagt ihre erste Zeile: Darin steht die Prüfsumme von allem, was
    folgt. Hat jemand darunter etwas geändert, stimmt sie nicht mehr."""

    def put(self, folder: str, text: str, *, hint: str, empty: bool) -> None:
        path = Path(folder) / PLACE
        try:
            if not Path(folder).is_dir():  # Sonst entstünde das Projekt selbst neu.
                raise FileNotFoundError(errno.ENOENT, os.strerror(errno.ENOENT))
            if not os.path.lexists(path):  # Ein Verweis ohne Ziel ist auch schon jemandes Datei.
                _create(path, _signed(_NAMES[0], text, hint))
                return
            if path.is_symlink() or (before := _ours(path.read_bytes())) is None:
                raise BoardError(sentence("copy.foreign", file=PLACE))
            # Eine von früher behält ihren Namen: Den neuen hielte die vorige Fassung für fremd,
            # und zu ihr kann der Nutzer zurück.
            data = _signed(before.name, text, hint)
            if before.text.encode() != data:
                if empty:
                    raise BoardError(sentence("copy.empty", file=PLACE))
                _replace(path, data)
        except FileExistsError as error:  # Eben schneller: Dann ist sie nicht von uns.
            raise BoardError(sentence("copy.foreign", file=PLACE)) from error
        except OSError as error:
            problem = error.strerror or type(error).__name__
            raise BoardError(sentence("copy.unwritable", file=PLACE, problem=problem)) from error


def _sum(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def _signed(name: str, text: str, hint: str) -> bytes:
    return f"<!-- {name} {_sum(text)}: {hint} -->\n{text}".encode()


@dataclass(frozen=True, slots=True)
class _Own:
    name: str
    """Unter welchem Namen des Programms sie entstand."""
    text: str


def _ours(data: bytes) -> _Own | None:
    """Was darin steht, wenn wir es geschrieben haben. Git setzt unter Windows gern andere
    Zeilenenden, das zählt nicht als Änderung."""
    try:
        text = data.decode().replace("\r\n", "\n")
    except UnicodeDecodeError:
        return None
    first, _, rest = text.partition("\n")
    found = _FIRST_LINE.fullmatch(first)
    return _Own(found[1], text) if found and found[2] == _sum(rest) else None


def _create(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    # `x` fragt und legt an in einem: Dazwischen kann niemand anderes schneller sein.
    with path.open("xb") as file:
        try:
            file.write(data)
            file.flush()
        except OSError:
            file.close()
            with contextlib.suppress(OSError):
                path.unlink()  # Unsere eigene, halb geschriebene.
            raise


def _replace(path: Path, data: bytes) -> None:
    """Ganz oder gar nicht: Eine halbe hielten wir danach für fremd."""
    draft = path.with_name(f".{path.name}.{secrets.token_hex(4)}")
    try:
        with draft.open("xb") as file:
            file.write(data)
        os.replace(draft, path)
    finally:
        with contextlib.suppress(OSError):
            draft.unlink()
