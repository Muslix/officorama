"""Karten von gestern (Spec 8): Sie kommen auch mit eigenem Startauftrag mit, und was hängen blieb,
gibt der Nutzer am Board mit einem Klick weiter."""

from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_kanban import card, title
from tests.acceptance.test_language import choose
from tests.acceptance.test_page import post, wait_until
from tests.acceptance.test_panels import PROTRUDING
from tests.acceptance.test_squads import row

MORNING = 1
"""Es ist noch niemand da, die Karten hängen bei den Sitzungen von gestern."""
HEIR = "mondhafen-performance"
LONG_NAME = "mondhafen-industrie"
YESTERDAYS = {"Spiel": 12, "Grafik": 13, "Industrie": 14, "Performance": 15, "Tester": 16}


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#squads")


def harbour(page: Page, app: App) -> dict[str, Any]:
    return page.request.get(f"{app.url}/api/stand").json()["bueros"][0]


def test_with_own_tasks_everybody_has_their_card_from_yesterday(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(MORNING))
    page.get_by_role("button", name="Team starten").first.click()
    view.get_by_role("button", name="Neues Team").click()
    view.get_by_role("textbox", name="Name").fill("Frühschicht")
    for role in YESTERDAYS:
        view.get_by_role("checkbox", name=role).check()
        view.get_by_role("textbox", name=f"Erster Auftrag für {role}").fill("Räum erst auf")
    view.get_by_role("button", name="Speichern").click()
    for role, number in YESTERDAYS.items():
        expect(row(view, role)).to_contain_text(f"Karte {number} kommt mit")
        expect(row(view, role)).to_contain_text("Erster Auftrag: Räum erst auf")
    view.get_by_role("button", name="5 Sitzungen starten").click()
    expect(view.get_by_role("heading", name="„Frühschicht“ ist da")).to_be_visible()
    page.keyboard.press("Escape")

    # Jede Karte gehört genau der neuen Sitzung, also darf nur sie abgeben (test_orphans.py).
    # Der Stand liest das Board in seinem eigenen Takt, also etwas später.
    wait_until(page, lambda: harbour(page, app)["zustellen"]["verwaist"], [])
    office = harbour(page, app)
    here = {person["id"]: person["rolle"] for person in office["personen"]}
    cards = page.request.get(f"{app.url}/api/bueros/mondhafen/board").json()["karten"]
    held = {each["nummer"]: each["hat"] for each in cards if each["spalte"] == "in_arbeit"}
    assert {here[who["id"]]: number for number, who in held.items()} == YESTERDAYS
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    for role, number in YESTERDAYS.items():
        expect(card(page, number)).to_contain_text(role)
    assert errors == []


@pytest.mark.parametrize(
    ("language", "theme", "says", "give", "done"),
    [
        ("DE", "light", "Hängt noch bei", "An Ruckler finden geben", "gehört jetzt Ruckler finden"),
        ("EN", "dark", "Still with", "Give to Ruckler finden", "now belongs to Ruckler finden"),
    ],
)
def test_an_orphan_goes_to_whoever_has_the_role(
    page: Page,
    app: App,
    errors: list[str],
    language: str,
    theme: str,
    says: str,
    give: str,
    done: str,
) -> None:
    """Der Tester ging mit einer Karte in Arbeit. Jemand, der da ist, bekommt seine Rolle."""

    def tidy() -> None:
        page.evaluate("Promise.all(document.getAnimations().map(({ finished }) => finished))")
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()
        assert "\n".join(page.evaluate(PROTRUDING)) == ""

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(82))
    if language == "EN":
        choose(page, language)
    page.get_by_role("button", name="Aufgaben" if language == "DE" else "Tasks", exact=True).click()
    orphan = card(page, 16)
    expect(orphan).to_be_visible()
    expect(orphan).not_to_contain_text(says)  # Es ist niemand da, der sie übernehmen könnte.
    assert post(page, f"personen/{HEIR}/rolle", {"rolle": "Tester"})[0] == 204
    expect(orphan).to_contain_text(says)
    tidy()

    # Ein langer Name bricht um, und der Knopf wächst mit.
    assert post(page, f"personen/{LONG_NAME}/rolle", {"rolle": "Tester"})[0] == 204
    buttons = orphan.locator(".heirs button")
    expect(buttons).to_have_count(2)
    for each in buttons.all():
        assert each.evaluate("(it) => it.scrollHeight <= it.clientHeight")
    tidy()

    # In der offenen Karte steht derselbe Knopf. Neben der Spalte öffnet er sie nicht.
    title(page, 16).click()
    detail = page.locator("#tasks .kanban").get_by_role("complementary")
    expect(detail.get_by_role("button", name=give)).to_be_visible()
    tidy()
    page.keyboard.press("Escape")
    expect(detail).to_be_hidden()
    orphan.get_by_role("button", name=give).click()
    expect(page.locator("#tasks .news-line")).to_contain_text(done)
    expect(orphan).not_to_contain_text(says)
    expect(orphan.get_by_role("button", name=give)).to_have_count(0)
    expect(title(page, 16)).to_be_focused()
    expect(detail).to_be_hidden()
    held = page.request.get(f"{app.url}/api/bueros/mondhafen/board").json()["karten"]
    assert next(each["hat"]["id"] for each in held if each["nummer"] == 16) == HEIR
    assert errors == []
