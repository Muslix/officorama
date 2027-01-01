"""Ein Release auf GitHub: seine Version, was darin neu ist und was zum Einrichten daran hängt."""

import re
from collections.abc import Collection, Iterable
from dataclasses import dataclass
from datetime import datetime

from officorama.fassung.domain.version import Version

# So heißen die Abschnitte in `scripts/changelog.py`, bis v0.24 auf Deutsch.
NEW, FIXED = ("New", "Neu"), ("Fixed", "Behoben")  # kein Text: Namen von Abschnitten.
_KEYS = re.compile(r"(\s*\((?:[A-Z]+-\d+(?:,\s*)?|#\d+)+\))+$")
"""„(TB-62) (#95)“ am Ende sagt dem Nutzer nichts."""


@dataclass(frozen=True, slots=True)
class Asset:
    """Eine Datei am Release."""

    name: str
    size: int


@dataclass(frozen=True, slots=True)
class Release:
    version: Version
    published: datetime
    new: tuple[str, ...]
    fixed: tuple[str, ...]
    archive: Asset | None
    """Fehlt bei den ersten Releases: Mit ihnen lässt sich nichts einrichten."""


@dataclass(frozen=True, slots=True)
class News:
    """Das neueste Release und alles, was seit der laufenden Fassung dazukam."""

    release: Release
    new: tuple[str, ...]
    fixed: tuple[str, ...]


def archives_of(version: Version) -> tuple[str, str]:
    """Dasselbe Zip unter zwei Namen, der neue zuerst. Eine Fassung von vor der Umbenennung sucht
    nur den alten (ADR 0085)."""
    return f"officorama-{version}.zip", f"teambuero-{version}.zip"


def checksum_of(archive: str) -> str:
    return f"{archive}.sha256"


def section(body: str, titles: Collection[str]) -> tuple[str, ...]:
    """Die Punkte unter `## <title>`, wie er auch heißt."""
    lines: list[str] = []
    inside = False
    for line in body.splitlines():
        if line.startswith("## "):
            inside = line[3:].strip() in titles
        elif inside and line.startswith("- "):
            lines.append(_KEYS.sub("", line[2:].strip()))
    return tuple(lines)


def news(releases: Iterable[Release], running: Version | None) -> News | None:
    """`None`, wenn nichts Neueres da ist. Weiß niemand, was läuft, zählt nur das neueste."""
    ordered = sorted(releases, key=lambda each: each.version, reverse=True)
    latest = next((each for each in ordered if each.archive), None)
    if latest is None or (running and latest.version <= running):
        return None
    since = [
        each
        for each in ordered
        if each.version <= latest.version
        and (each is latest or (running and each.version > running))
    ]
    return News(
        latest,
        new=tuple(text for each in since for text in each.new),
        fixed=tuple(text for each in since for text in each.fixed),
    )
