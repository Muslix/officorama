"""Terminals im Hintergrund: Niemand läuft unbemerkt, und jedes ist einen Klick entfernt (Spec 8).

Bei Sekunde 62 braucht „Fabriken am Kai“ eine Freigabe, bei 145 meldet sich „Termine eintragen“
nicht, und ab 157 ist im Terminal von „Startseite umbauen“ etwas markiert.
"""

from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
WAITS, SILENT, BUSY = "mondhafen-industrie", "vereinsseite-termine", "mondhafen-spiel"
STILL = "vereinsseite-startseite"
HIDDEN = 6
"""So viele hat das Büro in der Vorführung bei Sekunde 62 gestartet."""


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def check(page: Page) -> None:
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()


def test_a_terminal_is_shown_and_hidden_again(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    hide = card.get_by_role("button", name="Terminal verstecken")
    expect(hide).to_be_hidden()
    card.get_by_role("button", name="Terminal zeigen").click()
    hide.click()
    expect(card).to_contain_text("Das Terminal ist versteckt, die Sitzung läuft weiter.")
    expect(hide).to_be_hidden()
    expect(card.get_by_role("button", name="Terminal zeigen")).to_be_focused()
    assert errors == []


def test_whoever_needs_an_approval_has_the_button_right_there(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Für dich").click()
    entry = page.locator("#for-you-items > li").filter(has_text="Freigabe")
    entry.get_by_role("button", name="Terminal zeigen").click()
    expect(entry).to_contain_text("Mit /exit beendest du die Sitzung.")
    expect(entry.get_by_role("button", name="Fenster nach vorn")).to_be_visible()
    assert errors == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_whoever_does_not_answer_raises_a_hand(
    page: Page, app: App, card: Locator, theme: str, errors: list[str]
) -> None:
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(145))
    page.get_by_role("button", name="Vereinsseite").first.click()
    expect(sign(page, SILENT)).to_contain_text("wartet auf dich")
    sign(page, SILENT).click()
    expect(card).to_contain_text("Meldet sich nicht.")
    expect(card.get_by_role("textbox", name="Nachricht schreiben")).to_be_hidden()
    card.get_by_role("button", name="Noch nicht bereit").click()
    expect(card).to_contain_text("Schreiben kannst du ihr, sobald Claude Code läuft.")
    check(page)
    card.get_by_role("button", name="Terminal zeigen").click()
    expect(card.get_by_role("button", name="Terminal verstecken")).to_be_visible()
    check(page)
    assert errors == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_whoever_stands_still_runs_again_once_the_marking_is_lifted(
    page: Page, app: App, card: Locator, theme: str, errors: list[str]
) -> None:
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(164))
    page.get_by_role("button", name="Für dich").click()
    entry = page.locator("#for-you-items > li").filter(has_text="Hat eine Nachricht abgeholt")
    expect(entry).to_contain_text("In ihrem Terminal ist etwas markiert.")
    expect(entry.get_by_role("button", name="Terminal zeigen")).to_be_visible()
    check(page)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Vereinsseite").first.click()
    expect(sign(page, STILL)).to_contain_text("steht still")
    sign(page, STILL).click()
    expect(card).to_contain_text("Im Terminal ist etwas markiert, sie steht still.")
    expect(card.locator(".letters")).to_contain_text("rührt sich nicht")
    check(page)
    card.get_by_role("button", name="Markierung aufheben").click()
    expect(card).to_contain_text("gleich läuft sie weiter")
    expect(card.locator(".letters")).to_contain_text("zugestellt um")
    expect(sign(page, STILL)).to_contain_text("frei")
    expect(card.get_by_role("button", name="Markierung aufheben")).to_be_hidden()
    check(page)
    assert errors == []


def test_all_terminals_at_once_and_none_is_forgotten_when_closing(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    close = page.get_by_role("button", name="Büro schließen")
    question = page.locator("#hidden-list")
    close.click()
    expect(question).to_contain_text(f"{HIDDEN} Sitzungen laufen im Hintergrund weiter")
    check(page)
    question.get_by_role("button", name="Nicht schließen").click()
    page.get_by_role("button", name="An alle im Büro").click()
    everyone = page.locator("#everyone-list")
    expect(everyone.get_by_role("button", name="Alle verstecken")).to_be_disabled()
    everyone.get_by_role("button", name="Alle zeigen").click()
    expect(everyone).to_contain_text(f"{HIDDEN} Terminals sind zu sehen.")
    everyone.get_by_role("button", name="Alle verstecken").click()
    expect(everyone).to_contain_text(f"{HIDDEN} Terminals sind versteckt.")
    page.keyboard.press("Escape")
    asked: list[str] = []
    page.on("request", lambda each: asked.append(each.url) if each.method == "POST" else None)
    close.click()
    question.get_by_role("button", name="Fenster zeigen und schließen").click()
    expect(page.get_by_role("heading", name="Das Büro ist geschlossen")).to_be_visible()
    assert [url.removeprefix(app.url) for url in asked] == ["/api/terminals/zeigen", "/api/beenden"]
    assert app.ended() == 0
    assert errors == []


def test_the_user_chooses_how_sessions_start(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(82))
    desks = page.get_by_role("button", name="Hier jemanden starten")
    dialog = page.get_by_role("group", name="Jemanden starten")
    desks.first.click()
    background = dialog.get_by_role("checkbox", name="Im Hintergrund")
    expect(background).to_be_checked()
    expect(dialog).to_contain_text("steht es unter „Für dich“")
    check(page)
    background.uncheck()
    expect(dialog).to_contain_text("Es öffnet sich ein eigenes Fenster")
    page.reload()
    desks.first.click()
    expect(background).not_to_be_checked()
    assert errors == []
