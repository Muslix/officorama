"""„Schlanke Sitzungen“: Schalter, Auswahl für alle und je Rolle, Vorschlag, Grundlast (Spec 8)."""

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_panels import PROTRUDING


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#slim")


def member(view: Locator, name: str) -> Locator:
    return view.get_by_role("list", name="Für wen").get_by_role("button", name=name)


def test_the_user_decides_what_stays_on(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.start("--vorfuehrung", "--zeit", "62"))
    page.get_by_role("button", name="Schlanke Sitzungen").click()
    expect(view).to_be_focused()
    # Vorgeschlagen ist, was gebraucht wurde. Eingeschaltet ist noch nichts.
    switch = view.get_by_role("switch", name="Schlanke Sitzungen")
    expect(switch).not_to_be_checked()
    expect(view).to_contain_text("Gespeichert ist noch nichts.")
    kit, calendar, blender = (
        view.get_by_role("checkbox", name=name) for name in ("baukasten", "kalender", "blender")
    )
    expect(kit).to_be_checked()
    expect(calendar).not_to_be_checked()
    expect(blender).not_to_be_checked()
    expect(member(view, "Grafik")).to_contain_text("behält 2 dazu")

    member(view, "Grafik").click()
    expect(view.get_by_role("heading", name="Das behält „Grafik“ zusätzlich")).to_be_visible()
    expect(blender).to_be_checked()
    expect(kit).to_be_disabled()  # Das behalten schon alle.
    calendar.check()
    switch.check()
    expect(view).to_contain_text("laden nur, was rechts an bleibt")
    save = view.get_by_role("button", name="Speichern")
    save.click()
    expect(view.get_by_role("status")).to_contain_text("Es gilt ab dem nächsten Start")
    expect(save).to_be_disabled()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()

    page.reload()
    page.locator("#open-slim").click()
    expect(switch).to_be_checked()
    expect(member(view, "Grafik")).to_contain_text("behält 3 dazu")
    # Der Vorschlag lässt sich auch später noch holen.
    view.get_by_role("button", name="Vorschlag übernehmen").click()
    expect(member(view, "Grafik")).to_contain_text("behält 2 dazu")
    expect(save).to_be_enabled()
    assert errors == []


def test_an_office_without_numbers_keeps_everything_on(page: Page, app: App, view: Locator) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Vereinsseite").first.click()
    page.locator("#open-slim").click()
    expect(view).to_contain_text("Noch ist nicht gezählt, was hier benutzt wird.")
    expect(view.locator(".shelves input:not(:checked)")).to_have_count(0)
    expect(view.locator(".shelves input")).to_have_count(18)
    expect(view.get_by_role("button", name="Vorschlag übernehmen")).to_be_hidden()


def test_the_usage_shows_what_new_sessions_start_with(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    page.locator("#spending-button").click()
    rows = page.get_by_role("table", name="Womit neue Sitzungen beginnen").locator("tbody tr")
    expect(rows).to_have_count(5)
    expect(rows.first).to_contain_text("Grafik")
    expect(rows.first).to_contain_text("49")


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_it_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.start("--vorfuehrung", "--zeit", "62", "--sprache", language))
    page.locator("#open-slim").click()

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    expect(view.locator(".shelves input")).not_to_have_count(0)
    check()
    view.locator(".member").nth(3).click()
    view.locator(".lean input").check()
    check()
    view.focus()
    page.keyboard.press("1")  # Eine Karte daneben nimmt der Ansicht Platz weg.
    expect(page.locator("#card")).to_be_visible()
    check()
