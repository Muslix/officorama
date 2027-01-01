"""Die Arbeitsregeln in Worten für eine Sitzung (docs/adr/0078-arbeitsregeln-am-board.md).

Im Einstieg haben sie eigenen Platz und stehen dort ganz. Reicht er nicht, sagt eine Zeile, wie
viele fehlen, und der Rest kommt über den Briefkasten oder mit `regeln`.
"""

from collections.abc import Sequence
from dataclasses import dataclass

from officorama.board.domain.guidelines import Listed, Pace
from officorama.board.domain.wording import text_length
from officorama.shared.language import Say, sentence

ROOM = 6_500
"""Zeichen, so wie Claude Code zählt. Mit dem Einstieg davor bleibt es unter 10.000: Darüber gibt
Claude Code nur den Anfang weiter."""


@dataclass(frozen=True, slots=True)
class Told:
    text: str
    """Leer, wenn für ihn keine gilt."""
    read: tuple[Listed, ...] = ()
    """Diese stehen wirklich darin."""


def told(rules: Sequence[Listed], say: Say, room: int | None = ROOM) -> Told:
    """`room` `None`: alle. Sonst endet es vor der ersten, die nicht mehr ganz hineinpasst: Eine
    halbe Regel ist eine andere, und eine spätere überholt keine frühere."""
    if not rules:
        return Told("")
    lines, read = [say(sentence("entry.rules"))], list[Listed]()
    for each in rules:
        line = f"- {each.text}"
        if room is not None and _length([*lines, line]) > room:
            break
        lines.append(line)
        read.append(each)
    if left := len(rules) - len(read):
        lines.append(say(sentence("entry.more_rules", count=left)))
    return Told("\n".join(lines), tuple(read))


def pace_in_words(pace: Pace) -> str:
    """Der Schlüssel zum Satz."""
    return "guide.pace_on" if pace.on else "guide.pace_off"


def about_pace(pace: Pace, say: Say) -> str:
    return say(sentence(pace_in_words(pace), count=pace.at_once))


def _length(lines: Sequence[str]) -> int:
    return sum(text_length(line) + 1 for line in lines)
