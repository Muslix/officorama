"""Der Nutzer startet Sitzungen, setzt sie fort, holt ihr Fenster und wendet sich an die Leitung.

Bei Sekunde 82 ist der „Tester“ gegangen, die drei freien Tische sind leer. Die Vorführung startet
nichts Echtes, die Seite erfährt dasselbe wie am PC.
"""

import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App, drawn, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LEADER, GONE, FOREIGN = "mondhafen-leitung", "mondhafen-tester", "vereinsseite-termine"
NEW = "mondhafen-neu-1"


@pytest.fixture
def dialog(page: Page) -> Locator:
    return page.get_by_role("group", name="Jemanden starten")


@pytest.fixture
def desks(page: Page) -> Locator:
    return page.get_by_role("list", name="Leere Tische").get_by_role("button")


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def talks(dialog: Locator) -> Locator:
    return dialog.get_by_role("listitem").get_by_role("button")


def test_an_empty_desk_starts_somebody_new(
    page: Page, app: App, dialog: Locator, desks: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    expect(desks).to_have_count(3)
    desks.first.click()
    # An einem freien Tisch sitzt der Prüfer, der keinen eigenen hat.
    expect(dialog.get_by_role("button", name="Prüfer")).to_have_attribute("aria-pressed", "true")
    expect(talks(dialog)).to_have_text(["Runde 11 prüfen25.12. 15:00zuletzt mit Opus 5.6"])
    expect(dialog).to_contain_text("ob es dem Ordner trauen darf")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#steered")).to_have_text("Prüfer startet.")
    expect(sign(page, NEW)).to_contain_text("Prüfer (Mondhafen)")
    expect(desks).to_have_count(2)
    assert errors == []


def test_every_role_says_what_it_does(
    page: Page, app: App, dialog: Locator, desks: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    # Die Vereinsseite hat noch kein Team. Dort ist eine der vorgeschlagenen Rollen ausgeblendet.
    everyone = ["Leitung", "Coder", "Grafik", "Leveldesign", "Performance", "Tester", "Prüfer"]
    club = ["Leitung", "Programmierung", "Gestaltung", "Prüfer", "Putzkraft"]
    tester = ("Tester", "probiert fertige Aufgaben aus und meldet Fehler")
    design = ("Gestaltung", "entwirft Aussehen und Bedienung")
    for office, known, (role, does) in (
        ("Mondhafen", everyone, tester),
        ("Vereinsseite", club, design),
    ):
        page.get_by_role("button", name=office).first.click()
        desks.first.click()
        roles = dialog.locator(".known").get_by_role("button")
        expect(roles.locator("strong")).to_have_text(known)
        for sentence in roles.locator("span").all():
            expect(sentence).to_be_visible()
            expect(sentence).to_have_text(re.compile(r"\w+ \w+"))
        expect(dialog.get_by_role("button", name=role)).to_have_accessible_description(does)
        expect(dialog.get_by_role("button", name="Prüfer")).to_have_accessible_description(
            "kommt nur zum Rückblick und misst, ob die letzte Änderung am Ablauf geholfen hat"
        )
        page.keyboard.press("Escape")
    assert errors == []


def test_text_from_the_project_stays_text(
    page: Page, app: App, dialog: Locator, desks: Locator, errors: list[str]
) -> None:
    code = "<img src=x onerror=alert(1)> baut <b>Kräne</b>"

    def change(state: dict[str, Any]) -> None:
        state["bueros"][0]["rollen"] = [{"name": "Coder", "aufgabe": code, "tisch": None}]

    app.demo_at(82)
    pretend(page, app, change)
    desks.first.click()
    only = dialog.get_by_role("button", name="Coder")
    expect(only).to_have_attribute("aria-pressed", "true")
    expect(only.locator("span")).to_have_text(code)
    expect(only.locator("img, b")).to_have_count(0)
    assert errors == []


def test_the_desk_itself_can_be_clicked(
    page: Page, app: App, dialog: Locator, desks: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    drawn(page)
    place = desks.nth(1).bounding_box()
    assert place
    # Der Tisch steht links unter dem Knopf über seinem Stuhl.
    page.mouse.click(place["x"] - 25, place["y"] + 70)
    expect(dialog).to_be_visible()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    assert errors == []


def test_an_earlier_session_goes_on(
    page: Page, app: App, dialog: Locator, desks: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    desks.first.click()
    dialog.get_by_role("button", name="Tester").click()
    expect(talks(dialog)).to_have_count(5)
    expect(talks(dialog).first).to_contain_text("Speichern und Laden prüfen")
    talks(dialog).nth(1).click()
    expect(dialog).to_be_hidden()
    expect(sign(page, "mondhafen-nebel")).to_contain_text("Tester (Mondhafen)")
    page.get_by_role("button", name="Vereinsseite").first.click()
    desks.last.click()
    dialog.get_by_role("button", name="Gestaltung").click()
    talks(dialog).click()
    sign(page, "vereinsseite-farben").click()
    expect(page.locator("#card")).to_contain_text("Farben für das neue Logo")
    assert errors == []


def test_a_taken_role_asks_first(page: Page, app: App, dialog: Locator, desks: Locator) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    desks.first.click()
    dialog.get_by_role("button", name="Coder").click()
    question = dialog.get_by_role("group", name="Trotzdem starten?")
    begin = dialog.get_by_role("button", name="Neu beginnen")
    begin.click()
    expect(question).to_contain_text("Mit dieser Rolle läuft hier schon eine Session.")
    question.get_by_role("button", name="Lieber nicht").click()
    expect(question).to_be_hidden()
    # Mit einer anderen Rolle ist die Frage vom Tisch.
    begin.click()
    expect(question).to_be_visible()
    dialog.get_by_role("button", name="Tester").click()
    expect(question).to_be_hidden()
    expect(sign(page, NEW)).to_have_count(0)
    dialog.get_by_role("button", name="Coder").click()
    begin.click()
    question.get_by_role("button", name="Trotzdem starten").click()
    expect(dialog).to_be_hidden()
    expect(sign(page, NEW)).to_contain_text("Coder (Mondhafen)")


def test_a_late_question_belongs_to_nobody_else(
    page: Page, app: App, card: Locator, dialog: Locator, desks: Locator
) -> None:
    """Der Server liest beim ersten Mal viele Protokolle. Inzwischen klickt der Nutzer weiter."""
    waiting: list[Route] = []
    taken = {"detail": "Mit dieser Rolle läuft hier schon eine Session."}

    def asks_late(press: Callable[[], None], move_on: Callable[[], None]) -> None:
        with page.expect_request(lambda request: request.method == "POST"):
            press()
        move_on()
        # Gemeldet ist die Anfrage, einen Augenblick bevor sie hier in der Liste steht.
        for _ in range(500):
            if waiting:
                break
            page.wait_for_timeout(10)
        with page.expect_response(lambda response: response.status == 428):
            waiting.pop().fulfill(status=428, json=taken)

    page.route("**/fortsetzen", waiting.append)
    page.route("**/sitzungen", waiting.append)

    def gone_too(state: Any) -> None:
        for office in state["bueros"]:
            for person in office["personen"]:
                if person["id"] in (GONE, LEADER):
                    person["zustand"] = "weg"

    app.demo_at(82)
    pretend(page, app, gone_too)
    question = page.get_by_role("group", name="Trotzdem starten?")
    back = card.get_by_role("button", name="Im Büro fortsetzen")
    sign(page, GONE).click()
    asks_late(back.click, sign(page, LEADER).click)
    expect(back).not_to_have_attribute("aria-disabled", "true")
    expect(question).to_have_count(0)

    page.keyboard.press("Escape")
    desks.first.click()
    dialog.get_by_role("button", name="Coder").click()
    asks_late(
        dialog.get_by_role("button", name="Neu beginnen").click,
        dialog.get_by_role("button", name="Tester").click,
    )
    expect(dialog).not_to_contain_text("Startet …")
    expect(question).to_have_count(0)
    # Danach geht alles wie gewohnt.
    dialog.get_by_role("button", name="Coder").click()
    asks_late(dialog.get_by_role("button", name="Neu beginnen").click, lambda: None)
    expect(question).to_contain_text(taken["detail"])


def test_a_refused_start_says_why_and_leaves_the_dialog_open(
    page: Page, app: App, dialog: Locator, desks: Locator
) -> None:
    page.goto(app.demo_at(82))
    refusal = {"detail": "Claude Code ist auf diesem PC nicht zu finden."}
    page.route("**/sitzungen", lambda route: route.fulfill(status=503, json=refusal))
    desks.first.click()
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_contain_text(refusal["detail"])
    expect(dialog.get_by_role("button", name="Neu beginnen")).to_be_enabled()


def test_who_left_is_brought_back_from_the_card(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    sign(page, GONE).click()
    expect(card).to_contain_text("Läuft gerade nicht")
    back = card.get_by_role("button", name="Im Büro fortsetzen")
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    expect(field).to_be_hidden()
    back.click()
    expect(back).to_be_hidden()
    expect(field).to_be_enabled()
    expect(card.get_by_role("button", name="Hold")).to_be_enabled()
    expect(card.get_by_text("Läuft gerade nicht")).to_be_hidden()
    assert errors == []


def test_the_window_comes_to_the_front_and_the_text_is_copied(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    card.get_by_role("button", name="Terminal zeigen").click()
    expect(card).to_contain_text("Das Fenster ist vorn. Das X geht dort nicht.")
    expect(card.get_by_role("button", name="Fenster nach vorn")).to_be_visible()
    # „Termine eintragen“ und der „Tester“ liegen als Reiter in einem Fenster.
    page.get_by_role("button", name="Vereinsseite").first.click()
    sign(page, FOREIGN).click()
    card.get_by_role("button", name="Fenster nach vorn").click()
    expect(card).to_contain_text("mehrere Reiter. Gemeint ist „Termine eintragen“.")
    # Ein Entwurf geht mit, hier an jemanden, dem das Büro auch selbst schreiben könnte.
    page.get_by_role("button", name="Mondhafen").first.click()
    sign(page, LEADER).click()
    card.get_by_role("textbox").fill("Der Mai fehlt noch")
    card.get_by_role("button", name="Text kopieren und Fenster nach vorn").click()
    expect(card).to_contain_text("Strg+V")
    assert page.evaluate("navigator.clipboard.readText()") == "Der Mai fehlt noch"
    assert errors == []


def test_a_meeting_calls_the_examiner_and_says_so(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="An alle im Büro").click()
    everyone = page.get_by_role("group", name="An alle im Büro")
    everyone.get_by_role("button", name="Meeting einberufen").click()
    expect(everyone).to_contain_text("Der Prüfer bekommt den Auftrag.")
    expect(sign(page, NEW)).to_contain_text("Prüfer")
    assert errors == []
    everyone.get_by_role("button", name="Meeting einberufen").click()
    expect(everyone).to_contain_text("läuft schon")


def foreign_leader(state: dict[str, Any]) -> None:
    """Und ein Büro ohne Team: Dort fragt sie herum, statt dass ein Prüfer auswertet."""
    state["bueros"][0]["team"] = None
    for person in state["bueros"][0]["personen"]:
        if person["id"] == LEADER:
            person |= {"steuerbar": False, "terminal": None}


def test_what_is_prepared_for_a_foreign_leader_can_be_carried_over(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    """Das Büro kann ihr nicht schreiben. Das Feld steht nur da, solange etwas darin ist."""
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    app.demo_at(62)
    pretend(page, app, foreign_leader)
    sign(page, LEADER).click()
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    expect(card.get_by_role("button", name="Nicht vom Büro gestartet")).to_be_visible()
    expect(field).to_be_hidden()
    page.get_by_role("button", name="An alle im Büro").click()
    everyone = page.get_by_role("group", name="An alle im Büro")
    everyone.get_by_role("button", name="Meeting einberufen").click()
    expect(field).to_be_focused()
    prepared = field.input_value()
    assert "Meeting" in prepared
    for name in ("Senden", "Hold"):
        expect(card.get_by_role("button", name=name, exact=True)).to_be_hidden()
    card.get_by_role("button", name="Text kopieren und Fenster nach vorn").click()
    expect(card).to_contain_text("Strg+V")
    assert page.evaluate("navigator.clipboard.readText()") == prepared
    field.fill("")
    expect(field).to_be_visible()  # Wer noch darin steht, schreibt vielleicht weiter.
    # Der Klick, mit dem er das Feld verlässt, trifft, obwohl der Knopf danach woanders steht:
    # auch ein langsamer, und auch wenn währenddessen ein neuer Stand kommt.
    said = card.locator(".foot .said")
    expect(said).to_be_empty()
    card.get_by_role("button", name="Fenster nach vorn", exact=True).hover()
    page.mouse.down()
    with page.expect_request("**/api/strom"):  # Danach fragt die Seite erst, wenn er dasteht.
        pass
    expect(field).to_be_visible()
    page.mouse.up()
    expect(said).not_to_be_empty()
    expect(field).to_be_hidden()
    page.get_by_role("button", name="An alle im Büro").click()
    everyone.get_by_role("button", name="Meeting einberufen").click()
    expect(field).to_be_focused()
    field.fill("")
    # Es verschwindet, weil er es verlässt. Ein neuer Stand kommt von hier an nicht mehr.
    with page.expect_request("**/api/stand"):
        page.route("**/api/stand", lambda _: None)
    card.locator(".body").focus()
    expect(field).to_be_hidden()
    assert errors == []


def test_without_a_leader_the_office_offers_to_start_one(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Vereinsseite").first.click()
    page.get_by_role("button", name="An alle im Büro").click()
    page.get_by_role("button", name="Meeting einberufen").click()
    expect(dialog).to_contain_text("läuft gerade keine Leitung")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(sign(page, "vereinsseite-neu-1")).to_contain_text("Leitung (Vereinsseite)")
    assert errors == []


def endless(state: dict[str, Any]) -> None:
    for office in state["bueros"]:
        office["name"] = "Hafenkranführerausbildungsverordnungsentwurf" * 5


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_protrudes_however_long_the_titles_are(
    page: Page, app: App, dialog: Locator, desks: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(82)
    pretend(page, app, endless)
    rows = [
        {
            "id": f"{n}",
            "titel": "Verordnungsentwurf" * 9,
            "zeit": "2026-12-27T16:00:00+01:00",
            "modell": "claude-" + "x" * 53,
        }
        for n in range(5)
    ]
    page.route("**/frueher*", lambda route: route.fulfill(json={"sitzungen": rows}))
    question = {"detail": "Mit dieser Rolle läuft hier schon eine Session."}
    page.route("**/sitzungen", lambda route: route.fulfill(status=428, json=question))
    desks.first.click()
    expect(talks(dialog)).to_have_count(5)
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog.get_by_role("group", name="Trotzdem starten?")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, card: Locator, dialog: Locator, desks: Locator, theme: str
) -> None:
    def check() -> None:
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(82))
    sign(page, GONE).click()
    expect(card.get_by_role("button", name="Im Büro fortsetzen")).to_be_visible()
    check()
    desks.first.click()
    dialog.get_by_role("button", name="Coder").click()
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog.get_by_role("group", name="Trotzdem starten?")).to_be_visible()
    check()
