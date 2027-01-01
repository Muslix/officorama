"""Aufgabenwand, schwarzes Brett und Testrechner: im Raum zu sehen, groß zu lesen."""

import re

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, drawn

SIZES = [(1920, 1080), (1280, 720)]


@pytest.fixture
def tasks(page: Page) -> Locator:
    return page.locator("#tasks")


@pytest.fixture
def board(page: Page) -> Locator:
    return page.locator("#board")


def cards(view: Locator) -> Locator:
    return view.get_by_role("listitem")


def test_a_click_on_each_board_shows_it_large_with_the_whole_text(
    page: Page, app: App, tasks: Locator, board: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    heading = page.get_by_role("button", name="Aufgaben", exact=True)
    heading.click()
    expect(tasks).to_be_focused()
    expect(page.locator("#office")).to_be_hidden()
    expect(tasks.locator(".lane h3")).to_have_text(
        ["Fragen2", "Ideen3", "Als Nächstes3", "In Arbeit5", "Prüfen1", "Fertig3"]
    )
    expect(tasks).to_contain_text("Der Kran hält die Kiste auch über dem Wasser")
    page.keyboard.press("Escape")
    expect(tasks).to_be_hidden()
    expect(heading).to_be_focused()
    page.get_by_role("button", name="Schwarzes Brett").click()
    # Was der letzte Rückblick beschlossen hat, und das Wissen vom Board.
    for text in ("Rückblick 1", "Entscheidung"):
        expect(cards(board).filter(has_text=text).first).to_be_visible()
    board.get_by_role("button", name="Wissen am schwarzen Brett schließen").click()
    expect(board).to_be_hidden()
    expect(page.locator("#office")).to_be_visible()
    assert errors == []


def test_a_click_beside_the_heading_works_too(
    page: Page, app: App, tasks: Locator, board: Locator
) -> None:
    """Mitten auf die Tafeln, wo nur das Bild ist und kein Knopf."""
    rules = page.locator("#rules")
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.goto(app.demo_at(62))
    drawn(page)
    canvas = page.locator("canvas")
    for name, view in (("Aufgaben", tasks), ("Schwarzes Brett", board), ("Regeln", rules)):
        title = page.get_by_role("button", name=name, exact=True).bounding_box()
        assert title
        x, y = title["x"] + title["width"] / 2, title["y"] + title["height"]
        page.mouse.move(x, y)
        expect(canvas).to_have_css("cursor", "pointer")
        page.mouse.click(x, y)
        expect(view).to_be_visible()
        page.keyboard.press("Escape")
        expect(view).to_be_hidden()


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_headings_on_the_wall_are_whole(page: Page, app: App, width: int, height: int) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    drawn(page)
    for name in ("Aufgaben", "Schwarzes Brett", "Regeln"):
        heading = page.get_by_role("button", name=name, exact=True)
        expect(heading).to_be_visible()
        expect(heading).not_to_have_class(re.compile(r"\bcut\b"))
        assert heading.evaluate("(node) => node.scrollWidth <= node.clientWidth")


def test_the_keyboard_opens_the_tasks_and_a_card_beside_them(
    page: Page, app: App, tasks: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("l")
    expect(page.locator("#load")).to_be_visible()
    # Eine andere Ansicht löst die offene ab.
    page.keyboard.press("a")
    expect(tasks).to_be_focused()
    expect(page.locator("#load")).to_be_hidden()
    page.keyboard.press("3")
    card = page.locator("#card")
    expect(card.get_by_role("heading", level=2)).to_have_text("Grafik")
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(tasks).to_be_visible()
    page.keyboard.press("a")
    expect(tasks).to_be_hidden()
    expect(page.locator("#office")).to_be_visible()
    assert errors == []


def test_an_empty_board_says_why_and_where_the_tasks_still_are(
    page: Page, app: App, tasks: Locator, board: Locator
) -> None:
    page.goto(app.with_task_file(62))
    expect(page.locator("#moving")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.get_by_role("button", name=re.compile("Fragen? an dich"))).to_have_count(0)
    page.keyboard.press("a")
    expect(tasks).to_contain_text("In AUFGABEN.md stehen noch 14 Aufgaben und Fragen")
    expect(tasks.get_by_text("Keine offenen Fragen.")).to_be_visible()
    expect(cards(tasks)).to_have_count(0)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Schwarzes Brett").click()
    # Nur, was der Rückblick beschloss. Die Zettel aus BRETT.md bietet es an.
    expect(cards(board)).to_have_count(1)
    expect(board).to_contain_text("3 Einträge stehen nur in BRETT.md oder AUFGABEN.md.")


def test_an_office_without_team_files_starts_with_an_empty_board(
    page: Page, app: App, tasks: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("navigation", name="Büros").get_by_role("button", name="Vereinsseite").click()
    expect(page.locator("[data-person]")).to_have_count(2)
    page.keyboard.press("a")
    expect(tasks).to_contain_text("Vereinsseite")
    expect(tasks).to_contain_text("Am Board hängt noch nichts. Leg eine Karte an")
    expect(tasks.get_by_role("button", name="aufs Board holen")).to_have_count(0)
    tasks.get_by_role("textbox", name="Titel der neuen Karte").fill("Startseite aufräumen")
    tasks.get_by_role("button", name="Anlegen").click()
    expect(tasks.locator(".lane.als_naechstes")).to_contain_text("Startseite aufräumen")
    expect(tasks).not_to_contain_text("Am Board hängt noch nichts.")
    assert errors == []


def test_in_front_of_the_building_the_tasks_are_those_of_the_last_office(
    page: Page, app: App, tasks: Locator
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("0")
    building = page.locator("#building")
    expect(building).to_be_visible()
    page.keyboard.press("a")
    expect(tasks).to_contain_text("Aufgaben des TeamsMondhafen")
    expect(building).to_be_hidden()
    # Erst geht die Ansicht weg, dann geht es wieder hinein.
    page.keyboard.press("Escape")
    expect(tasks).to_be_hidden()
    expect(building).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#office")).to_be_visible()


@pytest.mark.parametrize(
    ("second", "users", "queue"),
    [
        (45, ["Tester", "Ruckler finden"], "Jemand wartet auf einen Testrechner"),
        (62, ["Kräne steuern", "frei"], None),
        (76, ["Kräne steuern", "frei"], "Jemand wartet auf beide Testrechner"),
    ],
)
def test_the_test_computers_say_who_uses_them_and_whether_somebody_waits(
    page: Page, app: App, second: int, users: list[str], queue: str | None
) -> None:
    page.goto(app.demo_at(second))
    expect(page.locator(".plate")).to_have_text(users)
    waiting = page.get_by_text("Jemand wartet auf")
    if queue:
        expect(waiting).to_have_text(queue)
    else:
        expect(waiting).to_be_hidden()


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_what_stands_above_the_wall_stays_inside_and_hides_no_name(
    page: Page, app: App, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(76))
    drawn(page)
    room = page.locator("#office").bounding_box()
    signs = page.locator(".above-wall:visible, [data-person]")
    expect(signs).to_have_count(8)
    boxes = [sign.bounding_box() for sign in signs.all()]
    assert room
    for index, one in enumerate(boxes):
        assert one
        assert one["x"] >= room["x"]
        assert one["x"] + one["width"] <= room["x"] + room["width"]
        assert one["y"] >= room["y"]
        for other in boxes[index + 1 :]:
            assert other
            beside = (
                one["x"] + one["width"] <= other["x"] or other["x"] + other["width"] <= one["x"]
            )
            below = (
                one["y"] + one["height"] <= other["y"] or other["y"] + other["height"] <= one["y"]
            )
            assert beside or below, (one, other)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, tasks: Locator, board: Locator, theme: str
) -> None:
    def check() -> None:
        # Während die Ansicht noch wächst, ist sie halb durchsichtig.
        page.evaluate("Promise.all(document.getAnimations().map(({ finished }) => finished))")
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(76))
    expect(page.locator("[data-person]")).to_have_count(6)
    check()
    page.keyboard.press("a")
    expect(tasks).to_be_visible()
    check()
    page.keyboard.press("a")
    page.get_by_role("button", name="Schwarzes Brett").click()
    expect(board).to_be_visible()
    check()
