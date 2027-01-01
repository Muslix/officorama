"""„Einstellungen“: finden, ändern, zurücksetzen, mitnehmen. Echte App und Vorführung."""

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready
from tests.acceptance.test_page import post
from tests.acceptance.test_panels import PROTRUDING

DAY, EVENING = "rgb(244, 246, 246)", "rgb(18, 25, 27)"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#settings")


@pytest.fixture
def home(app: App, tmp_path: Path) -> Path:
    """Die eigene Einstellungsdatei eines Nutzers, der schon Deutsch gewählt hat."""
    return app.at_home(tmp_path / "Nutzer") / "Officorama" / "einstellungen.json"


def saved(file: Path) -> Any:
    return json.loads(file.read_text(encoding="utf-8"))


def opened(page: Page, area: str = "Allgemein") -> None:
    page.get_by_role("button", name="Einstellungen", exact=True).click()
    page.locator("#settings .areas").get_by_role("button", name=area).click()


def row(view: Locator, name: str) -> Locator:
    return view.locator(".setting").filter(has=view.page.get_by_text(name, exact=True))


def test_with_the_keyboard_alone(page: Page, app: App, view: Locator, errors: list[str]) -> None:
    page.emulate_media(color_scheme="light")
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("e")
    expect(view).to_be_focused()
    page.keyboard.press("Tab")
    search = view.get_by_role("searchbox", name="Einstellung suchen")
    expect(search).to_be_focused()
    page.keyboard.type("dunkel")
    expect(view.locator(".setting")).to_have_count(1)
    look = view.get_by_role("combobox", name="Helligkeit")
    look.focus()
    page.keyboard.press("d")  # Die Auswahl springt zu „Dunkel“.
    expect(page.locator("body")).to_have_css("background-color", EVENING)
    # Der Schalter in der Leiste zeigt dasselbe.
    expect(page.locator("#theme").get_by_label("Dunkel")).to_be_checked()
    expect(view.get_by_role("status")).to_have_text("Gespeichert: Helligkeit.")
    page.keyboard.press("Tab")
    reset = view.get_by_role("button", name="Helligkeit zurücksetzen")
    expect(reset).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("body")).to_have_css("background-color", DAY)
    expect(reset).to_be_hidden()
    expect(look).to_be_focused()
    search.focus()
    page.keyboard.press("Escape")  # Erst die Suche, dann die Ansicht.
    expect(search).to_have_value("")
    expect(view).to_be_visible()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    assert errors == []


# Ein `time.sleep` in `page.route` hielte auch den Test an. Darum wartet die Seite selbst.
SLOW = """() => {
    const real = window.fetch;
    window.asked = 0;
    window.fetch = async (path, how) => {
        const asks = String(path).endsWith("/api/einstellungen");
        if (asks) window.asked += 1;
        if (asks) await new Promise((go) => setTimeout(go, 400));
        return real(path, how);
    };
}"""
BROKEN = """() => {
    const real = window.fetch;
    window.refused = 0;
    window.fetch = async (path, how) => {
        if (!String(path).endsWith("/api/einstellungen")) return real(path, how);
        window.refused += 1;
        throw new TypeError("Failed to fetch");
    };
}"""


def test_what_it_says_is_already_to_be_seen(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    """Steht „Gespeichert“ da, zeigt die Zeile schon, was gilt, auch wenn der neue Stand dauert."""
    page.goto(app.demo_at(62))
    opened(page)
    look = view.get_by_role("combobox", name="Helligkeit")
    look.focus()
    page.evaluate(SLOW)
    page.keyboard.press("d")
    status = view.get_by_role("status")
    expect(status).to_have_text("Gespeichert: Helligkeit.")
    page.keyboard.press("Tab")
    reset = view.get_by_role("button", name="Helligkeit zurücksetzen")
    expect(reset).to_be_focused()
    page.keyboard.press("Enter")
    expect(status).to_have_text("Wieder wie voreingestellt: Helligkeit.")
    assert reset.is_hidden()  # Ohne zu warten: Es muss schon so sein.
    expect(look).to_be_focused()
    # Bei der nächsten Änderung geht die alte Meldung sofort.
    assert (
        look.evaluate(
            """(field) => {
            field.value = "hell";
            field.dispatchEvent(new Event("change", { bubbles: true }));
            return document.querySelector("#settings [role=status]").textContent;
        }"""
        )
        == ""
    )
    expect(status).to_have_text("Gespeichert: Helligkeit.")
    assert reset.is_visible()
    assert errors == []


def test_what_it_says_stays_with_its_area(page: Page, app: App, view: Locator) -> None:
    """Wer weitergeht, bevor der neue Stand da ist, liest dort nichts über eine andere Zeile."""
    page.goto(app.demo_at(62))
    opened(page)
    page.evaluate(SLOW)
    view.get_by_role("combobox", name="Helligkeit").select_option("dunkel")
    page.wait_for_function("() => window.asked >= 1")
    view.locator(".areas").get_by_role("button", name="Daten").click()
    # Damit ist der neue Stand gezeichnet, und die Meldung käme im selben Zug.
    expect(view.locator(".areas").get_by_role("button", name="Allgemein")).to_contain_text(
        "1 geändert"
    )
    page.wait_for_timeout(100)
    expect(view.locator(".said")).to_be_empty()


def test_what_it_says_changes_its_language_too(page: Page, app: App, view: Locator) -> None:
    page.goto(app.demo_at(62))
    opened(page)
    view.get_by_role("combobox", name="Sprache").select_option("en")
    expect(page.locator("#settings-title")).to_have_text("Settings")
    expect(view.get_by_role("status")).to_have_text("Saved: Language.")


def test_saved_is_said_even_if_the_new_state_does_not_come(
    page: Page, app: App, view: Locator
) -> None:
    page.goto(app.demo_at(62))
    opened(page)
    look = view.get_by_role("combobox", name="Helligkeit")
    look.focus()
    page.evaluate(BROKEN)
    page.keyboard.press("d")
    # Eine nach dem Speichern, eine, weil der Stand sich geändert hat: Auch die nimmt nichts weg.
    page.wait_for_function("() => window.refused >= 2")
    status = view.get_by_role("status")
    expect(status).to_have_text("Gespeichert: Helligkeit. Das Büro antwortet nicht.")


def test_what_you_type_while_they_still_load_is_kept(page: Page, app: App, view: Locator) -> None:
    """Das Suchfeld bleibt stehen. Sonst ginge das Getippte an die Tastenkürzel des Büros."""
    held: list[Route] = []
    # Vor dem Laden: Auf der laufenden Seite greift das Abfangen unter Last erst nach der Anfrage.
    page.route("**/api/einstellungen", held.append)
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("e")
    expect(view).to_be_focused()
    page.keyboard.press("Tab")
    page.keyboard.type("dunkel")
    search = view.get_by_role("searchbox", name="Einstellung suchen")
    expect(search).to_have_value("dunkel")
    expect(search).to_be_focused()
    expect(view.locator(".areas")).to_be_hidden()
    assert held
    # Kurz nach dem Start meldet der Stand oft noch eine Änderung. Dann fragt die Ansicht noch
    # einmal, und nur diese Antwort zählt: Auch sie muss durch.
    page.route("**/api/einstellungen", lambda route: route.continue_())
    for request in held:
        request.continue_()
    expect(view.locator(".setting")).to_have_count(1)


def test_the_focus_stays_when_something_else_changes_meanwhile(
    page: Page, app: App, view: Locator
) -> None:
    """Dann überholt eine Abfrage die andere, und der Knopf verschwindet erst mit der letzten."""
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    assert post(page, "einstellungen/helligkeit", {"wert": "dunkel"})[0] < 300
    page.reload()
    opened(page)
    reset = view.get_by_role("button", name="Helligkeit zurücksetzen")
    reset.focus()
    held: list[Route] = []
    page.route("**/api/einstellungen", held.append)

    def asked(times: int) -> None:
        for _ in range(100):
            if len(held) >= times:
                return
            page.wait_for_timeout(50)
        pytest.fail(f"{len(held)} statt {times} Abfragen")

    page.keyboard.press("Enter")
    asked(2)  # Eine nach dem Speichern, eine, weil der Stand sich geändert hat.
    assert post(page, "einstellungen/ton", {"wert": True})[0] < 300
    asked(3)
    for request in held[:-1]:
        with page.expect_response("**/api/einstellungen"):
            request.continue_()
    page.wait_for_timeout(200)
    held[-1].continue_()
    expect(reset).to_be_hidden()
    expect(view.get_by_role("combobox", name="Helligkeit")).to_be_focused()


def test_every_kind_is_kept_over_a_restart(
    page: Page, app: App, home: Path, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    (harbour := tmp_path / "Häfen" / "Hafen").mkdir(parents=True)
    (drive := tmp_path / "Laufwerk").mkdir()
    page.goto(app.start())
    path_field(page).fill(str(harbour))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#office h2")).to_have_text("Hafen")

    opened(page)
    view.get_by_role("switch", name="Bewegung").click()
    expect(row(view, "Bewegung")).to_contain_text("Geändert")
    expect(page.locator("#motion").get_by_label("Aus", exact=True)).to_be_checked()
    opened_area = view.locator(".areas").get_by_role("button")
    opened_area.filter(has_text="Daten").click()
    folder = view.get_by_role("textbox", name="Ordner für Sicherungen")
    folder.fill(str(drive))
    folder.press("Enter")
    expect(row(view, "Ordner für Sicherungen")).to_contain_text(f"Zurzeit: {drive}")
    days = view.get_by_role("spinbutton", name="Sicherungen aufbewahren")
    days.fill("3")
    days.press("Tab")
    expect(view.get_by_role("alert").filter(has_text="365")).to_be_visible()
    expect(days).to_have_value("3")
    expect(days).to_have_attribute("aria-invalid", "true")
    days.fill("30")  # Doch wie zuvor: Zu speichern gibt es nichts, die Absage ist erledigt.
    days.press("Tab")
    expect(view.get_by_role("alert").filter(has_text="365")).to_be_hidden()
    expect(days).not_to_have_attribute("aria-invalid", "true")
    days.fill("90")
    days.press("Tab")
    expect(view.get_by_role("status")).to_have_text("Gespeichert: Sicherungen aufbewahren.")
    expect(days).not_to_have_attribute("aria-invalid", "true")

    opened_area.filter(has_text="Hafen").click()
    name = view.get_by_role("textbox", name="Name", exact=True)
    name.fill("Kai")
    name.press("Tab")
    expect(opened_area.filter(has_text="Kai")).to_contain_text("1 geändert")
    shared = view.get_by_role("textbox", name="Gemeinsame Dateien")
    shared.fill("docs/\nplan.md")
    shared.press("Tab")
    expect(opened_area.filter(has_text="Kai")).to_contain_text("2 geändert")
    now = saved(home)
    assert (now["bewegung"], now["aufbewahrung"], now["sicherungen"]) == (False, 90, str(drive))
    assert now["bueros"][0]["gemeinsame_dateien"] == ["docs/", "plan.md"]

    page.goto("about:blank")
    app.stop()
    page.goto(app.start())
    expect(page.locator("#office h2")).to_have_text("Kai")
    expect(page.locator("#motion").get_by_label("Aus", exact=True)).to_be_checked()
    opened(page, "Kai")
    view.get_by_role("button", name="Name zurücksetzen").click()
    expect(page.locator("#office h2")).to_have_text("Hafen")
    [refused] = errors  # Die Absage zu den drei Tagen.
    assert "422" in refused


def test_two_windows_show_the_same(
    page: Page, app: App, home: Path, view: Locator, errors: list[str]
) -> None:
    page.goto(app.start())
    opened(page)
    other = page.context.new_page()
    other.goto(app.url)
    other.locator("#theme").get_by_text("Dunkel", exact=True).click()
    expect(page.locator("body")).to_have_css("background-color", EVENING)
    expect(view.get_by_role("combobox", name="Helligkeit")).to_have_value("dunkel")
    view.get_by_role("switch", name="Bewegung").click()
    expect(other.locator("#motion").get_by_label("Aus", exact=True)).to_be_checked()
    other.locator("#language").get_by_text("EN", exact=True).click()
    expect(page.locator("#settings-title")).to_have_text("Settings")
    expect(row(view, "Motion")).to_contain_text("Changed")
    # Was gespeichert ist, ist von beiden.
    expect(view.get_by_role("status")).not_to_contain_text("nicht")
    assert saved(home) == {"helligkeit": "dunkel", "bewegung": False, "sprache": "en"}
    assert errors == []


def test_after_each_card_is_the_same_in_both_places(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.start("--vorfuehrung"))
    opened(page, "Mondhafen")
    way = view.get_by_role("combobox", name="Nach jeder Karte")
    expect(way).to_have_value("fragen")
    way.select_option("Von selbst frisch weitermachen")
    expect(view.get_by_role("status")).to_have_text("Gespeichert: Nach jeder Karte.")
    below = view.get_by_role("spinbutton", name="Ohne Neustart weitermachen unter")
    expect(below).to_have_value("80")
    below.fill("120")
    below.press("Tab")
    expect(row(view, "Ohne Neustart weitermachen unter")).to_contain_text("Geändert")
    page.locator("#everyone").click()
    ways = page.get_by_role("radiogroup", name="Nach jeder Karte")
    expect(ways.get_by_label("Von selbst frisch weitermachen")).to_be_checked()
    expect(page.locator(".after-card input[type=number]")).to_have_value("120")
    assert errors == []


def test_what_changes_at_its_usual_place_shows_at_once(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.start("--vorfuehrung"))
    opened(page)
    terminals = view.get_by_role("combobox", name="Neue Terminals")
    expect(terminals).to_have_value("im_hintergrund")
    other = page.context.new_page()
    other.goto(app.url)
    post(other, "terminals", {"hintergrund": False})
    expect(terminals).to_have_value("mit_fenster")
    view.locator(".areas").get_by_role("button", name="Mondhafen").click()
    way = view.get_by_role("combobox", name="Nach jeder Karte")
    expect(way).to_have_value("fragen")
    other.locator("#everyone").click()
    ways = other.get_by_role("radiogroup", name="Nach jeder Karte")
    ways.get_by_text("Von selbst frisch weitermachen").click()
    expect(way).to_have_value("von_selbst")
    assert errors == []


def test_what_the_browser_remembered_moves_in_once(
    page: Page, app: App, home: Path, errors: list[str]
) -> None:
    page.add_init_script(
        """if (!sessionStorage.moved) {
            sessionStorage.moved = "1";
            Object.assign(localStorage, { helligkeit: "dunkel", bewegung: "aus", ton: "an" });
        }"""
    )
    page.goto(app.start())
    expect(page.locator("body")).to_have_css("background-color", EVENING)
    # Als Funktion: Bei einem bloßen Ausdruck scheitert das zweite Nachsehen, denn die Seite
    # verbietet `eval`.
    page.wait_for_function("() => localStorage.ton === undefined")
    assert saved(home) == {"sprache": "de", "helligkeit": "dunkel", "bewegung": False, "ton": True}
    assert page.evaluate("[localStorage.helligkeit, localStorage.bewegung]") == [None, None]
    page.reload()
    expect(page.locator("body")).to_have_css("background-color", EVENING)
    expect(page.locator("#sound").get_by_label("An", exact=True)).to_be_checked()
    assert errors == []


def test_notifications_say_what_the_browser_still_lacks(
    page: Page, app: App, home: Path, view: Locator, errors: list[str]
) -> None:
    page.add_init_script(
        """window.asked = 0;
        window.Notification = class {
            static permission = "default";
            static requestPermission() { window.asked += 1; }
        };"""
    )
    page.goto(app.start())
    opened(page)
    notifications = row(view, "Mitteilungen von Windows")
    switch = notifications.get_by_role("switch")
    expect(switch).not_to_be_checked()
    expect(notifications).not_to_contain_text("Der Browser darf noch nichts melden")
    assert page.evaluate("asked") == 0
    switch.click()
    expect(notifications).to_contain_text("Der Browser darf noch nichts melden")
    assert page.evaluate("asked") == 1
    assert saved(home)["mitteilungen"] is True
    # Neu geladen fragt niemand ungebeten.
    page.reload()
    opened(page)
    expect(switch).to_be_checked()
    expect(notifications).to_contain_text("Der Browser darf noch nichts melden")
    assert page.evaluate("asked") == 0
    switch.click()
    expect(notifications).not_to_contain_text("Der Browser darf noch nichts melden")
    # Hat der Browser zugestimmt, kann Windows sie immer noch blockieren.
    page.evaluate("Notification.permission = 'granted'")
    switch.click()
    expect(notifications).to_contain_text("blockiert sie vielleicht Windows selbst")
    assert errors == []


def test_a_newer_file_can_only_be_read(page: Page, app: App, home: Path, view: Locator) -> None:
    content = '{"sprache": "de", "fassung": 2, "helligkeit": "dunkel", "spaeter": [1]}'
    home.write_text(content, encoding="utf-8")
    page.goto(app.start())
    expect(page.locator("body")).to_have_css("background-color", EVENING)
    opened(page)
    expect(view.locator(".locked")).to_contain_text("ein neueres Officorama")
    expect(view.get_by_role("switch", name="Bewegung")).to_be_disabled()
    expect(view.get_by_role("button", name="zurücksetzen")).to_have_count(0)
    page.locator("#theme").get_by_text("Hell", exact=True).click()
    expect(page.locator("body")).to_have_css("background-color", DAY)  # Gilt bis zum Neuladen.
    assert home.read_text(encoding="utf-8") == content


def test_taking_them_along(
    page: Page, app: App, home: Path, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    home.write_text('{"sprache": "de", "ton": true, "zugang": "geheim"}', encoding="utf-8")
    page.goto(app.start())
    opened(page, "Daten")
    with page.expect_download() as download:
        view.get_by_role("link", name="Als Datei speichern").click()
    assert download.value.suggested_filename == "officorama-einstellungen.json"
    content = json.loads(download.value.path().read_bytes())
    assert content["allgemein"]["ton"] is True
    assert "zugang" not in json.dumps(content)

    content["allgemein"] |= {"ton": False, "helligkeit": "dunkel", "aufbewahrung": 1}
    given = tmp_path / "officorama-einstellungen.json"
    given.write_text(json.dumps(content), encoding="utf-8")
    view.locator("input[type=file]").set_input_files(given)
    expect(view.get_by_role("status")).to_have_text("Eingelesen, bis auf eine Angabe:")
    expect(view.locator(".left-out li")).to_contain_text(["Sicherungen aufbewahren: "])
    expect(page.locator("body")).to_have_css("background-color", EVENING)
    assert saved(home) == {"sprache": "de", "helligkeit": "dunkel", "zugang": "geheim"}

    given.write_text("[]", encoding="utf-8")
    view.locator("input[type=file]").set_input_files(given)
    expect(view.get_by_role("status")).to_contain_text("Geändert hat sich nichts.")
    expect(view.locator(".left-out li")).to_have_count(0)
    assert errors == []


def test_it_leads_to_what_has_its_own_view(page: Page, app: App, view: Locator) -> None:
    page.goto(app.demo_at(62))
    opened(page, "Vereinsseite")
    row(view, "Rollen").get_by_role("button", name="Rollen öffnen").click()
    expect(view).to_be_hidden()
    expect(page.locator("#crew")).to_be_visible()
    expect(page.locator("#crew")).to_contain_text("Vereinsseite")
    page.keyboard.press("e")
    view.locator(".areas").get_by_role("button", name="Vereinsseite").click()
    row(view, "Vorlagen für den ersten Auftrag").get_by_role("button").click()
    expect(view).to_be_hidden()
    starting = page.locator("#start-list")
    expect(starting).to_be_visible()
    expect(starting.get_by_role("heading", level=2)).to_contain_text("Vereinsseite")
    expect(starting).to_contain_text("Mit einer Vorlage")
    page.keyboard.press("Escape")
    expect(starting).to_be_hidden()
    page.keyboard.press("e")
    view.locator(".areas").get_by_role("button", name="Mondhafen").click()
    row(view, "Mediathek").get_by_role("button", name="Mediathek öffnen").click()
    expect(view).to_be_hidden()
    expect(page.locator("#media")).to_contain_text("Mondhafen")
    page.keyboard.press("e")
    view.locator(".areas").get_by_role("button", name="Daten").click()
    row(view, "Board wiederherstellen").get_by_role(
        "button", name="Board wiederherstellen öffnen"
    ).click()
    expect(page.locator("#backups")).to_be_visible()
    page.keyboard.press("e")
    view.locator(".areas").get_by_role("button", name="Über").click()
    row(view, "Diagnose").get_by_role("button", name="Diagnose öffnen").click()
    expect(page.locator("#diagnosis")).to_be_visible()


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_it_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.start("--vorfuehrung", "--zeit", "62", "--sprache", language))
    page.locator("#open-settings").click()
    areas = view.locator(".area")
    expect(areas).to_have_count(5)

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    view.get_by_role("switch").first.click()  # So steht auch „Geändert“ da.
    expect(view.locator(".changed:visible")).to_be_visible()
    check()
    for number in (1, 3, 4):
        areas.nth(number).click()
        check()
    view.get_by_role("searchbox").fill("mod")
    expect(view.locator(".setting")).to_have_count(2)
    page.keyboard.press("Escape")
    areas.nth(1).click()
    page.keyboard.press("1")  # Eine Karte daneben nimmt Platz weg.
    expect(page.locator("#card")).to_be_visible()
    check()
