"""Das Wissen am schwarzen Brett: aus einer Antwort wird eine Entscheidung, und jeder findet sie."""

import re
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
STORM = "Soll der Hafen auch bei Sturm geöffnet bleiben?"


@pytest.fixture
def board(page: Page) -> Locator:
    return page.locator("#board")


def notes(board: Locator) -> Locator:
    return board.get_by_role("list", name="Einträge, der neueste zuerst").get_by_role("listitem")


def open_board(page: Page) -> None:
    page.get_by_role("button", name="Schwarzes Brett").click()
    expect(page.get_by_role("heading", name="Wissen am schwarzen Brett")).to_be_visible()


def test_an_answer_becomes_a_decision_and_the_search_finds_it(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.get_by_role("button", name="Für dich 6")).to_be_visible()
    page.keyboard.press("a")
    question = page.locator("#tasks .lane.fragen").get_by_role("group", name=STORM)
    question.get_by_label("Als Entscheidung festhalten").check()
    why = question.get_by_label(f"Grund für die Antwort auf: {STORM}")
    expect(why).to_be_focused()
    why.fill("Sonst ist es für die Spieler zu ruhig")
    question.get_by_role("button", name="Ja, aber Kräne stehen still").click()
    expect(question).to_have_count(0)
    page.keyboard.press("Escape")
    open_board(page)
    board.get_by_label("Wissen durchsuchen").fill("KRAENE spieler")
    expect(notes(board)).to_have_count(1)
    for words in ("25 Entscheidung", STORM, "Ja, aber Kräne stehen still", "zu ruhig", "Frage 11"):
        expect(notes(board)).to_contain_text(words)
    # Was die Sitzungen nicht dürfen, darf der Nutzer: Er überlegt es sich anders.
    notes(board).get_by_role("button", name="Überholt").click()
    expect(board.get_by_role("status")).to_have_text("Eintrag 25 ist überholt.")
    expect(board).to_contain_text("Dazu gibt es keinen Eintrag.")
    board.get_by_label("Auch Überholtes").check()
    notes(board).get_by_role("button", name="Gilt noch").click()
    expect(board.get_by_role("status")).to_have_text("Eintrag 25 gilt.")
    assert errors == []


def test_the_user_replaces_filters_checks_and_takes_over(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    open_board(page)
    # Vorn hängt weiter, was im Rückblick beschlossen wurde.
    expect(notes(board).first).to_contain_text("Wer einen Fehler sucht")
    turning = notes(board).filter(has_text="Schiffe erst drehen")
    turning.get_by_role("button", name="Ersetzen").click()
    form = board.locator("form").filter(visible=True)
    expect(form.get_by_label("Titel")).to_have_value("Schiffe erst drehen, dann anlegen lassen")
    expect(form.get_by_label("Leveldesign")).to_be_checked()
    form.get_by_label("Titel").fill("Schiffe drehen beim Anlegen")
    form.get_by_role("button", name="Speichern").click()
    expect(board.get_by_role("status")).to_have_text("Eintrag 25 ersetzt jetzt 2.")
    expect(form).to_be_hidden()
    expect(turning).to_have_count(0)
    board.get_by_label("Nach Art").select_option(label="Stolperfalle")
    expect(notes(board)).to_have_count(2)
    board.get_by_role("button", name="Alles zeigen").click()
    board.get_by_role("button", name="Zum Prüfen zeigen").click()
    expect(notes(board)).to_have_count(1)
    notes(board).get_by_role("button", name="Gilt noch").click()
    expect(board).to_contain_text("Alles ist geprüft.")
    board.get_by_role("button", name="Alle zeigen").click()
    board.get_by_role("button", name="Übernehmen").click()
    expect(board.get_by_role("status")).to_contain_text(re.compile("übernommen, die Dateien sind"))
    expect(notes(board).filter(has_text="Möwen dürfen Kisten nie berühren")).to_have_count(1)
    expect(board.get_by_role("button", name="Übernehmen")).to_be_hidden()
    assert errors == []


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_sticks_out_and_everybody_can_read_it(
    page: Page, app: App, board: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(100))
    open_board(page)
    board.get_by_label("Auch Überholtes").check()
    board.get_by_role("button", name="Neuer Eintrag").click()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
