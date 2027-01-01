"""Der Bildschirm für Git an der Wand und die Ansicht „Branches“. Echte App und Vorführung."""

import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready
from tests.acceptance.test_panels import PROTRUDING


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#git")


@pytest.fixture
def screen(page: Page) -> Locator:
    return page.locator(".on-wall.screen")


def git(folder: Path, *arguments: str) -> None:
    who = ("-c", "user.name=T", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false")
    subprocess.run(["git", "-C", str(folder), *who, *arguments], check=True, capture_output=True)


def commit(folder: Path, path: str, text: str, title: str) -> None:
    (folder / path).write_text(text, encoding="utf-8", newline="\n")
    git(folder, "add", "--all")
    git(folder, "commit", "--quiet", "-m", title)


def test_from_the_wall_to_a_single_line_of_a_real_project(
    page: Page, app: App, view: Locator, screen: Locator, tmp_path: Path, errors: list[str]
) -> None:
    folder = tmp_path / "Mein Hafen"
    folder.mkdir()
    git(folder, "init", "--quiet", "--initial-branch=main")
    commit(folder, "kai.gd", "1\n", "Kai")
    git(folder, "switch", "--quiet", "-c", "kran")
    commit(folder, "kai.gd", "<img src=x onerror=alert(1)>\n", "<b>Kran</b>")
    git(folder, "switch", "--quiet", "main")
    git(folder, "branch", "fertig")
    commit(folder, "kai.gd", "2\n", "Kai verlängert")
    app.at_home(tmp_path / "Nutzer")
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()

    expect(screen).to_have_text("1Branch offen", timeout=20_000)
    screen.click()
    expect(view).to_be_focused()
    waiting, done = view.locator(".group.wartet li"), view.locator(".group.fertig li")
    expect(waiting).to_have_count(1)
    expect(waiting).to_contain_text("Konflikt in kai.gd")
    expect(done).to_have_count(1)
    expect(view.locator(".log li")).to_have_count(3)

    # Was in Commits und Dateien steht, ist nie HTML.
    view.locator(".log").get_by_role("button", name="<b>Kran</b>").click()
    expect(view.locator(".detail h3")).to_have_text("<b>Kran</b>")
    file = view.locator(".detail").get_by_role("button", name="kai.gd")
    file.click()
    expect(view.locator("pre .add")).to_have_text("+<img src=x onerror=alert(1)>\n")
    assert view.locator("img, b").count() == 0
    file.click()
    expect(view.locator("pre")).to_have_count(0)
    view.get_by_role("button", name="Commit schließen").click()
    expect(view.locator(".detail")).to_be_hidden()
    expect(view.locator(".log").get_by_role("button", name="<b>Kran</b>")).to_be_focused()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    expect(screen).to_be_focused()
    assert errors == []


@pytest.mark.parametrize(
    ("order", "begins", "names"),
    [
        ("Zusammenführen lassen", "Bitte führe diese Branches mit main zusammen", "`nebel`"),
        ("Aufräumen lassen", "Bitte räum auf.", "`moewen`"),
    ],
)
def test_the_lead_gets_a_prepared_message(
    page: Page, app: App, view: Locator, screen: Locator, order: str, begins: str, names: str
) -> None:
    app.demo_at(108)
    page.goto(app.url)
    screen.click()
    view.get_by_role("button", name=order).click()
    expect(view).to_be_hidden()
    field = page.locator("#card textarea")
    expect(field).to_have_value(re.compile(rf"^{re.escape(begins)}"))
    assert names in field.input_value()


def test_a_german_lead_gets_it_in_german_even_from_an_english_page(
    page: Page, app: App, view: Locator, screen: Locator
) -> None:
    app.demo_at(108)
    page.goto(app.url)
    page.locator("#language").get_by_text("EN", exact=True).click()
    screen.click()
    view.get_by_role("button", name="Ask for tidying up").click()
    field = page.locator("#card textarea")
    expect(field).to_have_value(re.compile("^Bitte räum auf"))


def test_a_card_leads_to_the_board(page: Page, app: App, view: Locator, screen: Locator) -> None:
    app.demo_at(108)
    page.goto(app.url)
    screen.click()
    view.locator(".group").get_by_role("button", name="Karte 12", exact=True).click()
    expect(page.locator("#tasks")).to_be_visible()
    expect(view).to_be_hidden()


def test_a_commit_shows_its_picture(
    page: Page, app: App, view: Locator, screen: Locator, errors: list[str]
) -> None:
    app.demo_at(108)
    page.goto(app.url)
    screen.click()
    view.get_by_role("button", name="Karte 17: Nebel").first.click()
    file = view.locator(".detail").get_by_role("button", name="nebel.png")
    file.click()
    picture = view.get_by_role("img", name="art/wetter/nebel.png")
    expect(picture).to_be_visible()
    page.wait_for_function("() => document.querySelector('#git img').naturalWidth === 640")
    box = picture.bounding_box()
    assert box
    assert box["width"] / box["height"] == pytest.approx(640 / 360, abs=0.02), "nicht verzerrt"  # pyright: ignore[reportUnknownMemberType]
    assert page.evaluate(PROTRUDING) == []
    file.click()
    expect(picture).to_have_count(0)
    assert errors == []
    page.route("**/bild?*", lambda each: each.fulfill(status=404, json={"detail": "Weg."}))
    file.click()
    expect(view.locator(".detail")).to_contain_text("Dieses Bild gibt es nach dem Commit nicht")


def test_who_reads_a_change_keeps_the_place(
    page: Page, app: App, view: Locator, screen: Locator
) -> None:
    """Jede Minute ändert sich „vor 3 min“. Mehr darf sich dabei nicht bewegen."""
    app.demo_at(108)
    pretend(page, app, lambda _: None)
    ready(page)
    screen.click()
    view.locator(".log").get_by_role("button", name="Karte 12: Greifer").click()
    view.locator(".detail .file").first.click()
    view.locator("pre").focus()
    made = view.locator(".detail .made")
    before = made.inner_text()
    state = page.request.get(f"{app.url}/api/stand").json()
    state["zeit"] = state["zeit"].replace("T15:", "T16:")
    body = f"event: stand\ndata: {json.dumps(state)}\n\n"
    page.route(
        "**/api/strom", lambda each: each.fulfill(content_type="text/event-stream", body=body)
    )
    expect(made).not_to_have_text(before)
    expect(view.locator("pre")).to_be_focused()


def test_no_git_no_screen(page: Page, app: App, screen: Locator) -> None:
    app.demo_at(108)
    page.goto(app.url)
    expect(screen).to_be_visible()
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    expect(page.locator("#office h2")).to_have_text("Vereinsseite")
    expect(screen).to_be_hidden()


def test_closed_it_asks_nothing_and_open_only_once(
    page: Page, app: App, view: Locator, screen: Locator
) -> None:
    app.demo_at(108)
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url) if "/git" in request.url else None)

    pretend(page, app, lambda _: None)
    ready(page)
    assert asked == []
    screen.click()
    expect(view.locator(".log li").first).to_be_visible()
    # Der Strom reißt in `pretend` immer wieder ab; derselbe Stand ist keine neue Frage wert.
    page.wait_for_timeout(1500)
    assert len(asked) == 1


def test_it_says_why_it_cannot_be_read(
    page: Page, app: App, view: Locator, screen: Locator
) -> None:
    app.demo_at(108)
    page.goto(app.url)
    route = "**/api/bueros/*/git?*"
    page.route(route, lambda each: each.fulfill(status=503, json={"detail": "Gerade nicht."}))
    screen.click()
    expect(view.get_by_role("status")).to_have_text("Gerade nicht.")
    page.unroute(route)
    page.keyboard.press("Escape")
    screen.click()
    expect(view.locator(".log li").first).to_be_visible()
    expect(view.locator(".said.trouble")).to_be_hidden()


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("beside", [False, True])
def test_it_is_tidy_and_accessible(
    page: Page,
    app: App,
    view: Locator,
    screen: Locator,
    width: int,
    height: int,
    theme: Any,
    beside: bool,
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme=theme)
    app.demo_at(108)
    page.goto(app.url)
    if beside:
        page.locator("#office button.tag").first.click()  # Ohne `button` auch das versteckte „Du“.
        expect(page.locator("#card")).to_be_visible()
    screen.click()
    expect(view.locator(".log li").first).to_be_visible()
    ready(page)
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
    view.locator(".log").get_by_role("button", name="Karte 12: Greifer").click()
    view.locator(".detail .file").first.click()
    expect(view.locator("pre")).to_be_visible()
    ready(page)
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
