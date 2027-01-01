"""„Zusammenführen“ an der geprüften Karte und in der Git-Ansicht (Spec 3.4)."""

import re

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_kanban import PROTRUDING, card
from tests.acceptance.test_offices import accessible

SMOOTH, CLASHING = 9, 8
ARRIVES = 30_000
"""Millisekunden. Das Büro fragt Git nur alle paar Sekunden, auf einem vollen Rechner später."""


@pytest.fixture
def part(page: Page) -> Locator:
    return page.locator("#tasks .merge-part")


def opened(page: Page, app: App, number: int, *arguments: str) -> None:
    page.goto(app.start("--vorfuehrung", "--zeit", "108", *arguments))
    page.get_by_role("button", name=re.compile("^(Aufgaben|Tasks)$")).click()
    card(page, number).locator(".card-title").click()


def tidy(page: Page) -> None:
    """Nichts steht über den Rand, und jeder kann es bedienen."""
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)


def test_a_checked_card_is_merged_with_one_click(
    page: Page, app: App, part: Locator, errors: list[str]
) -> None:
    opened(page, app, SMOOTH)
    expect(part).to_contain_text("karte-9-container ist bereit")
    tidy(page)
    part.get_by_role("button", name="Zusammenführen").click()
    expect(part.get_by_role("status")).to_have_text(
        re.compile("Zusammengeführt mit Commit [0-9a-f]{8}"), timeout=ARRIVES
    )
    expect(part.locator("pre")).to_contain_text("3 Szenen, 0 Fehler")
    commit = part.get_by_role("status").inner_text().split()[-1].rstrip(".")
    detail = page.locator("#tasks .detail")
    expect(detail.locator(".where").first).to_contain_text("Fertig")
    detail.locator(".history summary").click()
    # Kurz danach sieht das Büro selbst in Git nach und trägt darüber ein, dass der Stand ankam.
    expect(detail.locator(".history li")).to_contain_text(
        ["ist im Hauptbranch", commit], timeout=ARRIVES
    )
    tidy(page)

    # Auch die Git-Ansicht kennt ihn: Der Branch kann weg, und der Commit steht im Verlauf.
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    page.locator(".on-wall.screen").click()
    view = page.locator("#git")
    expect(view.locator(".group.fertig")).to_contain_text("karte-9-container")
    expect(view.locator(".log")).to_contain_text("Karte 9: Container in vier Farben")
    assert errors == []


def test_a_conflict_names_the_files_and_merges_nothing(
    page: Page, app: App, part: Locator, errors: list[str]
) -> None:
    opened(page, app, CLASHING)
    part.get_by_role("button", name="Zusammenführen").click()
    expect(part.get_by_role("status")).to_contain_text(
        "Es ist nichts zusammengeführt", timeout=ARRIVES
    )
    expect(part.locator("li")).to_have_text(["game/hafen/kai.gd", "game/schiffe/steuerung.gd"])
    expect(part.get_by_role("button", name="Noch einmal versuchen")).to_be_visible()
    tidy(page)
    assert errors == []


def test_while_it_runs_the_user_can_watch_and_cancel(page: Page, app: App, part: Locator) -> None:
    """Der Server ist hier nachgestellt: Sonst wäre der Schritt vorbei, bevor der Test hinsieht."""
    opened(page, app, SMOOTH)
    expect(part.get_by_role("button", name="Zusammenführen")).to_be_visible()
    run: dict[str, object] = {
        "branch": "karte-9-container",
        "schritt": "prueft",
        "versuch": 2,
        "ergebnis": None,
        "satz": None,
        "dateien": [],
        "weitere": 0,
        "ausgabe": "Szene hafen.tscn: gut",
        "hauptordner": None,
    }
    offer = {
        "branch": "karte-9-container",
        "fehlt": None,
        "seite": None,
        "pruefbefehl": "godot",
        "commit": None,
        "lauf": run,
    }

    def answer(route: Route) -> None:
        if route.request.method == "GET":
            route.fulfill(json=offer)
        elif route.request.url.endswith("abbrechen"):
            run.update(schritt=None, ergebnis="abgebrochen", satz="Abgebrochen.")
            route.fulfill(status=204)
        else:
            route.fulfill(status=204)

    page.route("**/zusammenfuehren**", answer)
    page.route("**/zusammenfuehren/abbrechen", answer)
    part.get_by_role("button", name="Zusammenführen").click()
    expect(part.get_by_role("status")).to_contain_text("Der Prüfbefehl läuft … Versuch 2")
    expect(part.locator("pre")).to_have_text("Szene hafen.tscn: gut")
    stop = part.get_by_role("button", name="Abbrechen")
    expect(stop).to_be_focused()
    tidy(page)
    stop.click()
    expect(part.get_by_role("status")).to_have_text("Abgebrochen.")
    expect(stop).to_be_hidden()
    expect(part.get_by_role("button", name="Noch einmal versuchen")).to_be_visible()


def test_without_a_check_it_asks_first(page: Page, app: App, part: Locator) -> None:
    opened(page, app, SMOOTH)
    expect(part).to_be_visible()
    token = page.locator('meta[name="kennzeichen"]').get_attribute("content") or ""
    answer = page.request.post(
        f"{app.url}/api/bueros/mondhafen/einstellungen/pruefbefehl",
        data={"wert": ""},
        headers={"X-Officorama-Kennzeichen": token, "Origin": app.url},
    )
    assert answer.ok, answer.text()
    part.get_by_role("button", name="Zusammenführen").click()
    expect(part.get_by_role("alert")).to_contain_text("kein Prüfbefehl")
    tidy(page)
    part.get_by_role("button", name="Lieber nicht").click()
    expect(part.get_by_role("alert")).to_be_hidden()
    part.get_by_role("button", name="Zusammenführen").click()
    part.get_by_role("button", name="Ohne Prüfung zusammenführen").click()
    expect(part.get_by_role("status")).to_contain_text(
        "Zusammengeführt mit Commit", timeout=ARRIVES
    )


def test_at_the_branch_it_works_too_or_says_what_is_missing(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(108))
    page.locator(".on-wall.screen").click()
    waiting = page.locator("#git .group.wartet > ul > li")
    early = waiting.filter(has=page.get_by_text("nebel", exact=True))
    early.get_by_role("button", name="Zusammenführen").click()
    expect(early.get_by_text("Karte 17 ist noch nicht mit „gut“ geprüft")).to_have_count(1)
    clashing = waiting.filter(has=page.get_by_text("karte-8-anlegen", exact=True))
    clashing.get_by_role("button", name="Zusammenführen").click()
    expect(clashing.locator(".merge-part li")).to_have_count(2, timeout=ARRIVES)
    tidy(page)
    smooth = waiting.filter(has=page.get_by_text("karte-9-container", exact=True))
    smooth.get_by_role("button", name="Zusammenführen").click()
    done = page.locator("#git .group.fertig")
    expect(done).to_contain_text("karte-9-container", timeout=ARRIVES)
    # Ein Klick ohne „gut“ ist abgelehnt; das meldet der Browser selbst.
    assert [each for each in errors if "409" not in each] == []


def test_it_speaks_english_as_well(page: Page, app: App, part: Locator) -> None:
    opened(page, app, CLASHING, "--sprache", "en")
    part.get_by_role("button", name="Merge").click()
    expect(part.get_by_role("status")).to_contain_text("Nothing was merged", timeout=ARRIVES)
