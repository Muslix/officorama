"""Was auf fremden PCs anders ist und auf der Seite zu sehen sein muss (docs/fremde-pcs.md)."""

import re
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_panels import PROTRUDING

HINT = "Mit Strg und Minus wird alles kleiner"


@pytest.mark.parametrize(
    ("width", "height"),
    [(1280, 600), (1366, 648), (1536, 744)],
    ids=["1920 mit 150 %", "1366 mit 100 %", "1920 mit 125 %"],
)
def test_usual_screens_show_everything(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    expect(page.get_by_text(HINT)).to_be_hidden()
    for press in ("Büro schließen", "Feierabend", "Hold für alle"):
        expect(page.get_by_role("button", name=press, exact=True)).to_be_in_viewport(ratio=1)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    assert errors == []


@pytest.mark.parametrize(
    ("width", "height", "zoom"),
    [(960, 420, 0.75), (1093, 502, 0.8)],
    ids=["1920 mit 200 %", "1366 mit 125 %"],
)
def test_a_small_window_says_how_everything_fits(
    page: Page, app: App, width: int, height: int, zoom: float
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    expect(page.get_by_text(HINT)).to_be_visible()
    # Strg und Minus macht für die Seite das Fenster größer.
    page.set_viewport_size({"width": round(width / zoom), "height": round(height / zoom)})
    expect(page.get_by_text(HINT)).to_be_hidden()


def test_without_a_known_limit_the_office_says_why_and_reports_no_outage(
    page: Page, app: App, errors: list[str], tmp_path: Path
) -> None:
    app.at_home(tmp_path)
    # Hier war schon ein Büro offen: Beim allerersten Start fehlt die Leiste mit dem Verbrauch.
    settings = tmp_path / "Officorama" / "einstellungen.json"
    settings.write_text('{"sprache": "de", "bueros": []}', encoding="utf-8")
    page.goto(app.start())
    expect(page.get_by_role("button", name="Personen: lassen sich nur unter")).to_be_visible()
    expect(page.locator("#outages")).not_to_have_attribute("title", re.compile("Limit"))
    page.keyboard.press("v")
    expect(page.get_by_text("Mit einem API-Schlüssel gibt es keins.")).to_be_visible()
    assert errors == []
