"""„Zahlen“: was fertige Karten brauchten und ob eine Änderung am Ablauf half (Spec 7.1)."""

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_panels import PROTRUDING

OWN = "Vor jeder Probe lädt der Tester denselben Spielstand"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#numbers")


def opened(page: Page, app: App, *more: str) -> None:
    page.goto(app.start("--vorfuehrung", "--zeit", "62", *more))
    page.locator("#open-numbers").click()


def test_a_case_that_does_not_count_changes_the_verdict_and_stays_visible(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    opened(page, app)
    expect(view).to_be_focused()
    expect(view.get_by_role("region", name="Jede Karte").get_by_role("rowheader")).to_have_count(3)

    view.get_by_role("button", name=OWN).click()
    halves = view.locator(".halves")
    expect(halves).to_contain_text("geholfen")
    expect(halves).to_contain_text("5 Fälle")
    expect(halves).to_contain_text("mit allen: 3 (6 Fälle)")
    expect(view.locator(".reform-part")).to_contain_text("Godot ist dreimal abgestürzt")
    view.get_by_role("button", name="Zählt wieder: Probe bei Sturm").click()
    expect(halves).not_to_contain_text("mit allen")
    expect(view.locator(".reform-part li.out")).to_have_count(0)

    view.get_by_role("button", name="Zählt nicht: Probe bei Sturm").click()
    reason = view.get_by_role("textbox", name="Warum zählt er nicht?")
    expect(reason).to_be_focused()
    reason.fill("Der Rechner war ausgelastet.")
    page.keyboard.press("Enter")
    expect(view.locator(".reform-part li.out")).to_contain_text("Der Rechner war ausgelastet.")
    expect(halves).to_contain_text("mit allen: 3 (6 Fälle)")
    assert errors == []


def test_a_new_change_needs_a_value_before_it(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    opened(page, app)
    view.get_by_role("button", name="Neue Änderung").click()
    what = view.get_by_role("textbox", name="Was ändert sich?")
    expect(what).to_be_focused()
    what.fill("Übergaben passen auf eine Seite")
    view.get_by_role("combobox", name="Woran misst man es?").select_option(
        label="etwas anderes, das jemand zählt"
    )
    view.get_by_role("textbox", name="Was wird gezählt?").fill("Rückfragen")
    view.get_by_role("textbox", name="Je was?").fill("Übergabe")
    expect(view.get_by_role("spinbutton", name="Urteil ab … Fällen")).to_have_value("5")
    before = view.get_by_role("textbox", name="Die Fälle davor")
    before.fill("Montag")
    create = view.get_by_role("button", name="Änderung anlegen")
    create.click()
    expect(view.get_by_role("status")).to_contain_text("In dieser Zeile fehlt der Wert: „Montag“")
    before.fill("Montag: 4\nDienstag: 3")
    create.click()
    expect(view.get_by_role("status")).to_have_text("Die Änderung steht da.")
    expect(view.locator(".halves")).to_contain_text("3,5")

    case = view.get_by_role("textbox", name="Neuer Fall")
    case.fill("Mittwoch")
    view.get_by_role("textbox", name="Wert").fill("1,5")
    page.keyboard.press("Enter")
    expect(view.get_by_role("status")).to_have_text("Der Fall zählt jetzt mit.")
    expect(view.get_by_role("list", name="Nachher")).to_contain_text("Mittwoch")
    expect(view.locator(".halves")).to_contain_text("nicht messbar")
    expect(view.locator(".reform-part")).to_contain_text("erst 1 von 5 Fällen")
    view.get_by_role("textbox", name="Was sich sonst geändert hat").fill("Neue Rolle dabei.")
    page.keyboard.press("Enter")
    expect(view.locator(".notes")).to_contain_text("Neue Rolle dabei.")
    assert errors == []


def test_what_the_files_know_is_taken_over_with_one_click(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    opened(page, app)
    take = view.get_by_role("button", name="1 Eintrag von früher übernehmen")
    take.click()
    expect(take).to_be_hidden()
    view.get_by_role("button", name="Blender nacheinander statt zu zweit").click()
    expect(view.locator(".file")).to_contain_text("40 Minuten am Tag")
    expect(view.locator(".halves")).to_be_hidden()
    assert errors == []


def test_with_an_empty_board_it_says_why_there_is_nothing(
    page: Page, app: App, view: Locator
) -> None:
    page.goto(app.with_task_file(62))
    expect(page.locator("#moving")).to_be_visible()
    page.keyboard.press("Escape")
    page.locator("#open-numbers").click()
    expect(view).to_contain_text("Zahlen gibt es, sobald Karten am Board hängen.")


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_it_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    opened(page, app, "--sprache", language)

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    expect(view.locator("tbody tr")).to_have_count(3)
    check()
    for number in (0, 1):
        view.locator(".reforms .row").nth(number).click()
        expect(view.locator(".halves")).to_be_visible()
        check()
    view.locator(".left .choice").first.click()
    expect(view.locator(".proposal")).to_be_visible()
    check()
    view.locator(".reforms .row").nth(1).click()
    page.keyboard.press("1")  # Eine Karte daneben nimmt der Ansicht Platz weg.
    expect(page.locator("#card")).to_be_visible()
    check()
