"""Findet zu jedem Ordner unter `~/.claude/projects`, zu welchem Projekt er gehört.

Aus seinem Namen lässt sich der Pfad nicht zurückrechnen, denn jedes Sonderzeichen wurde zu `-`. Er
steht aber als `cwd` in den Zeilen der Protokolle. Gelesen wird je Ordner nur ein Stück vom Anfang
und eines vom Ende des neuesten Protokolls, denn die Dateien werden bis zu 700 MB groß.
"""

import json
import re
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

from officorama.sitzungen.adapters.transcript_files import OpenFile, folder_name
from officorama.sitzungen.domain.places import Place
from officorama.sitzungen.ports.places import Places

BITE = 64 * 1024
_CWD = re.compile(rb'"cwd"\s*:\s*("(?:[^"\\]|\\.)*")')


class TranscriptPlaces(Places):
    def __init__(self, projects: Path, open_file: OpenFile) -> None:
        self._projects = projects
        self._open = open_file

    def places(self) -> Iterator[Place]:
        for project in self._projects.glob("*/"):
            try:
                newest = _newest(project)
                folder = newest and self._folder(newest[1], project.name)
            except OSError:
                continue  # Wird gerade gelöscht oder gehört jemand anderem.
            if newest and folder:
                yield Place(folder, datetime.fromtimestamp(newest[0], UTC))

    def _folder(self, transcript: Path, name: str) -> str | None:
        with self._open(transcript) as file:
            pieces = [file.read(BITE)]
            file.seek(max(BITE, transcript.stat().st_size - BITE))
            pieces.append(file.read(BITE))
        return next(folders_in(b"\n".join(pieces), name), None)


def folders_in(data: bytes, name: str) -> Iterator[str]:
    """Jeder `cwd` aus einem Stück Protokoll, der zum Namen seines Ordners passt.

    Wechselt eine Sitzung den Ordner, stehen mehrere darin. Es gilt der dieses Projekts.
    """
    for found in _CWD.finditer(data):
        folder = _text(found[1])
        if folder_name(folder).casefold() == name.casefold():
            yield folder


def _newest(project: Path) -> tuple[float, Path] | None:
    return max(((file.stat().st_mtime, file) for file in project.glob("*.jsonl")), default=None)


def _text(quoted: bytes) -> str:
    try:
        return str(json.loads(quoted))
    except ValueError:
        return ""  # Mitten in einem Zeichen abgeschnitten.
