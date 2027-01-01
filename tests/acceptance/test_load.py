"""Die Ansicht „Last“: Wer hat den Rechner ausgelastet, jetzt und in der letzten Stunde?"""

import re
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend

NOW = 62
"""15:02 Uhr. Von 14:28 bis 14:44 rechnete Blender für die Sitzung „Grafik“."""


@pytest.fixture
def load(page: Page) -> Locator:
    return page.locator("#load")


@pytest.fixture
def opened(page: Page, app: App, load: Locator) -> Locator:
    page.goto(app.demo_at(NOW))
    expect(page.locator("#loads li").first).to_contain_text("GB")
    page.keyboard.press("l")
    expect(load.locator("tbody tr").first).to_be_visible()
    wait_for_the_hour(load)
    return load


def wait_for_the_hour(load: Locator) -> None:
    """Die Stunde kommt kurz nach der Ansicht. Bis dahin kennt der Regler nur einen Augenblick."""
    slider = load.get_by_role("slider", name="Zeitpunkt")
    expect(slider).to_have_attribute("max", re.compile(r"^[1-9]"))


def chart(load: Locator, metric: str) -> Locator:
    return load.locator(f"[data-metric={metric}]")


def point(page: Page, chart: Locator, minutes_ago: float, height: float) -> None:
    """Stellt den Zeiger in einen Verlauf. `height`: 0 ganz unten, 1 ganz oben."""
    box = chart.locator(".field").bounding_box()
    assert box
    across = box["width"] * (1 - minutes_ago / 60)
    page.mouse.move(box["x"] + across, box["y"] + box["height"] * (1 - height))


def row(load: Locator, name: str) -> Locator:
    return load.locator("tr.session").filter(has_text=name)


def test_pointing_at_a_peak_names_the_session_and_the_program(
    page: Page, opened: Locator, errors: list[str]
) -> None:
    time = opened.locator(".time")
    expect(time).to_have_text("Jetzt")
    first = opened.locator("tbody tr").first
    expect(first).to_contain_text("Kräne steuern")
    gpu = chart(opened, "gpu")
    for minutes_ago in (32, 26, 20):  # Anfang, Mitte und Ende der Spitze
        point(page, gpu, minutes_ago, 0.2)
        expect(time).to_contain_text(re.compile(rf"14:\d\d Uhrvor {minutes_ago}\smin"))
        expect(gpu.locator(".at-pointer")).to_have_text(re.compile(r"Grafik\d\d\s%"))
        expect(gpu.locator(".facts")).to_contain_text(re.compile(r"Grafik\d\d\s%Blender \d\d\s%"))
        # Die Tabelle zeigt denselben Augenblick: Grafik steht oben und ist hervorgehoben.
        expect(first).to_have_class(re.compile(r"\blit\b"))
        expect(first).to_contain_text("Grafik")
        expect(opened.locator("tbody tr").nth(1)).to_contain_text(re.compile(r"Blender\d\d\s%"))
    # Auch in den drei anderen Verläufen steht der Strich dort und der Name darüber.
    for metric in ("cpu", "vram_mb"):
        expect(chart(opened, metric).locator(".cross")).to_be_visible()
        expect(chart(opened, metric).locator(".facts")).to_contain_text("Grafik")
    # Über der höchsten Fläche ist niemand gemeint, der Augenblick gilt trotzdem.
    point(page, gpu, 45, 0.9)
    expect(gpu.locator(".at-pointer")).to_be_hidden()
    expect(time).to_contain_text("14:17 Uhr")
    page.mouse.move(5, 5)
    expect(time).to_have_text("Jetzt")
    expect(first).to_contain_text("Kräne steuern")
    assert errors == []


def test_the_colours_are_those_of_the_desks(page: Page, opened: Locator) -> None:
    swatch = row(opened, "Grafik").locator(".swatch")
    colour = swatch.evaluate("node => getComputedStyle(node).backgroundColor")
    area = chart(opened, "gpu").locator("[data-key=mondhafen-grafik]")
    assert area.evaluate("node => getComputedStyle(node).fill") == colour
    key = page.locator("#loads li").filter(has_text="Grafik").locator("button")
    assert colour in key.evaluate(
        "node => [node, ...node.querySelectorAll('*')].map(each => getComputedStyle(each))"
        ".flatMap(style => [style.backgroundColor, style.borderBottomColor, style.boxShadow])"
        ".join(' ')"
    )


def test_whoever_has_no_desk_here_is_striped(opened: Locator) -> None:
    """Ihre Farbe kann einem Tisch gleichen, „Rezepte sortieren“ etwa dem der Leitung."""
    striped = re.compile(r"\bstriped\b")
    for name in ("Rezepte sortieren", "Termine eintragen (Vereinsseite)"):
        expect(row(opened, name).locator(".swatch")).to_have_class(striped)
    for name in ("Leitung", "Grafik", "Übriges"):
        expect(row(opened, name).locator(".swatch")).not_to_have_class(striped)
    expect(
        opened.get_by_text("Gestreift ist, wer in diesem Büro keinen Tisch hat.")
    ).to_be_visible()
    assert chart(opened, "ram_mb").locator(".stripes").get_attribute("d")


def test_a_click_keeps_the_moment_until_it_is_let_go(page: Page, opened: Locator) -> None:
    time = opened.locator(".time")
    point(page, chart(opened, "cpu"), 26, 0.2)
    page.mouse.down()
    page.mouse.up()
    page.mouse.move(5, 5)
    expect(time).to_contain_text("14:36 Uhr")
    expect(row(opened, "Grafik")).to_contain_text(re.compile(r"\d\d\s%"))
    opened.get_by_role("button", name="Zurück zu jetzt").click()
    expect(time).to_have_text("Jetzt")
    expect(opened.get_by_role("button", name="Zurück zu jetzt")).to_be_hidden()


def test_the_table_sorts_by_every_column(opened: Locator) -> None:
    first = opened.locator("tbody tr").first
    ram = opened.get_by_role("columnheader", name="RAM", exact=True)
    ram.get_by_role("button").click()
    expect(ram).to_have_attribute("aria-sort", "descending")
    expect(first).to_contain_text("Übriges")
    expect(opened.locator("[aria-sort]")).to_have_count(1)
    ram.get_by_role("button").click()
    expect(ram).to_have_attribute("aria-sort", "ascending")
    expect(first).not_to_contain_text("Übriges")
    opened.get_by_role("button", name="Sitzung und Programme").click()
    expect(first).to_contain_text("Fabriken am Kai")


def test_the_keyboard_does_it_all(page: Page, app: App, load: Locator, errors: list[str]) -> None:
    page.goto(app.demo_at(NOW))
    machine = page.locator("#loads").get_by_role("button", name="Rechner")
    expect(machine).to_have_attribute("aria-expanded", "false")
    machine.focus()
    page.keyboard.press("Enter")
    expect(load).to_be_focused()
    expect(machine).to_have_attribute("aria-expanded", "true")
    expect(page.locator("#office")).to_be_hidden()
    page.keyboard.press("Tab")
    slider = load.get_by_role("slider", name="Zeitpunkt")
    expect(slider).to_be_focused()
    expect(slider).to_have_attribute("aria-valuetext", "Jetzt")
    wait_for_the_hour(load)
    page.keyboard.press("Home")
    expect(load.locator(".time")).to_contain_text(re.compile(r"vor 60\smin"))
    page.keyboard.press("ArrowRight")
    expect(slider).to_have_attribute("aria-valuetext", re.compile(r"14:02 Uhr, vor \d\d\smin"))
    page.keyboard.press("End")
    expect(slider).to_have_attribute("aria-valuetext", "Jetzt")
    # Die Karte legt sich daneben, und Esc schließt erst sie und dann die Last.
    page.keyboard.press("3")
    card = page.locator("#card")
    expect(card.get_by_role("heading", level=2)).to_have_text("Grafik")
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(load.get_by_role("button", name="Grafik")).to_be_focused()
    page.keyboard.press("Escape")
    expect(load).to_be_hidden()
    expect(machine).to_be_focused()
    expect(page.locator("#office")).to_be_visible()
    assert errors == []


def test_without_the_past_there_is_still_the_present(page: Page, app: App, load: Locator) -> None:
    page.route("**/api/last", lambda route: route.fulfill(status=503))
    page.goto(app.demo_at(NOW))
    expect(page.locator("#loads li").first).to_contain_text("GB")
    page.keyboard.press("l")
    expect(row(load, "Kräne steuern")).to_contain_text("17")
    load.get_by_role("button", name="Last schließen").click()
    expect(load).to_be_hidden()


def test_without_any_measurement_it_says_why(page: Page, app: App, load: Locator) -> None:
    def nothing_measured(state: dict[str, Any]) -> None:
        state |= {"rechner": None, "andere_last": []}
        for person in (person for office in state["bueros"] for person in office["personen"]):
            person["last"] = None
        [source] = [source for source in state["quellen"] if source["name"] == "Last"]
        source |= {"ok": False, "hinweis": "nur unter Windows", "zuletzt": None}

    app.demo_at(NOW)
    page.route("**/api/last", lambda route: route.fulfill(json={"momente": []}))
    pretend(page, app, nothing_measured)
    expect(page.locator("#loads li").first).to_be_visible()
    page.keyboard.press("l")
    expect(load.locator(".nothing")).to_contain_text("Last: nur unter Windows")
    expect(load.locator("table")).to_be_hidden()
