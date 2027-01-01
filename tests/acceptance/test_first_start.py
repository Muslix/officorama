"""Der allererste Start: Die Seite sagt, was da ist und was fehlt, und kommt danach nicht wieder."""

import json
import re
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_panels import PROTRUDING

SIZES = pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
CASES = ("bereit", "ohne-claude", "ohne-anmeldung", "ohne-ordner")


def first(page: Page, app: App, case: str, *more: str) -> Locator:
    page.goto(app.start("--vorfuehrung", "--zeit", "62", "--erster-start", case, *more))
    shown = page.locator(".first-steps")
    expect(shown).to_be_visible()
    return shown


def row(page: Page, step: str) -> Locator:
    return page.locator(f".step[data-step={step}]")


def sign(page: Page) -> Locator:
    return page.locator("#office h2")


def gone(page: Page) -> None:
    """Die Seite des ersten Starts ist weg, auch nach dem Neuladen."""
    expect(page.locator("#empty")).to_be_hidden()
    page.reload()
    expect(sign(page)).to_have_text("Mondhafen")
    expect(page.locator("#empty")).to_be_hidden()


def test_with_everything_there_one_click_leads_to_the_first_room(
    page: Page, app: App, errors: list[str]
) -> None:
    first(page, app, "bereit")
    expect(page.get_by_role("heading", name="Eröffne dein erstes Büro")).to_be_visible()
    expect(row(page, "claude")).to_contain_text("Ist auf diesem PC.")
    expect(row(page, "sign-in")).to_contain_text("Du bist bei Claude Code angemeldet.")
    expect(page.get_by_role("button", name="Noch einmal nachsehen")).to_be_hidden()
    expect(page.locator(".promises li")).to_have_count(5)
    expect(page.locator(".promises")).to_contain_text(r"C:\Users\Beispiel\.claude")
    expect(page.locator(".promises")).to_contain_text(r"AppData\Local\Officorama")
    page.locator("#empty").get_by_role("button", name=re.compile("^Mondhafen")).click()
    expect(sign(page)).to_have_text("Mondhafen")
    gone(page)
    assert errors == []


def test_without_claude_code_it_says_how_to_get_it(page: Page, app: App, errors: list[str]) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    shown = first(page, app, "ohne-claude")
    expect(row(page, "claude")).to_contain_text("Fehlt noch.")
    expect(row(page, "claude")).to_contain_text("PowerShell")
    expect(row(page, "sign-in")).to_contain_text("Kommt, sobald Claude Code da ist.")
    shown.get_by_role("button", name=re.compile("install.ps1")).click()
    expect(shown.get_by_role("status")).to_contain_text("Der Befehl ist kopiert.")
    copied = page.evaluate("navigator.clipboard.readText()")
    assert copied == "irm https://claude.ai/install.ps1 | iex"
    # Wer inzwischen installiert hat, muss das Büro nicht neu starten.
    there = {"da": True, "anmeldung": "da"}

    def installed(route: Route) -> None:
        route.fulfill(json=route.fetch().json() | {"claude": there})

    page.route("**/api/erster-start", installed)
    shown.get_by_role("button", name="Noch einmal nachsehen").click()
    expect(row(page, "claude")).to_contain_text("Ist auf diesem PC.")
    expect(shown.get_by_role("button", name="Noch einmal nachsehen")).to_be_hidden()
    assert errors == []


def test_without_a_sign_in_it_says_how_and_a_folder_still_opens(
    page: Page, app: App, errors: list[str]
) -> None:
    first(page, app, "ohne-anmeldung")
    expect(row(page, "claude")).to_contain_text("Ist auf diesem PC.")
    expect(row(page, "sign-in")).to_contain_text("Fehlt noch.")
    expect(row(page, "sign-in").locator("code")).to_have_text("claude")
    page.locator("#empty").get_by_label("Oder Pfad einfügen").fill(r"D:\Projekte\Mondhafen")
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(sign(page)).to_have_text("Mondhafen")
    gone(page)
    assert errors == []


def test_without_a_folder_it_says_where_to_begin(page: Page, app: App, errors: list[str]) -> None:
    first(page, app, "ohne-ordner")
    empty = page.locator("#empty")
    expect(empty).to_contain_text("Noch kein Projekt? Leg einen leeren Ordner an")
    expect(empty.get_by_text("Zuletzt hier gearbeitet")).to_be_hidden()
    expect(empty.get_by_role("button", name="Ordner wählen …")).to_be_visible()
    assert errors == []


def test_the_language_changes_the_whole_page(page: Page, app: App, errors: list[str]) -> None:
    shown = first(page, app, "ohne-claude")
    shown.get_by_text("English", exact=True).click()
    expect(page.get_by_role("heading", name="Open your first office")).to_be_visible()
    expect(row(page, "claude")).to_contain_text("Still missing.")
    expect(page.locator(".promises li").first).to_contain_text("It reads what")
    expect(shown.get_by_role("radio", name="English")).to_be_checked()
    assert errors == []


def test_the_demo_is_one_click_away_and_leads_back(
    page: Page, app: App, tmp_path: Path, errors: list[str]
) -> None:
    home = app.at_home(tmp_path / "Nutzer")
    page.goto(app.start())
    page.get_by_role("button", name="Vorführung ansehen").click()
    visit = page.locator("#visit")
    expect(visit).to_contain_text("Das ist die Vorführung.")
    expect(sign(page)).to_have_text("Mondhafen")
    expect(page.get_by_role("button", name="Büro schließen")).to_be_hidden()
    assert not page.url.startswith(app.url)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    visit.get_by_role("link", name="Zurück zu deinem Büro").click()
    expect(page.locator(".first-steps")).to_be_visible()
    expect(visit).to_be_hidden()
    assert page.url.startswith(app.url)
    # Vom Ansehen bleibt nichts zurück: Die Einstellungen sind, wie sie waren.
    saved = (home / "Officorama" / "einstellungen.json").read_text(encoding="utf-8")
    assert json.loads(saved) == {"sprache": "de"}
    assert errors == []


def test_who_once_opened_an_office_never_sees_it_again(
    page: Page, app: App, tmp_path: Path, errors: list[str]
) -> None:
    app.at_home(tmp_path / "Nutzer")
    project = tmp_path / "Mein Spiel"
    project.mkdir()
    page.goto(app.start())
    expect(page.locator(".first-steps")).to_be_visible()
    page.locator("#empty").get_by_label("Pfad des Ordners").fill(str(project))
    page.keyboard.press("Enter")
    expect(sign(page)).to_have_text("Mein Spiel")
    page.get_by_role("button", name="Büro bearbeiten").click()
    page.get_by_role("button", name="Aus der Liste nehmen").click()
    # Auch ohne ein offenes Büro ist es nicht mehr der erste Start.
    expect(page.locator("#empty")).to_be_visible()
    expect(page.locator(".first-steps")).to_be_hidden()
    page.goto("about:blank")
    app.stop()
    page.goto(app.start())
    expect(page.locator("#empty")).to_be_visible()
    expect(page.locator("#empty").get_by_label("Pfad des Ordners")).to_be_visible()
    expect(page.locator(".first-steps")).to_be_hidden()
    assert list(project.iterdir()) == []
    assert errors == []


def test_folders_that_come_late_do_not_disturb_the_open_office(
    page: Page, app: App, errors: list[str]
) -> None:
    """Ein getrenntes Netzlaufwerk hält die Liste bis zu zwei Sekunden auf."""
    held: list[Route] = []
    page.route("**/api/ordner", held.append, times=1)
    first(page, app, "bereit")
    page.locator("#empty").get_by_label("Pfad des Ordners").fill(r"D:\Projekte\Mondhafen")
    page.keyboard.press("Enter")
    expect(sign(page)).to_have_text("Mondhafen")
    with page.expect_response("**/api/ordner"):
        held[0].continue_()
    page.wait_for_timeout(200)
    expect(page.locator("#overview")).to_be_visible()
    expect(page.locator("footer")).to_be_visible()
    assert errors == []


def test_a_short_silence_does_not_end_the_first_start(page: Page, app: App) -> None:
    shown = first(page, app, "ohne-claude")
    page.route("**/api/erster-start", lambda route: route.abort())
    again = shown.get_by_role("button", name="Noch einmal nachsehen")
    again.click()
    expect(shown.get_by_role("status")).to_have_text("Das Büro antwortet nicht.")
    expect(row(page, "claude")).to_contain_text("Fehlt noch.")
    page.unroute("**/api/erster-start")
    again.click()
    expect(shown.get_by_role("status")).to_have_text("Eben nachgesehen.")


def test_without_an_answer_at_first_it_asks_again(page: Page, app: App) -> None:
    page.route("**/api/erster-start", lambda route: route.abort(), times=1)
    page.goto(app.start("--vorfuehrung", "--erster-start", "ohne-claude"))
    expect(row(page, "claude")).to_contain_text("Fehlt noch.", timeout=15_000)


@SIZES
@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("case", CASES)
def test_everyone_can_read_and_use_it(
    page: Page, app: App, case: str, scheme: str, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="dark" if scheme == "dark" else "light")
    first(page, app, case)
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
    last = page.locator("#empty").get_by_role("button", name="Eröffnen", exact=True)
    last.scroll_into_view_if_needed()
    expect(last).to_be_in_viewport(ratio=1)
