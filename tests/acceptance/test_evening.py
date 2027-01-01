"""Feierabend mit einem Knopf (Spec 8), in der Vorführung mit einer Uhr, die der Test stellt."""

import json
import re
import threading
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from officorama.__main__ import server, with_demo_media
from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from tests.acceptance.conftest import App, caught_up, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
ASKS = 52.0
"""Grafik wartet gerade auf eine Antwort, alle anderen arbeiten."""
TESTER_IS_BACK = 93.0
CALM = 62
WAY: dict[str, Any] = {
    "stufe": None,
    "fehlt": [],
    "uebergabe": True,
    "unklar": [],
    "haelt_auf": None,
    "bis": None,
    "ueberfaellig": False,
    "von_hand": False,
    "geht": False,
    "warum": None,
}


class Clock:
    now = 0.0

    def __init__(self, page: Page, url: str) -> None:
        self.page, self.url = page, url

    def runs_until(self, seen: Locator, latest: float) -> None:
        """Eine halbe Minute im Büro ist hier ein Augenblick."""
        while not seen.is_visible():
            assert self.now < latest, self.page.locator("#evening").inner_text()
            self.now += 0.5
            caught_up(self.page, self.now)
            self.page.wait_for_timeout(120)


@pytest.fixture
def clock(page: Page, app: App) -> Iterator[Clock]:
    port = app.reserved.getsockname()[1]
    clock = Clock(page, app.url)
    sources, at = demo(clock=lambda: clock.now)
    clock.now = ASKS
    running = server(
        Building(with_demo_media(sources, at), at, Pace(publish=0.05, freshen=0.05)), port
    )
    thread = threading.Thread(target=running.run)
    thread.start()
    while not running.started:
        time.sleep(0.01)
    yield clock
    running.should_exit = True
    thread.join(10)


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#evening")


def row(view: Locator, name: str) -> Locator:
    return view.get_by_role("list", name="Wie weit jeder ist").locator("> li").filter(has_text=name)


def test_one_button_until_the_computer_may_be_switched_off(
    page: Page, clock: Clock, view: Locator, errors: list[str]
) -> None:
    page.goto(clock.url)
    bar = page.locator("#evening-bar")
    # Auch im zweiten Büro: Die Ampel gilt für den ganzen PC.
    page.get_by_role("button", name="Vereinsseite").first.click()
    bar.click()
    expect(view).to_contain_text("Im Terminal gestartet")
    view.get_by_role("button", name="Bescheid geben").click()
    expect(row(view, "Startseite")).to_contain_text("Macht fertig")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Mondhafen").first.click()
    bar.click()
    expect(view.get_by_label("Danach nach Hause schicken")).to_be_checked()
    view.get_by_role("button", name="Bescheid geben").click()

    rows = view.get_by_role("list", name="Wie weit jeder ist").locator("> li")
    expect(rows).to_have_count(5)
    expect(rows.first).to_contain_text("Grafik wartet auf deine Antwort.")
    expect(rows.first.get_by_role("button", name="Ohne sie weiter")).to_be_visible()
    expect(page.locator("#closing")).not_to_have_text("PC kann aus")
    clock.runs_until(row(view, "Kräne steuern").get_by_text("Zu Hause"), ASKS + 60)
    expect(row(view, "Leitung")).to_contain_text("Wartet auf die anderen.")
    # Der Tester kommt aus dem Terminal zurück. Geschähe das erst danach, wäre der Feierabend zu
    # Ende. Nach Hause schicken kann ihn das Büro nicht.
    clock.now = max(clock.now, TESTER_IS_BACK)
    over = view.get_by_role("heading", name="Der Feierabend ist vorbei, eine Person ist noch da")
    clock.runs_until(over, ASKS + 80)
    clock.runs_until(view.get_by_text("PC kann aus"), ASKS + 100)
    expect(bar).to_have_text("Feierabend ist vorbei")
    view.get_by_role("button", name="Schließen", exact=True).last.click()
    expect(view.get_by_role("button", name="Niemand ausgewählt")).to_be_visible()
    assert errors == []


def test_who_hears_what_is_up_to_the_user(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(app.demo_at(CALM))
    page.locator("#evening-bar").click()
    lead, words = view.get_by_label("Das liest die Leitung"), view.get_by_label("Das liest jeder")
    expect(words).to_have_value(re.compile("30 Minuten"))
    view.get_by_label("So viele Minuten hat jeder noch").fill("45")
    expect(words).to_have_value(re.compile("45 Minuten"))
    words.fill("Schluss für heute.")
    view.get_by_label("So viele Minuten hat jeder noch").fill("20")
    expect(lead).to_have_value(re.compile("20 Minuten"))
    expect(words).to_have_value("Schluss für heute.")
    view.get_by_role("button", name="Text kopieren für Tester").click()
    expect(view).to_contain_text("Der Text ist kopiert.")
    assert page.evaluate("navigator.clipboard.readText()") == "Schluss für heute."
    who = view.get_by_role("list", name="Wer Bescheid bekommt")
    who.get_by_label("Leitung").uncheck()
    expect(lead).to_be_hidden()
    who.get_by_label("Grafik").uncheck()
    with page.expect_request("**/feierabend") as sent:
        view.get_by_role("button", name="Bescheid geben").click()
    plan: dict[str, Any] = json.loads(sent.value.post_data or "")
    assert plan["text"] == "Schluss für heute."
    assert (plan["minuten"], plan["nach_hause"], len(plan["personen"])) == (20, True, 3)
    # Wer keinen Bescheid bekam, steht trotzdem da, mit dem, was noch fehlt.
    expect(view.get_by_text("Die Übergabe fehlt noch.").first).to_be_visible()
    view.get_by_role("button", name="Doch weitermachen").click()
    expect(view.get_by_role("button", name="Bescheid geben")).to_be_visible()
    assert errors == []


def test_the_user_decides_about_whoever_holds_it_up(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    app.demo_at(CALM)

    def late(state: dict[str, Any]) -> None:
        office = state["bueros"][0]
        office["feierabend"] = {"seit": state["zeit"], "nach_hause": True, "vorbei": None}
        for person in office["personen"]:
            if person["rolle"] == "Spiel":
                person["heimweg"] = WAY | {
                    "stufe": "macht_fertig",
                    "ueberfaellig": True,
                    "bis": state["zeit"],
                    "fehlt": ["Spiel arbeitet noch."],
                }
            elif person["rolle"] == "Grafik":
                person["heimweg"] = WAY | {"stufe": "fertig"}

    pretend(page, app, late)
    page.locator("#evening-bar").click()
    expect(page.locator("#evening-bar")).to_have_text("Feierabend: 1 von 2 fertig")
    expect(row(view, "Spiel")).to_contain_text("Sollte um")
    for name, kind in (
        ("Noch 15 Minuten", "mehr_zeit"),
        ("Zwischenstand sichern und Schluss", "schluss"),
        ("Ohne sie weiter", "ohne"),
    ):
        with page.expect_request("**/personen/*/feierabend") as sent:
            row(view, "Spiel").get_by_role("button", name=name).click()
        assert sent.value.post_data_json == {"art": kind}
    with page.expect_request("**/personen/*/nach-hause"):
        row(view, "Grafik").get_by_role("button", name="Nach Hause schicken").click()
    # Die Vorführung kennt den Feierabend nicht und lehnt ab: Der Grund steht da.
    expect(view.get_by_role("status")).not_to_be_empty()


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_it_fits_and_everybody_can_use_it(
    page: Page, app: App, view: Locator, size: tuple[int, int], theme: Any
) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.emulate_media(color_scheme=theme)
    page.goto(app.demo_at(CALM))
    page.locator("#evening-bar").click()
    for name in ("Bescheid geben", "Doch weitermachen"):
        press = view.get_by_role("button", name=name)
        expect(press).to_be_in_viewport()
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        found = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert found.violations_count == 0, found.generate_report()
        press.click()


def test_the_card_says_what_is_missing_before_she_can_go(page: Page, app: App) -> None:
    app.demo_at(110)
    missing = ["Fabriken am Kai hat im Worktree foerderband einen Commit noch nicht gepusht."]

    def lacks(state: dict[str, Any]) -> None:
        for person in state["bueros"][0]["personen"]:
            if person["rolle"] == "Industrie":
                person["heimweg"] = WAY | {"fehlt": missing}

    def ready(state: dict[str, Any]) -> None:
        for person in state["bueros"][0]["personen"]:
            if person["rolle"] == "Industrie":
                person["heimweg"] = WAY

    part = page.locator("#card section").filter(
        has=page.get_by_role("heading", name="Nach Hause", exact=True)
    )
    send = part.get_by_role("button", name="Nach Hause schicken")
    pretend(page, app, lacks)
    page.locator("[data-person=mondhafen-industrie]").get_by_role("button").click()
    line = part.get_by_role("listitem")
    expect(line).to_have_text(missing)
    found, card = line.bounding_box(), page.locator("#card").bounding_box()
    assert found
    assert card
    assert found["width"] > card["width"] / 2  # Nicht Wort für Wort untereinander.
    expect(send).to_be_hidden()
    page.unroute_all()
    pretend(page, app, ready)
    page.locator("[data-person=mondhafen-industrie]").get_by_role("button").click()
    with page.expect_request("**/personen/mondhafen-industrie/nach-hause"):
        send.click()
