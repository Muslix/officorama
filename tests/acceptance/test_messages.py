"""Wer jemandem schreibt, geht hin. Wer auf den Nutzer wartet, steht im Titel und im Symbol."""

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import FloatRect, Page, expect

from tests.acceptance.conftest import App

FIRST = "Das Förderband hat heute Vorrang, die Halle kann warten."
SECOND = "Miss bitte zuerst die Nacht mit vollem Hafen."

COVERED = """(bubble) => {
  // Neun Stellen über die ganze Blase verteilt: Überall muss sie selbst zuoberst liegen.
  const { left, top, width, height } = bubble.getBoundingClientRect();
  const spots = [0.05, 0.5, 0.95].flatMap((x) => [0.1, 0.5, 0.9].map((y) => [x, y]));
  const topmost = ([x, y]) => document.elementFromPoint(left + width * x, top + height * y);
  return spots.filter((spot) => !bubble.contains(topmost(spot))).length;
}"""


def box(page: Page, selector: str) -> FloatRect:
    found = page.locator(selector).bounding_box()
    assert found, selector
    return found


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_who_writes_stands_at_the_other_desk_and_says_it(
    page: Page, app: App, errors: list[str], theme: str
) -> None:
    page.set_viewport_size({"width": 1280, "height": 720})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.start("--vorfuehrung"))
    bubble = page.locator("[data-person=mondhafen-leitung] .speech")
    expect(page.locator("[data-person=mondhafen-leitung]")).to_be_visible()
    expect(bubble).to_be_hidden()

    # Nach 24 Sekunden schreibt die Leitung an „Fabriken“, zwei Sekunden später an „Ruckler finden“.
    expect(bubble).to_be_visible(timeout=40_000)
    expect(bubble).to_have_text(FIRST)
    bubble.hover()
    page.wait_for_timeout(600)

    # Sie steht bei ihm: Die beiden Schilder hängen auf gleicher Höhe direkt nebeneinander.
    speaker, listener = (
        box(page, f"[data-person=mondhafen-{person}] .tag") for person in ("leitung", "industrie")
    )
    assert 0 <= speaker["x"] - listener["x"] - listener["width"] < 40
    assert abs(speaker["y"] - listener["y"]) < 40

    # Man kann es lesen: ganz im Raum, von nichts verdeckt, nichts abgeschnitten, genug Kontrast.
    room, said = box(page, "#office"), box(page, "[data-person=mondhafen-leitung] .speech")
    assert room["x"] <= said["x"]
    assert room["y"] <= said["y"]
    assert said["x"] + said["width"] <= room["x"] + room["width"]
    assert said["y"] + said["height"] <= room["y"] + room["height"]
    assert bubble.evaluate(COVERED) == 0
    assert bubble.locator("span").evaluate("(text) => text.scrollHeight <= text.clientHeight")
    result = Axe().run(page, context=".people")  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()

    # Solange der Zeiger darauf steht, bleibt sie; danach geht es gleich weiter zum Nächsten.
    page.wait_for_timeout(5_500)
    expect(bubble).to_have_text(FIRST)
    page.mouse.move(5, 5)
    expect(bubble).to_have_text(SECOND, timeout=8_000)
    expect(bubble).to_be_hidden(timeout=12_000)
    assert errors == []


@pytest.mark.parametrize(
    ("second", "title", "icon"),
    [
        (10, "2 Fragen · Officorama", "/static/icon.svg"),
        (52, "● 1 wartet auf dich, 2 Fragen, 1 Warnung · Officorama", "/symbol/1.svg"),
        (62, "● 2 warten auf dich, 2 Fragen · Officorama", "/symbol/2.svg"),
    ],
)
def test_title_and_icon_of_the_window_say_how_many_wait(
    page: Page, app: App, errors: list[str], second: int, title: str, icon: str
) -> None:
    page.goto(app.demo_at(second))
    expect(page).to_have_title(title)
    expect(page.locator("link[rel=icon]")).to_have_attribute("href", icon)
    drawn = "(src) => { const image = new Image(); image.src = src; return image.decode(); }"
    page.evaluate(drawn, icon)
    assert errors == []
