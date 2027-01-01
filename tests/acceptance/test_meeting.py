"""Das Meeting: alle am Tisch, dazu Pause, Überspringen, noch einmal ansehen und als Text lesen."""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
SIZES = [(1920, 1080), (1280, 720)]
AFTER = 120
"""Eine Sekunde der Vorführung, in der es Rückblick 2 schon gibt."""
LONG = "Das Hafenkranführerausbildungsverordnungsentwurfsverzeichnis war wieder nicht aktuell. " * 6


@pytest.fixture
def bar(page: Page) -> Locator:
    return page.locator("#meeting-bar")


@pytest.fixture
def bubble(page: Page) -> Locator:
    return page.locator(".speech").filter(visible=True)


def team_of(state: dict[str, Any]) -> dict[str, Any]:
    team: dict[str, Any] = state["bueros"][0]["team"]
    return team


def press(page: Page, name: str) -> None:
    page.get_by_role("button", name=name, exact=True).filter(visible=True).click()


def replay(page: Page) -> None:
    page.locator("#meeting").click()
    press(page, "Noch einmal ansehen")


def stop_the_clock(page: Page) -> None:
    """Ab jetzt vergeht in der Seite nur die Zeit, die der Test weiterstellt."""
    page.clock.install(time=0)
    page.clock.pause_at(1000)


def until(page: Page, done: Callable[[], bool]) -> None:
    """Stellt die Uhr weiter, bis es so weit ist, höchstens um die 90 Sekunden eines Meetings."""
    for _ in range(360):
        if done():
            return
        page.clock.run_for(250)
    raise AssertionError("Nach 90 Sekunden ist es noch nicht so weit.")


def begins(page: Page, app: App, moving: bool = True) -> dict[str, Any]:
    """Der zweite Rückblick kommt, während der Nutzer zusieht. Liefert, was darin steht."""
    review: dict[str, Any] = {}

    def before(state: dict[str, Any]) -> None:
        state["einstellungen"] |= {"bewegung": moving, "aenderung": 1}
        review.update(team_of(state)["rueckblick"])
        team_of(state)["rueckblick"] = None

    def after(state: dict[str, Any]) -> None:
        team_of(state)["rueckblick"] = review

    app.demo_at(AFTER)
    event = {"art": "meeting_beginnt", "buero": "mondhafen", "zeit": "2026-12-28T16:00:00+01:00"}
    pretend(page, app, before, after, [event])
    return review


def known(page: Page) -> Locator:
    """Das Wissen am Brett. Darüber steht, was noch offen ist (Spec 3.9)."""
    return (
        page.locator("#board")
        .get_by_role("list", name="Einträge, der neueste zuerst")
        .get_by_role("listitem")
    )


def test_the_whole_meeting_of_the_demo(
    page: Page, app: App, bar: Locator, bubble: Locator, errors: list[str]
) -> None:
    stop_the_clock(page)
    review = begins(page, app)
    expect(page.locator("#event")).to_contain_text("Das Meeting beginnt")
    page.clock.run_for(250)
    expect(bar).to_contain_text("Meeting 2")
    expect(bar).to_contain_text("Alle kommen an den Tisch")
    said: list[str] = []
    turns: list[str] = []

    def over() -> bool:
        if not bar.is_visible():
            return True
        turn = bar.locator("span").inner_text()
        text = "".join(bubble.all_inner_texts())
        turns.extend([turn] if turns[-1:] != [turn] else [])
        said.extend([text] if text and said[-1:] != [text] else [])
        # Am Tisch hat nur ein Schild, wer dran ist: Die anderen Gesichter bleiben frei.
        if " von " in turn:
            assert page.locator("[data-person]").filter(visible=True).count() <= 1
        return False

    until(page, over)
    speeches = review["beitraege"]
    assert turns[-7:] == [f"{one['rolle']}, {n} von 7" for n, one in enumerate(speeches, 1)]
    [verdict, *others] = [one["text"] for one in speeches if one["text"]]
    assert said == [f"Prüfer lässt ausrichten: {verdict}", *others]
    expect(page.locator("#event")).to_contain_text(f"Ab jetzt gilt: {review['aenderung']}")
    expect(page.locator("[data-person]").filter(visible=True)).to_have_count(6)
    # Danach gehen alle an ihren Platz, und die Leitung hängt die Änderung ans Brett.
    page.clock.run_for(8000)
    page.get_by_role("button", name="Schwarzes Brett").click()
    first = known(page).first
    expect(first).to_contain_text(review["aenderung"])
    expect(first).to_contain_text("Rückblick 2")
    assert errors == []


def test_pause_go_on_and_skip(
    page: Page, app: App, bar: Locator, bubble: Locator, errors: list[str]
) -> None:
    stop_the_clock(page)
    page.goto(app.demo_at(AFTER))
    expect(bar).to_be_hidden()
    replay(page)
    until(page, lambda: bubble.count() == 1)
    press(page, "Pause")
    page.clock.run_for(250)
    expect(bar).to_contain_text("Pause, 1 von 7")
    text = bubble.inner_text()
    page.clock.run_for(20_000)
    expect(bar).to_contain_text("Pause, 1 von 7")
    expect(bubble).to_have_text(text)
    press(page, "Weiter")
    until(page, lambda: "Spiel, 2 von 7" in bar.inner_text())
    press(page, "Überspringen")
    page.clock.run_for(250)
    expect(bar).to_be_hidden()
    expect(bubble).to_have_count(0)
    expect(page.locator("#meeting")).to_be_focused()
    expect(page.locator("#event")).to_contain_text("Das Meeting ist vorbei. Ab jetzt gilt: ")
    # Auf den Schildern steht wieder, was jeder tut.
    expect(page.locator("[data-person=mondhafen-grafik] .tag")).to_contain_text("frei")
    assert errors == []


def test_meanwhile_an_empty_desk_still_starts_somebody_who_then_sits_down_too(
    page: Page, app: App, bar: Locator, bubble: Locator, errors: list[str]
) -> None:
    stop_the_clock(page)
    page.goto(app.demo_at(AFTER))
    replay(page)
    until(page, lambda: bubble.count() == 1)
    vacant = page.get_by_role("list", name="Leere Tische").get_by_role("button")
    expect(vacant.filter(visible=True)).to_have_count(3)
    vacant.first.click()
    dialog = page.locator("#start-list")
    dialog.get_by_role("button", name="Prüfer", exact=True).click()
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("[data-person=mondhafen-neu-1]")).to_have_count(1)
    expect(vacant).to_have_count(2)
    # Das Meeting geht weiter. Beim nächsten Mal sagt der Prüfer sein Urteil selbst.
    until(page, lambda: "Spiel, 2 von 7" in bar.inner_text())
    replay(page)
    until(page, lambda: "Prüfer, 1 von 7" in bar.inner_text() and bubble.count() == 1)
    expect(bubble).not_to_contain_text("lässt ausrichten")
    assert errors == []


def test_whoever_uses_the_keyboard_keeps_the_focus_when_it_ends_by_itself(
    page: Page, app: App, bar: Locator, bubble: Locator, errors: list[str]
) -> None:
    stop_the_clock(page)
    page.goto(app.demo_at(AFTER))
    replay(page)
    until(page, lambda: bubble.count() == 1)
    bar.get_by_role("button", name="Pause").focus()
    page.keyboard.press("Enter")
    page.clock.run_for(250)
    expect(bar.get_by_role("button", name="Weiter")).to_be_focused()
    page.keyboard.press("Enter")
    until(page, lambda: not bar.is_visible())
    expect(page.locator("#meeting")).to_be_focused()
    # Wer woanders ist, wird am Ende nicht weggeholt.
    replay(page)
    until(page, lambda: bubble.count() == 1)
    page.locator("#end").focus()
    until(page, lambda: not bar.is_visible())
    expect(page.locator("#end")).to_be_focused()
    assert errors == []


def test_replay_works_again_and_again_and_from_above_another_view(
    page: Page, app: App, bar: Locator, errors: list[str]
) -> None:
    stop_the_clock(page)
    page.goto(app.demo_at(AFTER))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.clock.run_for(250)
    for _ in range(2):
        press(page, "Schwarzes Brett")
        expect(known(page).first).to_contain_text("Rückblick 2")
        replay(page)
        expect(page.locator("#board")).to_be_hidden()
        page.clock.run_for(250)
        expect(bar).to_contain_text("Alle kommen an den Tisch")
        until(page, lambda: "Prüfer, 1 von 7" in bar.inner_text())
        press(page, "Überspringen")
        # Bis alle an ihrem Platz sind: Unterwegs läuft jemand vor der Tafel vorbei.
        page.clock.run_for(8000)
        expect(bar).to_be_hidden()
    assert errors == []


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_meeting_as_text_and_everything_around_it_fits(
    page: Page, app: App, bar: Locator, width: int, height: int
) -> None:
    def talkative(state: dict[str, Any]) -> None:
        review = team_of(state)["rueckblick"]
        review.update(aenderung=LONG)
        for one in review["beitraege"]:
            one.update(text=LONG)

    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(AFTER)
    pretend(page, app, talkative)
    page.locator("#meeting").click()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    press(page, "Als Text lesen")
    minutes = page.locator("#minutes")
    expect(minutes).to_be_focused()
    expect(page.locator("#meeting-list")).to_be_hidden()
    expect(minutes.get_by_role("heading", level=2)).to_have_text(re.compile("^Meeting 2, "))
    expect(minutes.get_by_role("listitem")).to_have_count(7)
    for beside in (False, True):
        if beside:
            minutes.get_by_role("button", name="Grafik", exact=True).click()
            expect(page.locator("#card")).to_be_visible()
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(minutes).to_be_hidden()
    replay(page)
    expect(bar).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


def test_with_motion_off_nobody_plays_it_but_it_can_be_read(
    page: Page, app: App, bar: Locator, errors: list[str]
) -> None:
    begins(page, app, moving=False)
    switch = page.get_by_role("group", name="Bewegung")
    expect(switch.get_by_label("Aus", exact=True)).to_be_checked()
    expect(page.locator("#event")).to_contain_text("Das Meeting beginnt")
    expect(bar).to_be_hidden()
    page.locator("#meeting").click()
    expect(page.get_by_role("button", name="Noch einmal ansehen")).to_be_hidden()
    expect(page.get_by_text("oben „Bewegung“ auf „An“ stellen")).to_be_visible()
    press(page, "Als Text lesen")
    expect(page.locator("#minutes").get_by_text("Ab jetzt gilt")).to_be_visible()
    assert errors == []


def test_before_the_first_meeting_there_is_nothing_to_replay(page: Page, app: App) -> None:
    def never(state: dict[str, Any]) -> None:
        team_of(state).update(rueckblick=None, fertig_seit_rueckblick=6)
        team_of(state)["meeting"]["rhythmus"] = "aufgaben"

    app.demo_at(AFTER)
    pretend(page, app, never)
    expect(page.locator("#meeting")).to_have_text("Meeting fällig")
    page.locator("#meeting").click()
    expect(page.get_by_text("6 Aufgaben sind seit dem letzten Rückblick fertig.")).to_be_visible()
    expect(page.get_by_text("Hier gab es noch keines.")).to_be_visible()
    buttons = page.locator("#meeting-list").get_by_role("button")
    expect(buttons).to_have_text(["Meeting einberufen"])


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, bubble: Locator, theme: str
) -> None:
    def check() -> None:
        # Während die Ansicht noch wächst, ist sie halb durchsichtig.
        page.evaluate("Promise.all(document.getAnimations().map(({ finished }) => finished))")
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(AFTER))
    page.locator("#meeting").click()
    check()
    press(page, "Noch einmal ansehen")
    expect(bubble).to_have_count(1, timeout=10_000)
    check()
    press(page, "Als Text lesen")
    expect(page.locator("#minutes")).to_be_visible()
    check()
    page.keyboard.press("Escape")
    press(page, "Schwarzes Brett")
    expect(page.locator("#board")).to_be_visible()
    check()
