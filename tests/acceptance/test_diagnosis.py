"""„Diagnose“: was gerade nicht stimmt, die letzten Fehler, der Bericht. Echte App, Vorführung."""

import re

import pytest
from playwright.sync_api import Locator, Page, expect

from officorama.sitzungen.domain.fit import TESTED
from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_panels import PROTRUDING

UNFIT = ("--vorfuehrung", "--zeit", "62", "--neuere-version", "--nach-absturz")


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#diagnosis")


def opened(page: Page, view: Locator) -> None:
    page.get_by_role("button", name="Diagnose", exact=True).click()
    expect(view).to_be_focused()
    expect(view.locator("pre")).to_contain_text("# Officorama, Diagnose")
    expect(view.get_by_role("row")).to_have_count(13)  # die Überschrift und zwölf Quellen


def test_with_the_tested_version_there_is_nothing_to_see(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("#outages")).to_be_hidden()
    opened(page, view)
    expect(view).to_contain_text(f"Mit {TESTED} ist alles geprüft.")
    expect(view.get_by_role("heading", name="Letzter Absturz")).to_be_hidden()
    expect(view.locator("tbody .trouble")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    assert errors == []


def test_a_newer_version_shows_unknown_instead_of_wrong_values(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.start(*UNFIT))
    expect(page.locator("#outages")).to_contain_text("Claude Code")
    page.locator("#outages").click()
    expect(page.locator("#outage-list")).to_contain_text(
        "Zustände und Tokens unbekannt, Version 2.2.0 ist neuer als geprüft"
    )
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name="Leitung Zustand unbekannt")).to_be_visible()
    opened(page, view)
    expect(view.locator(".claude")).to_contain_text(f"Version 2.2.0 läuft, geprüft ist {TESTED}.")
    expect(view.locator(".findings li")).to_have_count(2)
    expect(view.locator("tbody tr").first).to_contain_text("Claude Code")
    assert errors == []


def test_what_was_unknown_is_neither_work_nor_a_sum(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.start(*UNFIT))
    ready(page)
    page.keyboard.press("t")
    day = page.locator("#day")
    lead = day.locator(".line", has_text="Leitung")
    expect(lead.locator("small")).to_have_text(re.compile("gearbeitet, .+ unbekannt$"))
    expect(day.get_by_role("img", name=re.compile("^Leitung: .*Zustand unbekannt"))).to_be_visible()
    expect(day.locator(".legend")).to_contain_text("Zustand unbekannt")
    page.keyboard.press("Escape")
    page.keyboard.press("v")
    spending = page.locator("#spending")
    expect(spending).to_contain_text("Hier fehlen Tokens")
    office = spending.get_by_role("row", name="Mondhafen")
    expect(office.get_by_role("cell")).to_have_text(["–", "–", "–"])
    assert errors == []


def test_the_report_is_copied_as_it_was_shown(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(app.start(*UNFIT))
    opened(page, view)
    shown = view.locator("pre").text_content()
    view.get_by_role("button", name="Bericht kopieren").click()
    expect(view.get_by_text("Kopiert. Du kannst ihn jetzt einfügen.")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == shown
    assert shown
    assert "MemoryError" in shown
    people = page.evaluate(
        """async () => (await (await fetch("/api/stand")).json()).bueros.flatMap(({personen}) =>
            personen.flatMap(({name, satz, nachrichten}) =>
                [name, satz, ...nachrichten.map(({text}) => text)]))"""
    )
    # Einzelne Wörter wie „Spiel“ könnten auch in einem Pfad stehen.
    assert [text for text in people if len(text.split()) > 2 and text in shown] == []
    assert errors == []


def test_a_crash_waits_in_for_you_and_leads_to_the_report(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.start(*UNFIT))
    page.locator("#for-you").click()
    notice = page.locator("#for-you-list").get_by_role("listitem").filter(has_text="abgestürzt")
    notice.get_by_role("button", name=re.compile("abgestürzt")).click()
    expect(view).to_be_visible()
    fallen = view.locator(".crash")
    expect(fallen).to_contain_text("Das Büro ist beim vorigen Mal abgestürzt: heute, 07:48.")
    fallen.get_by_text("Einzelheiten").click()
    expect(fallen.locator("code")).to_contain_text("MemoryError")
    assert errors == []


def test_a_fault_in_the_page_reaches_the_program(page: Page, app: App, view: Locator) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("#connection")).to_have_text("Verbunden")
    with page.expect_response("**/api/diagnose/fehler") as answered:
        page.evaluate("""() => { setTimeout(() => { throw new RangeError("geheimes Tor"); }); }""")
    assert answered.value.status == 204
    opened(page, view)
    newest = view.locator(".errors li").first
    expect(newest).to_contain_text("Fehler in der Seite")
    newest.get_by_text("Einzelheiten").click()
    expect(newest.locator("code")).to_contain_text("RangeError")
    expect(view.locator("pre")).to_contain_text("RangeError")
    expect(view).not_to_contain_text("geheimes Tor")


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_it_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.start(*UNFIT, "--sprache", language))

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    expect(page.locator("#outages")).to_be_visible()
    check()
    page.locator("#open-diagnosis").click()
    expect(view.locator("pre")).not_to_be_empty()
    expect(view.locator("tbody tr")).to_have_count(12)
    check()
    view.locator(".crash summary").click()
    view.locator(".errors summary").first.click()
    check()
    page.keyboard.press("1")  # Eine Karte daneben nimmt ihr Platz weg.
    expect(page.locator("#card")).to_be_visible()
    check()
