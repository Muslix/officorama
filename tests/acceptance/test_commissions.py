"""Aufträge: mehrere Wünsche in einem Text, und was daraus wurde (Spec 2 und 3.9).

Im Mondhafen gibt es drei: Der erste ist fertig, beim zweiten wartet Karte 19 auf Frage 11
und Idee 21 auf ein Ja, und aus dem dritten hat die Leitung noch keine Karten gemacht.
"""

import re

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_kanban import PROTRUDING
from tests.acceptance.test_offices import accessible, ready


@pytest.fixture
def strip(page: Page, app: App) -> Locator:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name=re.compile("^(Aufgaben|Tasks)$")).click()
    return page.locator("#tasks .commissions")


def tidy(page: Page) -> None:
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)


def test_each_one_shows_what_is_done_and_what_waits_for_the_user(
    page: Page, strip: Locator, errors: list[str]
) -> None:
    rows = strip.locator(".commission-list > li")
    expect(rows).to_contain_text(["Auftrag 2", "Auftrag 3", "Auftrag 1"])
    expect(rows).to_contain_text(["1 von 7 fertig", "Noch keine Karten", "Fertig: alle 2 Karten"])
    expect(rows.nth(0)).to_contain_text("Frage 11")
    expect(rows.nth(1).locator(".waits")).to_be_hidden()
    rows.nth(0).locator("summary").click()
    expect(rows.nth(0)).to_contain_text("Laternen am Kai und ein Leuchtturm")
    tidy(page)
    rows.nth(0).get_by_role("button", name="19 Hafen bei Sturm").click()
    expect(page.locator("#tasks .detail .where")).to_contain_text("Aus Auftrag 2")
    rows.nth(0).get_by_role("button", name="Frage 11").click()
    expect(page.locator('#tasks .lane.fragen li[data-key$=":11"]')).to_be_in_viewport()
    assert errors == []


def test_write_one_and_take_it_back(page: Page, strip: Locator, errors: list[str]) -> None:
    start = page.get_by_role("button", name="Auftrag …")
    start.click()
    field = strip.get_by_label("Was soll geschehen?")
    expect(field).to_be_focused()
    field.fill("Der Hafen im Winter:\n- Schnee\n- Eisschollen")
    tidy(page)
    # Zu heißt nicht weg, und das Board bleibt offen.
    field.press("Escape")
    expect(field).to_be_hidden()
    expect(start).to_be_focused()
    start.click()
    expect(field).to_have_value("Der Hafen im Winter:\n- Schnee\n- Eisschollen")
    field.press("Control+Enter")
    expect(strip.get_by_role("status")).to_contain_text("Auftrag 4")
    expect(field).to_be_hidden()
    new = strip.locator('.commission-list > li[data-key="4"]')
    expect(new).to_contain_text("Der Hafen im Winter:")
    new.locator("summary").click()
    new.get_by_role("button", name="Zurückziehen").click()
    expect(new).to_have_count(0)
    expect(strip.get_by_role("status")).to_contain_text("Auftrag 4 zurückgezogen.")
    tidy(page)
    strip.get_by_role("button", name="Rückgängig").click()
    expect(new).to_be_visible()
    start.click()
    expect(field).to_have_value("")
    assert errors == []


def test_an_idea_is_approved_right_there(page: Page, strip: Locator, errors: list[str]) -> None:
    row = strip.locator('.commission-list > li[data-key="2"]')
    expect(row).to_contain_text("Idee 21")
    row.get_by_role("button", name="Machen: Idee 21").click()
    expect(strip.get_by_role("status")).to_contain_text("Idee 21 liegt jetzt")
    expect(row).not_to_contain_text("Idee 21")
    expect(row).to_contain_text("Frage 11")
    expect(page.locator('#tasks .lane.als_naechstes li[data-key="mondhafen:21"]')).to_be_attached()
    assert errors == []


def test_a_done_one_is_put_away_and_its_cards_stay(page: Page, strip: Locator) -> None:
    done = strip.locator('.commission-list > li[data-key="1"]')
    done.locator("summary").click()
    done.get_by_role("button", name="Ablegen").click()
    expect(done).to_have_count(0)
    expect(page.locator('#tasks .lane.fertig li[data-key="mondhafen:9"]')).to_be_attached()
    running = strip.locator('.commission-list > li[data-key="2"]')
    running.locator("summary").click()
    expect(running.get_by_role("button", name=re.compile("Ablegen|Zurückziehen"))).to_have_count(0)
