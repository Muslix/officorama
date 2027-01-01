"""Das eigene Fenster: ein Browser ohne Adresszeile und Reiter."""

from dataclasses import dataclass

TITLE = "Officorama"
"""So heißt die Seite, also auch ihr Fenster."""
_NAMES = (TITLE, "Teambüro")  # kein Text: So hieß es früher.
"""Nach einem Update kann noch ein Fenster offen sein, das sich nicht neu geladen hat (ADR 0085)."""


@dataclass(frozen=True, slots=True)
class Browser:
    program: str
    mark: str
    """So beginnt seine Kennung, wenn er in Windows der Standard-Browser ist."""


KNOWN = (
    Browser("msedge.exe", "MSEdge"),
    Browser("brave.exe", "Brave"),
    Browser("chrome.exe", "Chrome"),
)


def in_order(default: str) -> list[Browser]:
    """Edge hat fast jeder PC. Ein anderer geht vor, wenn ihn der Nutzer zum Standard machte."""
    return sorted(KNOWN, key=lambda browser: not default.startswith(browser.mark))


def is_ours(title: str) -> bool:
    """Vor dem Namen darf etwas stehen („● 2 warten auf dich · Officorama“).

    In einem gewöhnlichen Browserfenster steht dahinter noch der Name des Browsers.
    """
    return any(title == name or title.endswith(f" {name}") for name in _NAMES)
