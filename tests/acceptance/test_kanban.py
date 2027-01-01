"""Das Board des Nutzers: anlegen, ziehen, öffnen, beantworten, filtern, mit Maus und Tastatur.

Was eine Sitzung währenddessen ändert, schickt der Test selbst an den Server. Die Seite erfährt es
erst mit dem nächsten Stand, wie im echten Büro.
"""

import json
import time
import urllib.request
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Position, Route, expect

from tests.acceptance.conftest import App, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
CRANE = "Der Kran hält die Kiste auch über dem Wasser"
STORM = "Soll der Hafen auch bei Sturm geöffnet bleiben?"
GULLS = "Dürfen die alten Möwen aus dem Spiel?"


@pytest.fixture
def board(page: Page) -> Locator:
    return page.locator("#tasks .kanban")


@pytest.fixture
def detail(board: Locator) -> Locator:
    return board.get_by_role("complementary")


def opened(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    expect(card(page, 12)).to_be_visible()


def lane(page: Page, name: str) -> Locator:
    return page.locator("#tasks .lane").filter(
        has=page.get_by_role("heading", name=name, exact=False)
    )


def card(page: Page, number: int, office: str = "mondhafen") -> Locator:
    return page.locator(f'#tasks .lane li[data-key="{office}:{number}"]')


def numbers(page: Page, name: str) -> list[str]:
    return lane(page, name).locator("li .number").all_inner_texts()


def title(page: Page, number: int) -> Locator:
    return card(page, number).locator(".card-title")


def news(board: Locator) -> Locator:
    return board.locator(".news-line")


def meanwhile(page: Page, app: App, path: str, body: object, office: str = "mondhafen") -> Any:
    """Jemand anderes ändert etwas am Board, nicht diese Seite."""
    token = page.locator('meta[name="kennzeichen"]').get_attribute("content") or ""
    request = urllib.request.Request(  # noqa: S310 (immer 127.0.0.1)
        f"{app.url}/api/bueros/{office}/{path}",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "Origin": app.url,
            "X-Officorama-Kennzeichen": token,
        },
    )
    with urllib.request.urlopen(request) as answer:  # noqa: S310
        return json.load(answer)


def drag(page: Page, number: int, target: Locator, below: bool = False) -> None:
    box = target.bounding_box()
    assert box
    at: Position = {"x": box["width"] / 2, "y": box["height"] - 10 if below else 3}
    card(page, number).drag_to(target, target_position=at)


def test_a_new_card_takes_one_line_and_waits_for_the_lead(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    field = board.get_by_label("Titel der neuen Karte")
    field.fill("Fähre zum Leuchtturm")
    field.press("Enter")
    expect(news(board)).to_have_text("Karte 27 angelegt, unter „Als Nächstes“.")
    expect(card(page, 27)).to_contain_text("Leitung verteilt")
    # Die Zeile ist gleich frei für die nächste.
    expect(field).to_be_focused()
    expect(field).to_have_value("")
    field.fill("Nur so ein Gedanke")
    board.get_by_role("button", name="Als Idee").click()
    expect(lane(page, "Ideen")).to_contain_text("Nur so ein Gedanke")
    title(page, 27).click()
    expect(detail).to_contain_text("Sie wartet darauf, dass die Leitung sie verteilt.")
    # Der Prüfer bekommt nie eine Karte, also steht er nicht zur Wahl.
    for choice in (
        board.get_by_role("combobox", name="Für wen").first,
        detail.get_by_label("Für wen"),
    ):
        expect(choice.get_by_role("option", name="Tester").first).to_be_attached()
        expect(choice.get_by_role("option", name="Prüfer")).to_have_count(0)
    detail.get_by_label("Für wen").select_option(label="Grafik")
    expect(card(page, 27)).to_contain_text("Grafik")
    expect(detail).to_contain_text("Für Grafik")
    assert errors == []


def test_a_card_is_drawn_into_another_column_and_to_its_place(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    # Hoch genug, dass keine Spalte rollt: Sonst zöge der Test an der Karte vorbei.
    page.set_viewport_size({"width": 1920, "height": 1080})
    opened(page, app)
    assert numbers(page, "Als Nächstes") == ["17", "18", "19", "26"]
    drag(page, 21, card(page, 18))
    expect(news(board)).to_have_text("Karte 21 liegt jetzt unter „Als Nächstes“.")
    expect(card(page, 21)).to_have_count(1)
    assert numbers(page, "Als Nächstes") == ["17", "21", "18", "19", "26"]
    drag(page, 17, card(page, 19), below=True)
    expect(news(board)).to_have_text("Karte 17 liegt jetzt an ihrem neuen Platz.")
    assert numbers(page, "Als Nächstes") == ["21", "18", "19", "17", "26"]
    # Der Stand sagt danach dasselbe.
    page.reload()
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("a")
    expect(card(page, 21)).to_be_visible()
    assert numbers(page, "Als Nächstes") == ["21", "18", "19", "17", "26"]
    assert errors == []


def test_the_board_says_at_once_why_a_card_cannot_go_there(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    opened(page, app)
    drag(page, 17, lane(page, "In Arbeit").locator("h3"))
    expect(news(board)).to_have_text(
        "Karte 17 wartet noch auf 13. Bis dahin nimmt sie niemand.", use_inner_text=True
    )
    drag(page, 21, lane(page, "Fertig").locator("h3"))
    expect(news(board)).to_contain_text("Karte 21 geht immer nur einen Schritt.")
    assert (numbers(page, "In Arbeit").count("17"), numbers(page, "Ideen")) == (
        0,
        ["21", "22", "24"],
    )
    assert errors == []


def test_somebody_else_took_the_card_while_the_user_still_saw_it(
    page: Page, app: App, board: Locator
) -> None:
    """Die Seite erfährt davon nichts, bis sie es selbst versucht."""
    opened(page, app)
    meanwhile(page, app, "karten/18", {"fassung": 1, "braucht": []})
    expect(card(page, 18)).not_to_contain_text("Wartet auf")
    page.route("**/api/bueros/*/board", lambda route: route.abort())
    # Ihre Nachfrage muss erst verloren sein. Von selbst fragt sie nicht noch einmal.
    with page.expect_event("requestfailed", lambda request: request.url.endswith("/board")):
        meanwhile(page, app, "karten/18/verschieben", {"spalte": "ideen"})
    page.unroute("**/api/bueros/*/board")
    title(page, 18).press("Shift+ArrowRight")
    expect(news(board)).to_contain_text("Karte 18")
    expect(news(board)).to_have_class("news-line trouble")
    expect(lane(page, "Ideen")).to_contain_text("Lager zeigt an, was fehlt")


def test_nothing_moves_while_the_user_drags(page: Page, app: App, errors: list[str]) -> None:
    opened(page, app)
    meanwhile(page, app, "karten/18", {"fassung": 1, "braucht": []})
    expect(card(page, 18)).not_to_contain_text("Wartet auf")
    grip = title(page, 18)
    grip.hover()
    page.mouse.down()
    over = lane(page, "In Arbeit").bounding_box()
    assert over
    middle = (over["x"] + over["width"] / 2, over["y"] + over["height"] - 20)
    page.mouse.move(middle[0] - 60, middle[1], steps=4)
    page.mouse.move(*middle, steps=4)
    expect(card(page, 18)).to_have_class("dragged")
    meanwhile(page, app, "karten", {"titel": "Kommt mitten im Ziehen", "spalte": "als_naechstes"})
    meanwhile(page, app, "karten/21/verschieben", {"spalte": "als_naechstes"})
    page.wait_for_timeout(1500)
    assert numbers(page, "Als Nächstes") == ["17", "18", "19", "26"]
    page.mouse.up()
    expect(lane(page, "In Arbeit")).to_contain_text("Lager zeigt an, was fehlt")
    expect(lane(page, "Als Nächstes")).to_contain_text("Kommt mitten im Ziehen")
    expect(lane(page, "Als Nächstes")).to_contain_text("Möwen, die auf den Pollern")
    assert errors == []


def test_an_open_card_shows_everything_and_leads_to_the_person(
    page: Page, app: App, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 12).click()
    expect(detail.get_by_role("heading", name=CRANE)).to_be_visible()
    # Aus dem Markdown werden Elemente, nie HTML.
    expect(detail.locator(".prose li").first).to_have_text("wenn sie schwerer als 20 t ist")
    expect(detail.locator(".prose strong").first).to_have_text("schwerer als 20 t")
    for text in ("50 Kisten ohne Verlust", "game/hafen/kran.gd", "fällt die dritte Kiste"):
        expect(detail).to_contain_text(text)
    handover = detail.locator("section", has=page.get_by_role("heading", name="Übergabe"))
    expect(handover).to_contain_text("Es fehlt: Nach dem Laden sitzt sie noch schief")
    expect(detail.locator("section", has_text="Commits")).to_contain_text("Karte 12: Greifer hält")
    detail.get_by_text("Verlauf", exact=True).click()
    expect(detail.locator(".history")).to_contain_text("Du hat sie angelegt")
    remark = detail.get_by_label("Kommentar zu Karte 12")
    remark.fill("Bitte auch bei <b>Nebel</b> testen, `kran.gd` reicht.")
    remark.press("Control+Enter")
    said = detail.locator(".remarks li").last
    expect(said).to_contain_text("Bitte auch bei <b>Nebel</b> testen, kran.gd reicht.")
    expect(said.locator("code")).to_have_text("kran.gd")
    expect(remark).to_have_value("")
    detail.get_by_role("button", name="Kevin").click()
    expect(page.locator("#card").get_by_role("heading", level=2)).to_have_text("Kevin")
    expect(detail).to_be_visible()
    assert errors == []


def test_two_change_the_same_card_and_nothing_gets_lost(
    page: Page, app: App, detail: Locator
) -> None:
    opened(page, app)
    title(page, 18).click()
    detail.get_by_role("button", name="Bearbeiten").click()
    detail.get_by_label("Beschreibung").fill("Mein Text.")
    detail.get_by_label("Kommentar zu Karte 18").fill("Halb geschrieben")
    # Zuerst etwas anderes an derselben Karte: Dann gilt beides, ohne Rückfrage.
    meanwhile(page, app, "karten/18", {"fassung": 1, "titel": "Lager zeigt Fehlendes"})
    expect(detail.get_by_role("heading", name="Lager zeigt Fehlendes")).to_be_visible()
    expect(detail.get_by_label("Beschreibung")).to_have_value("Mein Text.")
    detail.get_by_role("button", name="Speichern").click()
    expect(detail.locator(".card-form")).to_be_hidden()
    expect(detail).to_contain_text("Mein Text.")
    expect(detail.get_by_role("heading", name="Lager zeigt Fehlendes")).to_be_visible()
    # Jetzt dieselbe Stelle: Der Nutzer sieht beides und entscheidet.
    detail.get_by_role("button", name="Bearbeiten").click()
    detail.get_by_label("Beschreibung").fill("Mein zweiter Text.")
    meanwhile(page, app, "karten/18", {"fassung": 3, "beschreibung": "Ihr Text."})
    detail.get_by_role("button", name="Speichern").click()
    expect(detail.locator(".clash:visible")).to_contain_text("Ihr Text.")
    expect(detail.get_by_label("Beschreibung")).to_have_value("Mein zweiter Text.")
    # Auch eine andere Karte dazwischen nimmt den Entwurf nicht weg.
    title(page, 19).click()
    expect(detail.get_by_role("heading", name="Hafen bei Sturm")).to_be_visible()
    title(page, 18).click()
    expect(detail.get_by_label("Beschreibung")).to_have_value("Mein zweiter Text.")
    expect(detail.get_by_label("Kommentar zu Karte 18")).to_have_value("Halb geschrieben")
    detail.get_by_role("button", name="Speichern").click()
    expect(detail.locator(".card-form")).to_be_hidden()
    expect(detail).to_contain_text("Mein zweiter Text.")
    detail.get_by_text("Verlauf", exact=True).click()
    expect(detail.locator(".history")).to_contain_text("Beschreibung vorher: Ihr Text.")


class Held:
    """Hält die erste Änderung der Seite an, bis der Test sie weiterlässt oder absagt."""

    def __init__(self, page: Page, path: str) -> None:
        self.page = page
        self.route: Route | None = None
        page.route(f"**/api/bueros/mondhafen/{path}", self.hold)

    def hold(self, route: Route) -> None:
        if self.route is None and route.request.method == "POST":
            self.route = route
        else:
            route.continue_()

    def held(self) -> Route:
        while self.route is None:
            self.page.wait_for_timeout(10)
        return self.route

    def release(self) -> None:
        self.held().continue_()

    def refuse(self, detail: str) -> None:
        self.held().fulfill(status=409, json={"detail": detail})


def test_a_card_that_needs_two_others_can_need_a_third(
    page: Page, app: App, detail: Locator
) -> None:
    opened(page, app)
    meanwhile(page, app, "karten/18", {"fassung": 1, "braucht": [20, 21]})
    title(page, 18).click()
    expect(detail.locator(".waits")).to_contain_text("20")
    detail.get_by_role("button", name="Bearbeiten").click()
    needs = detail.get_by_label("Braucht (Nummern)")
    expect(needs).to_have_value("20, 21")
    needs.press("End")
    needs.press_sequentially(", 22")
    detail.get_by_role("button", name="Speichern").click()
    expect(detail.locator(".card-form")).to_be_hidden()
    expect(detail.locator(".waits button")).to_have_text(["20", "21", "22"])


def test_a_text_never_lands_on_the_card_opened_meanwhile(
    page: Page, app: App, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 18).click()
    detail.get_by_role("button", name="Bearbeiten").click()
    detail.get_by_label("Beschreibung").fill("Gehört zum Lager.")
    held = Held(page, "karten/18")
    # Die erste Antwort ist eine Absage, denn die Karte ist inzwischen eine andere.
    meanwhile(page, app, "karten/18", {"fassung": 1, "titel": "Lager zeigt Fehlendes"})
    detail.get_by_role("button", name="Speichern").click()
    title(page, 19).click()
    expect(detail.get_by_role("heading", name="Hafen bei Sturm")).to_be_visible()
    held.release()
    expect(card(page, 18)).to_contain_text("Lager zeigt Fehlendes")
    title(page, 18).click()
    expect(detail.locator(".prose:visible").first).to_have_text("Gehört zum Lager.")
    expect(detail.locator(".card-form")).to_be_hidden()
    title(page, 19).click()
    expect(detail.get_by_role("heading", name="Hafen bei Sturm")).to_be_visible()
    expect(detail).not_to_contain_text("Gehört zum Lager.")
    # Auch wenn gar keine Karte mehr offen ist, kommt der Text an.
    detail.get_by_role("button", name="Bearbeiten").click()
    detail.get_by_label("Beschreibung").fill("Gehört zum Sturm.")
    held = Held(page, "karten/19")
    detail.get_by_role("button", name="Speichern").click()
    page.keyboard.press("Escape")
    expect(detail).to_be_hidden()
    held.release()
    title(page, 19).click()
    expect(detail).to_contain_text("Gehört zum Sturm.")
    # Die Absage selbst schreibt der Browser in die Konsole.
    assert [each for each in errors if "409" not in each] == []


def test_who_writes_on_while_the_page_sends_loses_nothing(
    page: Page, app: App, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 18).click()
    held = Held(page, "karten/18/kommentare")
    remark = detail.get_by_label("Kommentar zu Karte 18")
    remark.fill("Erster Satz")
    detail.get_by_role("button", name="Kommentieren").click()
    remark.fill("Zweiter Satz")
    held.release()
    expect(detail.locator(".remarks")).to_contain_text("Erster Satz")
    expect(remark).to_have_value("Zweiter Satz")
    detail.get_by_role("button", name="Kommentieren").click()
    expect(detail.locator(".remarks")).to_contain_text("Zweiter Satz")
    expect(remark).to_have_value("")
    # Dasselbe beim Bearbeiten: Was schon weiterging, ist gespeichert, der Rest bleibt offen.
    detail.get_by_role("button", name="Bearbeiten").click()
    held = Held(page, "karten/18")
    description = detail.get_by_label("Beschreibung")
    description.fill("Zeile eins")
    detail.get_by_role("button", name="Speichern").click()
    description.fill("Zeile eins und zwei")
    held.release()
    expect(detail.locator(".history")).to_contain_text("Beschreibung vorher")
    expect(description).to_have_value("Zeile eins und zwei")
    expect(detail.locator(".clash:visible")).to_have_count(0)
    detail.get_by_role("button", name="Speichern").click()
    expect(detail.locator(".card-form")).to_be_hidden()
    expect(detail.locator(".prose:visible").first).to_have_text("Zeile eins und zwei")
    assert errors == []


def test_a_refused_choice_shows_what_counts_again(
    page: Page, app: App, board: Locator, detail: Locator
) -> None:
    opened(page, app)
    title(page, 18).click()
    for label, path, before, wanted in (
        ("Priorität", "prioritaet", "normal", "dringend"),
        ("Für wen", "fuer", "role:Leveldesign", ""),
    ):
        select = detail.get_by_label(label)
        expect(select).to_have_value(before)
        held = Held(page, f"karten/18/{path}")
        select.focus()
        select.select_option(wanted)
        held.refuse("Das Board ist gerade gesperrt.")
        expect(news(board)).to_have_text("Das Board ist gerade gesperrt.")
        expect(select).to_have_value(before)
        page.keyboard.press("Escape")
        title(page, 18).click()


def test_a_card_gets_somebody_of_its_own(
    page: Page, app: App, board: Locator, detail: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt die Rückfrage (428) in der Konsole."""
    opened(page, app)
    begin = detail.get_by_role("button", name="Dafür jemanden starten")
    title(page, 12).click()
    expect(detail.get_by_role("button", name="Bearbeiten")).to_be_visible()
    expect(begin).to_be_hidden()  # Daran arbeitet schon jemand.
    new = {"titel": "Steg", "spalte": "als_naechstes", "fuer": {"name": "Coder"}}
    meanwhile(page, app, "karten", new)
    title(page, 27).click()
    begin.click()
    question = detail.get_by_role("group", name="Trotzdem starten?")
    expect(question).to_contain_text("Mit dieser Rolle läuft hier schon eine Session.")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    question.get_by_role("button", name="Trotzdem starten").click()
    expect(news(board)).to_have_text("Coder startet für Karte 27.")
    expect(begin).to_be_hidden()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


def without_board(page: Page, app: App, last_good: str | None) -> None:
    def fail(state: dict[str, Any]) -> None:
        [source] = [each for each in state["quellen"] if each["name"] == "Board"]
        source |= {"ok": False, "hinweis": "gesperrt", "zuletzt": last_good}
        for office in state["bueros"] if last_good is None else ():
            office["board"] = None

    app.demo_at(62)
    pretend(page, app, fail)
    page.get_by_role("button", name="Aufgaben", exact=True).click()


def test_when_the_board_fails_the_old_cards_say_from_when_they_are(page: Page, app: App) -> None:
    without_board(page, app, "2026-12-28T14:40:00+01:00")
    expect(card(page, 12)).to_be_visible()
    expect(page.locator("#tasks .stale")).to_have_text("Stand 14:40 Uhr")


def test_before_the_board_was_ever_read_the_wall_says_so(
    page: Page, app: App, board: Locator
) -> None:
    without_board(page, app, None)
    expect(page.locator("#tasks > .nothing")).to_contain_text("ließ sich noch nicht lesen")
    expect(board).to_be_hidden()


def test_escape_while_a_card_is_reopened_breaks_nothing(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 8).focus()
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.type("Sie legen wieder falsch an")
    held = Held(page, "karten/8/verschieben")
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    expect(board.get_by_label("Warum ist Karte 8 wieder offen?")).to_be_hidden()
    held.release()
    expect(lane(page, "Als Nächstes").locator(".number", has_text="8").first).to_be_visible()
    expect(news(board)).to_contain_text("Karte 8 liegt jetzt")
    title(page, 8).click()
    expect(detail.locator(".history")).to_contain_text("Sie legen wieder falsch an")
    assert errors == []


def test_one_click_answers_a_question_and_frees_the_card(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    opened(page, app)
    expect(card(page, 19)).to_contain_text("Wartet auf 11")
    question = board.get_by_role("group", name=STORM)
    expect(question.get_by_role("button", name="Ja, aber Kräne stehen still")).to_contain_text(
        "empfohlen"
    )
    question.get_by_role("button", name="Ja, aber Kräne stehen still").click()
    expect(news(board)).to_have_text("Frage 11 beantwortet: Ja, aber Kräne stehen still")
    expect(question).to_have_count(0)
    expect(card(page, 19)).not_to_contain_text("Wartet auf")
    # Eine eigene Antwort geht auch, und was schon dasteht, bleibt bei jeder Änderung stehen.
    other = board.get_by_role("group", name=GULLS)
    other.get_by_role("textbox").fill("Nur die am Kai")
    meanwhile(page, app, "karten", {"titel": "Kommt dazwischen"})
    expect(lane(page, "Ideen")).to_contain_text("Kommt dazwischen")
    expect(other.get_by_role("textbox")).to_have_value("Nur die am Kai")
    other.get_by_role("button", name="Antworten").click()
    expect(news(board)).to_have_text("Frage 23 beantwortet: Nur die am Kai")
    expect(lane(page, "Fragen")).to_contain_text("Keine offenen Fragen.")
    expect(page.get_by_role("button", name="Für dich 4")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".above-wall.questions")).to_be_hidden()
    assert errors == []


def test_a_no_keeps_the_card_and_says_so_until_the_answer_changes(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    """Spec 3.9, ADR 0087: Karte 19 geht nur weiter, wenn der Hafen bei Sturm offen bleibt."""
    opened(page, app)
    expect(card(page, 19)).to_contain_text("Wartet auf 11, frei nur bei „Ja, aber")
    question = board.get_by_role("group", name=STORM)
    question.get_by_role("button", name="Nein, er schließt").click()
    expect(news(board)).to_have_text("Frage 11 beantwortet: Nein, er schließt")
    expect(card(page, 19)).to_contain_text("Wartet auf 11: beantwortet mit „Nein, er schließt“")
    title(page, 19).click()
    expect(detail.locator(".waits")).to_contain_text("beantwortet mit „Nein, er schließt“")
    assert page.evaluate(PROTRUDING) == []
    # Mit eigenen Worten geht es auch nicht weiter, mit einer der Antworten schon.
    change = {"antwort": "Ja, irgendwie schon", "fassung": 2}
    meanwhile(page, app, "fragen/11/antwort", change)
    expect(card(page, 19)).to_contain_text("Wartet auf 11: beantwortet in eigenen Worten")
    change = {"antwort": "Ja, aber Kräne stehen still", "fassung": 3}
    meanwhile(page, app, "fragen/11/antwort", change)
    expect(card(page, 19)).not_to_contain_text("Wartet auf")
    assert errors == []


def test_the_user_ticks_which_answer_clears_a_card(
    page: Page, app: App, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 19).click()
    detail.get_by_role("button", name="Bearbeiten").click()
    gates = detail.get_by_role("group", name=f"11 gibt frei bei: „{STORM}“")
    expect(gates.get_by_role("checkbox")).to_have_count(3)
    no = gates.get_by_role("checkbox", name="Nein, er schließt")
    expect(no).not_to_be_checked()
    for name in ("Ja, aber Kräne stehen still", "Ja, alles läuft weiter"):
        box = gates.get_by_role("checkbox", name=name)
        expect(box).to_be_checked()
        box.uncheck()
    no.check()
    assert page.evaluate(PROTRUDING) == []
    # Eine Frage mehr unter „Braucht“, und auch ihre Antworten stehen zur Wahl.
    needs = detail.get_by_label("Braucht (Nummern)")
    needs.press("End")
    needs.press_sequentially(", 23")
    expect(
        detail.get_by_role("group", name=f"23 gibt frei bei: „{GULLS}“")
        .get_by_role("checkbox")
        .first
    ).to_be_visible()
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
    detail.get_by_role("button", name="Speichern").click()
    expect(detail.locator(".card-form")).to_be_hidden()
    expect(card(page, 19)).to_contain_text("frei nur bei „Nein, er schließt“")
    assert errors == []


def mail_about(page: Page, words: str) -> dict[str, list[str]]:
    """Je Rolle, was ihr das Büro mit diesen Worten geschrieben hat."""
    state = page.evaluate("async () => (await fetch('/api/stand')).json()")
    return {
        person["rolle"]: [each["text"] for each in person["post"] if words in each["text"]]
        for person in state["bueros"][0]["personen"]
    }


def test_the_answer_goes_to_whoever_needs_it(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    """Gefragt hat die Leitung, die Karte hat die Grafik."""
    page.goto(app.demo_at(152))
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    question = card(page, 27)
    expect(question.locator(".author")).to_have_text("Sophie")
    expect(question).to_contain_text("Antwort geht an Grafik")
    question.get_by_role("button", name="Nur bei Nacht").click()
    expect(question).to_have_count(0)
    answered = lane(page, "Fragen").locator(".answered")
    expect(answered).to_contain_text("Beantwortet: Nur bei Nacht")
    expect(answered).to_contain_text("Zugestellt an Grafik, 16:32")
    title(page, 13).click()
    expect(detail.locator(".asked")).to_contain_text("Zugestellt an Grafik, 16:32")
    # Und genau dort ist sie angekommen, die Leitung bekam nur einen Hinweis. Am Board steht es
    # sofort, die Briefkästen liest das Büro erst in der nächsten Runde.
    latest = time.monotonic() + 10
    while not (post := mail_about(page, "Frage 27"))["Grafik"]:
        assert time.monotonic() < latest, post
        page.wait_for_timeout(100)
    [answer] = post["Grafik"]
    assert answer.startswith("Der Nutzer hat am Board selbst geantwortet.")
    assert not [text for text in post["Leitung"] if not text.startswith("Zur Kenntnis")]
    assert errors == []


def test_a_question_is_answered_in_the_list_for_you(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.get_by_role("button", name="Für dich 6")).to_be_visible()
    page.keyboard.press("f")
    entry = page.locator("#for-you-items li", has_text=STORM)
    entry.get_by_role("button", name="Nein, er schließt").click()
    expect(entry).to_have_count(0)
    expect(page.get_by_role("button", name="Für dich 5")).to_be_visible()
    page.keyboard.press("Escape")
    page.keyboard.press("a")
    title(page, 19).click()
    expect(page.locator("#tasks .detail")).to_contain_text("Beantwortet: Nein, er schließt")
    assert errors == []


def test_a_begun_answer_is_the_same_everywhere(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 19).click()
    column = lane(page, "Fragen").get_by_role("group", name=STORM).get_by_role("textbox")
    here = detail.get_by_role("group", name=STORM).get_by_role("textbox")
    # Buchstabe für Buchstabe, wie es ein Mensch tut.
    here.press_sequentially("Nur bei Tag")
    expect(column).to_have_value("Nur bei Tag")
    column.press("End")
    column.press_sequentially(" und Ebbe")
    expect(here).to_have_value("Nur bei Tag und Ebbe")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Für dich 6").click()
    listed = page.locator("#for-you-items li", has_text=STORM).get_by_role("textbox")
    expect(listed).to_have_value("Nur bei Tag und Ebbe")
    listed.press("End")
    listed.press_sequentially(", sonst nicht")
    expect(column).to_have_value("Nur bei Tag und Ebbe, sonst nicht")
    page.keyboard.press("Escape")
    # Wer weiterschreibt, während die Antwort hinausgeht, behält auch das.
    held = Held(page, "fragen/11/antwort")
    column.press("Enter")
    column.press("End")
    column.press_sequentially(" mehr")
    held.release()
    expect(lane(page, "Fragen")).to_contain_text(
        "Inzwischen beantwortet: „Nur bei Tag und Ebbe, sonst nicht“"
    )
    expect(column).to_have_value("Nur bei Tag und Ebbe, sonst nicht mehr")
    column.press("Enter")
    expect(news(board)).to_have_text("Frage 11 beantwortet: Nur bei Tag und Ebbe, sonst nicht mehr")
    expect(column).to_have_count(0)
    assert errors == []


def test_a_card_that_did_not_load_comes_by_itself(
    page: Page, app: App, board: Locator, detail: Locator
) -> None:
    opened(page, app)
    refused = {"detail": "Das Board ist gerade gesperrt."}
    address = "**/api/bueros/mondhafen/karten/12"
    page.route(address, lambda route: route.fulfill(status=503, json=refused))
    title(page, 12).click()
    expect(news(board)).to_have_text("Das Board ist gerade gesperrt.")
    page.unroute(address)
    # Am Board ändert sich nichts, trotzdem kommt sie mit dem nächsten Stand.
    expect(detail.get_by_role("heading", name=CRANE)).to_be_visible(timeout=15_000)
    expect(news(board)).to_have_text("")


def test_a_new_commit_joins_the_open_card_by_itself(
    page: Page, app: App, detail: Locator, errors: list[str]
) -> None:
    app.demo_at(62)
    address = f"{app.url}/api/bueros/mondhafen/karten/12/commits"
    log = page.request.get(address).json()
    state: list[dict[str, Any]] = []
    pretend(page, app, lambda _: None, state.append)
    page.route("**/karten/12/commits", lambda route: route.fulfill(json=log))
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    title(page, 12).click()
    commits = detail.locator("section", has=page.get_by_role("heading", name="Commits"))
    rows = commits.get_by_role("listitem")
    expect(rows).to_have_count(len(log["commits"]))
    remark = detail.get_by_label("Kommentar zu Karte 12")
    remark.fill("Noch nicht fertig geschrieben")
    body = detail.locator(".detail-body")
    body.evaluate("node => { node.scrollTop = 120; }")
    before = body.evaluate("node => node.scrollTop")
    assert before > 0

    # Am Board ändert sich nichts, nur am Git des Büros. Einmal ist der Verlauf dabei gesperrt.
    new = log["commits"][0] | {"zeit": state[0]["zeit"], "text": "Greifer geölt (Karte 12)"}
    log["commits"].insert(0, new)
    page.route("**/karten/12/commits", lambda route: route.fulfill(status=503, json={}), times=1)
    [office] = [each for each in state[0]["bueros"] if each["id"] == "mondhafen"]
    office["git"]["aenderung"] = "neu"
    expect(rows.first).to_contain_text("Greifer geölt (Karte 12)", timeout=15_000)
    expect(rows).to_have_count(len(log["commits"]))
    expect(remark).to_have_value("Noch nicht fertig geschrieben")
    expect(remark).to_be_focused()
    assert body.evaluate("node => node.scrollTop") == before
    assert all("Failed to load resource" in error for error in errors)


def test_filters_by_person_role_and_text(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    opened(page, app)

    def shown() -> list[str]:
        return sorted(board.locator(".lane li .number").all_inner_texts(), key=int)

    everything = shown()
    board.get_by_label("Nach Person").select_option(label="Kevin")
    expect(card(page, 21)).to_have_count(0)
    assert shown() == ["8", "11", "12", "19"] or shown() == ["8", "11", "12"]
    board.get_by_label("Nach Person").select_option(label="Alle Personen")
    board.get_by_label("Nach Rolle").select_option(label="Coder")
    expect(card(page, 19)).to_be_visible()
    assert "19" in shown()
    assert "13" not in shown()
    board.get_by_label("Text oder Nummer").fill("kiste wasser")
    expect(card(page, 19)).to_have_count(0)
    assert shown() == ["11", "12"] or shown() == ["12"]
    expect(lane(page, "Ideen")).to_contain_text("Nichts gefunden.")
    board.get_by_role("button", name="Alles zeigen").click()
    expect(card(page, 21)).to_be_visible()
    assert shown() == everything
    assert errors == []


@pytest.mark.parametrize(
    ("words", "place", "there"),
    [
        ("bremse", "Beschreibung: ", "wenn er dabei bremse() aufruft"),
        ("kran.gd", "Datei: game/hafen/kran.gd", "game/hafen/kran.gd"),
        ("dritte Kiste", "Kommentar von Walter: ", "Nach dem Laden fällt die dritte Kiste"),
    ],
)
def test_the_search_finds_what_only_the_open_card_shows_and_leads_there(
    page: Page,
    app: App,
    board: Locator,
    detail: Locator,
    errors: list[str],
    words: str,
    place: str,
    there: str,
) -> None:
    opened(page, app)
    board.get_by_label("Text oder Nummer").fill(words)
    found = card(page, 12).locator(".found")
    expect(found).to_contain_text(place)
    expect(found).to_contain_text(words)
    expect(card(page, 21)).to_have_count(0)
    found.click()
    expect(detail.get_by_role("heading", name=CRANE)).to_be_visible()
    spot = detail.locator(".found-here")
    expect(spot).to_contain_text(there)
    expect(spot).to_be_in_viewport()
    # Ohne Suche ist die Karte wieder, wie sie war.
    board.get_by_role("button", name="Alles zeigen").click()
    expect(card(page, 21)).to_be_visible()
    expect(card(page, 12).locator(".found")).to_have_count(0)
    assert errors == []


def test_the_click_leads_to_the_paragraph_that_the_card_quoted(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    far = "Danach prüft jemand den Haken und das Seil, beides bei Wind von vorn. " * 6
    remark = (
        f"Der Kran verliert die Kurbel, sobald er bremst.\n\n{far}\n\n- Kurbel prüfen\n- Lampe an"
    )
    meanwhile(page, app, "karten/18/kommentare", {"text": remark})
    board.get_by_label("Text oder Nummer").fill("kurbel lampe")
    # Beide stehen im selben Kommentar, und beide sind zu sehen.
    found = card(page, 18).locator(".found")
    expect(found).to_have_count(1)
    expect(found).to_contain_text("Kurbel prüfen - Lampe an")
    found.click()
    expect(detail.locator(".found-here")).to_have_text("Kurbel prüfen")
    board.get_by_label("Text oder Nummer").fill("verliert lampe")
    expect(found).to_have_count(2)
    found.nth(1).click()
    expect(detail.locator(".found-here")).to_have_text("Lampe an")
    board.get_by_label("Text oder Nummer").fill("kurbel")
    expect(found).to_contain_text("Der Kran verliert die Kurbel, sobald")
    found.click()
    # Weiter unten steht ein kürzerer Absatz mit demselben Wort.
    expect(detail.locator(".found-here")).to_have_text(
        "Der Kran verliert die Kurbel, sobald er bremst."
    )
    expect(detail.locator(".found-here")).to_be_in_viewport()
    assert errors == []


def test_nobody_sorts_a_column_whose_order_the_search_changed(
    page: Page, app: App, board: Locator, errors: list[str]
) -> None:
    page.set_viewport_size({"width": 1920, "height": 1080})
    opened(page, app)
    before = numbers(page, "Als Nächstes")
    assert before == ["17", "18", "19", "26"]
    meanwhile(page, app, "karten/17/kommentare", {"text": "Danach kommt 19."})
    board.get_by_label("Text oder Nummer").fill("19")
    expect(card(page, 17)).to_be_visible()
    assert numbers(page, "Als Nächstes") == ["19", "17"]
    title(page, 19).press("Shift+ArrowDown")
    expect(news(board)).to_contain_text("Solange du eine Nummer suchst, steht sie oben")
    drag(page, 17, card(page, 19))
    expect(news(board)).to_contain_text("Solange du eine Nummer suchst, steht sie oben")
    # In eine andere Spalte darf sie, und beim Loslassen sagt das Board, wo sie liegt.
    title(page, 19).press("Shift+ArrowLeft")
    expect(news(board)).to_have_text("Karte 19 liegt jetzt unter „Ideen“.")
    board.get_by_role("button", name="Alles zeigen").click()
    expect(card(page, 18)).to_be_visible()
    assert numbers(page, "Als Nächstes") == ["17", "18", "26"]
    assert errors == []


def test_a_number_brings_its_card_to_the_top(page: Page, app: App, board: Locator) -> None:
    opened(page, app)
    meanwhile(page, app, "karten/19/kommentare", {"text": "Danach kommt 18."})
    before = numbers(page, "Als Nächstes")
    assert before.index("18") < before.index("19")
    for words in ("19", "#19"):
        board.get_by_label("Text oder Nummer").fill(words)
        expect(lane(page, "Als Nächstes").locator("li .number").first).to_have_text("19")
    board.get_by_label("Text oder Nummer").fill("18")
    expect(card(page, 19).locator(".found")).to_have_text("Dein Kommentar: Danach kommt 18.")
    assert numbers(page, "Als Nächstes")[:2] == ["18", "19"]


def test_without_an_answer_the_page_still_searches_what_it_has(
    page: Page, app: App, board: Locator
) -> None:
    opened(page, app)
    page.route("**/board/suche?*", lambda route: route.abort())
    board.get_by_label("Text oder Nummer").fill("kiste")
    expect(news(board)).to_contain_text("Gesucht ist nur in Nummer, Titel und „Fertig, wenn …“.")
    expect(card(page, 12)).to_be_visible()
    expect(card(page, 21)).to_have_count(0)
    board.get_by_role("button", name="Alles zeigen").click()
    expect(news(board)).to_have_text("")


def test_the_board_still_says_so_after_a_look_into_another_office(
    page: Page, app: App, board: Locator
) -> None:
    opened(page, app)
    offices = page.get_by_role("navigation", name="Büros")
    offices.get_by_role("button", name="Vereinsseite").click()
    page.keyboard.press("a")
    field = board.get_by_label("Titel der neuen Karte")
    field.fill("Fotos vom Sommerfest")
    field.press("Enter")
    expect(card(page, 1, "vereinsseite")).to_be_visible()
    page.route("**/board/suche?*", lambda route: route.abort())
    # Mit allen Büros bleibt die Suche beim Wechsel dieselbe, und niemand fragt noch einmal.
    board.get_by_label("Alle Büros").check()
    board.get_by_label("Text oder Nummer").fill("kiste")
    sentence = "Gesucht ist nur in Nummer, Titel und „Fertig, wenn …“."
    expect(news(board)).to_contain_text(sentence)
    offices.get_by_role("button", name="Mondhafen").click()
    page.keyboard.press("a")
    expect(card(page, 12)).to_be_visible()
    expect(news(board)).to_contain_text(sentence)


def test_all_offices_at_once_name_the_project_on_each_card(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    opened(page, app)
    # Im zweiten Büro hängt noch nichts am Board.
    page.get_by_role("navigation", name="Büros").get_by_role("button", name="Vereinsseite").click()
    page.keyboard.press("a")
    expect(page.locator("#tasks")).to_contain_text("Am Board hängt noch nichts.")
    field = board.get_by_label("Titel der neuen Karte")
    field.fill("Fotos vom Sommerfest")
    field.press("Enter")
    expect(card(page, 1, "vereinsseite")).to_be_visible()
    expect(page.locator("#tasks")).not_to_contain_text("Am Board hängt noch nichts.")
    board.get_by_label("Alle Büros").check()
    expect(card(page, 1, "vereinsseite")).to_contain_text("Vereinsseite")
    expect(card(page, 17)).to_contain_text("Mondhafen")
    # Ordnen geht auch hier, jede Karte unter denen ihres Büros.
    title(page, 18).press("Shift+ArrowUp")
    expect(news(board)).to_have_text("Karte 18 liegt jetzt an ihrem neuen Platz.")
    assert numbers(page, "Als Nächstes") == ["18", "17", "19", "26", "1"]
    title(page, 12).click()
    expect(detail).to_contain_text("Karte 12 · In Arbeit · Mondhafen")
    assert errors == []


def test_everything_works_with_the_keyboard(
    page: Page, app: App, board: Locator, detail: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.keyboard.press("a")
    expect(card(page, 12)).to_be_visible()
    board.get_by_label("Titel der neuen Karte").focus()
    page.keyboard.type("Boje vor dem Kai")
    page.keyboard.press("Enter")
    expect(card(page, 27)).to_be_visible()
    title(page, 17).focus()
    page.keyboard.press("ArrowDown")
    expect(title(page, 18)).to_be_focused()
    page.keyboard.press("ArrowLeft")
    expect(title(page, 22)).to_be_focused()
    page.keyboard.press("ArrowUp")
    expect(title(page, 21)).to_be_focused()
    # Der Fokus geht mit der Karte in die andere Spalte.
    page.keyboard.press("Shift+ArrowRight")
    expect(lane(page, "Als Nächstes").locator(".card-title:focus")).to_have_text(
        "Möwen, die auf den Pollern sitzen"
    )
    page.keyboard.press("Shift+ArrowUp")
    expect(news(board)).to_have_text("Karte 21 liegt jetzt an ihrem neuen Platz.")
    page.keyboard.press("Shift+ArrowRight")
    expect(news(board)).to_have_text("Karte 21 liegt jetzt unter „In Arbeit“.")
    expect(card(page, 21)).to_contain_text("Du")
    # Was nicht geht, sagt es auch hier gleich.
    title(page, 19).focus()
    page.keyboard.press("Shift+ArrowRight")
    expect(news(board)).to_contain_text("Karte 19 wartet noch auf 11, frei nur bei „Ja, aber")
    # Wieder offen braucht einen Grund.
    expect(card(page, 8)).to_contain_text("Kam schon einmal vom Prüfen zurück")
    expect(card(page, 8)).not_to_contain_text("schon einmal fertig")
    title(page, 8).focus()
    page.keyboard.press("Shift+ArrowLeft")
    why = board.get_by_label("Warum ist Karte 8 wieder offen?")
    expect(why).to_be_focused()
    page.keyboard.press("Escape")
    expect(why).to_be_hidden()
    expect(title(page, 8)).to_be_focused()
    page.keyboard.press("Shift+ArrowLeft")
    page.keyboard.type("Sie legen wieder falsch an")
    page.keyboard.press("Enter")
    expect(card(page, 8)).to_contain_text("War schon einmal fertig")
    expect(title(page, 8)).to_be_focused()
    page.keyboard.press("Enter")
    expect(detail).to_be_focused()
    expect(detail.locator(".history")).to_contain_text("Sie legen wieder falsch an")
    # Zuerst geht die Karte zu, dann die Ansicht.
    page.keyboard.press("Escape")
    expect(detail).to_be_hidden()
    expect(title(page, 8)).to_be_focused()
    board.get_by_role("group", name=STORM).get_by_role("button").first.focus()
    page.keyboard.press("Enter")
    expect(news(board)).to_contain_text("Frage 11 beantwortet")
    expect(page.locator("#tasks .lane :focus")).to_have_count(1)
    page.keyboard.press("Escape")
    expect(page.locator("#tasks")).to_be_hidden()
    assert errors == []


@pytest.mark.alle_bilder
def test_two_hundred_cards_stay_fluid(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    for number in range(200):
        words = {"titel": f"Karte Nummer {number} für den Hafen", "spalte": "als_naechstes"}
        meanwhile(page, app, "karten", words)
    page.keyboard.press("a")
    expect(lane(page, "Als Nächstes").locator("li")).to_have_count(204)
    # Ein neuer Stand, an dem sich am Board nichts ändert, kostet fast nichts, und eine Änderung
    # hält kein Bild lange auf. Die Grenze ist großzügig: Die CI teilt sich ihren Rechner.
    longest = page.evaluate(
        """async () => {
            const lane = document.querySelector("#tasks .lane.als_naechstes .cards");
            const gaps = [];
            let last = performance.now();
            for (let frame = 0; frame < 90; frame += 1) {
                lane.scrollTop += 90;
                await new Promise(requestAnimationFrame);
                const now = performance.now();
                gaps.push(now - last);
                last = now;
            }
            return gaps.sort((a, b) => a - b)[Math.floor(gaps.length * 0.9)];
        }"""
    )
    assert longest < 50
    title(page, 223).press("Shift+ArrowUp")
    expect(page.locator("#tasks .news-line")).to_contain_text("Karte 223 liegt jetzt")
    expect(title(page, 223)).to_be_focused()
    assert errors == []


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_sticks_out(page: Page, app: App, detail: Locator, width: int, height: int) -> None:
    page.set_viewport_size({"width": width, "height": height})
    opened(page, app)
    long = "Hafenkranführerausbildungsverordnungsentwurf" * 3
    meanwhile(page, app, "karten", {"titel": long, "beschreibung": f"{long}\n\n- {long}"})
    expect(card(page, 27)).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    title(page, 27).click()
    expect(detail.locator(".prose li")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    detail.get_by_role("button", name="Bearbeiten").click()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    # Auch neben der Karte einer Person.
    page.locator("#loads").get_by_role("button", name="Sophie").click()
    expect(page.locator("#card")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, board: Locator, detail: Locator, theme: str
) -> None:
    def check() -> None:
        page.evaluate("Promise.all(document.getAnimations().map(({ finished }) => finished))")
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    opened(page, app)
    check()
    title(page, 12).click()
    expect(detail.locator(".remarks li")).to_have_count(2)
    detail.get_by_text("Verlauf", exact=True).click()
    check()
    detail.get_by_role("button", name="Bearbeiten").click()
    title(page, 20).press("Shift+ArrowLeft")
    expect(board.get_by_label("Warum ist Karte 20 wieder offen?")).to_be_visible()
    check()
