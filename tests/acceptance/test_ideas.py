"""Ideen durchgehen: vom Glas, aus „Für dich“ und vom Board aus, mit Maus und Tastatur.

Im Mondhafen liegen drei neue Ideen: 21 mit kleinem Aufwand, 22 ohne Aufwand und ersten Schritt,
24 mit mittlerem. Bei Sekunde 62 ist die Leitung da.
"""

from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App, drawn

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
GULLS = "Möwen, die auf den Pollern sitzen"
CAPTAINS = "Kapitäne grüßen beim Einlaufen"
FIREWORKS = "Feuerwerk beim tausendsten Container"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#ideas")


@pytest.fixture
def jar(page: Page) -> Locator:
    return page.locator("#office .jar-count")


SLOW = """() => {
  const real = window.fetch;
  window.fetch = async (path, ...more) => {
    const answer = await real(path, ...more);
    await new Promise((done) => setTimeout(done, String(path).includes("/board") ? 700 : 0));
    return answer;
  };
}"""


def reads(view: Locator, title: str) -> None:
    expect(view.get_by_role("heading", level=3)).to_have_text(title)


def says(view: Locator, words: str) -> None:
    expect(view.get_by_role("status")).to_have_text(words)


def lane(page: Page, name: str) -> Locator:
    return page.locator(f"#tasks .lane.{name}")


def test_three_ideas_are_decided_from_the_jar_to_the_board(
    page: Page, app: App, view: Locator, jar: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(jar).to_have_text("3")
    page.get_by_role("button", name="3 neue Ideen durchgehen").click()
    expect(view).to_contain_text("Noch 3")
    reads(view, GULLS)
    for words in ("Idee 21 · Grafik", "Der Hafen wirkt belebt", "klein", "Eine Möwe zeichnen"):
        expect(view).to_contain_text(words)
    view.get_by_label("Ein Satz dazu").fill("Erst nach dem Leuchtturm.")
    view.get_by_role("button", name="Machen").click()
    says(view, f"„{GULLS}“ steht jetzt unter „Als Nächstes“. Die Leitung bekommt Bescheid.")
    # Der Satz gehörte zur ersten.
    expect(view.get_by_label("Ein Satz dazu")).to_have_value("")
    reads(view, CAPTAINS)
    expect(view).to_contain_text("nicht geschätzt")
    expect(view.get_by_text("Erster Schritt")).to_have_count(0)
    view.get_by_role("button", name="Nein").click()
    says(view, f"„{CAPTAINS}“ ist abgelehnt und kommt nicht wieder.")
    reads(view, FIREWORKS)
    view.get_by_role("button", name="Später").click()
    expect(view).to_contain_text("Alle neuen Ideen sind entschieden.")
    view.get_by_role("button", name="Zum Board").click()
    expect(lane(page, "als_naechstes")).to_contain_text(GULLS)
    expect(lane(page, "ideen").get_by_role("listitem")).to_contain_text([FIREWORKS])
    page.locator("#tasks").get_by_role("button", name=GULLS).click()
    detail = page.locator("#tasks .detail")
    detail.get_by_text("Verlauf", exact=True).click()
    expect(detail.locator(".history")).to_contain_text("Erst nach dem Leuchtturm.")
    expect(detail).to_contain_text("Eine Möwe zeichnen")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(page.locator("#tasks")).to_be_hidden()
    expect(jar).to_be_hidden()
    assert errors == []


def test_no_key_is_lost_while_the_answer_takes_its_time(
    page: Page, app: App, view: Locator, jar: Locator, errors: list[str]
) -> None:
    """Der neue Stand kommt oft vor der Antwort. Sobald die nächste Idee dasteht, zählen Tasten."""
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    jar.press("Enter")
    reads(view, GULLS)
    page.evaluate(SLOW)
    page.keyboard.press("n")
    reads(view, CAPTAINS)
    page.keyboard.press("z")
    says(view, f"„{GULLS}“ ist wieder offen.")
    reads(view, GULLS)
    assert errors == []


def test_the_keys_decide_and_take_back(
    page: Page, app: App, view: Locator, jar: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    jar.press("Enter")
    reads(view, GULLS)
    expect(view).to_be_focused()
    page.keyboard.press("n")
    reads(view, CAPTAINS)
    page.keyboard.press("m")
    reads(view, FIREWORKS)
    page.keyboard.press("z")
    says(view, f"„{CAPTAINS}“ ist wieder offen.")
    reads(view, CAPTAINS)
    page.keyboard.press("z")
    reads(view, GULLS)
    expect(view).to_contain_text("Noch 3")
    expect(view.get_by_role("button", name="Zurücknehmen")).to_be_hidden()
    # Im Feld sind es Buchstaben, `Esc` verlässt nur das Feld.
    field = view.get_by_label("Ein Satz dazu")
    page.keyboard.press("Tab")
    while not field.evaluate("node => node === document.activeElement"):
        page.keyboard.press("Tab")
    page.keyboard.type("mnsz")
    expect(field).to_have_value("mnsz")
    page.keyboard.press("Escape")
    expect(view).to_be_focused()
    reads(view, GULLS)
    page.keyboard.press("s")
    # Was zurückgenommen ist, liegt danach unten in der Spalte.
    reads(view, FIREWORKS)
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    expect(jar).to_be_focused()
    expect(jar).to_have_text("2")
    assert errors == []


def test_ideas_put_off_come_back_when_the_user_wants_them(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("a")
    lane(page, "ideen").get_by_role("button", name="Durchgehen").click()
    for title in (GULLS, CAPTAINS, FIREWORKS):
        reads(view, title)
        page.keyboard.press("s")
    expect(view).to_contain_text("Alle neuen Ideen sind entschieden.")
    page.keyboard.press("Escape")
    page.keyboard.press("a")
    lane(page, "ideen").get_by_role("button", name="Durchgehen").click()
    expect(view).to_contain_text("Gerade gibt es keine neuen Ideen.")
    view.get_by_role("button", name="3 zurückgestellte durchgehen").click()
    reads(view, GULLS)
    page.keyboard.press("n")
    reads(view, CAPTAINS)
    page.keyboard.press("z")
    reads(view, GULLS)
    expect(view).to_contain_text("Noch 3")
    assert errors == []


def test_the_sentence_to_the_last_idea_is_gone_when_it_comes_back(
    page: Page, app: App, view: Locator, jar: Locator
) -> None:
    """Was im Feld steht, geht mit: Ein Satz, der nur noch zu sehen ist, ginge still verloren."""
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    jar.press("Enter")
    for title in (GULLS, CAPTAINS):
        reads(view, title)
        page.keyboard.press("n")
    reads(view, FIREWORKS)
    field = view.get_by_label("Ein Satz dazu")
    field.fill("Zu laut")
    view.get_by_role("button", name="Später").click()
    expect(view).to_contain_text("Alle neuen Ideen sind entschieden.")
    # Das steht schon da, während die Antwort noch aussteht, und solange zählt keine Taste.
    says(view, f"„{FIREWORKS}“ bleibt liegen.")
    page.keyboard.press("z")
    reads(view, FIREWORKS)
    expect(field).to_have_value("")
    # Auch wenn man später die zurückgestellten durchgeht.
    field.fill("Zu laut")
    view.get_by_role("button", name="Später").click()
    expect(view).to_contain_text("Alle neuen Ideen sind entschieden.")
    page.keyboard.press("Escape")
    page.keyboard.press("a")
    lane(page, "ideen").get_by_role("button", name="Durchgehen").click()
    view.get_by_role("button", name="1 zurückgestellte durchgehen").click()
    reads(view, FIREWORKS)
    expect(field).to_have_value("")


def test_the_next_idea_only_shows_once_the_keys_count_again(
    page: Page, app: App, view: Locator, jar: Locator, errors: list[str]
) -> None:
    """Zwischen der Antwort und dem neuen Board kommt oft schon der nächste Stand vom Server."""
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    jar.press("Enter")
    reads(view, GULLS)
    waiting: list[Route] = []
    page.route("**/api/bueros/mondhafen/board", waiting.append)
    for title, following in ((GULLS, CAPTAINS), (CAPTAINS, FIREWORKS), (FIREWORKS, None)):
        reads(view, title)
        with page.expect_request("**/api/bueros/mondhafen/board"):
            page.keyboard.press("n")
        page.wait_for_timeout(700)
        reads(view, title)
        # Je nachdem, wer zuerst fragte, holt die Seite das Board zweimal.
        while waiting:
            waiting.pop().continue_()
            page.wait_for_timeout(300)
        if following:
            reads(view, following)
    expect(view).to_contain_text("Alle neuen Ideen sind entschieden.")
    page.unroute("**/api/bueros/mondhafen/board")
    page.keyboard.press("z")
    reads(view, FIREWORKS)
    assert errors == []


def test_for_you_leads_to_the_ideas_and_does_not_press(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("f")
    entry = page.locator("#for-you-items > li").filter(has_text="3 neue Ideen")
    expect(entry).to_have_class("entry")
    entry.get_by_role("button", name="3 neue Ideen").click()
    reads(view, GULLS)
    assert errors == []


def test_a_click_on_the_jar_itself_opens_them(
    page: Page, app: App, view: Locator, jar: Locator
) -> None:
    page.goto(app.demo_at(62))
    drawn(page)
    box = jar.bounding_box()
    assert box
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] + 18)
    reads(view, GULLS)


def test_an_answer_that_fails_leaves_the_idea_and_the_sentence(
    page: Page, app: App, view: Locator, jar: Locator
) -> None:
    page.goto(app.demo_at(62))
    jar.click()
    reads(view, GULLS)
    field = view.get_by_label("Ein Satz dazu")
    field.fill("Gute Idee")
    page.route("**/idee", lambda route: route.abort())
    view.get_by_role("button", name="Machen").click()
    expect(view.locator(".said.trouble")).not_to_be_empty()
    reads(view, GULLS)
    expect(field).to_have_value("Gute Idee")


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1440, 900), (1280, 720)])
def test_the_view_is_accessible_and_nothing_sticks_out(
    page: Page, app: App, view: Locator, jar: Locator, scheme: Any, size: tuple[int, int]
) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.emulate_media(color_scheme=scheme)
    page.goto(app.demo_at(62))
    jar.click()
    reads(view, GULLS)
    expect(view).to_contain_text("Eine Möwe zeichnen")
    page.keyboard.press("m")
    reads(view, CAPTAINS)
    expect(view).to_contain_text("Jede Ankunft")
    page.evaluate("Promise.all(document.getAnimations().map(({ finished }) => finished))")
    found = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert found.violations_count == 0, found.generate_report()
    assert page.evaluate(PROTRUDING) == []
