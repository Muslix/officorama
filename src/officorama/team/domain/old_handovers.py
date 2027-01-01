"""Übergaben von früher, als jede Rolle ihre Datei hatte (docs/adr/0072).

Sie gelten nicht mehr: Eine Übergabe steht am Board. Das Büro sieht nur noch nach, ob welche
daliegen, damit nichts verloren geht, bis eine Sitzung sie entfernt. Ändern oder löschen tut es sie
nie.
"""

from dataclasses import dataclass
from datetime import datetime

NAME = "UEBERGABE.md"


@dataclass(frozen=True, slots=True)
class OldHandover:
    role: str
    file: str
    """Vom Projekt aus gesehen: `docs/spiel/UEBERGABE.md`."""
    written: datetime | None
    """Wann zuletzt jemand etwas hineinschrieb; `None`, wenn nur eine Vorlage dasteht."""


def is_untouched(text: str) -> bool:
    """Ob noch niemand etwas hineingeschrieben hat. Die Überschrift zählt nicht: Darin steht die
    Rolle, und die kann inzwischen anders heißen."""
    return not (body := _body(text)) or body in _UNTOUCHED


def _body(text: str) -> str:
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return "\n".join(lines[1:] if lines and lines[0].startswith("# ") else lines)


TEMPLATES = (
    """\
# Übergabe

Die Übergabe steht am Board im Teambüro, nicht hier. `einstieg` zeigt die letzte, `melden` mit
`uebergabe` schreibt eine neue.
""",  # kein Text: So legte das Büro sie einmal an, wie alle hier.
    """\
# Übergabe

## Stand

Noch nichts.

## Nächster Schritt

`docs/team/ABLAUF.md` lesen.

## Rückblick

<!-- Höchstens drei Sätze: Was lief gut, was hat aufgehalten, was soll sich ändern? -->
""",  # kein Text: ebenso.
    """\
# Handover

The handover is on the board in Teambüro, not here. `einstieg` shows the last one, `melden` with
`uebergabe` writes a new one.
""",  # kein Text: ebenso.
    """\
# Handover

## Status

Nothing yet.

## Next step

Read `docs/team/ABLAUF.md`.

## Review

<!-- At most three sentences: What went well, what held us up, what should change? -->
""",
)
_UNTOUCHED = frozenset(map(_body, TEMPLATES))
