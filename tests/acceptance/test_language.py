"""Deutsch und Englisch: umschalten, ohne dass etwas verloren geht, und die Wahl bleibt."""

import json
import re
from itertools import pairwise
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Page, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_panels import PROTRUDING, exaggerate, sign

WALL = {
    "DE": ["Fragen", "Ideen", "Nächstes", "In Arbeit", "Prüfen", "Fertig"],
    "EN": ["Asked", "Ideas", "Next", "Doing", "Review", "Done"],
}
SIZES = pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])


def choose(page: Page, language: str) -> None:
    with page.expect_response("**/api/sprache") as answer:
        page.locator("#language").get_by_text(language, exact=True).click()
    assert answer.value.status == 200


def test_the_choice_counts_at_once_and_stays(
    page: Page, app: App, tmp_path: Path, errors: list[str]
) -> None:
    app.home = tmp_path
    page.goto(app.start())
    status, html = page.locator("#connection"), page.locator("html")
    # Beim ersten Start gilt die Sprache des Systems. Kennt das Programm sie nicht, ist es Englisch.
    expect(status).to_have_text("Connected")
    expect(html).to_have_attribute("lang", "en")
    page.evaluate("window.before = true")
    choose(page, "DE")
    expect(status).to_have_text("Verbunden")
    expect(html).to_have_attribute("lang", "de")
    assert page.evaluate("window.before")  # Ohne Neuladen.
    settings = json.loads((tmp_path / "Officorama" / "einstellungen.json").read_text("utf-8"))
    assert settings == {"sprache": "de"}
    page.reload()
    expect(status).to_have_text("Verbunden")
    expect(page.locator("#language").get_by_role("radio", name="Deutsch")).to_be_checked()
    # Eine offene Seite fragte nach einer Sekunde nach, und so lange kann der Neustart dauern.
    page.goto("about:blank")
    app.stop()
    page.goto(app.start())
    expect(status).to_have_text("Verbunden")
    assert errors == []


def test_the_open_card_and_a_draft_survive_the_change(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    card, reasons = page.locator("#card"), page.locator("#closing-list")
    waiting = page.locator("[data-person=mondhafen-industrie]")
    expect(waiting).to_contain_text("wartet auf dich")
    sign(page, "mondhafen-spiel").click()
    draft = card.get_by_label("Nachricht schreiben")
    draft.fill("Bitte zuerst den Greifer")
    message = card.get_by_role("button", name="von Tester")
    message.click()
    expect(card.locator(".body")).to_contain_text("So stellst du es nach:")
    choose(page, "EN")
    expect(waiting).to_contain_text("waiting for you")
    expect(page.locator("#closing")).to_have_text("Keep the PC on: 16 open")
    expect(page.locator("#clock")).to_have_text("15:02")
    expect(page.locator("#for-you")).to_have_attribute(
        "title", "Everything in your offices that is waiting for you (key F)"
    )
    expect(page).to_have_title(re.compile(r"^● 2 are waiting for you, 2 questions"))
    # Was Menschen und Sitzungen schrieben, bleibt, wie es ist.
    expect(card.get_by_role("heading", level=2)).to_have_text("Kräne steuern")
    expect(card).to_contain_text("Prüft den Greifer über dem Wasser")
    expect(card.locator("textarea")).to_have_value("Bitte zuerst den Greifer")
    message = card.get_by_role("button", name="from Tester")
    expect(message).to_have_attribute("aria-expanded", "true")
    expect(card.locator(".body")).to_contain_text("So stellst du es nach:")
    # Auch was der Server sagt, kommt gleich in der neuen Sprache.
    page.locator("#closing").click()
    expect(reasons).to_contain_text("Ruckler finden is still working.")
    expect(reasons).to_contain_text("Grafik has not written a handover on card 13 yet.")
    page.keyboard.press("Escape")
    choose(page, "DE")
    expect(waiting).to_contain_text("wartet auf dich")
    expect(draft).to_have_value("Bitte zuerst den Greifer")
    page.locator("#closing").click()
    expect(reasons).to_contain_text("Ruckler finden arbeitet noch.")
    assert errors == []


def test_what_was_not_on_the_page_changes_too(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    choose(page, "EN")
    for left in (1, 0):
        page.locator("#edit").click()
        page.get_by_role("button", name="Take off the list").click()
        expect(page.locator("#tabs li")).to_have_count(left)
    welcome = page.locator("#empty")
    expect(welcome.get_by_role("heading", name="Open your first office")).to_be_visible()
    expect(welcome.get_by_label("Or paste a path")).to_be_visible()
    expect(welcome.get_by_role("button", name="Open", exact=True)).to_be_visible()
    assert errors == []


def test_what_could_not_be_remembered_still_counts_and_is_said(page: Page, app: App) -> None:
    said = {"detail": "The language is set for now, but could not be remembered."}
    page.route("**/api/sprache", lambda route: route.fulfill(status=503, json=said))
    page.goto(app.demo_at(62))
    page.locator("#language").get_by_text("EN", exact=True).click()
    expect(page.locator("#steered")).to_have_text(said["detail"])
    expect(page.locator("#connection")).to_have_text("Connected")


@SIZES
def test_the_bars_have_room_for_both_languages(
    page: Page, app: App, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(62)
    pretend(page, app, exaggerate)
    for language in ("EN", "DE"):
        choose(page, language)
        page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        page.keyboard.press("f")
        expect(page.locator("#for-you-list")).to_be_visible()
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        page.keyboard.press("Escape")


def test_a_pretended_state_keeps_the_chosen_language(page: Page, app: App) -> None:
    """Der Strom reißt in `pretend` immer wieder ab, und jedes Mal kommt der ganze Stand neu."""
    app.demo_at(62)
    pretend(page, app, lambda _: None)
    for language in ("EN", "DE"):
        choose(page, language)
        for _ in range(2):  # Der erste kann schon vor dem Klick unterwegs gewesen sein.
            with page.expect_response("**/api/strom"):
                pass
        expect(page.locator("html")).to_have_attribute("lang", language.lower())


@SIZES
def test_what_hangs_on_the_wall_fits_in_both_languages(
    page: Page, app: App, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    for language in ("EN", "DE"):
        choose(page, language)
        page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
        page.wait_for_timeout(200)
        cut = page.locator("#office .on-wall:not(.plate):visible").evaluate_all(
            "(all) => all.filter((one) => one.scrollWidth > one.clientWidth"
            " || one.classList.contains('cut')).map((one) => one.textContent)"
        )
        assert cut == [], language
        titles = page.locator("#office .column:visible")
        if titles.count():
            assert titles.all_text_contents() == WALL[language]
            # Auch zwischen zweien bleibt etwas frei, sonst lesen sie sich wie ein Wort.
            ends = titles.evaluate_all(
                """(all) => all.map((one) => {
                    const range = document.createRange();
                    range.selectNodeContents(one);
                    const { left, right } = range.getBoundingClientRect();
                    return [left, right];
                })"""
            )
            gaps = [round(after[0] - before[1], 1) for before, after in pairwise(ends)]
            assert min(gaps) >= 3, (language, gaps)


def test_the_english_page_is_accessible(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    choose(page, "EN")
    expect(page.locator("#connection")).to_have_text("Connected")
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
