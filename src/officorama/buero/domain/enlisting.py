"""Für eine Karte jemanden starten (docs/spec.md, Abschnitt 8)."""

import re
import unicodedata

LONGEST_SLUG = 30
"""Unter Windows darf ein Pfad nicht beliebig lang werden, und darunter liegt das ganze Projekt."""
_SPELLED = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})  # kein Text: Umschrift.


class NotStartableError(Exception):
    """Für diese Karte lässt sich gerade niemand starten."""


def branch_for(number: int, title: str) -> str:
    """Etwa `karte-12-kran`: Daran erkennt das Büro, zu welcher Karte ein Branch gehört. Aus dem
    Titel bleiben nur `a-z`, `0-9` und `-`, denn daraus wird ein Ordner."""
    spelled = unicodedata.normalize("NFKC", title).lower().translate(_SPELLED)
    plain = unicodedata.normalize("NFKD", spelled).encode("ascii", "ignore").decode()
    slug = ""
    for word in re.findall(r"[a-z0-9]+", plain):
        longer = f"{slug}-{word}"
        if len(longer) > LONGEST_SLUG:
            break
        slug = longer
    return f"karte-{number}{slug}"
