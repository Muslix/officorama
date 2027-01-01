"""Nach der Karte mit leerem Kontext weitermachen (Spec 8).

Den ganzen Weg mit Uhr prüft `tests/unit/test_fresh_web.py`: Bis dahin dauert der Tag zwei Minuten.
"""

from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App, Change, pretend
from tests.acceptance.test_kanban import meanwhile

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
DONE = "mondhafen-industrie"
READY = 110
"""Sie hat Karte 14 abgegeben und ist frei. Karte 18 liegt bereit, wenn sie nichts braucht."""
START, SAME, REOPEN = "Frisch weitermachen", "Ohne Neustart weitermachen", "Altes Gespräch öffnen"
RELIEF = "Übergeben und frisch weitermachen"
FRESH: dict[str, Any] = {
    "schritt": "bereit",
    "karte": 14,
    "naechste": 18,
    "fehlt": [],
    "unklar": None,
    "behalten": None,
    "warum": None,
    "zeit": "2026-12-28T15:46:00+01:00",
    "tokens": 210_000,
    "davor": None,
}


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def part(card: Locator) -> Locator:
    return card.locator(".fresh")


def sign(page: Page) -> Locator:
    return page.locator(f"[data-person={DONE}]").get_by_role("button")


def button(part: Locator, name: str) -> Locator:
    return part.get_by_role("button", name=name, exact=True)


def finished(more: dict[str, Any], **person: Any) -> Change:
    def change(state: dict[str, Any]) -> None:
        for each in state["bueros"][0]["personen"]:
            if each["id"] == DONE:
                each.update({"frisch": FRESH | more} | person)

    return change


def test_the_choice_of_an_office_stays(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.start("--vorfuehrung"))
    everyone = page.locator("#everyone")
    everyone.click()
    ways = page.get_by_role("radiogroup", name="Nach jeder Karte")
    expect(ways.get_by_label("Mich fragen")).to_be_checked()
    below = page.locator(".after-card input[type=number]")
    expect(below).to_have_value("80")
    below.fill("120")
    with page.expect_response(lambda answer: "von_selbst" in (answer.request.post_data or "")):
        ways.get_by_label("Von selbst frisch weitermachen").check()
    page.keyboard.press("Escape")
    page.reload()
    everyone.click()
    expect(ways.get_by_label("Von selbst frisch weitermachen")).to_be_checked()
    expect(below).to_have_value("120")
    ways.get_by_label("Nichts tun").check()
    expect(below).to_be_hidden()
    assert errors == []


def test_of_two_quick_choices_the_last_one_counts(page: Page, app: App) -> None:
    """Die Zahl und gleich danach die Art: Käme die ältere Wahl zuletzt an, gälte sie."""
    held: list[Route] = []
    page.route("**/nach-der-karte", held.append)
    page.goto(app.start("--vorfuehrung"))
    page.locator("#everyone").click()
    page.locator(".after-card input[type=number]").fill("120")
    page.get_by_label("Nichts tun").check()
    page.wait_for_timeout(300)
    assert [each.request.post_data_json for each in held] == [{"art": "fragen", "unter": 120_000}]
    with page.expect_request("**/nach-der-karte") as second:
        held[0].fulfill(status=204)
    assert second.value.post_data_json == {"art": "aus", "unter": 120_000}


def test_everything_is_saved_and_one_click_is_enough(
    page: Page, app: App, card: Locator, part: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(READY))
    expect(sign(page)).to_contain_text("Karte fertig")
    meanwhile(page, app, "karten/18", {"fassung": 1, "braucht": []})
    sign(page).click()
    expect(part).to_contain_text("Karte 14 ist abgegeben.")
    expect(part).to_contain_text("Danach nimmt sie Karte 18.")
    expect(button(part, SAME)).to_be_visible()
    expect(card.get_by_role("button", name=RELIEF)).to_be_hidden()
    button(part, START).click()
    # Die Uhr steht, also wird der Kontext nie leer. Kein zweiter Klick ist möglich.
    expect(part).to_contain_text("Ihr Kontext wird gerade geleert.")
    expect(button(part, START)).to_be_hidden()
    expect(sign(page)).to_contain_text("Räumt auf")
    assert errors == []


def test_what_is_missing_is_listed_and_nothing_can_be_pressed(
    page: Page, app: App, part: Locator
) -> None:
    app.demo_at(READY)
    lacking = ["Ihre Frage 11 an dich ist noch offen.", "Sie arbeitet noch."]
    pretend(page, app, finished({"schritt": "wartet", "fehlt": lacking}))
    sign(page).click()
    expect(part.get_by_role("listitem")).to_have_text(lacking)
    expect(part.get_by_role("button")).to_have_count(0)


def test_if_it_failed_the_relief_stands_out(
    page: Page, app: App, card: Locator, part: Locator
) -> None:
    app.demo_at(READY)
    why = "In ihrer Eingabezeile steht ein angefangener Text."
    pretend(page, app, finished({"schritt": "gescheitert", "warum": why}))
    sign(page).click()
    expect(part).to_contain_text(why)
    expect(button(part, START)).to_be_visible()
    expect(card.get_by_role("button", name=RELIEF)).to_have_class("choice")


def test_the_old_conversation_opens_again_once_she_has_left(
    page: Page, app: App, part: Locator
) -> None:
    app.demo_at(READY)
    earlier = {"schritt": "frisch", "davor": "s-1"}
    pretend(page, app, finished(earlier, zustand="weg", terminal=None, steuerbar=False))
    sent: list[Any] = []

    def answer(route: Any) -> None:
        sent.append(route.request.post_data_json)
        route.fulfill(status=204)

    page.route("**/fortsetzen", answer)
    sign(page).click()
    button(part, REOPEN).click()
    expect(button(part, REOPEN)).to_be_hidden()
    assert sent == [{"trotzdem": False, "gespraech": "s-1"}]


def test_changes_that_may_be_hers_are_named_beside_the_button(
    page: Page, app: App, part: Locator
) -> None:
    app.demo_at(READY)
    unclear = "In ihrem Ordner sind noch 2 Änderungen nicht committet."
    pretend(page, app, finished({"unklar": unclear}))
    sign(page).click()
    expect(part).to_contain_text(unclear)
    expect(part).not_to_contain_text("Alles ist gesichert")
    expect(button(part, START)).to_be_visible()


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("step", ["bereit", "gescheitert", "frisch"])
def test_every_step_is_readable_and_nothing_sticks_out(
    page: Page, app: App, part: Locator, step: str, scheme: Any
) -> None:
    app.demo_at(READY)
    page.emulate_media(color_scheme=scheme)
    keep = "Karte 18 berührt dieselben Dateien, da nützt ihr, was sie schon weiß."
    pretend(page, app, finished({"schritt": step, "unklar": keep, "warum": keep, "davor": "s"}))
    sign(page).click()
    part.scroll_into_view_if_needed()
    expect(part.get_by_role("heading", name="Nach der Karte")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    found = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert found.violations_count == 0, found.generate_report()
