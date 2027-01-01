"""Befehle, die eine Sitzung im Hintergrund laufen lässt (docs/adr/0090-abgeben-mit-nachweis.md)."""

import re
from dataclasses import dataclass
from datetime import datetime

from officorama.shared.language import Sentence

_OVER = re.compile(
    r"<task[-_]id>([^<]+)</task[-_]id>(?:(?!<task[-_]id>).)*?<status>(?!running|pending)",
    re.DOTALL,
)


@dataclass(frozen=True, slots=True)
class Command:
    since: datetime
    what: str | Sentence


def over_in(text: str) -> tuple[str, ...]:
    """Welche laut dieser Meldung von Claude Code zu Ende sind, egal wie. Ohne `status` erzählt sie
    nur etwas von einem, der weiterläuft."""
    return tuple(_OVER.findall(text))
