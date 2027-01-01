"""Ein festes Team zusammenstellen, einen abwählen und mit einem Klick starten."""

from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_language import choose
from tests.acceptance.test_offices import SIZES, accessible, ready, tab
from tests.acceptance.test_panels import PROTRUDING, exaggerate


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#squads")


def members(view: Locator) -> Locator:
    return view.get_by_role("list", name="Wer kommt")


def row(view: Locator, role: str) -> Locator:
    return members(view).get_by_role("listitem").filter(has=view.page.get_by_text(role, exact=True))


def test_a_squad_is_put_together_and_comes_with_one_click(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    page.get_by_role("button", name="Team starten").click()
    # Alle sind da außer dem Tester und dem Prüfer. Was das Team braucht, steht über dem Knopf.
    expect(row(view, "Leitung")).to_contain_text("Ist schon da")
    expect(row(view, "Tester")).to_contain_text("Macht weiter: „Speichern und Laden prüfen“")
    expect(view).to_contain_text("Arbeitsspeicher. Frei sind")
    expect(view).to_contain_text("Vom Wochenlimit sind")

    view.get_by_role("button", name="Neues Team").click()
    name = view.get_by_role("textbox", name="Name")
    expect(name).to_be_focused()
    view.get_by_role("button", name="Speichern").click()
    expect(name).to_be_focused()  # Ohne Namen speichert der Browser nicht.
    name.fill("Abendschicht")
    for role in ("Grafik", "Tester", "Prüfer"):
        view.get_by_role("checkbox", name=role).check()
    view.get_by_role("textbox", name="Erster Auftrag für Tester").fill("Prüf den Kran")
    view.get_by_role("button", name="Speichern").click()
    expect(view.get_by_role("heading", name="Abendschicht")).to_be_visible()
    expect(row(view, "Tester")).to_contain_text("Erster Auftrag: Prüf den Kran")

    # Heute ohne Prüfer. Das Team bleibt, wie es ist.
    view.get_by_role("checkbox", name="Prüfer").uncheck()
    view.get_by_role("button", name="Eine Session starten").click()
    expect(view.get_by_role("heading", name="„Abendschicht“ ist da")).to_be_visible()
    expect(members(view).get_by_role("listitem")).to_have_count(1)
    expect(row(view, "Tester")).to_contain_text("Ist da")
    view.get_by_role("button", name="Fertig").click()
    expect(view.get_by_role("checkbox", name="Prüfer")).to_be_checked()
    expect(row(view, "Tester")).to_contain_text("Ist schon da")
    expect(view.get_by_role("button", name="Abendschicht")).to_contain_text("3 Rollen")

    # Löschen fragt nach, und wer woanders hinklickt, meint nein.
    view.get_by_role("button", name="Löschen", exact=True).click()
    really = view.get_by_role("button", name="Wirklich löschen?")
    expect(really).to_be_focused()
    page.keyboard.press("Tab")
    expect(really).to_have_count(0)
    view.get_by_role("button", name="Löschen", exact=True).click()
    really.click()
    expect(view.get_by_role("button", name="Abendschicht")).to_have_count(0)
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    assert errors == []


def test_a_squad_goes_to_another_office_which_offers_the_missing_roles(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    page.get_by_role("button", name="Team starten").click()
    view.get_by_role("button", name="Kopieren").click()
    expect(view.get_by_role("status")).to_have_text("Kopiert nach Vereinsseite.")
    tab(page, "Vereinsseite").click()
    page.get_by_role("button", name="Team starten").click()
    industry = row(view, "Leveldesign")
    expect(industry).to_contain_text("Diese Rolle gibt es hier nicht")
    expect(industry.get_by_role("checkbox")).to_be_disabled()
    view.get_by_role("button", name="Leveldesign in diesem Büro dazunehmen").click()
    expect(industry.get_by_role("checkbox")).to_be_checked()
    assert errors == []


def alone(state: dict[str, Any]) -> None:
    """Niemand ist da, und ein Team gibt es schon."""
    for person in state["bueros"][0]["personen"]:
        person["zustand"] = "weg"


def without_squads(state: dict[str, Any]) -> None:
    alone(state)
    state["bueros"][0]["teams"] = []


def half_there(state: dict[str, Any]) -> None:
    def one(role: str, stand: str, why: str | None = None) -> dict[str, object]:
        return {"rolle": role, "stand": stand, "grund": why, "neu_begonnen": stand == "da"}

    why = "Claude Code ist auf diesem Rechner nicht zu finden. " * 3
    rows = [one("Leitung", "da"), one("Coder", "gescheitert", why), one("Grafik", "startet")]
    rows += [one("Leveldesign", "wartet"), one("Tester", "still")]
    state["bueros"][0]["teamstart"] = {"name": "Alle", "laeuft": True, "mitglieder": rows}


COVERED = """() => {
  const big = document.querySelector("#squads-middle").getBoundingClientRect();
  const signs = [...document.querySelectorAll("#office .people li:not([hidden]) button")];
  const covered = ({ left, right, top, bottom }) =>
    left < big.right && right > big.left && top < big.bottom && bottom > big.top;
  const under = signs.filter((sign) => covered(sign.getBoundingClientRect()));
  return under.map((sign) => sign.textContent);
}"""
"""Schilder, die der große Knopf verdeckt."""


def test_in_an_empty_office_the_button_stands_in_the_middle(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    app.demo_at(82)
    pretend(page, app, without_squads)
    middle = page.locator("#squads-middle")
    expect(middle).to_contain_text("Team zusammenstellen")
    middle.click()
    expect(view.get_by_role("textbox", name="Name")).to_have_value("Alle")
    expect(view.get_by_role("button", name="Dieses Team merken")).to_be_visible()
    expect(view.get_by_role("checkbox", checked=True)).to_have_count(7)
    assert errors == []


@SIZES
@pytest.mark.parametrize("language", ["DE", "EN"])
@pytest.mark.parametrize("change", [alone, half_there])
def test_the_view_is_tidy_and_accessible(
    page: Page, app: App, width: int, height: int, language: str, change: Any
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(82)
    pretend(page, app, change)
    if language == "EN":  # Deutsch ist schon gewählt.
        choose(page, language)
    caller = page.locator("#squads-middle" if change is alone else "#squads-bar")
    expect(caller).to_be_visible()
    ready(page)
    assert page.evaluate(PROTRUDING) == []
    if change is alone:
        assert page.evaluate(COVERED) == []
    accessible(page)
    caller.click()
    expect(page.locator("#squads .team-roles:visible li").first).to_be_visible()
    ready(page)
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
    if change is alone:
        page.locator("#squads .handles button").first.click()
        expect(page.locator("#squads textarea").first).to_be_visible()
        assert page.evaluate(PROTRUDING) == []
        accessible(page)


def crowded(state: dict[str, Any]) -> None:
    exaggerate(state)
    half_there(state)


@SIZES
@pytest.mark.parametrize("change", [exaggerate, crowded])
def test_whoever_waits_keeps_a_readable_place_beside_the_button(
    page: Page, app: App, width: int, height: int, change: Any
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(82)
    pretend(page, app, change)
    waiting = page.locator("#waiting li:visible")
    for language in ("EN", "DE"):
        choose(page, language)
        ready(page)
        expect(page.locator("#squads-bar")).to_be_visible()
        expect(waiting).to_have_count(3 if width > 1400 else 1)
        assert page.evaluate(PROTRUDING) == []
    page.locator("#squads-bar").click()
    expect(page.locator("#squads")).to_be_visible()
    ready(page)
    assert page.evaluate(PROTRUDING) == []


def test_whoever_left_a_handover_goes_on_without_a_message(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(1))  # Es ist noch niemand da.
    page.get_by_role("button", name="Team starten").first.click()
    view.get_by_role("button", name="Neues Team").click()
    view.get_by_role("textbox", name="Name").fill("Frühschicht")
    for role in ("Leitung", "Coder", "Leveldesign"):
        view.get_by_role("checkbox", name=role).check()
    view.get_by_role("button", name="Speichern").click()
    expect(row(view, "Leitung")).to_contain_text("Wartet auf dich")
    for role in ("Coder", "Leveldesign"):
        expect(row(view, role)).to_contain_text("Macht weiter, Übergabe von")
    view.get_by_role("button", name="3 Sessions starten").click()
    expect(view.get_by_role("heading", name="„Frühschicht“ ist da")).to_be_visible()
    page.keyboard.press("Escape")

    # Zwei sind schon dran, die dritte wartet auf den Nutzer. Geschrieben hat er niemandem.
    people = page.locator("#office .people li:not([hidden])")
    expect(people.filter(has_text="Liest die Übergabe")).to_have_count(2)
    expect(people.filter(has_text="Leitung")).not_to_contain_text("Übergabe")
    assert errors == []
