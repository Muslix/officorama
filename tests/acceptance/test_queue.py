"""Das Büro führt Geprüftes von selbst zusammen, am Board und in der Git-Ansicht (Spec 3.4)."""

import re

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_kanban import PROTRUDING, card, meanwhile
from tests.acceptance.test_offices import accessible, ready

EARLY = "20"
"""Da liegen drei geprüfte Karten bereit: 10, 9 und 8. Die 8 stößt mit dem Hauptbranch zusammen."""


@pytest.fixture
def queue(page: Page) -> Locator:
    return page.locator("#tasks .queue")


def opened(page: Page, app: App, *arguments: str) -> None:
    page.goto(app.start("--vorfuehrung", "--zeit", EARLY, *arguments))
    page.get_by_role("button", name=re.compile("^(Aufgaben|Tasks)$")).click()


def switched_on(page: Page, app: App) -> None:
    meanwhile(page, app, "einstellungen/von_selbst_zusammenfuehren", {"wert": True})


def tidy(page: Page) -> None:
    """Nichts steht über den Rand, und jeder kann es bedienen."""
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)


def test_two_arrive_and_the_third_goes_back_to_who_built_it(
    page: Page, app: App, queue: Locator, errors: list[str]
) -> None:
    opened(page, app)
    expect(card(page, 8)).to_be_visible()
    expect(queue).to_be_hidden()
    switched_on(page, app)
    expect(queue.get_by_role("status")).to_contain_text(re.compile(r"^Karte \d+, karte-"))
    expect(queue.locator("li").first).to_be_visible()
    tidy(page)
    expect(queue.get_by_role("status")).to_contain_text("Gerade wartet nichts", timeout=40_000)
    expect(queue).to_contain_text("Dauer zuletzt")

    # Die dritte liegt wieder bei der Rolle, die sie gebaut hat, mit den Dateien.
    back = page.locator('#tasks .lane.als_naechstes li[data-key="mondhafen:8"]')
    expect(back).to_contain_text("Spiel")
    back.locator(".card-title").click()
    why = page.locator("#tasks .detail .returned")
    expect(why).to_contain_text("game/hafen/kai.gd")
    expect(why).to_contain_text("game/schiffe/steuerung.gd")
    expect(why).to_contain_text("Hol main herein und löse den Konflikt")
    tidy(page)
    for number in (9, 10):
        expect(
            page.locator(f'#tasks .lane.fertig li[data-key="mondhafen:{number}"]')
        ).to_be_attached()
        merged = page.request.get(f"{app.url}/api/bueros/mondhafen/karten/{number}/zusammenfuehren")
        assert merged.json()["commit"]
    assert errors == []


def test_paused_and_resumed_from_the_board_and_beside_the_branches(
    page: Page, app: App, queue: Locator, errors: list[str]
) -> None:
    opened(page, app)
    switched_on(page, app)
    pause, resume = (
        queue.get_by_role("button", name=name, exact=True) for name in ("Anhalten", "Weiter")
    )
    pause.click()
    expect(resume).to_be_focused()
    expect(queue).to_contain_text("Angehalten.")
    # Was schon lief, geht zu Ende. Danach beginnt nichts mehr.
    expect(queue.get_by_role("status")).to_contain_text("Angehalten.", timeout=20_000)
    waiting = queue.locator("li")
    expect(waiting).not_to_have_count(0)
    tidy(page)
    waiting.first.get_by_role("button").click()
    expect(page.locator("#tasks .detail")).to_be_visible()

    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.locator(".on-wall.screen").click()
    beside = page.locator("#git .queue")
    expect(beside.get_by_role("status")).to_contain_text("Angehalten.")
    tidy(page)
    beside.get_by_role("button", name="Weiter", exact=True).click()
    expect(beside.get_by_role("status")).to_contain_text("Gerade wartet nichts", timeout=40_000)
    expect(page.locator("#git .group.fertig")).to_contain_text("karte-10-laden")
    assert errors == []


def test_it_speaks_english_as_well(page: Page, app: App, queue: Locator) -> None:
    opened(page, app, "--sprache", "en")
    switched_on(page, app)
    queue.get_by_role("button", name="Pause", exact=True).click()
    expect(queue.get_by_role("button", name="Resume", exact=True)).to_be_visible()
    expect(queue.get_by_role("status")).to_contain_text("Paused", timeout=20_000)
