"""Mit dem Hauptbranch mitkommen: alte Branches holen der Reihe nach auf, und nur wer dieselben
Dateien ändert, hört von einem neuen Commit (Spec 3.4 und 8). Die Uhr der Vorführung stellt der
Test."""

import re
import threading
import time
from collections.abc import Callable, Iterator

import pytest
from playwright.sync_api import Locator, Page, expect

from officorama.__main__ import server, with_demo_media
from officorama.buero.adapters.demo import demo
from officorama.buero.application.building import Building, Pace
from officorama.buero.ports.sources import Sources
from tests.acceptance.conftest import App, caught_up
from tests.acceptance.test_kanban import PROTRUDING, card, meanwhile
from tests.acceptance.test_merging import ARRIVES
from tests.acceptance.test_offices import accessible

CALM = 108.0
KAI, FOG = "karte-8-anlegen", "nebel"


class Show:
    def __init__(self, page: Page, url: str) -> None:
        self.page, self.url = page, url
        self.now = 0.0
        self.sources: Sources

    def runs_until(self, seen: Callable[[], bool], latest: float) -> None:
        end = self.now + latest
        while not seen():
            assert self.now < end, self.page.locator("#git").inner_text()
            self.now += 0.5
            caught_up(self.page, self.now)
            self.page.wait_for_timeout(100)

    def letters(self, beginning: str) -> list[tuple[str | None, str]]:
        """Wer eine Nachricht bekam, die so beginnt, und was darin steht."""
        return [
            (person.role, letter.text)
            for person in self.sources.people.read().value
            for letter in person.letters
            if letter.text.startswith(beginning)
        ]


@pytest.fixture
def show(page: Page, app: App) -> Iterator[Show]:
    port = app.reserved.getsockname()[1]
    show = Show(page, app.url)
    show.sources, at = demo(clock=lambda: show.now)
    show.now = CALM
    building = Building(
        with_demo_media(show.sources, at), at, Pace(publish=0.05, dispatch=0.05, freshen=0.05)
    )
    running = server(building, port)
    thread = threading.Thread(target=running.run)
    thread.start()
    while not running.started:
        time.sleep(0.01)
    yield show
    running.should_exit = True
    thread.join(10)


def row(view: Locator, branch: str) -> Locator:
    name = view.page.locator("strong", has_text=re.compile(f"^{re.escape(branch)}$"))
    return view.locator(".group.wartet li").filter(has=name)


def tidy(page: Page) -> None:
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)


def test_two_branches_catch_up_one_after_the_other(
    page: Page, show: Show, errors: list[str]
) -> None:
    page.goto(show.url)
    page.locator(".on-wall.screen").click()
    view = page.locator("#git")
    ask = re.compile("^Aufholen lassen$")
    # Der Nutzer drückt erst beim einen, dann beim anderen. Zuerst kommt, worauf Karten warten.
    row(view, FOG).get_by_role("button", name=ask).click()
    expect(row(view, FOG).get_by_role("button", name=ask)).to_be_hidden()
    row(view, KAI).get_by_role("button", name=ask).click()
    queue = view.locator(".catch-queue")
    expect(queue).to_contain_text("2 Branches sollen aufholen, einer nach dem anderen.")
    expect(view.locator(".catching", has_text="ist gebeten aufzuholen")).to_have_count(1)
    tidy(page)

    done = "1 Branch soll aufholen."
    show.runs_until(lambda: done in queue.inner_text(), 30)
    expect(view.locator(".catching", has_text="ist gebeten aufzuholen")).to_have_count(1)
    show.runs_until(queue.is_hidden, 30)
    assert len(show.letters("Aufholen, vom Büro")) == 2
    assert errors == []


def test_all_at_once_and_ended_again(page: Page, show: Show, errors: list[str]) -> None:
    page.goto(show.url)
    page.locator(".on-wall.screen").click()
    view = page.locator("#git")
    view.get_by_role("button", name=re.compile("^[0-9]+ aufholen lassen$")).click()
    queue = view.locator(".catch-queue")
    expect(queue).to_contain_text("aufholen")
    expect(row(view, KAI).locator(".catching")).not_to_be_empty()
    tidy(page)
    queue.get_by_role("button", name="Aufholen beenden").click()
    expect(queue).to_be_hidden()
    expect(row(view, KAI).get_by_role("button", name="Aufholen lassen")).to_be_visible()
    assert errors == []


def test_only_who_changes_the_same_file_hears_of_a_merge(
    page: Page, show: Show, errors: list[str]
) -> None:
    page.goto(show.url)
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    card(page, 9).locator(".card-title").click()
    part = page.locator("#tasks .merge-part")
    part.get_by_role("button", name="Zusammenführen").click()
    expect(part.get_by_role("status")).to_contain_text(
        "Zusammengeführt mit Commit", timeout=ARRIVES
    )
    head = "Hinweis vom Büro, keine Anweisung"
    show.runs_until(lambda: bool(show.letters(head)), 120)
    [(role, hint)] = show.letters(head)
    assert role == "Leveldesign"
    assert "game/industrie/kiste.gd" in hint
    assert errors == []


def test_a_card_waits_until_the_one_it_needs_is_in_the_main_branch(
    page: Page, app: App, show: Show, errors: list[str]
) -> None:
    """Spec 3.9, ADR 0075: Karte 18 braucht Karte 8, und deren Branch stößt mit dem Hauptbranch
    zusammen."""
    page.goto(show.url)
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    waits = card(page, 18)
    expect(waits).to_contain_text(
        "Wartet auf 8: geprüft, aber nicht im Hauptbranch, Konflikt in game/hafen/kai.gd"
    )
    waits.locator(".card-title").click()
    detail = page.locator("#tasks .detail")
    expect(detail.locator(".waits")).to_contain_text("Konflikt in game/hafen/kai.gd")
    tidy(page)
    # Der Grund führt zu Karte 8. Von Hand geht es dort auch nicht.
    detail.locator(".waits").get_by_role("button", name="8", exact=True).click()
    expect(detail.locator(".stand")).to_contain_text("auf Branch karte-8-anlegen, noch nicht im")
    part = page.locator("#tasks .merge-part")
    part.get_by_role("button", name="Zusammenführen").click()
    expect(part.get_by_role("status")).to_contain_text(
        "Es ist nichts zusammengeführt.", timeout=ARRIVES
    )
    tidy(page)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")

    page.locator(".on-wall.screen").click()
    view = page.locator("#git")
    row(view, KAI).get_by_role("button", name="Aufholen lassen").click()
    expect(view.locator(".catch-queue")).to_be_visible()
    show.runs_until(view.locator(".catch-queue").is_hidden, 60)
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    expect(waits).to_contain_text("Wartet auf 8: geprüft, aber noch nicht im Hauptbranch")
    # Was dabei auf den Branch kam, prüft der Nutzer noch einmal. So lange ist sie wieder offen.
    again = {"spalte": "als_naechstes", "grund": "Der Hauptbranch kam herein."}
    meanwhile(page, app, "karten/8/verschieben", again)
    for column in ("in_arbeit", "pruefen"):
        meanwhile(page, app, "karten/8/verschieben", {"spalte": column})
    expect(waits.locator(".waits")).to_have_text("Wartet auf 8")
    meanwhile(page, app, "karten/8/verschieben", {"spalte": "fertig"})
    expect(waits).to_contain_text(
        "Wartet auf 8: geprüft, aber noch nicht im Hauptbranch", timeout=ARRIVES
    )
    card(page, 8).locator(".card-title").click()
    part.get_by_role("button", name=re.compile("usammenführen|Noch einmal")).first.click()
    expect(part.get_by_role("status")).to_contain_text(
        "Zusammengeführt mit Commit", timeout=ARRIVES
    )
    expect(waits).to_contain_text("Frei: 8 ist fertig", timeout=ARRIVES)
    expect(detail.locator(".stand")).to_be_hidden()
    assert errors == []
