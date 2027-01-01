"""Der Reiter „Pull Requests“ in der Ansicht „Branches“. Echte App und Vorführung."""

from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_branches import commit, git
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready
from tests.acceptance.test_panels import PROTRUDING

SERVER = "git.mondhafen.example"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#git")


@pytest.fixture
def desk(view: Locator) -> Locator:
    return view.locator(".desk")


def opened(page: Page, view: Locator) -> None:
    page.locator(".on-wall.screen").click()
    view.get_by_role("button", name="Pull Requests").click()


def connected(page: Page, view: Locator) -> None:
    opened(page, view)
    view.get_by_role("button", name=f"Mit {SERVER} verbinden").click()
    field = view.get_by_label(f"Token für {SERVER}")
    field.fill("erfunden")
    view.get_by_role("button", name="Token speichern").click()
    expect(view.locator(".requests > li")).to_have_count(7)


def test_connect_read_and_disconnect(page: Page, app: App, view: Locator, desk: Locator) -> None:
    page.goto(app.demo_at(108))
    opened(page, view)
    # Bevor er zustimmt, steht da, wohin etwas geht und was.
    expect(desk).to_contain_text(f"hafen/mondhafen auf {SERVER}")
    expect(desk).to_contain_text("höchstens alle zwei Minuten")
    view.get_by_role("button", name=f"Mit {SERVER} verbinden").click()
    expect(desk).to_contain_text(f"Für {SERVER} fehlt noch ein Token.")
    field = view.get_by_label(f"Token für {SERVER}")
    expect(field).to_have_attribute("type", "password")
    field.fill("zwei Wörter")
    view.get_by_role("button", name="Token speichern").click()
    expect(desk.get_by_role("status")).to_contain_text("Das sieht nicht wie ein Token aus")
    field.fill("erfunden")
    view.get_by_role("button", name="Token speichern").click()

    rows = view.locator(".requests > li")
    expect(rows).to_have_count(7)
    expect(field).to_be_hidden()
    expect(field).to_have_value("")
    expect(view.get_by_role("button", name="Pull Requests · 7")).to_be_visible()
    crane, light, belt = rows.nth(0), rows.nth(1), rows.nth(2)
    expect(crane).to_contain_text("Prüfungen laufen")
    expect(crane).to_contain_text("Kräne steuern")
    expect(light.locator(".marks li")).to_have_text(
        ["Wartet auf dich", "Prüfungen grün", "Freigegeben"]
    )
    expect(belt).to_contain_text("Rot: Tests, Formatierung")
    expect(rows.nth(3)).to_contain_text("Konflikt")
    expect(rows.nth(4)).to_contain_text("lotsin")
    link = light.get_by_role("link", name="Leuchtturm dreht sein Licht")
    expect(link).to_have_attribute("href", f"https://{SERVER}/hafen/mondhafen/pulls/30")
    expect(link).to_have_attribute("target", "_blank")
    expect(view.locator(".runs li")).to_have_count(6)
    expect(view.locator(".runs li").nth(1)).to_contain_text("Rot")

    view.get_by_text("Verbindung · Stand").click()
    view.get_by_role("button", name="Verbindung trennen").click()
    expect(view.get_by_role("button", name=f"Mit {SERVER} verbinden")).to_be_visible()
    expect(rows.first).to_be_hidden()
    # Das Token ist mit weg.
    view.get_by_role("button", name=f"Mit {SERVER} verbinden").click()
    expect(field).to_be_visible()
    view.get_by_role("button", name="Verlauf").click()
    expect(view.locator(".log li").first).to_be_visible()
    expect(desk).to_be_hidden()


def test_for_you_tells_and_leads_there_until_told_not_to(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(108))
    connected(page, view)
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    page.locator("#for-you").click()
    entries = page.locator("#for-you-items > li")
    waiting = entries.filter(has_text="2 Pull Requests warten auf dich")
    broken = entries.filter(has_text="main ist rot (Tests), seit „Möwen übernommen“.")
    expect(waiting).to_contain_text("Mondhafen")
    expect(broken).to_have_count(1)
    waiting.get_by_role("button").first.click()
    expect(view.locator(".requests > li").first).to_be_visible()

    page.locator("#for-you").click()
    broken.get_by_role("button", name="Verstanden").click()
    expect(broken).to_have_count(0)
    page.keyboard.press("Escape")
    page.locator("#open-settings").click()
    settings = page.locator("#settings")
    settings.locator(".areas").get_by_role("button", name="Mondhafen").click()
    settings.get_by_role("switch", name="Pull Requests in „Für dich“").click()
    expect(waiting).to_have_count(0)
    assert errors == []


def test_a_project_without_a_server_says_so(
    page: Page, app: App, view: Locator, desk: Locator, tmp_path: Path
) -> None:
    folder = tmp_path / "Mein Hafen"
    folder.mkdir()
    git(folder, "init", "--quiet", "--initial-branch=main")
    commit(folder, "kai.gd", "1\n", "Kai")
    app.at_home(tmp_path / "Nutzer")
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    opened(page, view)
    expect(desk).to_contain_text("Ohne Server gibt es keine Pull Requests.")
    # Hinter SSH kennt das Büro nur den Rechner: Die Adresse der Webseite steht da zum Ändern.
    git(folder, "remote", "add", "origin", "git@localhost:hafen/projekt.git")
    page.reload()
    opened(page, view)
    address = view.get_by_label("Adresse von Forgejo")
    expect(address).to_have_value("https://localhost")
    address.fill("http://example.org")
    expect(desk).to_contain_text("Diese Adresse ist nicht verschlüsselt.")
    view.get_by_role("button", name="Mit localhost verbinden").click()
    expect(desk.get_by_role("status")).to_contain_text("Verbunden wird nur mit dem Rechner")
    kept = tmp_path / "Nutzer" / "Officorama" / "einstellungen.json"
    assert "verbindung" not in kept.read_text(encoding="utf-8")
    # Verschwindet origin nach dem Verbinden, lässt sich die Verbindung trotzdem trennen.
    address.fill("http://localhost:1")
    view.get_by_role("button", name="Mit localhost verbinden").click()
    expect(desk).to_contain_text("Für localhost fehlt noch ein Token.")
    git(folder, "remote", "remove", "origin")
    page.reload()
    opened(page, view)
    expect(desk).to_contain_text("Ohne Server gibt es keine Pull Requests.")
    view.get_by_text("Verbindung", exact=True).click()
    expect(desk.get_by_text("localhost:1", exact=True)).to_be_visible()
    view.get_by_role("button", name="Verbindung trennen").click()
    expect(view.get_by_text("Verbindung", exact=True)).to_be_hidden()
    assert "verbindung" not in kept.read_text(encoding="utf-8")


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("beside", [False, True])
def test_it_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: Any, beside: bool
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme=theme)
    page.goto(app.demo_at(108))
    if beside:
        page.locator("#office button.tag").first.click()
        expect(page.locator("#card")).to_be_visible()

    def tidy() -> None:
        ready(page)
        assert page.evaluate(PROTRUDING) == []
        accessible(page)

    opened(page, view)
    confirm = view.get_by_role("button", name=f"Mit {SERVER} verbinden")
    expect(confirm).to_be_visible()
    tidy()
    confirm.click()
    field = view.get_by_label(f"Token für {SERVER}")
    expect(field).to_be_visible()
    tidy()
    field.fill("erfunden")
    view.get_by_role("button", name="Token speichern").click()
    expect(view.locator(".requests > li")).to_have_count(7)
    tidy()
    view.get_by_text("Verbindung · Stand").click()
    tidy()
