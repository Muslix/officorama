"""Die Wachrunde (Spec 11, ADR 0090) in der Vorführung, in der eine Sekunde eine Minute ist.

Ab Sekunde 70 dreht sich „Jonas“ im Kreis. Zwischen 112 und 148 sind alle frei außer „Nia“, und
„Greta“ hat Karte 13 in Arbeit, „Walter“ Karte 16. Ab
Sekunde 165 ist der Branch von Karte 26 im Hauptbranch.
"""

from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_for_you import open_list
from tests.acceptance.test_offices import accessible
from tests.acceptance.test_page import post
from tests.acceptance.test_panels import PROTRUDING
from tests.acceptance.test_settings import opened, row

ONCE_MORE = "Das Büro hat um"
SPINS, STANDS = "Du drehst dich im Kreis", "Vom Büro: Seit"
LOOPS, HOLDER, LEAD = "mondhafen-industrie", "mondhafen-grafik", "mondhafen-leitung"
ARRIVES = 20_000


@pytest.fixture
def entries(page: Page) -> Locator:
    return page.get_by_role("group", name="Für dich").get_by_role("list").get_by_role("listitem")


def letters(page: Page, app: App, who: str, begins: str) -> list[str]:
    office = page.request.get(f"{app.url}/api/stand").json()["bueros"][0]
    [person] = [each for each in office["personen"] if each["id"] == who]
    return [each["text"] for each in person["nachrichten"] if each["text"].startswith(begins)]


def hears_once(page: Page, app: App, who: str, begins: str) -> None:
    """Das Büro sieht erst nach, wenn es jede Quelle gelesen hat. Das dauert ein paar Sekunden."""
    for _ in range(ARRIVES // 100):
        if letters(page, app, who, begins):
            break
        page.wait_for_timeout(100)
    assert len(letters(page, app, who, begins)) == 1


def switch_on(page: Page) -> None:
    assert post(page, "bueros/mondhafen/einstellungen/stupst_an", {"wert": True})[0] == 200


def column(page: Page, app: App, number: int) -> str:
    cards = page.request.get(f"{app.url}/api/bueros/mondhafen/board").json()["karten"]
    return next(each["spalte"] for each in cards if each["nummer"] == number)


def test_the_switch_stands_in_the_settings(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    opened(page, "Mondhafen")
    wanted = row(page.locator("#settings"), "Von selbst anstupsen")
    switch = wanted.get_by_role("checkbox")
    expect(switch).not_to_be_checked()
    switch.check()
    expect(page.locator("#settings").get_by_role("status")).to_contain_text("Von selbst anstupsen")
    page.reload()
    opened(page, "Mondhafen")
    expect(switch).to_be_checked()
    assert errors == []


def test_who_is_stuck_is_nudged_once_and_then_it_stands_with_the_user(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_from(69))
    switch_on(page)
    open_list(page)
    loops = entries.filter(has_text="im Kreis")
    hears_once(page, app, LOOPS, SPINS)
    expect(loops).to_have_count(0)
    expect(loops).to_contain_text(ONCE_MORE, timeout=ARRIVES)
    hears_once(page, app, LOOPS, SPINS)
    assert errors == []


def test_when_all_wait_for_each_other_who_has_the_card_is_woken_once(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_from(112))
    # Nur sie arbeitet noch, Gretas Karte wartet sonst auf eine Antwort, und mit zweien in Arbeit
    # ginge es an die Leitung.
    assert post(page, "personen/mondhafen-performance/hold")[0] < 300
    answer = {"antwort": "Ja", "fassung": 1}
    assert post(page, "bueros/mondhafen/fragen/23/antwort", answer)[0] < 300
    back = {"spalte": "als_naechstes"}
    assert post(page, "bueros/mondhafen/karten/16/verschieben", back)[0] < 300
    switch_on(page)
    hears_once(page, app, HOLDER, STANDS)
    open_list(page)
    still = entries.filter(has_text="arbeitet hier niemand, obwohl")
    expect(still).to_contain_text(ONCE_MORE, timeout=ARRIVES)
    expect(still).to_contain_text("Karte 13")
    hears_once(page, app, HOLDER, STANDS)
    assert letters(page, app, LEAD, STANDS) == []
    assert errors == []


@pytest.mark.parametrize(
    ("language", "kind", "says", "fix", "fine"),
    [
        ("DE", "Passt nicht zusammen", "ist noch offen", "Abschließen", "In Ordnung so"),
        ("EN", "Does not add up", "is still open", "Finish", "Fine as it is"),
    ],
)
def test_a_card_whose_branch_is_in_main_is_finished_with_one_click(
    page: Page,
    app: App,
    errors: list[str],
    language: str,
    kind: str,
    says: str,
    fix: str,
    fine: str,
) -> None:
    page.goto(app.demo_at(170))
    assert post(page, "sprache", {"sprache": language.lower()})[0] < 300
    page.reload()
    open_list(page)
    found = page.locator("#for-you-list li").filter(has_text=kind)
    expect(found).to_contain_text("26")
    expect(found).to_contain_text(says)
    expect(found.get_by_role("button", name=fine)).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)
    assert column(page, app, 26) == "als_naechstes", "von selbst ändert sich nichts"
    found.get_by_role("button", name=fix).click()
    expect(found).to_have_count(0)
    assert column(page, app, 26) == "fertig"
    assert errors == []


def test_what_is_fine_stays_away(page: Page, app: App, entries: Locator, errors: list[str]) -> None:
    page.goto(app.demo_at(170))
    open_list(page)
    found = entries.filter(has_text="Passt nicht zusammen")
    found.get_by_role("button", name="In Ordnung so").click()
    expect(found).to_have_count(0)
    page.reload()
    open_list(page)
    expect(entries.first).to_be_visible()
    expect(found).to_have_count(0)
    assert column(page, app, 26) == "als_naechstes"
    assert errors == []


def test_a_fix_that_fails_is_said_and_can_be_tried_again(
    page: Page, app: App, entries: Locator
) -> None:
    def refuses(route: Any) -> None:
        route.fulfill(status=503, json={"detail": "Das ließ sich nicht speichern."})

    page.goto(app.demo_at(170))
    page.route("**/richten", refuses)
    open_list(page)
    found = entries.filter(has_text="Passt nicht zusammen")
    found.get_by_role("button", name="Abschließen").click()
    expect(found).to_contain_text("Das ließ sich nicht speichern.")
    page.unroute("**/richten")
    found.get_by_role("button", name="Abschließen").click()
    expect(found).to_have_count(0)
