"""Feierabend mit Meeting, der Tagesabschluss und „Weitermachen“ am nächsten Morgen (Spec 8), in
der Vorführung mit einer Uhr, die der Test stellt."""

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
from tests.rounds import Rounds

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
EVENING = 101.0
"""Von hier an ist das Meeting vor dem Ende des Tages vorbei."""
MIDNIGHT = 180.0


class Clock:
    now = 0.0

    def __init__(self, page: Page, url: str, rounds: Rounds) -> None:
        self.page, self.url, self.rounds = page, url, rounds

    def runs_until(self, seen: Locator, latest: float = MIDNIGHT - 1) -> None:
        while not seen.is_visible() and self.now < latest:
            self.now += 1
            self.rounds.settle(evening=self.now < MIDNIGHT)
            caught_up(self.page, self.now)
            self.page.wait_for_timeout(50)
        # Der letzte geht in der letzten Minute des Tages. Dass er weg ist, kommt etwas später an.
        expect(seen).to_be_visible()


@pytest.fixture
def clock(page: Page, app: App, monkeypatch: pytest.MonkeyPatch) -> Iterator[Clock]:
    port = app.reserved.getsockname()[1]
    clock = Clock(page, app.url, Rounds(monkeypatch))
    sources, at = demo(clock=lambda: clock.now)
    clock.now = EVENING
    pace = Pace(publish=0.05, freshen=0.05, meeting=0.1, muster=0.05)
    running = server(Building(with_demo_media(sources, at), at, pace), port)
    thread = threading.Thread(target=running.run)
    thread.start()
    while not running.started:
        time.sleep(0.01)
    yield clock
    running.should_exit = True
    thread.join(10)


def test_from_the_meeting_to_the_next_morning(page: Page, clock: Clock, errors: list[str]) -> None:
    page.goto(clock.url)
    view, summary = page.locator("#evening"), page.locator("#dayend")
    carry_on = page.locator("#squads-middle").filter(has_text="Weitermachen")
    expect(page.locator("#open-dayend")).to_be_hidden()
    page.locator("#evening-bar").click()
    view.get_by_label("Vorher Meeting").check()
    view.get_by_role("button", name="Bescheid geben").click()

    expect(view).to_contain_text("Meeting: beginnt, sobald alle übergeben haben")
    clock.runs_until(view.get_by_text("Meeting: Der Prüfer wertet aus"))
    expect(
        view.get_by_role("heading", name="Alle haben übergeben, jetzt ist Meeting")
    ).to_be_visible()
    expect(view.get_by_role("button", name="Ausfallen lassen")).to_be_visible()
    clock.runs_until(view.get_by_text("Das Meeting ist gehalten"))
    clock.runs_until(view.get_by_role("heading", name="Alle sind fertig und gehen nach Hause"))
    # Im Hauptordner liegen Änderungen, die von anderen sein können: Da wartet sie auf den Klick.
    # Ohne ihn ginge sie erst in der letzten Sekunde des Tages.
    lead = view.locator("li").filter(has_text="Sophie")
    lead.get_by_role("button", name="Nach Hause schicken").click()
    over = re.compile("Der Feierabend ist vorbei|Alle sind zu Hause")
    clock.runs_until(view.get_by_role("heading", name=over))

    view.get_by_role("button", name="Tagesabschluss ansehen").click()
    expect(summary).to_contain_text("So war es am Schluss")
    expect(summary).to_contain_text("Hol vor jedem Push zuerst den Stand von main.")
    steps = summary.locator(".steps > li")
    expect(steps).to_have_count(5)
    expect(steps.filter(has_text="Leuchtturm")).to_contain_text("Ihn bei Nacht im Spiel ansehen")
    expect(steps.filter(has_text="Leuchtturm")).to_contain_text(
        "Macht mit Opus 5.6, xhigh weiter, wie an diesem Abend."
    )
    expect(summary).not_to_contain_text("fehlt")
    page.keyboard.press("Escape")

    clock.now = MIDNIGHT + 0.2
    expect(carry_on).to_be_visible()
    expect(carry_on).to_contain_text(
        "Leitung, Coder, Grafik (Opus 5.6, xhigh), Leveldesign und Performance"
    )
    carry_on.click()
    people = page.locator("[data-person^=mondhafen-]")
    clock.runs_until(people.nth(2), MIDNIGHT + 120)
    expect(carry_on).to_be_hidden()
    grafik = page.get_by_role("button", name=re.compile("^Grafik"))
    clock.runs_until(grafik.first, MIDNIGHT + 120)
    grafik.first.click()
    clock.runs_until(page.locator("#card").get_by_text("Opus 5.6, xhigh"), MIDNIGHT + 160)
    assert errors == []


def test_the_user_calls_the_meeting_off(page: Page, clock: Clock) -> None:
    page.goto(clock.url)
    view = page.locator("#evening")
    page.locator("#evening-bar").click()
    view.get_by_label("Vorher Meeting").check()
    view.get_by_role("button", name="Bescheid geben").click()
    view.get_by_role("button", name="Ausfallen lassen").click()
    expect(view).to_contain_text("Das Meeting fällt heute aus")
    expect(view.get_by_role("button", name="Ausfallen lassen")).to_be_hidden()


STEP: dict[str, Any] = {
    "person": "mondhafen-grafik",
    "name": "Leuchtturm",
    "rolle": "Grafik",
    "aufgabe": "14: Leuchtturm in der Hafeneinfahrt",
    "schritt": "Ihn bei Nacht im Spiel ansehen und die Farbe des Lichts festlegen. " * 4,
    "uebergabe": "2026-12-28T16:20:00+01:00",
    "fehlt": False,
}
LACKS = STEP | {
    "person": "mondhafen-spiel",
    "name": "Kevin",
    "rolle": "Coder",
    "schritt": None,
    "uebergabe": None,
    "fehlt": True,
}
OWN = {
    "person": "mondhafen-grafik",
    "rolle": "Grafik",
    "modell": "claude-fable-5-2",
    "aufwand": "high",
}
SUMMARY: dict[str, Any] = {
    "tag": "2026-12-28",
    "seit": "2026-12-28T15:50:00+01:00",
    "stand": "2026-12-28T16:55:00+01:00",
    "fertig": True,
    "geschafft": [
        {"zeit": "2026-12-28T14:20:00+01:00", "text": f"{number}: Der Kran", "wer": "Coder"}
        for number in range(14)
    ],
    "weiter": [STEP, LACKS],
    "fragen": ["Dürfen die alten Möwen aus dem Spiel?"],
    "meeting": {"stufe": "gescheitert", "aenderung": None, "warum": "Der Prüfer kam nicht."},
    "pc_kann_aus": False,
    "laeuft": ["Tester ist noch da."],
    "verbrauch": None,
}


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_page_fits_and_says_what_is_missing(
    page: Page, app: App, size: tuple[int, int], theme: Any
) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.emulate_media(color_scheme=theme)
    app.demo_at(62)

    def yesterday(state: dict[str, Any]) -> None:
        state["bueros"][0]["tagesabschluss"] = {
            "tag": "2026-12-28",
            "fertig": True,
            "weiter": ["Grafik", "Coder"],
            "modelle": [OWN],
        }

    days = ["2026-12-27", "2026-12-28"]
    page.route(
        "**/api/bueros/mondhafen/tagesabschluss**",
        lambda route: route.fulfill(json={"tage": days, "abschluss": SUMMARY}),
    )
    pretend(page, app, yesterday)
    page.locator("#open-dayend").click()
    view = page.locator("#dayend")
    lacks = view.locator(".steps > li").filter(has_text="Kevin")
    expect(lacks).to_contain_text("Kein nächster Schritt bekannt")
    expect(lacks).to_contain_text("Die Übergabe von diesem Abend fehlt.")
    expect(lacks).not_to_contain_text("Macht mit")
    expect(view.locator(".steps > li").first).to_contain_text(
        "Macht mit Fable 5.2, high weiter, wie an diesem Abend. "
        "Für die Rolle gewählt ist Sonnet, high."
    )
    expect(view.locator(".again")).to_contain_text("Grafik (Fable 5.2, high) und Coder")
    expect(view).to_contain_text("Der Prüfer kam nicht.")
    expect(view).to_contain_text("Für diesen Tag nicht bekannt.")
    expect(view.get_by_label("Welcher Tag").locator("option")).to_have_text(
        ["Montag, 28. Dezember", "Sonntag, 27. Dezember"]
    )
    expect(view.get_by_role("button", name="Weitermachen")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    found = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert found.violations_count == 0, found.generate_report()
    with page.expect_request("**/tagesabschluss?tag=2026-12-27"):
        view.get_by_label("Welcher Tag").select_option("2026-12-27")
