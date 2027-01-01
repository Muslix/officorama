"""Eine Sitzung fragt den Nutzer etwas, und er antwortet im Büro, in der Karte oder „Für dich“.

Sekunde 52: „Grafik“ stellt eine Frage mit zwei Antworten. Sekunde 125: „Startseite umbauen“ stellt
zwei auf einmal, bei der zweiten sind mehrere Antworten erlaubt.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Request, expect

from tests.acceptance.conftest import App, Change, pretend
from tests.acceptance.test_language import choose

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
ARTIST, SITE = "mondhafen-grafik", "vereinsseite-startseite"
COLOUR = "Soll der Leuchtturm rot oder weiß werden?"
PHOTO, MENU = "Soll das Foto vom Bootshaus oben stehen?", "Welche Seiten sollen ins Menü?"


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def listed(page: Page) -> Locator:
    return page.get_by_role("group", name="Für dich")


@pytest.fixture
def sent(page: Page) -> list[object]:
    """Was die Seite als Antwort verschickt hat."""
    found: list[object] = []

    def note(request: Request) -> None:
        if "/rueckfrage/" in request.url:
            found.append(json.loads(request.post_data or "")["antworten"])

    page.on("request", note)
    return found


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def bubble(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}] .speech")


def option(place: Locator, question: str, name: str) -> Locator:
    return place.get_by_role("group", name=question).get_by_role("button", name=name)


def own(place: Locator, question: str) -> Locator:
    return place.get_by_role("group", name=question).get_by_role("textbox")


def of(state: dict[str, Any], person: str) -> dict[str, Any]:
    everybody = [each for office in state["bueros"] for each in office["personen"]]
    return next(each for each in everybody if each["id"] == person)


def without_strom(errors: list[str]) -> list[str]:
    """Der erfundene Strom reißt immer wieder ab; das ist hier kein Fehler."""
    return [error for error in errors if "strom" not in error]


def test_one_click_answers_the_question_somebody_calls_out(
    page: Page, app: App, card: Locator, sent: list[object], errors: list[str]
) -> None:
    page.goto(app.demo_at(52))
    expect(page.get_by_role("button", name="Für dich 6")).to_be_visible()
    expect(bubble(page, ARTIST)).to_have_text(COLOUR)
    bubble(page, ARTIST).click()
    expect(card).to_contain_text("wartet auf dich seit")
    expect(card).to_contain_text("Hebt sich vom Meer ab")
    option(card, COLOUR, "Weiß").click()
    expect(card.get_by_role("group", name=COLOUR)).to_have_count(0)
    expect(card).to_contain_text("Denkt nach")
    expect(card).not_to_contain_text("wartet auf dich")
    expect(bubble(page, ARTIST)).to_be_hidden()
    expect(page.get_by_role("button", name="Für dich 5")).to_be_visible()
    # Mit der Tastatur geht es in der Karte weiter, nicht am Anfang der Seite.
    expect(card.get_by_role("group", name="Grafik")).to_be_focused()
    assert sent == [[{"gewaehlt": [1], "text": ""}]]
    assert errors == []


def test_an_own_text_answers_too(
    page: Page, app: App, card: Locator, sent: list[object], errors: list[str]
) -> None:
    page.goto(app.demo_at(52))
    sign(page, ARTIST).click()
    answer = card.get_by_role("button", name="Antworten", exact=True)
    expect(answer).to_be_disabled()
    # Buchstaben sind hier keine Tastenkürzel.
    own(card, COLOUR).press_sequentially("Gelb, Kai l f")
    expect(answer).to_be_enabled()
    own(card, COLOUR).press("Enter")
    expect(card.get_by_role("group", name=COLOUR)).to_have_count(0)
    assert sent == [[{"gewaehlt": [], "text": "Gelb, Kai l f"}]]
    assert errors == []


def test_two_questions_begun_in_the_list_and_finished_in_the_card(
    page: Page, app: App, card: Locator, listed: Locator, sent: list[object], errors: list[str]
) -> None:
    page.goto(app.demo_at(125))
    expect(page.get_by_role("button", name="Für dich 6")).to_be_visible()
    page.keyboard.press("f")
    option(listed, PHOTO, "Ganz oben").click()
    option(listed, PHOTO, "Gar nicht").click()
    expect(option(listed, PHOTO, "Ganz oben")).to_have_attribute("aria-pressed", "false")
    answer = listed.get_by_role("button", name="Antworten", exact=True)
    expect(answer).to_be_disabled()
    listed.get_by_role("button", name="Startseite umbauen").click()
    expect(bubble(page, SITE)).to_have_text(f"2 Fragen: {PHOTO}")
    expect(option(card, PHOTO, "Gar nicht")).to_have_attribute("aria-pressed", "true")
    for name in ("Bootshaus", "Mannschaft", "Termine", "Mannschaft"):
        option(card, MENU, name).click()
    own(card, MENU).fill("ein Link zum Hafen")
    assert sent == []
    card.get_by_role("button", name="Antworten", exact=True).click()
    expect(card.get_by_role("group", name=MENU)).to_have_count(0)
    page.keyboard.press("f")
    expect(listed).to_be_visible()
    expect(listed).not_to_contain_text("Startseite umbauen")
    assert sent == [
        [{"gewaehlt": [2], "text": ""}, {"gewaehlt": [0, 2], "text": "ein Link zum Hafen"}]
    ]
    assert errors == []


def test_answered_in_the_list_the_focus_stays_there(
    page: Page, app: App, listed: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(52))
    expect(page.locator("#overview")).to_be_visible()
    page.keyboard.press("f")
    option(listed, COLOUR, "Rot").press("Enter")
    expect(listed).not_to_contain_text(COLOUR)
    expect(listed).to_be_focused()
    assert errors == []


def test_answered_in_the_terminal_the_question_goes_away_by_itself(
    page: Page, app: App, card: Locator, sent: list[object], errors: list[str]
) -> None:
    app.demo_at(52)

    def answered(state: dict[str, Any]) -> None:
        of(state, ARTIST).update(zustand="arbeitet", rueckfrage=None, satz="Malt den Leuchtturm")
        state["fuer_dich"] = [each for each in state["fuer_dich"] if each["art"] != "frage"]

    pretend(page, app, lambda _: None, answered)
    sign(page, ARTIST).click()
    expect(card).to_contain_text("Malt den Leuchtturm")
    expect(card.get_by_role("group", name=COLOUR)).to_have_count(0)
    expect(bubble(page, ARTIST)).to_be_hidden()
    assert sent == []
    assert without_strom(errors) == []


def test_card_and_list_show_the_same_choice_at_once(
    page: Page, app: App, card: Locator, listed: Locator, errors: list[str]
) -> None:
    """Zeigte die Liste noch die alte Auswahl, nähme ein Klick dort die aus der Karte zurück."""
    # Bleibt der Strom stumm, hilft auch kein neuer Stand nach.
    page.route("**/api/strom", lambda route: None)
    page.goto(app.demo_at(125))
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    sign(page, SITE).click()
    own(card, MENU).fill("ein Link zum Hafen")
    option(card, MENU, "Termine").click()
    page.keyboard.press("f")
    expect(option(listed, MENU, "Termine")).to_have_attribute("aria-pressed", "true", timeout=500)
    expect(own(listed, MENU)).to_have_value("ein Link zum Hafen", timeout=500)
    option(listed, PHOTO, "Gar nicht").click()
    expect(option(card, PHOTO, "Gar nicht")).to_have_attribute("aria-pressed", "true", timeout=500)
    expect(card.get_by_role("button", name="Antworten", exact=True)).to_be_enabled(timeout=500)
    assert errors == []


def test_the_office_says_why_an_answer_did_not_arrive(
    page: Page, app: App, card: Locator, sent: list[object]
) -> None:
    page.goto(app.demo_at(52))
    trouble = "Das ließ sich gerade nicht speichern."
    page.route("**/rueckfrage/*", lambda route: route.fulfill(status=503, json={"detail": trouble}))
    sign(page, ARTIST).click()
    option(card, COLOUR, "Rot").click()
    expect(card).to_contain_text(trouble)
    page.unroute("**/rueckfrage/*")
    # Jetzt kommt sie an, aber die Sitzung holt sie nicht ab.
    page.route("**/rueckfrage/*", lambda route: route.fulfill(status=204))
    option(card, COLOUR, "Rot").click()
    expect(card).to_contain_text("Abgeschickt.")
    option(card, COLOUR, "Weiß").click(force=True)
    # Der Nutzer sieht inzwischen woanders nach und kommt zurück.
    sign(page, "mondhafen-leitung").click()
    expect(card.get_by_role("group", name=COLOUR)).to_have_count(0)
    page.wait_for_timeout(6_500)
    sign(page, ARTIST).click()
    expect(card).to_contain_text("Antworte bitte im Terminal.")
    assert sent == [[{"gewaehlt": [0], "text": ""}]] * 2


def test_a_begun_answer_survives_the_change_of_the_language(
    page: Page, app: App, card: Locator, sent: list[object], errors: list[str]
) -> None:
    page.goto(app.demo_at(125))
    # Auch wer umstellt, bevor er die erste Rückfrage sieht, bekommt sie ganz in seiner Sprache.
    choose(page, "EN")
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    sign(page, SITE).click()
    expect(card.get_by_role("button", name="Answer", exact=True)).to_be_disabled()
    choose(page, "DE")
    expect(card.get_by_role("button", name="Antworten", exact=True)).to_be_disabled()
    option(card, PHOTO, "Ganz oben").click()
    own(card, MENU).fill("ein Link zum Hafen")
    choose(page, "EN")
    expect(card).to_contain_text("More than one possible")
    expect(bubble(page, SITE)).to_have_text(f"2 questions: {PHOTO}")
    expect(option(card, PHOTO, "Ganz oben")).to_have_attribute("aria-pressed", "true")
    expect(card.get_by_role("textbox", name=f"Something else: {MENU}")).to_have_value(
        "ein Link zum Hafen"
    )
    card.get_by_role("button", name="Answer", exact=True).click()
    expect(card.get_by_role("group", name=MENU)).to_have_count(0)
    assert sent == [[{"gewaehlt": [0], "text": ""}, {"gewaehlt": [], "text": "ein Link zum Hafen"}]]
    assert errors == []


@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080)], ids=["klein", "groß"])
def test_a_question_that_waits_leaves_the_boards_free(
    page: Page, app: App, size: tuple[int, int], errors: list[str]
) -> None:
    """Sie steht, bis der Nutzer antwortet. So lange kommt er trotzdem an alle drei Tafeln."""
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.goto(app.demo_at(52))
    expect(bubble(page, ARTIST)).to_have_text(COLOUR)
    # Wie jede Änderung im Stand baut das die Schilder neu auf, während die Blase schon steht.
    for language in ("EN", "DE"):
        choose(page, language)
    page.wait_for_timeout(800)
    asked, wall = (
        place.bounding_box()
        for place in (bubble(page, ARTIST), page.get_by_role("button", name="Aufgaben", exact=True))
    )
    assert asked
    assert wall
    assert asked["x"] + asked["width"] <= wall["x"]
    for name, view in (("Aufgaben", "#tasks"), ("Schwarzes Brett", "#board"), ("Regeln", "#rules")):
        page.get_by_role("button", name=name, exact=True).click(timeout=3_000)
        expect(page.locator(view)).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator(view)).to_be_hidden()
    assert errors == []


def test_nobody_hangs_a_sign_over_the_face_of_who_asks(
    page: Page, app: App, errors: list[str]
) -> None:
    """„Termine eintragen“ steht gleich daneben am Stehtisch, sein Schild reicht sonst herüber."""
    page.set_viewport_size({"width": 1280, "height": 720})
    page.goto(app.demo_at(125))
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    expect(bubble(page, SITE)).to_be_visible()
    page.wait_for_timeout(800)
    above = sign(page, SITE).bounding_box()
    assert above
    middle, below = above["x"] + above["width"] / 2, above["y"] + above["height"]
    # Unter seinem Schild ist der Kopf: Dort liegt nur das Bild, kein anderes Schild.
    seen = page.evaluate(
        "points => points.map(([x, y]) => document.elementFromPoint(x, y).tagName)",
        [[middle + x, below + y] for x in (-6, 0, 6) for y in (10, 18)],
    )
    assert set(seen) == {"CANVAS"}
    assert errors == []


def test_an_approval_has_no_answers_here(
    page: Page, app: App, card: Locator, listed: Locator
) -> None:
    app.demo_at(52)

    def approval(state: dict[str, Any]) -> None:
        text = "Darf ich den alten Leuchtturm löschen?"
        of(state, ARTIST).update(rueckfrage=None, satz=text)
        [entry] = [each for each in state["fuer_dich"] if each["art"] == "frage"]
        entry.update(art="freigabe", text=text)

    pretend(page, app, approval)
    sign(page, ARTIST).click()
    expect(card).to_contain_text("Darf ich den alten Leuchtturm löschen?")
    expect(card.get_by_role("button", name="Terminal zeigen")).to_be_visible()
    expect(bubble(page, ARTIST)).to_be_hidden()
    page.keyboard.press("f")
    expect(listed).to_contain_text("Darf ich den alten Leuchtturm löschen?")
    for place in (card, listed):
        expect(place.get_by_role("button", name="Antworten", exact=True)).to_have_count(0)


def crowd(state: dict[str, Any]) -> None:
    """So viel, wie Claude Code höchstens fragt, auch ohne Stelle zum Trennen."""
    answers = [
        {"name": "Hafenverwaltungsgebäudeplanung" * 2, "erklaerung": "Gründlich und lang " * 9},
        {"name": "Ja", "erklaerung": ""},
        {"name": "Nein, lieber erst morgen", "erklaerung": "E:/Erfunden/" + "langerordner" * 9},
        {"name": "Weiß", "erklaerung": "Kurz"},
    ]
    questions = [
        {
            "frage": f"{number}. " + text,
            "mehrere": number % 2 == 0,
            "antworten": answers,
        }
        for number, text in enumerate([COLOUR, "Leuchtturmwärterhaus" * 6, PHOTO, MENU * 6])
    ]
    of(state, ARTIST)["rueckfrage"]["fragen"] = questions


def alone(state: dict[str, Any]) -> None:
    """Eine einzige Frage, aber mit so vielen und so langen Antworten wie möglich."""
    crowd(state)
    inquiry = of(state, ARTIST)["rueckfrage"]
    inquiry["fragen"] = [inquiry["fragen"][0] | {"mehrere": False}]


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080)], ids=["klein", "groß"])
@pytest.mark.parametrize("asks", [None, alone, crowd], ids=["üblich", "allein", "voll"])
def test_questions_fit_and_can_be_read(
    page: Page,
    app: App,
    card: Locator,
    listed: Locator,
    size: tuple[int, int],
    theme: str,
    asks: Change | None,
) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    app.demo_at(52)
    pretend(page, app, asks or (lambda _: None))
    sign(page, ARTIST).click()
    question = card.get_by_role("group", name=COLOUR)
    expect(question).to_be_visible()
    if asks is crowd:
        question.get_by_role("button", name="Ja").click()
        card.get_by_role("group", name=PHOTO).get_by_role("button", name="Ja").click()
    page.keyboard.press("f")
    # Darüber stehen ältere Fragen aus den Aufgaben, auch mit Antworten.
    listed.get_by_role("group", name=COLOUR).scroll_into_view_if_needed()
    for place in (card, listed):
        # Auch wenn das Formular länger ist als der Platz: Womit man abschickt, ist zu sehen.
        answer = place.get_by_role("button", name="Antworten", exact=True)
        expect(answer).to_be_in_viewport(ratio=1)
    assert page.evaluate(PROTRUDING) == []
    for place in ("#card", "header"):
        result = Axe().run(page, context=place)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()


def test_a_question_can_be_answered_beside_the_enlarged_conversation(
    page: Page, app: App, card: Locator, sent: list[object], errors: list[str]
) -> None:
    page.goto(app.demo_at(52))
    sign(page, ARTIST).click()
    talk = card.get_by_role("region", name="Gespräch")
    expect(talk).to_be_visible()
    # Hier geht es ja: Der Weg ins Fenster ist nur für Freigaben und Pläne.
    expect(card).not_to_contain_text("Das geht nur im Fenster.")
    card.get_by_role("button", name="Groß stellen").click()
    expect(card).not_to_contain_text("Das geht nur im Fenster.")
    option(card, COLOUR, "Weiß").click()
    expect(card.get_by_role("group", name=COLOUR)).to_have_count(0)
    expect(talk).to_be_focused()
    assert sent == [[{"gewaehlt": [1], "text": ""}]]
    assert errors == []


@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080)], ids=["klein", "groß"])
@pytest.mark.parametrize("asks", [None, alone, crowd], ids=["üblich", "allein", "voll"])
def test_enlarged_there_is_room_for_the_questions_and_the_conversation(
    page: Page, app: App, card: Locator, size: tuple[int, int], asks: Change | None
) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    app.demo_at(52)
    pretend(page, app, asks or (lambda _: None))
    sign(page, ARTIST).click()
    card.get_by_role("button", name="Groß stellen").click()
    expect(card.get_by_role("group", name=COLOUR)).to_be_visible()
    answer = card.get_by_role("button", name="Antworten", exact=True)
    expect(answer).to_be_in_viewport(ratio=1)
    talk = card.get_by_role("region", name="Gespräch")
    if size[1] > 720:
        expect(talk).to_be_in_viewport(ratio=1)
    # Im niedrigen Fenster geht die Frage vor, zum Gespräch rollt man.
    talk.scroll_into_view_if_needed()
    expect(talk).to_be_in_viewport(ratio=1)
    place = talk.bounding_box()
    assert place
    assert place["height"] >= 96
    assert page.evaluate(PROTRUDING) == []
    result = Axe().run(page, context="#card")  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
