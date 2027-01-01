"""Wiederkehrende Karten (Spec 3.9): der Nutzer legt eine an, ändert sie, hält sie an und
entfernt sie wieder."""

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_panels import PROTRUDING
from tests.acceptance.test_settings import opened as open_settings
from tests.acceptance.test_settings import row as settings_row

CHECK = "Abhängigkeiten prüfen"


def opened(page: Page) -> Locator:
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    page.locator("#tasks").get_by_role("button", name="Wiederkehrende Karten").click()
    view = page.locator("#recurring")
    expect(view.get_by_role("heading", name="Wiederkehrende Karten")).to_be_in_viewport()
    expect(view.locator(".repeating > li")).to_have_count(3)
    return view


def test_from_the_first_to_the_last_step(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    view = opened(page)
    rows = view.locator(".repeating > li")
    expect(rows.first).to_contain_text(CHECK)
    expect(rows.first).to_contain_text("Jeden Montag um 08:00. Für Tester")
    expect(rows.first).to_contain_text("Die nächste kommt am Montag")
    expect(rows.nth(1)).to_contain_text("Karte 15 davon ist noch nicht fertig")
    expect(rows.last).to_contain_text("Angehalten")

    view.get_by_role("button", name="Neue wiederkehrende Karte").click()
    form = view.locator(".roll > form")
    form.get_by_role("textbox", name="Titel").fill("Sicherung ansehen")
    whom = form.get_by_role("combobox", name="Für wen")
    expect(whom.get_by_role("option", name="Tester")).to_be_attached()
    expect(whom.get_by_role("option", name="Prüfer")).to_have_count(0)
    form.get_by_role("combobox", name="Wie oft").select_option("Jeden Monat")
    form.get_by_role("combobox", name="Tag").select_option("Am 15.")
    form.get_by_label("Uhrzeit").fill("09:30")
    form.get_by_role("button", name="Anlegen").click()
    expect(view.locator(".said")).to_contain_text("Angelegt")
    expect(rows).to_have_count(4)
    expect(rows.last).to_contain_text("Jeden Monat am 15. um 09:30. Die Leitung verteilt sie")

    view.get_by_role("button", name="„Sicherung ansehen“ ändern").click()
    changing = rows.last.locator("form")
    expect(changing.get_by_role("textbox", name="Titel")).to_have_value("Sicherung ansehen")
    changing.get_by_role("combobox", name="Wie oft").select_option("Jeden Tag")
    expect(changing.get_by_role("combobox", name="Tag", exact=True)).to_be_hidden()
    changing.get_by_role("button", name="Übernehmen").click()
    expect(rows.last).to_contain_text("Jeden Tag um 09:30")
    expect(changing).to_be_hidden()

    view.get_by_role("button", name="„Sicherung ansehen“ anhalten").click()
    expect(rows.last).to_contain_text("Angehalten")
    view.get_by_role("button", name="Weiter mit „Sicherung ansehen“").click()
    expect(rows.last).to_contain_text("Die nächste kommt")
    view.get_by_role("button", name="„Sicherung ansehen“ entfernen").click()
    expect(rows).to_have_count(3)
    page.reload()
    opened(page)
    assert errors == []


def test_what_is_there_already_is_refused_and_the_words_stay(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    view = opened(page)
    view.get_by_role("button", name="Neue wiederkehrende Karte").click()
    form = view.locator(".roll > form")
    title = form.get_by_role("textbox", name="Titel")
    title.fill(CHECK)
    form.get_by_role("combobox", name="Für wen").select_option("Tester")
    form.get_by_role("button", name="Anlegen").click()
    expect(view.locator(".said.trouble")).to_be_visible()
    expect(title).to_have_value(CHECK)


def test_an_old_window_never_overwrites_a_new_one(page: Page, app: App) -> None:
    """Dort ist noch das Formular der alten offen, und es erfährt nichts von der neuen."""
    page.goto(app.demo_at(62))
    view = opened(page)
    view.get_by_role("button", name="„Alte Branches durchsehen“ ändern").click()
    form = view.locator(".repeating form:visible")
    form.get_by_role("textbox", name="Titel").fill("Aus dem alten Fenster")
    page.route(
        "**/wiederkehrend",
        lambda route: route.abort() if route.request.method == "GET" else route.continue_(),
    )

    other = page.context.new_page()
    other.goto(page.url)
    there = opened(other)
    rows = there.locator(".repeating > li")
    there.get_by_role("button", name="„Alte Branches durchsehen“ entfernen").click()
    expect(rows).to_have_count(2)
    there.get_by_role("button", name="Neue wiederkehrende Karte").click()
    new = there.locator(".roll > form")
    new.get_by_role("textbox", name="Titel").fill("Neu angelegt")
    new.get_by_role("button", name="Anlegen").click()
    expect(rows).to_have_count(3)

    form.get_by_role("button", name="Übernehmen").click()
    expect(view.locator(".said.trouble")).to_be_visible()
    other.reload()
    expect(opened(other).locator(".repeating > li").last).to_contain_text("Neu angelegt")


def test_the_settings_lead_there_too(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    open_settings(page, "Mondhafen")
    settings_row(page.locator("#settings"), "Wiederkehrende Karten").get_by_role("button").click()
    expect(page.locator("#recurring")).to_contain_text(CHECK)


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_everything_fits_and_everybody_can_use_it(
    page: Page, app: App, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(62))
    view = opened(page)
    view.get_by_role("button", name="Neue wiederkehrende Karte").click()
    form = view.locator(".roll > form")
    form.get_by_role("textbox", name="Titel").fill("Hafenkranführer" * 9)
    form.get_by_role("button", name="Anlegen").click()
    expect(view.locator(".repeating > li")).to_have_count(4)
    view.get_by_role("button", name=f"„{CHECK}“ ändern").click()
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)
