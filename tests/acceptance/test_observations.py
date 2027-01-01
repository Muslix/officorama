"""Was auffällt (Spec 3.9): melden, Zettel im Raum, in der Ansicht sehen, und was daraus wird.

Im Mondhafen ist ein Beitrag vorgemerkt, einer verteilt, einer im Wissen, einer geschlossen.
Bei Sekunde 67 meldet das Spiel etwas für den Prüfer, der nicht da ist.
"""

import re
from collections.abc import Callable
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
MAIN_FIRST = "Vor dem Push erst den Stand von main holen."
CRANE = "Auf main dreht der Kran am Ostkai gerade nicht."


@pytest.fixture
def board(page: Page) -> Locator:
    return page.locator("#board")


@pytest.fixture
def observed(board: Locator) -> Locator:
    return board.get_by_role("region", name="Aufgefallen")


def slips(observed: Locator) -> Locator:
    return observed.get_by_role("list", name="Beiträge").get_by_role("listitem")


def open_board(page: Page) -> None:
    page.get_by_role("button", name="Schwarzes Brett").click()
    expect(page.get_by_role("heading", name="Wissen am schwarzen Brett")).to_be_visible()


def beside_the_board(page: Page) -> float:
    """Wie weit das Schild des Spiels von der Mitte des schwarzen Bretts weg ist, waagerecht."""
    who = page.locator("[data-person=mondhafen-spiel] .tag").bounding_box()
    title = page.get_by_role("button", name="Schwarzes Brett").bounding_box()
    assert who
    assert title
    return abs(who["x"] + who["width"] / 2 - title["x"] - title["width"] / 2)


def until(page: Page, there: Callable[[], bool]) -> None:
    for _ in range(200):
        if there():
            return
        page.wait_for_timeout(100)
    raise AssertionError("Das Spiel geht nicht zum Kasten und zurück.")


def test_who_notices_something_puts_a_slip_into_the_box(
    page: Page, app: App, observed: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(66))
    expect(page.locator("[data-person=mondhafen-spiel] .tag")).to_be_visible()
    app.stop()
    expect(page.locator("#connection")).to_have_text(re.compile("Getrennt"))
    app.demo_at(68)
    # Das Spiel steht auf, geht zum Kasten unter dem Brett und wieder zurück.
    until(page, lambda: beside_the_board(page) < 100)
    until(page, lambda: beside_the_board(page) > 200)
    open_board(page)
    expect(slips(observed)).to_have_count(2)
    expect(slips(observed).first).to_contain_text(CRANE)
    expect(slips(observed).first).to_contain_text("Wartet auf Prüfer")
    # Dasselbe von zweien ist ein Beitrag und wiegt mehr.
    expect(slips(observed).last).to_contain_text(MAIN_FIRST)
    expect(slips(observed).last).to_contain_text("Auch Grafik")
    expect(slips(observed).last).to_contain_text("Vorgemerkt für das nächste Meeting")
    assert [each for each in errors if "ERR_" not in each] == []


def test_the_user_adds_something_and_closes_it(
    page: Page, app: App, board: Locator, observed: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    open_board(page)
    observed.get_by_role("button", name="Etwas dazulegen").click()
    form = observed.locator("form").filter(visible=True)
    form.get_by_label("Art").select_option(label="So arbeiten wir")
    words = form.get_by_label("In höchstens 300 Zeichen")
    words.fill("Freitags räumen wir gemeinsam auf")
    form.get_by_role("button", name="In den Kasten").click()
    expect(board.get_by_role("status")).to_have_text("Liegt im Kasten.")
    expect(slips(observed)).to_have_count(2)
    mine = slips(observed).filter(has_text="Freitags räumen wir gemeinsam auf")
    expect(mine).to_contain_text("Vorgemerkt für das nächste Meeting")
    # Noch einmal dasselbe legt nichts an.
    observed.get_by_role("button", name="Etwas dazulegen").click()
    form.get_by_label("Art").select_option(label="So arbeiten wir")
    words.fill("Freitags räumen wir gemeinsam auf!")
    form.get_by_role("button", name="In den Kasten").click()
    expect(board.get_by_role("status")).to_have_text("Das ist schon gemeldet und steht hier.")
    expect(slips(observed)).to_have_count(2)
    # Geschlossen wird nur mit Grund, und der bleibt zu lesen.
    mine.get_by_role("button", name="Schließen").click()
    reason = observed.get_by_label("Warum? Wer es gemeldet hat, liest das hier.")
    expect(reason).to_be_focused()
    reason.fill("Das machen wir schon montags")
    reason.press("Enter")
    expect(board.get_by_role("status")).to_have_text("Geschlossen.")
    expect(slips(observed)).to_have_count(1)
    observed.get_by_label("Auch Erledigtes").check()
    expect(mine).to_contain_text("Geschlossen: Das machen wir schon montags")
    expect(slips(observed).filter(has_text="Die neuen Laternen")).to_contain_text(
        "Verteilt an Grafik"
    )
    assert errors == []


def test_a_pitfall_is_a_suggestion_until_the_user_confirms_it(
    page: Page, app: App, board: Locator, observed: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    open_board(page)
    observed.get_by_label("Auch Erledigtes").check()
    expect(slips(observed).filter(has_text="fehlt der Greifer")).to_contain_text(
        "Steht als 4 im Wissen"
    )
    known = board.get_by_role("list", name="Einträge, der neueste zuerst").get_by_role("listitem")
    insight = known.filter(has_text="fehlt der Greifer")
    expect(insight).to_contain_text("Vorschlag")
    expect(insight).to_contain_text("Fiel auch auf")
    insight.get_by_role("button", name="Gilt noch").click()
    expect(insight).not_to_contain_text("Vorschlag")
    assert errors == []


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_sticks_out_and_everybody_can_read_it(
    page: Page, app: App, observed: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(100))
    expect(page.get_by_role("button", name="Schwarzes Brett")).to_be_visible()
    open_board(page)
    observed.get_by_label("Auch Erledigtes").check()
    expect(slips(observed)).to_have_count(5)
    observed.get_by_role("button", name="Etwas dazulegen").click()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
