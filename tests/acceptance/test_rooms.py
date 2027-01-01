"""Jedes Büro sieht aus wie sein Projekt: An den Tischen sitzen die Rollen, die es dort gibt."""

import json
from pathlib import Path
from typing import Any

from playwright.sync_api import Page, expect

from tests.acceptance.conftest import App, pretend

SOMEBODY = "Hier jemanden starten"
CLUB = {
    "Leitung": ("leitung", "leitung"),
    "Programmierung": ("spiel", "programmierung"),
    "Gestaltung": ("grafik", "gestaltung"),
    "Test": ("industrie", "tester"),
    "Prüfer": (None, None),
    "Regatten": ("performance", "texte"),
}
"""Je Rolle ihr Platz und was darauf steht."""


def office(page: Page, name: str) -> dict[str, Any]:
    state = page.evaluate("fetch('/api/stand').then((answer) => answer.json())")
    return next(each for each in state["bueros"] if each["name"] == name)


def desks(room: dict[str, Any]) -> dict[str, tuple[str | None, str | None]]:
    return {role["name"]: (role["tisch"], role["ausstattung"]) for role in room["rollen"]}


def show(page: Page, name: str) -> None:
    page.get_by_role("navigation", name="Büros").get_by_role("button", name=name).click()
    expect(page.locator("#office h2")).to_have_text(name)


def set_up_team(page: Page) -> None:
    """Der Vorschlag für eine Webseite und eine eigene Rolle mit Büchern auf dem Tisch."""
    page.get_by_role("button", name="Team einrichten …").click()
    view = page.locator("#founding")
    view.get_by_role("textbox", name="Eigene Rolle").fill("Regatten")
    view.get_by_role("textbox", name="Was sie macht").fill("pflegt die Termine")
    view.get_by_role("button", name="Dazu").click()
    outfit = view.get_by_role("combobox", name="Auf dem Tisch von Regatten")
    outfit.select_option("Bücher und Manuskript")
    view.get_by_role("button", name="Team einrichten", exact=True).click()
    view.get_by_role("button", name="Zum Büro").click()


def test_the_game_and_the_website_each_have_their_own_room(page: Page, app: App) -> None:
    errors: list[str] = []
    page.on("pageerror", lambda error: errors.append(error.message))
    page.goto(app.demo_at(62))
    free = page.get_by_role("list", name="Leere Tische").get_by_role("button")
    game = [SOMEBODY] * 3
    show(page, "Mondhafen")
    expect(free).to_have_count(3)
    before = office(page, "Mondhafen")
    assert before["renderplatz"]
    assert len(before["godot"]) == 2
    assert desks(before) == {
        **{role: (role.lower(), role.lower()) for role in
           ("Leitung", "Grafik", "Performance", "Tester")},
        "Coder": ("spiel", "spiel"), "Leveldesign": ("industrie", "industrie"),
        "Prüfer": (None, None),
    }  # fmt: skip

    # Ohne Team gelten die vorgeschlagenen Rollen, und nur die Leitung hat schon ihren Tisch.
    # Render- und Testplätze gibt es dort nicht.
    show(page, "Vereinsseite")
    alone = [f"{SOMEBODY}: Leitung", *[SOMEBODY] * 6]
    expect(free).to_have_count(7)
    assert [each.get_attribute("aria-label") for each in free.all()] == alone
    club = office(page, "Vereinsseite")
    assert (club["renderplatz"], club["godot"]) == (False, [])

    set_up_team(page)
    named = ("Leitung", "Programmierung", "Gestaltung", "Test", "Regatten")
    expect(free.nth(4)).to_have_accessible_name(f"{SOMEBODY}: Regatten")
    shown = [each.get_attribute("aria-label") for each in free.all()]
    assert shown == [*(f"{SOMEBODY}: {role}" for role in named), *[SOMEBODY] * 2]
    assert desks(office(page, "Vereinsseite")) == CLUB

    for _ in range(2):
        show(page, "Mondhafen")
        expect(free).to_have_count(3)
        assert [each.get_attribute("aria-label") for each in free.all()] == game
        assert desks(office(page, "Mondhafen")) == desks(before)
        show(page, "Vereinsseite")
        expect(free).to_have_count(7)
        assert desks(office(page, "Vereinsseite")) == CLUB
    assert errors == []


def test_a_desk_gets_its_role_even_if_nothing_else_is_new(page: Page, app: App) -> None:
    """Gleich nach dem Eröffnen kann das Team eine Runde früher da sein als seine Plätze."""
    app.demo_at(82)
    desks = {"Leitung": "leitung", "Programmierung": "tester"}

    def seated(state: dict[str, Any], places: dict[str, str]) -> None:
        state["bueros"] = [each for each in state["bueros"] if each["name"] == "Vereinsseite"]
        for role in state["bueros"][0]["rollen"]:
            role["tisch"] = places.get(role["name"])

    pretend(page, app, lambda state: seated(state, {}), lambda state: seated(state, desks))
    free = page.get_by_role("list", name="Leere Tische")
    for role in desks:
        expect(free.get_by_role("button", name=f"{SOMEBODY}: {role}", exact=True)).to_be_visible()


def test_after_a_restart_everybody_still_has_the_same_desk(
    page: Page, app: App, tmp_path: Path
) -> None:
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Ruderverein"
    folder.mkdir()
    (folder / "package.json").write_bytes(b"{}")
    page.goto(app.start())
    page.locator("#empty").get_by_label("Pfad des Ordners").fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#office h2")).to_have_text("Ruderverein")
    set_up_team(page)
    first = page.get_by_role("button", name=f"{SOMEBODY}: Programmierung", exact=True)
    expect(first).to_be_visible()
    assert desks(office(page, "Ruderverein")) == CLUB

    app.stop()
    # Eine neue Rolle: Sie bekommt einen freien Tisch, alle anderen behalten ihren.
    rules = folder / "docs" / "team" / "ABLAUF.md"
    rules.parent.mkdir(parents=True)
    rules.write_text("| Rolle | Aufgabe |\n| --- | --- |\n| Ton | macht Klänge |\n", "utf-8")
    page.goto(app.start())
    page.get_by_role("button", name="Team", exact=True).click()
    page.locator("#crew").get_by_role("button", name="Übernehmen", exact=True).click()
    page.keyboard.press("Escape")
    new = page.get_by_role("button", name=f"{SOMEBODY}: Ton", exact=True)
    expect(new).to_be_visible()
    assert desks(office(page, "Ruderverein")) == {**CLUB, "Ton": ("tester", "ton")}
    own = tmp_path / "Nutzer" / "Officorama"
    [places] = json.loads((own / "plaetze.json").read_text(encoding="utf-8")).values()
    assert places == {
        role: desk for role, (desk, _) in {**CLUB, "Ton": ("tester", "")}.items() if desk
    }
