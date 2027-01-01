"""Der Nutzer schreibt, zieht zurück, hält an und lässt weiterlaufen, einer Person und allen.

Die Zeit steht bei Sekunde 62: „Leitung“ ist frei und nimmt alles sofort an, „Kräne steuern“
arbeitet und wird mit dem Schritt nie fertig, den „Tester“ hat das Büro nicht gestartet.
"""

import re
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Request, Route, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_page import wait_until

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LEADER, BUSY, FOREIGN = "mondhafen-leitung", "mondhafen-spiel", "mondhafen-tester"


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def field(card: Locator) -> Locator:
    return card.get_by_role("textbox", name="Nachricht schreiben")


@pytest.fixture
def letters(card: Locator) -> Locator:
    return card.get_by_role("list", name="Deine letzten Nachrichten").get_by_role("listitem")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def in_all(page: Page, name: str) -> Locator:
    return page.locator("#overview").get_by_role("button", name=name)


def test_a_message_waits_and_can_be_taken_back(
    page: Page, app: App, field: Locator, letters: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    send = page.locator("#card").get_by_role("button", name="Senden")
    expect(send).to_be_disabled()
    field.fill("Nimm Grün")
    field.press("Enter")  # Nur eine neue Zeile.
    field.press_sequentially("statt Rot")
    expect(letters).to_have_count(0)
    field.press("Control+Enter")
    expect(letters).to_have_count(1)
    expect(letters).to_contain_text("wartet")
    expect(field).to_have_value("")
    field.fill("Und danach Blau")
    send.click()
    expect(letters).to_have_count(2)
    first = letters.filter(has_text="Nimm Grün")
    first.get_by_role("button", name="Zurückziehen").click()
    expect(letters).to_have_count(1)
    expect(letters).to_contain_text("Und danach Blau")
    expect(field).to_be_focused()
    assert errors == []


def test_a_delivered_message_says_when_and_the_user_walks_in_with_it(
    page: Page, app: App, field: Locator, letters: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    you = page.locator(".you li")
    expect(sign(page, LEADER)).to_be_visible()
    expect(you).to_be_hidden()
    sign(page, LEADER).click()
    field.fill("Der Hafen hat heute Vorrang")
    field.press("Control+Enter")
    expect(letters).to_contain_text("zugestellt um 15:02")
    expect(letters.get_by_role("button")).to_be_hidden()
    heard = page.locator("#card .body").get_by_role("listitem").filter(has_text="von dir")
    expect(heard).to_contain_text("Der Hafen hat heute Vorrang")
    expect(page.locator("#event")).to_have_text(
        "15:02 Du an Leitung: „Der Hafen hat heute Vorrang“"
    )
    # Er kommt zur Tür herein und spricht erst am Tisch.
    bubble = you.locator(".speech")
    expect(you).to_be_visible()
    expect(bubble).to_be_hidden()
    expect(bubble).to_have_text("Der Hafen hat heute Vorrang")
    expect(bubble).to_be_visible(timeout=8_000)
    page.wait_for_timeout(600)
    own, other = you.locator(".tag").bounding_box(), sign(page, LEADER).bounding_box()
    assert own
    assert other
    assert abs(own["y"] - other["y"]) < 60, "steht nicht am Tisch der Leitung"
    expect(you).to_be_hidden(timeout=20_000)
    assert errors == []


def test_hold_and_continue_for_one_person(
    page: Page, app: App, card: Locator, field: Locator, letters: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    hold, go = (card.get_by_role("button", name=name, exact=True) for name in ("Hold", "Weiter"))
    hold.click()
    expect(go).to_be_enabled()
    expect(card).to_contain_text(re.compile("angehalten seit eben", re.IGNORECASE))
    expect(sign(page, LEADER)).to_contain_text("angehalten")
    # Was der Nutzer jetzt schreibt, kommt beim Weiterlaufen an.
    field.fill("Danach bitte die Halle")
    field.press("Control+Enter")
    expect(letters).to_contain_text("wartet")
    expect(card).to_contain_text("Nachrichten kommen an, wenn es weitergeht.")
    go.click()
    expect(hold).to_be_enabled()
    expect(letters).to_contain_text("zugestellt um 15:02")
    expect(sign(page, LEADER)).to_contain_text("frei")
    # Wer mitten in einem Schritt ist, hält erst danach an.
    sign(page, BUSY).click()
    hold.click()
    expect(go).to_be_enabled()
    expect(card).to_contain_text("Hält an, sobald der laufende Schritt fertig ist.")
    rolls = "(foot) => foot.scrollHeight > foot.clientHeight"
    assert not card.locator(".foot").evaluate(rolls), "der Fuß passt nicht in ein kleines Fenster"
    assert errors == []


def test_hold_and_continue_for_the_office_and_for_everybody(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    everyone = page.get_by_role("group", name="An alle im Büro")
    go = in_all(page, "Weiter für alle")
    expect(go).to_be_hidden()
    in_all(page, "Hold für alle").click()
    expect(go).to_have_text("Weiter für alle (6)")  # Fünf hier, eine auf der Vereinsseite.
    in_all(page, "An alle im Büro").click()
    expect(everyone).to_contain_text("Erreicht 5 von 6, nicht Tester.")
    release = everyone.get_by_role("button", name="Weiter")
    expect(release).to_have_text("Weiter (5)")
    expect(everyone.get_by_role("button", name="Büro anhalten")).to_be_disabled()
    release.click()
    expect(go).to_have_text("Weiter für alle (1)")
    everyone.get_by_role("button", name="Büro anhalten").click()
    expect(go).to_have_text("Weiter für alle (6)")
    page.keyboard.press("Escape")
    expect(everyone).to_be_hidden()
    go.click()
    expect(go).to_be_hidden()
    # Vor dem Gebäude gibt es kein einzelnes Büro, für alle geht es trotzdem.
    page.keyboard.press("0")
    expect(in_all(page, "An alle im Büro")).to_be_hidden()
    expect(in_all(page, "Hold für alle")).to_be_visible()
    assert errors == []


def test_a_message_to_everybody_in_the_office(
    page: Page, app: App, letters: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    everyone = page.get_by_role("group", name="An alle im Büro")
    in_all(page, "An alle im Büro").click()
    field = everyone.get_by_role("textbox")
    field.fill("Gleich ist Meeting")
    field.press("Control+Enter")
    expect(everyone).to_contain_text("Geht an 5 Personen.")
    expect(field).to_have_value("")
    page.keyboard.press("Escape")
    for person, state in ((BUSY, "wartet"), (LEADER, "zugestellt um 15:02")):
        sign(page, person).click()
        expect(letters).to_contain_text("Gleich ist Meeting")
        expect(letters).to_contain_text(state)
    assert errors == []


def test_who_cannot_be_steered_says_why_and_what_helps(
    page: Page, app: App, card: Locator, field: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, FOREIGN).click()
    why = card.get_by_role("button", name="Nicht vom Büro gestartet")
    help_ = card.get_by_text("Beende sie im Terminal und setze sie im Büro fort")
    expect(why).to_be_visible()
    expect(help_).to_be_hidden()
    # Nur diese eine Zeile, kein leeres Feld und kein Knopf, der nichts tut.
    expect(field).to_be_hidden()
    for name in ("Senden", "Hold"):
        expect(card.get_by_role("button", name=name)).to_be_hidden()
    foot = card.locator(".foot").bounding_box()
    front = card.get_by_role("button", name="Fenster nach vorn").bounding_box()
    line = why.bounding_box()
    assert foot
    assert front
    assert line
    assert foot["height"] < 60, "der Fuß ist mehr als eine Zeile"
    assert front["x"] >= line["x"] + line["width"], "Grund und Knopf überlagern sich"
    why.click()
    expect(help_).to_be_visible()
    card.get_by_role("button", name="Karte schließen").click()
    sign(page, FOREIGN).click()
    expect(why).to_be_visible()
    expect(help_).to_be_hidden()
    why.click()
    expect(help_).to_be_visible()
    sign(page, BUSY).click()
    expect(field).to_be_visible()
    expect(why).to_be_hidden()
    expect(help_).to_be_hidden()
    assert errors == []


def test_a_session_from_the_terminal_gets_a_command_for_the_board(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(app.demo_at(62))
    sign(page, FOREIGN).click()
    why = card.get_by_role("button", name="Nicht vom Büro gestartet")
    offer = card.get_by_role("button", name="Befehl zeigen")
    copy = card.get_by_role("button", name="Befehl für das Board kopieren")
    expect(offer).to_be_hidden()
    why.click()
    offer.click()
    expect(offer).to_be_hidden()
    expect(copy).to_be_focused()
    command = card.locator(".joining code")
    expect(command).to_have_text(re.compile(r'^claude --resume \S+ --mcp-config "C:.+\.json"$'))
    expect(card.get_by_text("Beende die Sitzung im Terminal und füg dort")).to_be_visible()
    copy.click()
    expect(card.get_by_text("Füg ihn im Terminal mit Strg+V ein.")).to_be_visible()
    assert page.evaluate("navigator.clipboard.readText()") == command.text_content()
    # Wen das Büro gestartet hat, der ist längst am Board.
    sign(page, LEADER).click()
    expect(card.locator(".joining")).to_be_hidden()
    sign(page, FOREIGN).click()
    why.click()
    expect(offer).to_be_visible()
    expect(command).to_be_hidden()
    assert errors == []


def test_a_draft_stays_with_its_person(
    page: Page, app: App, card: Locator, field: Locator, letters: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    field.fill("Noch nicht fert")
    sign(page, LEADER).click()
    expect(field).to_have_value("")
    field.fill("Etwas anderes")
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    page.keyboard.press("2")
    expect(field).to_have_value("Noch nicht fert")
    field.press("End")
    field.press_sequentially("ig")
    field.press("Control+Enter")
    expect(letters).to_contain_text("Noch nicht fertig")
    page.locator("#card .body").focus()
    page.keyboard.press("1")
    expect(field).to_have_value("Etwas anderes")
    expect(letters).to_have_count(0)
    assert errors == []


def test_a_message_that_was_not_taken_stays_as_a_draft(
    page: Page, app: App, card: Locator, field: Locator, letters: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    refusal = {"detail": "Der Briefkasten lässt sich gerade nicht beschreiben."}
    page.route("**/nachrichten", lambda route: route.fulfill(status=503, json=refusal))
    field.fill("Nimm Grün")
    field.press("Control+Enter")
    expect(card).to_contain_text(refusal["detail"])
    expect(field).to_have_value("Nimm Grün")
    page.unroute("**/nachrichten")
    field.press("Control+Enter")
    expect(letters).to_contain_text("Nimm Grün")
    expect(card).not_to_contain_text(refusal["detail"])
    field.fill("x" * 8001)
    expect(card).to_contain_text("1 Zeichen zu lang.")
    expect(card.get_by_role("button", name="Senden")).to_be_disabled()


@pytest.mark.parametrize("released", [True, False])
def test_closing_asks_first_while_somebody_is_on_hold(
    page: Page, app: App, card: Locator, errors: list[str], *, released: bool
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    card.get_by_role("button", name="Hold").click()
    expect(sign(page, LEADER)).to_contain_text("angehalten")
    asked: list[str] = []

    def note(request: Request) -> None:
        if request.method == "POST":
            asked.append(request.url.removeprefix(app.url))

    page.on("request", note)
    end = page.get_by_role("button", name="Büro schließen")
    question = page.get_by_role("group", name="Büro schließen")
    end.click()
    expect(question).to_contain_text("Leitung steht auf Hold.")
    question.get_by_role("button", name="Nicht schließen").click()
    expect(question).to_be_hidden()
    assert asked == []
    end.click()
    answer = "Weiterlaufen lassen und schließen" if released else "Angehalten lassen und schließen"
    question.get_by_role("button", name=answer).click()
    # Die anderen laufen im Hintergrund, danach fragt es noch.
    unseen = page.locator("#hidden-list")
    unseen.get_by_role("button", name="Weiterlaufen lassen und schließen").click()
    expect(page.get_by_role("heading", name="Das Büro ist geschlossen")).to_be_visible()
    assert asked == [*(["/api/weiter"] if released else []), "/api/beenden"]
    assert app.ended() == 0
    assert errors == []


@pytest.mark.parametrize("ends", [True, False])
def test_while_closing_the_page_asks_nothing_more(
    page: Page, app: App, card: Locator, errors: list[str], *, ends: bool
) -> None:
    """Die Antwort auf „Büro schließen“ lässt auf sich warten, und die offene Karte fragte sonst
    jede Sekunde weiter."""
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    expect(card.get_by_role("region", name="Gespräch")).to_be_visible()
    held: list[Route] = []
    page.route("**/api/beenden", held.append)
    page.get_by_role("button", name="Büro schließen").click()
    with page.expect_request("**/api/beenden"):
        page.locator("#hidden-list").get_by_role("button", name="Weiterlaufen lassen").click()
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url.removeprefix(app.url)))
    # Gemeldet ist die Anfrage, einen Augenblick bevor sie hier in der Liste steht.
    wait_until(page, lambda: len(held), 1)
    if ends:
        [closing] = held
        assert closing.fetch().status == 204
        assert app.ended() == 0
    page.wait_for_timeout(2_500)
    assert asked == []
    assert errors == []
    [closing] = held
    if ends:
        closing.fulfill(status=204)
        expect(page.get_by_role("heading", name="Das Büro ist geschlossen")).to_be_visible()
        assert errors == []
        return
    with page.expect_response("**/gespraech?*") as answer:
        closing.fulfill(status=500)
    assert answer.value.ok
    expect(page.locator("#connection")).to_contain_text("500")
    # Es geht weiter wie vorher: Auch was der Nutzer jetzt drückt, kommt an.
    card.get_by_role("button", name="Hold").click()
    expect(sign(page, LEADER)).to_contain_text("angehalten")


def test_the_office_stays_open_when_somebody_cannot_be_released(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    card.get_by_role("button", name="Hold").click()
    expect(sign(page, LEADER)).to_contain_text("angehalten")
    answer = {"personen": [], "nicht_erreicht": [LEADER]}
    page.route("**/api/weiter", lambda route: route.fulfill(json=answer))
    page.get_by_role("button", name="Büro schließen").click()
    question = page.get_by_role("group", name="Büro schließen")
    question.get_by_role("button", name="Weiterlaufen lassen").click()
    expect(question).to_contain_text("Nicht erreicht: Leitung. Darum ist das Büro noch offen.")
    expect(sign(page, LEADER)).to_be_visible()
    assert errors == []


def talkative(state: dict[str, Any]) -> None:
    """Viele und lange Nachrichten, und jeder ist angehalten."""
    long = "Hafenkranführerausbildungsverordnungsentwurf" * 5
    row = {"text": long, "gekuerzt": True, "zugestellt": None}
    row["geschrieben"] = "2026-12-28T14:00:00+01:00"
    for office in state["bueros"]:
        office["name"] = long
        for person in office["personen"]:
            person |= {"name": long, "hold": "angehalten", "steuerbar": True}
            person["post"] = [row | {"id": f"{number}"} for number in range(9)]


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_protrudes_however_much_is_written(
    page: Page, app: App, card: Locator, field: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(62)
    pretend(page, app, talkative)
    expect(page.locator("#loads li").first).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    page.keyboard.press("1")
    field.fill("Ein langer Entwurf. " * 500)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    body = card.locator(".body").bounding_box()
    assert body
    assert body["height"] > 90, "über dem Fuß ist kein Platz mehr"
    for press, list_ in (("#everyone", "#everyone-list"), ("#end", "#end-list")):
        page.locator(press).click()
        expect(page.locator(list_)).to_be_visible()
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        page.keyboard.press("Escape")


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, card: Locator, field: Locator, letters: Locator, theme: str
) -> None:
    def check() -> None:
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(62))
    sign(page, FOREIGN).click()
    expect(card).to_be_visible()
    check()
    card.get_by_role("button", name="Nicht vom Büro gestartet").click()
    card.get_by_role("button", name="Befehl zeigen").click()
    expect(card.locator(".joining code")).to_be_visible()
    check()
    sign(page, BUSY).click()
    field.fill("Nimm Grün")
    field.press("Control+Enter")
    expect(letters).to_have_count(1)
    in_all(page, "Hold für alle").click()
    expect(in_all(page, "Weiter für alle")).to_be_visible()
    page.mouse.move(5, 300)
    check()
    in_all(page, "An alle im Büro").click()
    expect(page.locator("#everyone-list")).to_be_visible()
    check()
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Büro schließen").click()
    expect(page.locator("#end-list")).to_be_visible()
    check()
