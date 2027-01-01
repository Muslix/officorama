"""Büros eröffnen, wechseln, umbenennen und schließen, und das Gebäude mit allen."""

import json
import re
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_panels import LONG_WORD, PROTRUDING

SIZES = pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])


@pytest.fixture
def home(app: App, tmp_path: Path) -> Path:
    """Die echte App, für die dieser Ordner der des Nutzers ist. Noch ist kein Büro eröffnet."""
    return app.at_home(tmp_path / "Nutzer")


def folder(tmp_path: Path, name: str) -> Path:
    path = tmp_path / "Häfen & Größen" / name
    path.mkdir(parents=True)
    return path


def tab(page: Page, name: str) -> Locator:
    return page.get_by_role("navigation", name="Büros").get_by_role(
        "button", name=re.compile(rf"^{re.escape(name)} ")
    )


def tabs(page: Page) -> Locator:
    return page.locator("#tabs strong")


def sign(page: Page) -> Locator:
    return page.locator("#office h2")


def path_field(page: Page, place: str = "#empty") -> Locator:
    return page.locator(place).get_by_label("Pfad des Ordners")


def ready(page: Page) -> None:
    """Erst mit der eigenen Schrift und dem ersten Bild steht alles fest."""
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    page.wait_for_timeout(200)


def accessible(page: Page) -> None:
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()


def test_offices_are_opened_changed_renamed_and_closed_and_survive_a_restart(
    page: Page, app: App, home: Path, tmp_path: Path, errors: list[str]
) -> None:
    harbour, tower = folder(tmp_path, "Mein schöner Hafen"), folder(tmp_path, "Turm")
    page.goto(app.start())
    expect(page.get_by_role("heading", name="Eröffne dein erstes Büro")).to_be_visible()
    history = page.evaluate("history.length")
    path_field(page).fill(f'"{harbour}"')
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(sign(page)).to_have_text("Mein schöner Hafen")
    expect(page.locator("#empty")).to_be_hidden()

    page.get_by_role("button", name="Büro eröffnen").click()
    path_field(page, "#opening-list").fill(str(tower))
    page.keyboard.press("Enter")
    expect(sign(page)).to_have_text("Turm")
    expect(page.locator("#opening-list")).to_be_hidden()
    expect(tabs(page)).to_have_text(["Mein schöner Hafen", "Turm"])
    expect(tab(page, "Turm")).to_have_attribute("aria-current", "page")
    tab(page, "Mein schöner Hafen").click()
    expect(sign(page)).to_have_text("Mein schöner Hafen")

    page.get_by_role("button", name="Büro bearbeiten").click()
    page.get_by_label("Name auf dem Schild").fill("Hafen Süd")
    page.get_by_role("button", name="Speichern").click()
    expect(sign(page)).to_have_text("Hafen Süd")

    # Kein Wechsel steht im Verlauf: Sonst dürfte das Fenster sich nicht selbst schließen.
    assert page.evaluate("history.length") == history

    page.goto("about:blank")
    app.stop()
    page.goto(app.start())
    expect(tabs(page)).to_have_text(["Hafen Süd", "Turm"])
    expect(sign(page)).to_have_text("Hafen Süd")  # Auch in welchem Büro er war, bleibt.

    page.get_by_role("button", name="Büro bearbeiten").click()
    page.get_by_role("button", name="Aus der Liste nehmen").click()
    expect(tabs(page)).to_have_text(["Turm"])
    expect(sign(page)).to_have_text("Turm")
    saved = json.loads(next(home.rglob("einstellungen.json")).read_text(encoding="utf-8"))
    assert [entry["ordner"] for entry in saved["bueros"]] == [str(tower)]
    assert [
        path for path in tmp_path.rglob("*") if path.is_file() and home not in path.parents
    ] == []
    assert errors == []


def test_a_refused_folder_says_why_and_stays_in_the_field(
    page: Page, app: App, home: Path, tmp_path: Path
) -> None:
    assert home.is_dir()
    page.goto(app.start())
    missing = tmp_path / "Gibt es nicht"
    path_field(page).fill(str(missing))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#empty")).to_contain_text(f"Den Ordner {missing} gibt es nicht")
    expect(path_field(page)).to_have_value(str(missing))
    path_field(page).fill("Mein Spiel")
    page.keyboard.press("Enter")
    expect(page.locator("#empty")).to_contain_text("Das ist kein ganzer Pfad.")


def test_a_recent_folder_is_one_click_away(
    page: Page, app: App, home: Path, tmp_path: Path, errors: list[str]
) -> None:
    project = folder(tmp_path, "Mein Spiel")
    logs = home / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project))
    logs.mkdir(parents=True)
    (logs / "s-1.jsonl").write_text(json.dumps({"cwd": str(project)}) + "\n", encoding="utf-8")
    page.goto(app.start())
    page.get_by_role("button", name="Mein Spiel").click()
    expect(sign(page)).to_have_text("Mein Spiel")
    assert errors == []


def test_an_office_without_its_folder_is_dark_and_comes_back_by_itself(
    page: Page, app: App, home: Path, tmp_path: Path, errors: list[str]
) -> None:
    assert home.is_dir()
    drive = folder(tmp_path, "Netzlaufwerk")
    page.goto(app.start())
    path_field(page).fill(str(drive))
    page.keyboard.press("Enter")
    expect(sign(page)).to_have_text("Netzlaufwerk")
    missing = page.locator(".folder-missing")
    expect(missing).to_be_hidden()
    drive.rmdir()
    expect(missing).to_be_visible(timeout=15_000)
    expect(missing).to_contain_text(str(drive))
    expect(page.locator("#office")).to_have_css("color-scheme", "dark")
    expect(tab(page, "Netzlaufwerk")).to_have_accessible_name("Netzlaufwerk Ordner nicht da")
    accessible(page)
    drive.mkdir()
    expect(missing).to_be_hidden(timeout=15_000)
    assert errors == []


def test_the_dialog_opens_an_office(page: Page, app: App, errors: list[str]) -> None:
    """In der Vorführung „wählt“ er den ersten Vorschlag."""
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Büro eröffnen").click()
    first = page.locator("#opening-list .folder strong").first
    expect(first).to_be_visible()
    name = first.text_content() or ""
    page.get_by_role("button", name="Ordner wählen …").click()
    expect(sign(page)).to_have_text(name)
    expect(tabs(page)).to_have_count(3)
    assert errors == []


def test_the_building_shows_every_office_and_leads_inside(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(sign(page)).to_have_text("Mondhafen")
    building = page.get_by_role("list", name="Alle Büros")
    page.keyboard.press("0")
    tiles = building.get_by_role("button")
    expect(tiles).to_have_count(2)
    expect(tiles.nth(0)).to_have_accessible_name(
        re.compile("Mondhafen.*3 von 6 arbeiten.*2 warten auf dich")
    )
    expect(tiles.nth(1)).to_have_accessible_name(re.compile("Vereinsseite.*2 von 2 arbeiten"))
    expect(page.locator("#office")).to_be_hidden()
    expect(page.locator(".hands span:visible")).to_have_count(2)
    page.keyboard.press("0")
    expect(building).to_be_hidden()
    expect(sign(page)).to_have_text("Mondhafen")
    page.get_by_role("button", name="Gebäude").click()
    tiles.nth(1).click()
    expect(sign(page)).to_have_text("Vereinsseite")
    page.keyboard.press("0")
    page.keyboard.press("Escape")
    expect(sign(page)).to_have_text("Vereinsseite")
    assert errors == []


def test_who_waits_elsewhere_shows_at_the_tab(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    expect(tab(page, "Mondhafen")).to_have_accessible_name(re.compile("2 warten$"))
    expect(tab(page, "Mondhafen").locator(".mark")).to_have_text("2 warten")
    expect(tab(page, "Mondhafen").locator(".count")).to_have_text("3")
    expect(tab(page, "Vereinsseite").locator(".mark")).to_be_hidden()


COUNT_FRAMES = """
    window.drawn = {};
    const clear = CanvasRenderingContext2D.prototype.clearRect;
    CanvasRenderingContext2D.prototype.clearRect = function (...area) {
      const place = this.canvas.closest("#office, #building li, #empty");
      if (place) drawn[place.dataset.key ?? place.id] = true;
      return clear.apply(this, area);
    };
"""


def test_only_what_can_be_seen_is_drawn(page: Page, app: App, errors: list[str]) -> None:
    page.add_init_script(COUNT_FRAMES)
    page.goto(app.demo_at(62))

    def drawn() -> set[str]:
        page.wait_for_timeout(300)
        page.evaluate("window.drawn = {}")
        page.wait_for_timeout(700)
        return set(page.evaluate("Object.keys(drawn)"))

    expect(sign(page)).to_have_text("Mondhafen")
    assert drawn() == {"office"}
    page.keyboard.press("0")
    assert drawn() == {"mondhafen", "vereinsseite"}
    page.keyboard.press("l")  # Die Last liegt über dem Gebäude.
    assert drawn() == set()
    page.keyboard.press("l")
    assert drawn() == {"mondhafen", "vereinsseite"}
    page.keyboard.press("0")
    assert drawn() == {"office"}
    assert errors == []


def test_from_the_load_every_way_leads_to_what_it_names(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(sign(page)).to_have_text("Mondhafen")
    load = page.locator("#load")
    building = page.get_by_role("list", name="Alle Büros")
    mondhafen, vereinsseite = (building.get_by_role("button").nth(index) for index in (0, 1))
    legend = load.locator(".legend")

    def striped(name: str) -> Locator:
        return load.locator("tr.session").filter(has_text=name).locator(".swatch.striped")

    # Ein Reiter führt in sein Büro, auch in das, das schon darunter liegt.
    for name in ("Vereinsseite", "Vereinsseite", "Mondhafen"):
        page.keyboard.press("l")
        expect(load).to_be_visible()
        tab(page, name).click()
        expect(load).to_be_hidden()
        expect(sign(page)).to_have_text(name)
        expect(tab(page, name)).to_be_focused()
    page.keyboard.press("l")
    page.locator("#loads").get_by_role("button", name="Vereinsseite").click()
    expect(load).to_be_hidden()
    expect(sign(page)).to_have_text("Vereinsseite")

    # Die Taste 0 führt vor das Gebäude, auch wenn man schon davor steht.
    page.keyboard.press("l")
    expect(legend).to_have_text("Gestreift ist, wer in diesem Büro keinen Tisch hat.")
    for _ in range(2):
        page.keyboard.press("0")
        expect(load).to_be_hidden()
        expect(vereinsseite).to_be_focused()
        page.keyboard.press("l")
        expect(load).to_be_focused()
        expect(building).to_be_hidden()

    # Vor dem Gebäude gelten die Farben des Büros, in dem man zuletzt war.
    expect(legend).to_have_text("Gestreift ist, wer in „Vereinsseite“ keinen Tisch hat.")
    expect(striped("Grafik (Mondhafen)")).to_have_count(1)
    expect(load.locator("tr.session").filter(has_text="Termine eintragen")).to_have_count(1)
    expect(striped("Termine eintragen")).to_have_count(0)

    # Esc schließt, was zuoberst liegt: Karte, Last, Gebäude.
    page.keyboard.press("Escape")
    expect(load).to_be_hidden()
    expect(vereinsseite).to_be_focused()
    page.keyboard.press("l")
    load.get_by_role("button", name="Grafik (Mondhafen)").click()
    expect(page.locator("#card").get_by_role("heading", level=2)).to_have_text("Grafik")
    expect(load).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#card")).to_be_hidden()
    expect(load).to_be_visible()
    page.keyboard.press("Escape")
    expect(load).to_be_hidden()
    expect(sign(page)).to_have_text("Mondhafen")
    expect(tab(page, "Mondhafen")).to_be_focused()
    page.keyboard.press("0")
    expect(mondhafen).to_be_focused()
    page.keyboard.press("Escape")
    expect(building).to_be_hidden()
    assert errors == []


def many(state: dict[str, Any]) -> None:
    """Zwanzig Büros, jedes mit einem Namen, der nirgends hineinpasst."""
    first, second = state["bueros"]
    first["name"] = LONG_WORD[:80]
    second["name"] = (
        "Verein für die Pflege alter Leuchttürme und Hafenanlagen an der Küste im Norden e. V."
    )
    state["bueros"] += [
        second | {"id": f"b{number}", "name": f"{number} {LONG_WORD}"[:80], "personen": []}
        for number in range(18)
    ]


@SIZES
def test_long_names_fit_on_the_sign_and_nothing_protrudes(
    page: Page, app: App, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(62)
    pretend(page, app, many)
    ready(page)

    def fits(selector: str) -> None:
        for wall in page.locator(selector).all():
            measured = wall.evaluate(
                """node => [
                    node.scrollWidth - node.clientWidth,
                    node.scrollHeight - node.clientHeight,
                    Number.parseFloat(getComputedStyle(node).fontSize),
                ]"""
            )
            assert measured[0] <= 0
            assert measured[1] <= 0
            assert measured[2] >= 9

    expect(sign(page)).to_have_attribute("title", LONG_WORD[:80])
    fits("#office h2")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("0")
    ready(page)
    fits("#building .sign:visible")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("l")
    expect(page.locator("#load .legend")).to_contain_text(LONG_WORD[:80])
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("l")
    # Zwanzig sind mehr, als hineinpassen: Dann rollt das Gebäude, statt die Räume zu verkleinern.
    last = page.get_by_role("list", name="Alle Büros").get_by_role("button").last
    last.scroll_into_view_if_needed()
    expect(last).to_be_in_viewport()


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_lists_building_and_empty_page_are_tidy_and_accessible(
    page: Page, app: App, tmp_path: Path, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    page.goto(app.demo_at(62))
    for press, listed in (("#open", "#opening-list .folder"), ("#edit", "#edit-list .path")):
        page.locator(press).click()
        expect(page.locator(listed).first).to_be_visible()
        check()
        page.keyboard.press("Escape")
    page.keyboard.press("0")
    expect(page.locator("#building")).to_be_visible()
    check()
    page.keyboard.press("l")
    expect(page.locator("#load tbody tr").first).to_be_visible()
    check()
    app.stop()
    app.at_home(tmp_path)
    page.goto(app.start())
    expect(page.get_by_role("heading", name="Eröffne dein erstes Büro")).to_be_visible()
    check()


def test_a_list_nobody_can_read_is_not_taken_for_an_empty_one(
    page: Page, app: App, home: Path
) -> None:
    page.goto(app.start())
    expect(page.get_by_role("heading", name="Eröffne dein erstes Büro")).to_be_visible()
    settings = home / "Officorama" / "einstellungen.json"
    settings.write_text("{", encoding="utf-8")
    title = page.get_by_role("heading", name="Deine Büros sind gerade nicht lesbar")
    expect(title).to_be_visible(timeout=15_000)
    expect(page.locator("#empty")).to_contain_text("einstellungen.json ist nicht verständlich.")
    expect(path_field(page)).to_be_hidden()
