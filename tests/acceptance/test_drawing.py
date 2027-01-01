from pathlib import Path

import pytest
from playwright.sync_api import Page

from tests.acceptance.conftest import App

COMPARE = Path(__file__).with_name("compare_drawing.js").read_text(encoding="utf-8")

# Bewegungen unter einem Viertel Bildpunkt lösen kein neues Bild aus: Einzelne Punkte an Kanten
# bleiben übrig. Ein Stuhl an der falschen Stelle sind Tausende.
EDGES = 120


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_patched_picture_equals_a_fresh_one(page: Page, app: App, theme: str) -> None:
    page.goto(app.demo_at(62))
    different: list[int] = page.evaluate(COMPARE, theme)
    assert len(different) == 52
    assert max(different) <= EDGES, different
