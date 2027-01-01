"""Beantwortet eine einzige Nachricht einer Sitzung und endet.

Die Hülle (`mcp_server.py`) startet es für jede neu, und es reicht an die Fassung weiter, die gerade
gilt (`shared/pointer.py`), auch wenn das Büro inzwischen erneuert wurde. Es braucht nur die
Standardbibliothek und nichts aus der Umgebung des Programms: Die gibt es bei einer Fassung von
früher vielleicht nicht mehr.
"""

import subprocess
import sys
import time
import uuid
from collections.abc import Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import BinaryIO

from officorama.board.adapters.access_files import FOLDER
from officorama.board.adapters.board_file import BoardFile
from officorama.board.adapters.folder_file import FolderFiles
from officorama.board.adapters.mcp import answer
from officorama.board.adapters.office_media import OfficeMedia
from officorama.board.adapters.people_file import actor_from
from officorama.board.adapters.role_file import spoken_with, what_it_does
from officorama.board.adapters.session_git import SessionGit
from officorama.board.adapters.step_file import StepFiles
from officorama.board.application.board import Board
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import Actor
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.roster import called
from officorama.plaetze.adapters import platz
from officorama.plaetze.adapters.line_file import LineFile
from officorama.plaetze.application.asking import SlotDesk
from officorama.shared.language import Language, sentence, speaking
from officorama.shared.pointer import follow


def main(arguments: Sequence[str], stdin: BinaryIO, stdout: BinaryIO) -> int:
    language = _language(*arguments)
    said = answer(stdin.read(), desk_of(*arguments), speaking(language), language)
    stdout.write(said)
    stdout.flush()
    return 0


def desk_of(own: str, office: str, person: str) -> ToolDesk:
    folder, say = Path(own), speaking(_language(own, office, person))
    board = Board(BoardFile(folder), now)
    actor = _as_today(
        board, office, actor_from(folder, person, unknown=say(sentence("desk.nobody")))
    )
    does = what_it_does(folder / FOLDER, actor)
    step = StepFiles(folder).of(person)
    media = OfficeMedia(folder, office)
    # Dieser Prozess läuft in dem Ordner, in dem die Sitzung begann. `Path.cwd()` wirft, wenn es ihn
    # nicht mehr gibt.
    noted = FolderFiles(folder).of(person)
    place = SessionGit(noted, Path()) if noted else SessionGit(Path())
    slots = SlotDesk(
        LineFile(folder),
        person,
        say,
        now,
        wait=time.sleep,
        new_id=lambda: uuid.uuid4().hex,
        command=_command(own, office, person),
    )
    return ToolDesk(board, office, actor, say, now, does, media, step, place, slots)


def _command(own: str, office: str, person: str) -> str:
    """Wie ein Skript auf diesem PC auf einen Platz wartet, auch ohne `uv` im PATH."""
    language = _language(own, office, person)
    return subprocess.list2cmdline([sys.executable, "-I", "-S", platz.__file__, own, language])


def _as_today(board: Board, office: str, actor: Actor) -> Actor:
    """Der Nutzer kann eine Rolle umbenennen, während jemand mit ihr arbeitet."""
    if actor.role is None:
        return actor
    try:
        roster = board.roles.look(office).roster
    except BoardError:
        return actor  # Was nicht geht, sagt ihr gleich das Werkzeug selbst.
    return replace(actor, role=called(roster, actor.role))


def _language(own: str, _office: str, person: str) -> Language:
    """Die, in der das Büro ihr auch schreibt."""
    return spoken_with(Path(own) / FOLDER, person)


def now() -> datetime:
    return datetime.now().astimezone()


if __name__ == "__main__":
    follow(sys.argv[1], "board.adapters.mcp_call")
    raise SystemExit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer))
