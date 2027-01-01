"""Neues in der Mediathek ansehen, beurteilen und die Urteile gesammelt abschicken."""

import re
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_media import row, tile, title
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_page import read
from tests.acceptance.test_panels import PROTRUDING

LIBRARY = "mondhafen/mediathek"
NEWS = "3 neue Einträge in der Mediathek"


@pytest.fixture
def media(page: Page) -> Locator:
    return page.locator("#media")


@pytest.fixture
def outbox(media: Locator) -> Locator:
    return media.locator(".outbox")


def open_news(page: Page) -> None:
    """Der Weg, den der Nutzer geht: „Für dich“, dann die Zeile."""
    expect(page.locator("#overview")).to_be_visible()
    page.keyboard.press("f")
    page.locator("#for-you-items").get_by_role("button", name=NEWS).click()


def opinion(media: Locator, name: str) -> Locator:
    return media.locator(".verdict:visible").get_by_role("button", name=name, exact=True)


def wish(media: Locator) -> Locator:
    return media.locator(".verdict:visible").get_by_role("textbox")


def entry(page: Page, name: str) -> dict[str, Any]:
    status, found = read(page, LIBRARY)
    assert status == 200
    [one] = [
        each for group in found["gruppen"] for each in group["eintraege"] if each["name"] == name
    ]
    return one


def test_two_pictures_are_judged_and_sent_and_stand_as_done(
    page: Page, app: App, media: Locator, outbox: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    open_news(page)
    names = media.locator(".thing strong")
    expect(names).to_have_text(["hafen_bei_nacht", "rover_faehrt", "rover"])
    expect(media.locator(".thing .news-mark")).to_have_text(["Neu", "Neu", "Geändert"])
    expect(outbox).to_be_hidden()

    tile(media, "hafen_bei_nacht").click()
    opinion(media, "Gefällt mir").click()
    expect(opinion(media, "Gefällt mir")).to_have_attribute("aria-pressed", "true")
    expect(outbox).to_contain_text("Ein Urteil ist noch nicht abgeschickt.")

    # Die Pfeiltasten blättern gleich weiter, auch wenn der Knopf noch den Fokus hat.
    page.keyboard.press("ArrowLeft")
    expect(title(media)).to_have_text("rover")
    expect(media.locator(".earlier:visible")).to_contain_text("Ein früheres Urteil")
    opinion(media, "Bitte ändern").click()
    # Buchstaben sind hier keine Tastenkürzel.
    wish(media).press_sequentially("Die Räder dunkler, Kai. l m f")
    opinion(media, "Stelle markieren").click()
    ready(page)
    field = media.locator(".lying")
    field.click()
    expect(media.locator(".spot-ring")).to_be_visible()
    opinion(media, "Merken").click()
    expect(wish(media)).to_be_hidden()
    expect(media.locator(".spot-ring")).to_be_visible()
    expect(media.locator(".verdict:visible")).to_contain_text("Noch nicht abgeschickt")
    page.keyboard.press("ArrowRight")
    expect(title(media)).to_have_text("hafen_bei_nacht")
    page.keyboard.press("Escape")

    expect(outbox).to_contain_text("2 Urteile sind noch nicht abgeschickt.")
    # Was er eben ansah, steht noch da, aber nicht mehr als neu.
    expect(names).to_have_text(["hafen_bei_nacht", "rover_faehrt", "rover"])
    expect(media.locator(".thing .news-mark:not(:empty)")).to_have_text(["Neu"])
    outbox.get_by_role("button", name="An die Leitung schicken").dblclick()
    expect(outbox).to_contain_text("2 Urteile sind abgeschickt.")
    expect(outbox.get_by_role("button")).to_have_count(0)
    expect(tile(media, "hafen_bei_nacht")).to_contain_text("Gefällt mir, geschickt")
    expect(tile(media, "rover")).to_contain_text("Bitte ändern, geschickt")
    assert entry(page, "hafen_bei_nacht")["urteil"]["abgeschickt"]
    asked = entry(page, "rover")["urteil"]
    assert (asked["art"], asked["text"]) == ("aendern", "Die Räder dunkler, Kai. l m f")
    assert asked["stelle"].keys() == {"datei", "x", "y"}
    assert asked["abgeschickt"]
    assert errors == []


def test_everything_can_be_marked_as_seen(
    page: Page, app: App, media: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    open_news(page)
    media.get_by_role("button", name="Alle als gesehen").click()
    expect(media.locator(".thing .news-mark:not(:empty)")).to_have_count(0)
    fresh = media.get_by_role("button", name="Neu (0)")
    fresh.click()
    expect(media.locator(".thing")).to_have_count(23)
    expect(fresh).to_be_disabled()
    page.keyboard.press("Escape")
    page.keyboard.press("f")
    expect(page.locator("#for-you-items")).to_contain_text("neue Ideen")
    expect(page.locator("#for-you-items")).not_to_contain_text(NEWS)
    assert errors == []


def test_a_verdict_can_be_changed_and_taken_back(
    page: Page, app: App, media: Locator, outbox: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    row(media, "music_hafen").click()
    opinion(media, "Bitte ändern").click()
    # Bei einem Klang gibt es keine Stelle zu markieren.
    expect(opinion(media, "Stelle markieren")).to_be_hidden()
    expect(opinion(media, "Merken")).to_be_disabled()
    wish(media).fill("Leiser")
    wish(media).press("Control+Enter")
    expect(row(media, "music_hafen")).to_contain_text("Bitte ändern")
    opinion(media, "Bitte ändern").click()
    expect(wish(media)).to_have_value("Leiser")
    wish(media).press("Escape")
    expect(media).to_be_visible()
    opinion(media, "Gefällt mir").click()
    expect(row(media, "music_hafen")).to_contain_text("Gefällt mir")
    expect(outbox).to_contain_text("Ein Urteil ist noch nicht abgeschickt.")
    opinion(media, "Zurücknehmen").click()
    expect(outbox).to_be_hidden()
    assert entry(page, "music_hafen")["urteil"] is None
    assert errors == []


def test_what_was_kept_is_there_again_even_if_the_list_comes_late(
    page: Page, app: App, media: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    row(media, "music_hafen").click()
    opinion(media, "Bitte ändern").click()
    wish(media).fill("Leiser")

    def late(route: Route) -> None:
        # Inzwischen malt die Seite neu, etwa weil der Nutzer noch einmal hinsieht.
        page.wait_for_timeout(300)
        route.continue_()

    page.route(re.compile(r"/mediathek(\?.*)?$"), late, times=1)
    opinion(media, "Merken").click()
    media.get_by_role("searchbox").fill("hafen")
    expect(row(media, "music_hafen")).to_contain_text("Bitte ändern")
    opinion(media, "Bitte ändern").click()
    expect(wish(media)).to_have_value("Leiser")
    assert errors == []


def test_by_hand_where_the_lead_cannot_be_written_to(
    page: Page, app: App, media: Locator, outbox: Locator, errors: list[str]
) -> None:
    app.demo_at(62)

    def out_of_reach(state: dict[str, Any]) -> None:
        for person in state["bueros"][0]["personen"]:
            person["steuerbar"] = False

    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    pretend(page, app, out_of_reach)
    open_news(page)
    tile(media, "hafen_bei_nacht").click()
    opinion(media, "Gefällt mir").click()
    expect(outbox).to_contain_text("Füg den Text selbst bei ihr ein.")
    outbox.get_by_role("button", name="Text kopieren und Fenster nach vorn").click()
    ticked = outbox.get_by_role("button", name="Eingefügt, abhaken")
    expect(ticked).to_be_visible()
    copied = page.evaluate("navigator.clipboard.readText()")
    assert re.search(r"„hafen_bei_nacht“: gefällt mir\n  Datei: .+\n  Stand: Commit ", copied)
    assert entry(page, "hafen_bei_nacht")["urteil"]["abgeschickt"] is None
    # Er überlegt es sich anders: Das neue Urteil stand nie im kopierten Text.
    opinion(media, "Bitte ändern").click()
    wish(media).fill("Heller")
    opinion(media, "Merken").click()
    expect(ticked).to_be_hidden()
    expect(outbox).to_contain_text("Ein Urteil ist noch nicht abgeschickt.")
    now = entry(page, "hafen_bei_nacht")["urteil"]
    assert (now["text"], now["abgeschickt"]) == ("Heller", None)
    outbox.get_by_role("button", name="Text kopieren und Fenster nach vorn").click()
    expect(ticked).to_be_visible()
    # Er schließt die Mediathek, fügt den Text ein und kommt zurück.
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    expect(outbox).to_contain_text("Ein Urteil ist noch nicht abgeschickt.")
    ticked.click()
    expect(outbox).to_contain_text("Abgehakt.")
    assert entry(page, "hafen_bei_nacht")["urteil"]["abgeschickt"]
    # Der erfundene Strom reißt immer wieder ab; das ist hier kein Fehler.
    assert [error for error in errors if "strom" not in error] == []


def test_taking_the_letter_back_opens_the_verdict_again(
    page: Page, app: App, media: Locator, outbox: Locator, errors: list[str]
) -> None:
    """In Sekunde 90 arbeitet die Leitung: Die Nachricht wartet auf das Ende ihres Schritts."""
    page.goto(app.demo_at(90))
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    row(media, "music_hafen").click()
    opinion(media, "Gefällt mir").click()
    outbox.get_by_role("button", name="An die Leitung schicken").click()
    expect(outbox).to_contain_text("Ein Urteil ist abgeschickt.")
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    page.locator("[data-person=mondhafen-leitung]").get_by_role("button").click()
    person = page.locator("#card")
    person.get_by_role("button", name="Zurückziehen").click()
    # Der Fokus geht ins Nachrichtenfeld, eine Taste landete dort.
    expect(person.get_by_role("textbox", name="Nachricht schreiben")).to_be_focused()
    page.keyboard.press("Escape")
    expect(person).to_be_hidden()
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    expect(outbox).to_contain_text("Ein Urteil ist noch nicht abgeschickt.")
    outbox.get_by_role("button", name="An die Leitung schicken").click()
    expect(outbox).to_contain_text("Ein Urteil ist abgeschickt.")
    assert errors == []


def test_while_tidying_up_the_verdicts_wait(
    page: Page, app: App, media: Locator, outbox: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    row(media, "music_hafen").click()
    opinion(media, "Gefällt mir").click()
    expect(outbox).to_be_visible()
    media.get_by_role("button", name="Aufräumen", exact=True).click()
    findings = media.locator(".findings")
    expect(findings).to_contain_text("hafen_bei_nacht")
    expect(outbox).to_be_hidden()
    # Ein Bild von dort lässt sich auch beurteilen.
    findings.get_by_role("button", name="hafen_bei_nacht").first.click()
    opinion(media, "Gefällt mir").click()
    expect(outbox).to_contain_text("2 Urteile sind noch nicht abgeschickt.")
    page.keyboard.press("Escape")
    expect(findings).to_be_visible()
    expect(outbox).to_be_hidden()
    page.keyboard.press("Escape")
    expect(outbox).to_contain_text("2 Urteile sind noch nicht abgeschickt.")
    assert errors == []


def test_nobody_to_reach_is_forgotten_when_the_mediathek_closes(
    page: Page, app: App, media: Locator, outbox: Locator, errors: list[str]
) -> None:
    app.demo_at(62)

    def without_lead(state: dict[str, Any]) -> None:
        office = state["bueros"][0]
        office["personen"] = [each for each in office["personen"] if each["rolle"] != "Leitung"]

    pretend(page, app, without_lead)
    open_news(page)
    tile(media, "hafen_bei_nacht").click()
    opinion(media, "Gefällt mir").click()
    left = {"abgeschickt": [], "offen": [entry(page, "hafen_bei_nacht")["id"]]}
    page.route("**/urteile/abschicken", lambda route: route.fulfill(json=left))
    outbox.get_by_role("button", name="Abschicken", exact=True).click()
    expect(outbox).to_contain_text("Wer das gemacht hat, ist gerade nicht zu erreichen.")
    expect(outbox.get_by_role("button", name="Text kopieren", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    expect(outbox.get_by_role("button", name="Abschicken", exact=True)).to_be_visible()
    assert [error for error in errors if "strom" not in error] == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_judging_fits_and_can_be_read(
    page: Page, app: App, media: Locator, width: int, height: int, theme: Any, errors: list[str]
) -> None:
    page.emulate_media(color_scheme=theme)
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    open_news(page)
    expect(media.locator(".thing")).to_have_count(3)
    accessible(page)
    tile(media, "rover").click()
    opinion(media, "Bitte ändern").click()
    media.get_by_text("Ein früheres Urteil").click()
    ready(page)
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    wish(media).fill("Ein langer Wunsch, der umbricht. " * 12)
    opinion(media, "Merken").click()
    expect(media.locator(".outbox")).to_be_visible()
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("Escape")
    expect(media.locator(".thing")).to_have_count(3)
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    assert errors == []
