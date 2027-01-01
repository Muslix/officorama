"""Plätze für schwere Programme: Drei wollen Blender, zwei Plätze gibt es."""

import re

from playwright.sync_api import Page, expect

from tests.acceptance.conftest import App


def test_the_third_waits_in_sight_and_starts_as_soon_as_a_slot_is_free(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(40))
    machine = page.locator("#loads .machine")
    expect(machine).to_contain_text("1 wartet auf Blender")
    page.locator("#loads").get_by_role("button", name=re.compile("Kevin")).click()
    card = page.locator("#card")
    expect(card.locator(".now")).to_contain_text("wartet auf Blender, Platz 1")
    page.keyboard.press("l")
    load = page.locator("#load")
    expect(load.locator(".slots")).to_contain_text("Blender: 2 von 2 Plätzen belegt")
    expect(load.locator(".slots")).to_contain_text("Kevin wartet auf Blender, Platz 1")
    rows = load.locator("tbody tr")
    expect(rows.filter(has_text="Blender")).to_have_count(2)
    # Sonst verbindet sich die offene Seite neu, solange die App steht, und der Browser beklagt es.
    page.goto("about:blank")
    app.stop()
    page.goto(app.demo_at(46))
    expect(machine).to_be_visible()
    expect(machine).not_to_contain_text("Blender")
    page.locator("#loads").get_by_role("button", name=re.compile("Kevin")).click()
    expect(card.get_by_role("rowheader", name="Blender")).to_be_visible()
    expect(card.locator(".now")).not_to_contain_text("wartet auf")
    assert errors == []


def test_the_room_for_programs_is_set_in_the_settings(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(40))
    expect(page.locator("#loads .machine")).to_contain_text("1 wartet auf Blender")
    page.keyboard.press("e")
    page.locator("#settings .areas").get_by_role("button", name="Allgemein").click()
    field = page.get_by_role("textbox", name="Plätze für schwere Programme")
    expect(field).to_have_value("Godot: 2\nBlender: 2")
    field.fill("Godot: 2\nblender.exe = 3")
    field.blur()
    expect(field).to_have_value("Godot: 2\nBlender: 3")
    expect(page.locator("#loads .machine")).not_to_contain_text("Blender")
    field.fill("Blender viele")
    field.blur()
    expect(page.get_by_text("ist keine Grenze")).to_be_visible()
    assert errors == [] or all("422" in each for each in errors)
