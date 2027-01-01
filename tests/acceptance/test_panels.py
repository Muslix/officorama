"""Karte und Leisten: öffnen, mit der Tastatur wechseln, schließen, und nichts ragt heraus."""

import re
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LONG_WORD = "Hafenkranführerausbildungsverordnungsentwurf" * 3
LONG_PATH = "D:\\Projekte\\Mondhafen\\" + "sehr_langer_ordner_" * 8 + "kran.gd"
LONG_TEXT = f"Prüft {LONG_WORD} und danach {LONG_PATH}, dann noch vieles andere mehr. " * 3


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def test_a_click_opens_the_card_with_everything_about_a_person(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(sign(page, "mondhafen-spiel")).to_be_visible()
    expect(card).to_be_hidden()
    sign(page, "mondhafen-spiel").click()
    expect(card.get_by_role("heading", name="Kräne steuern")).to_be_visible()
    for text in (
        "Prüft den Greifer über dem Wasser",
        "Der Kran hält die Kiste auch über dem Wasser",
        "Fertig, wenn 50 Kisten ohne Verlust verladen sind",
        "Schiffe legen am richtigen Kai an",
        "Nach dem Laden lässt der Kran die Kiste fallen, jedes Mal.",
        "Godot",
    ):
        expect(card.get_by_text(text)).to_be_visible()
    expect(card).to_contain_text(re.compile(r"Testet seit 6\sMin", re.IGNORECASE))
    expect(sign(page, "mondhafen-spiel")).to_have_attribute("aria-pressed", "true")
    # Der Raum macht Platz, statt unter der Karte zu verschwinden.
    room, side = page.locator("#office").bounding_box(), card.bounding_box()
    assert room
    assert side
    assert room["x"] + room["width"] <= side["x"]
    card.get_by_role("button", name="Karte schließen").click()
    expect(card).to_be_hidden()
    assert errors == []


def test_the_card_names_the_commits_and_the_light_every_reason(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(84))
    light, reasons = page.locator("#closing"), page.locator("#closing-list")
    sign(page, "mondhafen-spiel").click()
    commit = card.get_by_role("listitem").filter(has_text="Greifer des Krans umgebaut")
    expect(commit).to_contain_text("14:54")
    old = r"Vor 1\sh 24\smin geschrieben, seitdem 2\sCommits\."
    expect(card).to_contain_text(re.compile(old))
    missing = card.get_by_text("Vor dem Feierabend fehlt eine neue.")
    expect(missing).to_be_visible()
    expect(light).to_have_text("PC noch nicht aus: 14 offen")
    light.click()
    for reason in (
        "Ruckler finden arbeitet noch.",
        "Alte Bilder wegräumen arbeitet noch.",
        "Das Team hat im Hauptordner einen Commit noch nicht gepusht.",
        "Grafik hat im Worktree leuchtturm 2 Änderungen noch nicht committet.",
        "Kräne steuern hat seit dem letzten Commit keine Übergabe geschrieben.",
        "Grafik hat an Karte 13 noch keine Übergabe geschrieben.",
    ):
        expect(reasons.get_by_text(reason)).to_be_visible()
    # Eine offene Seite fragte nach einer Sekunde nach, und so lange kann der Neustart dauern.
    page.goto("about:blank")
    app.stop()
    page.goto(app.demo_at(175))
    expect(light).to_have_text("PC kann aus")
    page.keyboard.press("2")
    expect(card).to_contain_text(re.compile(r"Vor 14\smin geschrieben\."))
    expect(missing).to_have_count(0)
    assert errors == []


def test_the_card_says_what_comes_next_and_when_there_is_no_task(
    page: Page, app: App, card: Locator
) -> None:
    def without_a_task(state: dict[str, Any]) -> None:
        [tester] = [
            person for person in state["bueros"][0]["personen"] if person["rolle"] == "Tester"
        ]
        tester["aufgabe"] = None

    app.demo_at(100)
    pretend(page, app, without_a_task)
    sign(page, "mondhafen-grafik").click()
    expect(card.get_by_role("heading", name="Aufgabe 13")).to_be_visible()
    expect(card.get_by_role("heading", name="Als Nächstes")).to_be_visible()
    expect(card.get_by_text("17 · Nebel über dem Wasser")).to_be_visible()
    sign(page, "mondhafen-tester").click()
    expect(card.get_by_text("Keine Aufgabe eingetragen.")).to_be_visible()
    expect(card.get_by_role("heading", name="Als Nächstes")).to_have_count(0)


def test_without_team_files_the_card_has_no_handover(page: Page, app: App, card: Locator) -> None:
    page.goto(app.demo_at(62))
    heading = card.get_by_role("heading", name="Übergabe")
    sign(page, "mondhafen-tester").click()
    expect(heading).to_be_visible()
    offices = page.get_by_role("navigation", name="Büros")
    offices.get_by_role("button", name="Vereinsseite").click()
    sign(page, "vereinsseite-startseite").click()
    expect(card.get_by_role("heading", name="Startseite umbauen")).to_be_visible()
    expect(heading).to_have_count(0)


def test_a_click_on_the_figure_opens_the_card_too(page: Page, app: App, card: Locator) -> None:
    page.goto(app.demo_at(62))
    expect(sign(page, "mondhafen-grafik")).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    page.wait_for_timeout(300)
    found = sign(page, "mondhafen-grafik").bounding_box()
    assert found
    body = found["x"] + found["width"] / 2, found["y"] + found["height"] + 35
    page.mouse.click(*body)
    expect(card.get_by_role("heading", name="Grafik")).to_be_visible()


def test_the_keyboard_opens_changes_and_closes_the_card(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    heading = card.get_by_role("heading", level=2)
    sign(page, "mondhafen-leitung").focus()
    page.keyboard.press("Enter")
    expect(heading).to_have_text("Leitung")
    expect(card.get_by_role("group")).to_be_focused()
    page.keyboard.press("4")
    expect(heading).to_have_text("Fabriken am Kai und die langen Förderbänder dahinter")
    expect(card).to_contain_text(re.compile("wartet auf dich", re.IGNORECASE))
    page.keyboard.press("9")  # So viele sind es nicht.
    page.keyboard.press("Control+1")
    expect(heading).to_have_text("Fabriken am Kai und die langen Förderbänder dahinter")
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(sign(page, "mondhafen-industrie")).to_be_focused()
    # Eine offene Liste schließt sich zuerst, die Karte bleibt.
    page.keyboard.press("2")
    page.locator("#closing").click()
    reasons = page.locator("#closing-list")
    expect(reasons).to_be_visible()
    page.keyboard.press("Escape")
    expect(reasons).to_be_hidden()
    expect(card).to_be_visible()
    assert errors == []


def test_the_keyboard_scrolls_through_every_reason(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    light, reasons = page.locator("#closing"), page.locator("#closing-list")
    last = reasons.get_by_role("listitem").last
    light.focus()
    page.keyboard.press("Enter")
    expect(reasons).to_be_visible()
    expect(last).not_to_be_in_viewport()
    page.keyboard.press("Tab")
    expect(reasons).to_be_focused()
    page.keyboard.press("End")
    expect(last).to_be_in_viewport()
    page.keyboard.press("Escape")
    expect(reasons).to_be_hidden()
    expect(light).to_be_focused()


def test_the_bar_below_names_everybody_and_opens_the_card(
    page: Page, app: App, card: Locator
) -> None:
    page.goto(app.demo_at(62))
    cells = page.locator("#loads li")
    expect(cells).to_have_count(11)
    expect(cells.first).to_contain_text(re.compile(r"Rechner\s*CPU 33\s%GPU 21\s%RAM 18,6\sGB"))
    page.locator("#loads").get_by_role("button", name="Ruckler finden").click()
    expect(card.get_by_role("heading", level=2)).to_have_text("Ruckler finden")
    page.locator("#loads").get_by_role("button", name="Vereinsseite").click()
    expect(page.get_by_role("heading", name="Vereinsseite")).to_be_visible()
    expect(card).to_be_hidden()


def test_wsl_says_what_it_is_and_codex_belongs_to_whoever_started_it(
    page: Page, app: App, card: Locator
) -> None:
    page.goto(app.demo_at(75))
    linux = page.locator("#loads li").filter(has_text="WSL").locator(".head")
    expect(linux).to_have_text("WSL")
    expect(linux).to_have_attribute("title", "Alles, was in Linux auf diesem PC läuft")
    page.locator("#loads").get_by_role("button", name="Ruckler finden").click()
    expect(card.get_by_role("row").filter(has_text="Codex")).to_contain_text(re.compile(r"\d\s%"))
    page.keyboard.press("l")
    row = page.locator("#load tr.session").filter(has_text="WSL").locator(".name")
    expect(row).to_have_attribute("title", "Alles, was in Linux auf diesem PC läuft")
    expect(page.locator("body")).not_to_contain_text("WSL (Codex)")
    page.locator("#language").get_by_text("EN", exact=True).click()
    for name in (linux, row):
        expect(name).to_have_attribute("title", "Everything running in Linux on this PC")


def test_whoever_waits_in_another_office_is_one_click_away(
    page: Page, app: App, card: Locator
) -> None:
    page.goto(app.demo_at(120))
    waiting = page.get_by_role("list", name="Wer auf dich wartet").get_by_role("button")
    expect(waiting).to_have_count(1)
    expect(waiting).to_contain_text("Soll das Foto vom Bootshaus oben stehen?")
    waiting.click()
    expect(page.get_by_role("heading", name="Vereinsseite")).to_be_visible()
    expect(card.get_by_role("heading", level=2)).to_have_text("Startseite umbauen")


def test_the_card_gives_somebody_another_role(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, "mondhafen-tester").click()
    role = card.locator(".role")
    expect(role).to_contain_text("Tester")
    change = card.get_by_role("button", name="Rolle ändern")
    change.click()
    own = card.get_by_label("Eigene Rolle")
    own.fill("Ton 1")
    own.press("2")  # Wer schreibt, wechselt nicht die Karte.
    expect(own).to_have_value("Ton 12")
    own.press("Enter")
    expect(role).to_contain_text("Ton 12")
    expect(own).to_be_hidden()
    change.click()
    page.keyboard.press("Escape")
    expect(own).to_be_hidden()
    expect(card).to_be_visible()
    change.click()
    card.get_by_role("button", name="Von selbst bestimmen").click()
    expect(role).to_contain_text("Tester")
    assert errors == []


def test_the_card_says_what_somebody_does(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, "mondhafen-tester").click()
    # `ABLAUF.md` sagt beim Tester nichts dazu. Dann gilt der eingebaute Satz.
    does = card.locator(".does")
    expect(does).to_have_text("probiert fertige Aufgaben aus und meldet Fehler")
    card.get_by_role("button", name="Rolle ändern").click()
    industry = card.get_by_role("button", name="Industrie", exact=True)
    expect(industry).to_have_accessible_description(re.compile("^baut die Fabriken am Kai.*…$"))
    expect(industry).to_have_attribute("title", re.compile("stimmt das mit der Leitung ab$"))
    industry.click()
    expect(does).to_have_text(re.compile("^baut die Fabriken am Kai.*…$"))
    expect(does).to_have_attribute("title", re.compile("stimmt das mit der Leitung ab$"))
    # Was eine erfundene Rolle macht, weiß niemand. Dann steht auch nichts da.
    card.get_by_role("button", name="Rolle ändern").click()
    card.get_by_label("Eigene Rolle").fill("Kranführung")
    card.get_by_role("button", name="Geben").click()
    expect(card.locator(".role")).to_contain_text("Kranführung")
    expect(does).to_be_hidden()
    assert errors == []


def test_the_card_says_why_a_role_was_not_taken(page: Page, app: App, card: Locator) -> None:
    page.route("**/api/personen/*/rolle", lambda route: route.fulfill(status=503))
    page.goto(app.demo_at(62))
    sign(page, "mondhafen-tester").click()
    card.get_by_role("button", name="Rolle ändern").click()
    card.get_by_role("button", name="Grafik").click()
    expect(card.get_by_text("Das ließ sich nicht speichern.")).to_be_visible()


def test_an_outage_is_named_above_and_the_old_number_keeps_its_time(
    page: Page, app: App, card: Locator
) -> None:
    def break_load(state: dict[str, Any]) -> None:
        [load] = [source for source in state["quellen"] if source["name"] == "Last"]
        load |= {"ok": False, "hinweis": "antwortet nicht", "zuletzt": "2026-12-28T14:40:00+01:00"}

    app.demo_at(62)
    pretend(page, app, break_load)
    outage = page.get_by_role("button", name="Last: antwortet nicht (Stand 14:40 Uhr)")
    expect(outage).to_be_visible()
    expect(page.locator("footer")).to_contain_text("Stand 14:40 Uhr")
    expect(page.locator("#loads li").first).to_contain_text("18,6")
    page.keyboard.press("2")
    expect(card.locator(".stale")).to_have_text("Stand 14:40 Uhr")


def exaggerate(state: dict[str, Any]) -> None:
    """Alles so lang, wie es werden kann, und von allem mehr als üblich."""
    [harbour, club] = state["bueros"]
    first = harbour["personen"][0]
    moment = first["seit"]
    message = {"zeit": "2026-12-27T10:00:00+01:00", "von": first["id"], "an": "fort"}
    amount = {"cpu": 100, "ram_mb": 999_999, "gpu": 100, "vram_mb": 99_999}
    programs = [amount | {"name": f"{LONG_WORD} {number}", "anzahl": 120} for number in range(12)]
    load = amount | {"programme": programs}
    changes = {
        "name": LONG_WORD,
        "rolle": "Hafenkranführerausbildungsverordnung 123",
        "zustand": "wartet_auf_dich",
        "satz": LONG_TEXT,
        "aufgabe": {"nr": "12", "titel": LONG_TEXT},
        "danach": LONG_TEXT,
        "fertig": [{"nr": LONG_WORD, "titel": LONG_PATH}] * 6,
        "nachrichten": [
            message | {"id": f"n{number}", "text": text[:140], "gekuerzt": True}
            for number, text in enumerate((LONG_TEXT, LONG_PATH))
        ],
        "commits_heute": [
            {"id": f"c{number}", "zeit": moment, "titel": LONG_PATH, "gekuerzt": number > 2}
            for number in range(6)
        ],
        "last": load,
        "ueberschneidungen": [{"mit": LONG_WORD, "dateien": [LONG_PATH] * 5, "weitere": 9_999}] * 2,
    }
    harbour["personen"] = [
        first | changes | {"id": f"p{number}", "tisch": None if number > 8 else first["tisch"]}
        for number in range(14)
    ]
    harbour["team"] |= {"rueckblick_ab": 100}
    harbour["rollen"] = [
        {"name": f"{LONG_WORD[:36]} {number}", "aufgabe": text, "tisch": None}
        for number, text in enumerate((LONG_TEXT, LONG_PATH, LONG_WORD) * 4, start=100)
    ]
    club["name"] = LONG_WORD
    spent = dict.fromkeys(harbour["verbrauch_heute"], 9_999_900_000)
    everybody = [
        {"person": f"p{number}", "name": LONG_WORD, "rolle": LONG_WORD, "verbrauch": spent}
        for number in range(14)
    ]
    for office in (harbour, club):
        span = {"seit": moment, "personen": everybody}
        office["verbrauch"] = dict.fromkeys(("heute", "seit_rueckblick", "sieben_tage"), span)
        office["verbrauch"]["unbekannte_modelle"] = [LONG_WORD] * 3
    state["andere_last"] = [
        load | {"name": LONG_WORD, "sitzung": f"s{number}"} for number in range(3)
    ]
    state["feierabend"] = {
        "bereit": False,
        "offen": [{"buero": club["id"], "person": None, "grund": LONG_TEXT}] * 30,
    }
    for source in state["quellen"]:
        source |= {"ok": False, "hinweis": LONG_TEXT, "zuletzt": "2026-12-27T14:40:00+01:00"}


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_protrudes_however_long_the_names_are(
    page: Page, app: App, card: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(62)
    pretend(page, app, exaggerate)
    expect(page.locator("#loads li")).to_have_count(19)
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("1")
    card.get_by_role("button", name="Rolle ändern").click()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    for bar, list_ in (("#outages", "#outage-list"), ("#closing", "#closing-list")):
        page.locator(bar).click()
        expect(page.locator(list_)).to_be_visible()
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        page.keyboard.press("Escape")
    page.keyboard.press("v")
    expect(page.locator("#spending")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_protrudes_from_the_view_of_the_load(
    page: Page, app: App, card: Locator, width: int, height: int
) -> None:
    def busy(state: dict[str, Any]) -> None:
        exaggerate(state)
        for source in state["quellen"]:
            source["ok"] = True

    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(62)
    pretend(page, app, busy)
    expect(page.locator("#loads li")).to_have_count(19)
    page.keyboard.press("l")
    expect(page.locator("#load tbody tr").first).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    for _ in ("allein", "neben der Karte"):
        for metric in ("cpu", "vram_mb"):
            field = page.locator(f"[data-metric={metric}] .field").bounding_box()
            assert field
            for x, y in ((0.02, 0.95), (0.5, 0.5), (0.99, 0.05)):
                page.mouse.move(field["x"] + field["width"] * x, field["y"] + field["height"] * y)
                assert "\n".join(page.evaluate(PROTRUDING)) == ""
        page.keyboard.press("1")
        expect(card).to_be_visible()


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("second", [62, 175])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, card: Locator, theme: str, second: int
) -> None:
    def check() -> None:
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(second))
    expect(page.locator("#loads li").first).to_contain_text("GB")
    check()
    page.keyboard.press("2")
    expect(card).to_be_visible()
    check()
    card.get_by_role("button", name="Rolle ändern").click()
    check()
    page.locator("#closing").click()
    expect(page.locator("#closing-list")).to_be_visible()
    check()
    page.keyboard.press("Escape")
    page.keyboard.press("v")
    expect(page.locator("#spending")).to_be_visible()
    check()
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.locator("#loads").get_by_role("button", name="Rechner").click()
    expect(page.locator("#load tbody tr").first).to_be_visible()
    page.locator("[data-metric=cpu] .field").click()
    check()
