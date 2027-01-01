"""Wer in der Vorführung für wen arbeitet: über die Schnittstelle, im Raum, auf seiner Karte."""

import re
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Page, expect

from tests.acceptance.conftest import App, drawn, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LANTERNS = '[data-helper="codex-laternen"]'
PERFORMANCE = '[data-person="mondhafen-performance"] .tag'


def fetched(page: Page, path: str) -> tuple[int, Any]:
    status, answer = page.evaluate(
        """async (path) => {
            const answer = await fetch(path);
            return [answer.status, await answer.json()];
        }""",
        f"/api/{path}",
    )
    return status, answer


def test_the_page_learns_who_works_for_whom(page: Page, app: App) -> None:
    page.goto(app.demo_at(70))
    status, state = fetched(page, "stand")
    assert status == 200
    [harbour] = [office for office in state["bueros"] if office["id"] == "mondhafen"]
    helpers = {
        helper["id"]: (person["id"], helper["art"], helper["stand"])
        for person in harbour["personen"]
        for helper in person["helfer"]
    }
    assert helpers == {
        "codex-laternen": ("mondhafen-performance", "codex", "arbeitet"),
        "probe-greifer": ("mondhafen-spiel", "unteragent", "arbeitet"),
        "suche-kiste": ("mondhafen-spiel", "unteragent", "fertig"),
    }
    assert {each["id"]: each["stand"] for each in harbour["gaeste"]} == {
        "codex-wasser": "arbeitet",
        "codex-moewen": "abgebrochen",
    }

    status, lanterns = fetched(page, "helfer/codex-laternen")
    assert (status, lanterns["stand"], lanterns["ergebnis"]) == (200, "arbeitet", "")
    assert lanterns["ganzer_auftrag"].startswith("Fasse die Lichter der Laternen je Straße")
    assert lanterns["ganzer_auftrag"].endswith("Miss vorher und nachher die Bildrate.")
    assert lanterns["modell"] == {"kennung": "gpt-5.6-codex", "aufwand": "high"}

    status, search = fetched(page, "helfer/suche-kiste")
    assert (status, search["stand"], search["taetigkeit"]) == (200, "fertig", "nichts")
    assert search["ergebnis"].startswith("Drei Stellen: beim Drehen")
    assert search["modell"]["kennung"] == "claude-haiku-5-5"


def test_a_helper_nobody_knows_is_not_found(page: Page, app: App) -> None:
    page.goto(app.demo_at(70))
    status, answer = fetched(page, "helfer/gibt-es-nicht")
    assert (status, answer["detail"]) == (404, "Diesen Helfer kennt das Büro nicht mehr.")


def _of(state: dict[str, Any], person: str) -> dict[str, Any]:
    [found] = [
        each for office in state["bueros"] for each in office["personen"] if each["id"] == person
    ]
    return found


def test_codex_comes_works_shows_its_card_and_goes(page: Page, app: App) -> None:
    app.demo_at(70)
    codex: dict[str, Any] = {}

    def not_yet(state: dict[str, Any]) -> None:
        [codex["helfer"]] = _of(state, "mondhafen-performance")["helfer"]
        _of(state, "mondhafen-performance")["helfer"] = []

    def there(state: dict[str, Any]) -> None:
        _of(state, "mondhafen-performance")["helfer"] = [codex["helfer"]]

    pretend(page, app, not_yet, there)
    # Er kommt zur Tür herein und setzt sich zu der Person, für die er arbeitet.
    sign = page.locator(f"{LANTERNS} button")
    expect(sign).to_have_text("Codex")
    page.wait_for_timeout(5000)
    sign.click()
    card = page.locator("#helper")
    expect(card.locator("h2")).to_have_text("Codex")
    expect(card).to_contain_text("Miss vorher und nachher die Bildrate.")
    expect(card).to_contain_text("gpt-5.6-codex, high")
    expect(card).to_contain_text("Noch keines, er arbeitet noch.")
    expect(card).to_contain_text("„Hold“ gibt es hier nicht")
    expect(card.locator("textarea")).to_have_count(0)

    # Der Knopf führt zu der Person, und von dort eine Zeile zurück.
    card.get_by_role("button", name="Arbeitet für Ruckler finden").click()
    expect(card).to_be_hidden()
    line = page.locator("#card .helpers button")
    expect(line).to_contain_text("Codex arbeitet seit")
    expect(line).to_contain_text("Fasse die Lichter der Laternen je Straße zusammen.")
    line.click()
    expect(card).to_be_visible()
    expect(page.locator("#card")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(sign).to_be_focused()

    # Ist er fertig, legt er sein Ergebnis hin und geht. Der nächste Strom bringt den neuen Stand.
    codex["helfer"] |= {"stand": "fertig", "beendet": codex["helfer"]["seit"], "satz": ""}
    expect(sign).to_have_count(0, timeout=20_000)
    page.locator(PERFORMANCE).click()
    expect(line).to_contain_text("Codex fertig")


def test_the_result_is_on_the_card_once_a_helper_is_done(page: Page, app: App) -> None:
    page.goto(app.demo_at(70))
    page.locator('[data-person="mondhafen-spiel"] .tag').click()
    page.locator("#card .helpers button", has_text="Explore fertig").click()
    card = page.locator("#helper")
    expect(card).to_contain_text("Drei Stellen: beim Drehen")
    expect(card).to_contain_text("Haiku 5.5")
    expect(card).to_contain_text("Er läuft nicht mehr.")
    # Er hat kein Schild mehr im Raum: Die Tastatur geht zu der Person, für die er arbeitete.
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(page.locator('[data-person="mondhafen-spiel"] .tag')).to_be_focused()


def test_a_guest_sits_at_a_free_desk_and_the_bar_names_helpers_with_their_person(
    page: Page, app: App
) -> None:
    page.goto(app.demo_at(70))
    page.locator('[data-helper="codex-wasser"] button').click()
    expect(page.locator("#helper")).to_contain_text("Wer ihn geschickt hat, ist nicht bekannt.")
    cell = page.locator('#loads [data-key="person:mondhafen-performance"]')
    expect(cell.locator("small")).to_have_text("Codex")
    expect(page.locator("#loads .other .head", has_text="Codex")).to_have_count(0)


def test_helpers_leave_room_for_the_end_of_the_conversation(page: Page, app: App) -> None:
    page.set_viewport_size({"width": 1440, "height": 900})
    page.goto(app.demo_at(72))
    page.locator(PERFORMANCE).click()
    card = page.locator("#card")
    expect(card.locator(".helpers button")).to_have_count(1)
    expect(card.get_by_text("Ich fasse sie je Straße zusammen.")).to_be_in_viewport(ratio=1)


def test_a_guest_gives_way_when_the_user_fills_every_free_desk(page: Page, app: App) -> None:
    page.goto(app.demo_at(70))
    guest = page.locator('[data-helper="codex-wasser"] button')
    empty = page.get_by_role("list", name="Leere Tische").get_by_role("button")
    expect(guest).to_be_visible()
    drawn(page)
    before = guest.bounding_box()
    # Auch der Tisch, an dem er sitzt, steht dem Nutzer offen.
    expect(empty).to_have_count(3)
    for left, template in (
        (2, "Ideen sammeln"),
        (1, "Projekt durchsehen"),
        (0, "Erklär mir den Stand"),
    ):
        empty.last.click()
        dialog = page.get_by_role("group", name="Jemanden starten")
        dialog.locator(".templates").get_by_role("button", name=template).click()
        dialog.get_by_role("button", name="Neu beginnen").click()
        expect(empty).to_have_count(left)
    # Er bleibt im Raum und setzt sich in die Ecke.
    page.wait_for_timeout(6000)
    after = guest.bounding_box()
    assert before is not None
    assert after is not None
    assert abs(after["x"] - before["x"]) + abs(after["y"] - before["y"]) > 60


def test_more_than_three_helpers_are_counted_on_a_sign(page: Page, app: App) -> None:
    app.demo_at(70)

    def five(state: dict[str, Any]) -> None:
        person = _of(state, "mondhafen-performance")
        [codex] = person["helfer"]
        person["helfer"] = [codex | {"id": f"viele-{number}"} for number in range(5)]

    later: list[dict[str, Any]] = []

    def remember(state: dict[str, Any]) -> None:
        later.extend(_of(state, "mondhafen-performance")["helfer"])

    pretend(page, app, five, remember)
    expect(page.locator("[data-helper^=viele-]")).to_have_count(3)
    more = page.locator(".aides .crowd button")
    expect(more).to_have_text("+2")
    expect(more).to_have_attribute("aria-label", "2 weitere Helfer")
    # Gleich viele, aber andere: Das Schild nennt die neuen.
    later[4] |= {"auftrag": "Zähle die Möwen"}
    expect(more).to_have_attribute("title", re.compile("Zähle die Möwen"), timeout=20_000)
    more.click()
    expect(page.locator("#card .helpers button")).to_have_count(5)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_has_no_complaint_about_helpers(page: Page, app: App, theme: Any) -> None:
    page.emulate_media(color_scheme=theme)
    page.goto(app.demo_at(80))
    for opened in (f"{LANTERNS} button", PERFORMANCE):
        page.locator(opened).click()
        shown = page.locator("#helper, #card").filter(visible=True)
        expect(shown).to_be_visible()
        expect(shown).not_to_contain_text("Noch nicht bekannt.")
        assert page.evaluate(PROTRUDING) == []
        results = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert results.violations_count == 0, results.generate_report()
