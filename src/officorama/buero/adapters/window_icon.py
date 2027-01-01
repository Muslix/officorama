"""Das Symbol des Fensters mit der Zahl der Wartenden, für Taskleiste und Reiter."""

from pathlib import Path

ICON = Path(__file__).parent / "static" / "icon.svg"
MOST = 9
"""Mehr als eine Ziffer ist in der Taskleiste nicht zu lesen."""


def window_icon(waiting: int) -> str:
    """Bernstein wie jede Marke „wartet auf dich“ (DESIGN.md)."""
    text, size = (str(waiting), 18) if waiting <= MOST else (f"{MOST}+", 14)
    badge = (
        '<circle cx="21" cy="21" r="11" fill="#A55D00" stroke="#fff" stroke-width="1.5"/>'
        f'<text x="21" y="{21 + size * 0.36:g}" text-anchor="middle" fill="#fff"'
        f' font-family="Segoe UI, system-ui, sans-serif" font-weight="700" font-size="{size}">'
        f"{text}</text></svg>"
    )
    return ICON.read_text(encoding="utf-8").strip().removesuffix("</svg>") + badge
