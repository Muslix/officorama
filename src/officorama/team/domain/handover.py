"""Der nächste Schritt aus einer Übergabe, wie Menschen und Sitzungen ihn hinschreiben."""

import re
from itertools import dropwhile, takewhile

from officorama.team.domain.markdown import Title, chapters, content, plain, prose, sections

_NEXT = Title(
    "Nächster Schritt",  # kein Text: So steht es in den Übergaben, je Sprache.
    "Nächster Schritt",  # kein Text: ebenso.
    ("Nächste Schritte", "Der nächste Schritt", "Next step", "The next step"),  # kein Text: ebenso.
)
_INLINE = re.compile(
    r"(?:^|(?<=[.!?;\n]))\s*(?:und\s+)?(?:(?:der|die|mein|the|my)\s+)?"
    r"(?:nächste[rn]?\s+schritte?|next\s+steps?)\s*(?:(?:ist|sind|wäre|is|are)\b\s*:?|[:–-])\s*"
    r"(\S.*?)(?=\n\s*\n|\Z)",
    re.I | re.S,
)


def next_step(text: str) -> str:
    """Leer, wenn keiner dasteht."""
    parts = sections(content(text))
    lines = chapters(parts, (_NEXT,))[_NEXT]
    if not any(_NEXT.heads(part.title) for part in parts):
        # „**Nächster Schritt:** …“ gilt für seinen Absatz, eine Überschrift bis zur nächsten.
        lines = list(takewhile(str.strip, dropwhile(lambda line: not line.strip(), lines)))
    if found := prose(lines):
        return found
    inline = _INLINE.search("\n".join(content(text)))
    return plain(inline[1]) if inline else ""
