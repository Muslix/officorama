"""Unter dem Raum stehen links die Wege in die Ansichten und daneben das letzte Ereignis."""

import pytest
from playwright.sync_api import Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_steering import LEADER, sign

LONG = "Der Hafen hat heute Vorrang, danach kommen die Kräne und die Möwen an die Reihe. " * 2


def edges(page: Page, selector: str) -> list[tuple[float, float]]:
    """Linker und rechter Rand von allem, was davon zu sehen ist, von links nach rechts."""
    boxes = [each.bounding_box() for each in page.locator(f"{selector}:visible").all()]
    return sorted((box["x"], box["x"] + box["width"]) for box in boxes if box)


def stands_beside_the_links(page: Page) -> None:
    links, [(left, right)] = edges(page, "#ways button"), edges(page, "#event")
    assert len(links) >= 4
    for (_, end), (start, _) in zip(links, [*links[1:], (left, right)], strict=True):
        assert end + 8 <= start
    # Kurz genug für den Rand rechts, und lang genug, dass die Uhrzeit und ein paar Wörter bleiben.
    [(_, edge)] = edges(page, "#stage")
    assert right <= edge - 200
    assert right - left >= 160


@pytest.mark.parametrize("language", ["de", "en"])
@pytest.mark.parametrize(("width", "height"), [(1280, 720), (1920, 1080)])
def test_the_last_event_begins_behind_the_last_link(
    page: Page, app: App, errors: list[str], width: int, height: int, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.start("--vorfuehrung", "--sprache", language, "--zeit", "82"))
    sign(page, LEADER).click()
    field = page.locator("#card").get_by_role("textbox").last
    field.fill(LONG)
    field.press("Control+Enter")
    expect(page.locator("#event")).to_contain_text("Der Hafen hat heute Vorrang")
    page.evaluate("document.fonts.ready.then(() => null)")
    stands_beside_the_links(page)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(page.locator("#card")).to_be_hidden()
    stands_beside_the_links(page)
    # Kommt ein Weg dazu, rückt das Ereignis nach.
    page.evaluate("""() => {
      const last = document.querySelector("#ways button:last-child");
      const more = last.cloneNode(true);
      more.removeAttribute("id");
      last.after(more);
    }""")
    stands_beside_the_links(page)
    assert errors == []
