"""Ein Meeting am Board (Spec 6), vom Knopf bis zur Regel, in der Vorführung mit einer Uhr, die der
Test stellt."""

import re
import threading
import time
from collections.abc import Iterator
from datetime import UTC, datetime

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from officorama.__main__ import server, with_demo_media
from officorama.board.application.board import Board
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import Actor
from officorama.board.domain.meetings import LONGEST_RULE
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.shared.language import Language, speaking
from tests.acceptance.conftest import App, caught_up
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_page import wait_until
from tests.acceptance.test_panels import PROTRUDING
from tests.rounds import Rounds

CHANGE = "Hol vor jedem Push zuerst den Stand von main."
BEGIN, LATEST = 60.0, 110.0
GRAFIK = Actor("mondhafen-grafik", "Leuchtturm", "Grafik")
INDUSTRIE = Actor("mondhafen-industrie", "Fabriken", "Leveldesign")


class Clock:
    """Anders als am Feierabend geht hier niemand nach Hause."""

    now = 40.0

    def __init__(self, page: Page, url: str, rounds: Rounds) -> None:
        self.page, self.url, self.rounds = page, url, rounds

    def runs_until(self, seen: Locator, latest: float = LATEST) -> None:
        while not seen.is_visible():
            assert self.now < latest, self.page.locator("#for-you-items").inner_text()
            self.now += 1
            self.rounds.settle(evening=False)
            caught_up(self.page, self.now - Clock.now)  # Die Vorführung begann bei 40.
            self.page.wait_for_timeout(50)


@pytest.fixture
def boards() -> list[Board]:
    """Dahinein kommt das Board der Vorführung."""
    return []


@pytest.fixture
def clock(
    page: Page, app: App, monkeypatch: pytest.MonkeyPatch, boards: list[Board]
) -> Iterator[Clock]:
    clock = Clock(page, app.url, Rounds(monkeypatch))
    # Sonst vergehen zwischen zwei Blicken aufs Board zwanzig Minuten der Vorführung.
    monkeypatch.setattr(OfficeBoards, "interval", 0.05)
    sources, at = demo(clock=lambda: clock.now)
    assert sources.board
    boards.append(sources.board)
    clock.now = BEGIN
    pace = Pace(publish=0.05, freshen=0.05, muster=0.05, dispatch=0.05)
    running = server(
        Building(with_demo_media(sources, at), at, pace), app.reserved.getsockname()[1]
    )
    thread = threading.Thread(target=running.run)
    thread.start()
    while not running.started:
        time.sleep(0.01)
    yield clock
    running.should_exit = True
    thread.join(10)


def proposed(page: Page, clock: Clock) -> Locator:
    """Beruft eines ein und wartet, bis der Vorschlag in „Für dich“ steht."""
    page.goto(clock.url)
    page.locator("#meeting").click()
    listed = page.locator("#meeting-list")
    listed.get_by_role("button", name="Meeting einberufen").click()
    clock.runs_until(listed.get_by_text(re.compile(r"Meeting \d+ läuft")))
    expect(listed.get_by_role("button", name="Meeting einberufen")).to_be_hidden()
    expect(listed.get_by_role("button", name="Abbrechen")).to_be_visible()
    page.keyboard.press("Escape")
    page.locator("#for-you").click()
    entry = page.locator("#for-you-items > li").filter(has_text=CHANGE)
    clock.runs_until(entry)
    return entry


def entry_of(board: Board, actor: Actor) -> str:
    """Womit eine Sitzung dieser Rolle anfängt."""
    say = speaking(Language.GERMAN)
    return ToolDesk(board, "mondhafen", actor, say, lambda: datetime.now(UTC)).begin()


def test_from_the_button_to_the_entry_of_the_role(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    entry = proposed(page, clock)
    expect(entry).to_contain_text("Änderung aus dem Meeting")
    expect(entry).to_contain_text("Für Leveldesign und Grafik")
    entry.get_by_role("button", name="Ändern", exact=True).click()
    expect(entry.get_by_role("textbox")).to_have_value(CHANGE)
    expect(entry.get_by_role("textbox")).to_have_attribute("maxlength", f"{LONGEST_RULE}")
    entry.get_by_role("checkbox", name="Leveldesign").uncheck()
    entry.get_by_role("button", name="So geändert machen").click()
    expect(entry).to_be_hidden()

    [board] = boards
    for actor, applies in ((GRAFIK, True), (INDUSTRIE, False)):
        assert (CHANGE in entry_of(board, actor)) is applies

    page.keyboard.press("Escape")
    page.locator("#open-numbers").click()
    view = page.locator("#numbers")
    view.get_by_role("button", name=CHANGE).click()
    rule = view.locator(".rule")
    expect(rule).to_contain_text("Beschlossen in Meeting")
    expect(rule).to_contain_text("Für Grafik")
    expect(rule).to_contain_text("Das kennen: Grafik")
    view.get_by_role("button", name="Beenden", exact=True).click()
    expect(rule).to_contain_text("Gilt nicht mehr")
    expect(view.get_by_role("button", name="Beenden", exact=True)).to_be_hidden()
    assert errors == []


def test_declined_it_is_gone_and_nobody_hears_of_it(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    entry = proposed(page, clock)
    entry.get_by_role("button", name="Nicht", exact=True).click()
    expect(entry).to_be_hidden()
    [board] = boards
    assert CHANGE not in entry_of(board, GRAFIK)
    assert errors == []


def leaves_it_to_the_lead(page: Page, clock: Clock) -> None:
    """In den Einstellungen des Büros."""
    page.goto(clock.url)
    page.locator("#open-settings").click()
    settings = page.locator("#settings")
    settings.locator(".areas").get_by_role("button", name="Mondhafen").click()
    choice = settings.get_by_role("combobox", name="Über Änderungen aus dem Meeting entscheidet")
    expect(choice).to_have_value("nutzer")
    choice.select_option("leitung")
    expect(settings.locator("[role=status]")).to_contain_text("Gespeichert")
    page.keyboard.press("Escape")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_left_to_the_lead_it_decides_unless_the_user_gets_there_first(
    page: Page, clock: Clock, boards: list[Board], errors: list[str], theme: str
) -> None:
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    leaves_it_to_the_lead(page, clock)
    entry = proposed(page, clock)
    expect(entry).to_contain_text("Darüber entscheidet die Leitung. Du kannst ihr zuvorkommen.")
    expect(entry.get_by_role("button", name="So machen", exact=True)).to_be_visible()
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)

    page.keyboard.press("Escape")
    page.locator("#open-numbers").click()
    view = page.locator("#numbers")
    expect(view.get_by_role("button", name=CHANGE)).to_contain_text("wartet auf die Leitung")
    view.get_by_role("button", name=CHANGE).click()
    rule = view.locator(".rule")
    expect(rule).to_contain_text("Darüber entscheidet die Leitung, du kannst ihr zuvorkommen.")
    clock.runs_until(rule.get_by_text("Beschlossen in Meeting"), latest=170)
    expect(rule).to_contain_text(": Leitung.")
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)
    [board] = boards
    assert CHANGE in entry_of(board, GRAFIK)
    # Beenden kann der Nutzer sie trotzdem.
    view.get_by_role("button", name="Beenden", exact=True).click()
    expect(rule).to_contain_text(": du.")
    assert errors == []


def test_called_off_nothing_changes_and_the_next_can_begin(page: Page, clock: Clock) -> None:
    page.goto(clock.url)
    page.locator("#meeting").click()
    listed = page.locator("#meeting-list")
    call = listed.get_by_role("button", name="Meeting einberufen")
    call.click()
    listed.get_by_role("button", name="Abbrechen").click()
    expect(call).to_be_visible()
    expect(listed).not_to_contain_text("läuft")


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_everything_about_it_fits_and_everybody_can_use_it(
    page: Page, clock: Clock, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    entry = proposed(page, clock)
    entry.get_by_role("button", name="Ändern", exact=True).click()
    check()
    page.keyboard.press("Escape")
    page.locator("#meeting").click()
    check()
    page.locator("#meeting-list").get_by_role("button", name="Als Text lesen").click()
    minutes = page.locator("#minutes")
    expect(minutes.locator(".proposal")).to_contain_text(CHANGE)
    expect(minutes).to_contain_text("Darin waren sie sich nicht einig")
    expect(minutes.locator("ol > li")).not_to_have_count(0)
    check()
    page.keyboard.press("Escape")
    page.locator("#open-numbers").click()
    page.locator("#numbers").get_by_role("button", name=CHANGE).click()
    expect(page.locator("#numbers .rule")).to_contain_text("Es gilt erst, wenn du ja sagst")
    check()


LOOKING_BACK = "Meeting 1, 2 und 3 kosteten zusammen mindestens"


def after_three(page: Page, app: App) -> Locator:
    """Die Vorführung nach drei Meetings, mit offener Liste."""
    app.start("--vorfuehrung", "--zeit", "62", "--nach-meetings")
    page.goto(app.url)
    page.locator("#meeting").click()
    listed = page.locator("#meeting-list")
    expect(listed).to_contain_text(LOOKING_BACK)
    return listed


def test_after_three_it_says_whether_they_were_worth_it_and_changes_nothing_by_itself(
    page: Page, app: App, errors: list[str]
) -> None:
    listed = after_three(page, app)
    expect(listed).to_contain_text("Verbrauch: 347 Tsd. Tokens")
    expect(listed).to_contain_text("Die Änderung daraus half nicht.")
    opener = page.locator("#meeting")
    expect(opener).to_have_text("Meeting zum Feierabend")
    weekly = listed.get_by_role("button", name="Einmal in der Woche")
    held: list[Route] = []
    page.route("**/api/bueros/*/meeting", held.append)
    weekly.focus()
    page.keyboard.press("Enter")
    expect(listed.get_by_text("Umgestellt.", exact=True)).to_be_focused()
    expect(opener).not_to_have_text("Meeting zum Feierabend")
    wait_until(page, lambda: bool(held), wanted=True)
    expect(weekly).to_be_hidden()  # Auch solange die neue Bilanz noch nicht da ist.
    for route in held:
        route.continue_()
    page.unroute("**/api/bueros/*/meeting")
    expect(weekly).to_be_hidden()
    page.reload()
    page.locator("#meeting").click()
    expect(listed).to_contain_text(LOOKING_BACK)
    expect(weekly).to_be_hidden()
    assert errors == []


def test_who_wants_to_go_on_like_this_is_not_asked_again(
    page: Page, app: App, errors: list[str]
) -> None:
    listed = after_three(page, app)
    listed.get_by_role("button", name="So lassen").focus()
    page.keyboard.press("Enter")
    expect(listed.get_by_text("Es bleibt dabei.")).to_be_focused()
    weekly = listed.get_by_role("button", name="Einmal in der Woche")
    expect(weekly).to_be_hidden()
    page.reload()
    page.locator("#meeting").click()
    expect(listed).to_contain_text(LOOKING_BACK)
    expect(weekly).to_be_hidden()
    expect(page.locator("#meeting")).to_have_text("Meeting zum Feierabend")
    assert errors == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_whether_they_were_worth_it_fits_and_everybody_can_use_it(
    page: Page, app: App, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    after_three(page, app)
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)
