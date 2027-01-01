import json
import re
from collections.abc import Callable
from itertools import combinations
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import APIResponse, Browser, FloatRect, Page, Route, expect

from tests.acceptance.conftest import App

STEERABLE = {
    f"mondhafen-{key}" for key in ("leitung", "spiel", "grafik", "industrie", "performance")
}
"""Im Büro „Mondhafen“ der Vorführung alle, die das Büro gestartet hat."""


def test_the_running_demo_reaches_the_page(page: Page, errors: list[str]) -> None:
    page.goto("/")
    expect(page.get_by_role("heading", name="Officorama")).to_be_visible()
    expect(page.get_by_role("status")).to_have_text("Verbunden")
    expect(page.get_by_role("heading", name="Mondhafen")).to_be_visible()
    clock = page.locator("#clock").text_content()
    expect(page.locator("#clock")).not_to_have_text(clock or "")
    # Die längste Strecke ohne Ereignis ist das Meeting mit 26 Sekunden.
    expect(page.locator("#event")).not_to_be_empty(timeout=40_000)
    assert errors == []


def test_the_demo_stands_still_at_a_given_second(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("#clock")).to_have_text("15:02 Uhr")
    expect(page.locator("[data-person]")).to_have_count(6)
    expect(page.get_by_text("wartet auf dich")).to_have_count(2)
    assert errors == []


@pytest.mark.parametrize(
    ("name", "view"),
    [("Einstellungen", "#settings"), ("Diagnose", "#diagnosis"), ("Verbrauch", "#spending")],
)
def test_a_button_waits_for_what_it_shows(
    page: Page, app: App, name: str, view: str, errors: list[str]
) -> None:
    """Vor dem ersten Stand hat die Ansicht nichts zu zeigen. Ein Klick ginge verloren."""
    held: list[Route] = []
    page.route("**/api/stand", held.append)
    with page.expect_request("**/api/stand"):
        page.goto(app.demo_at(62))
    button = page.get_by_role("button", name=name)
    expect(button).to_be_visible()
    expect(button).to_be_disabled()
    # Alles andere, was schon zu sehen ist, braucht keinen Stand.
    expect(page.locator("button:enabled:visible")).to_have_text(["Büro schließen"])
    [request] = held
    request.continue_()
    button.click()
    expect(page.locator(view)).to_be_visible()
    assert errors == []


def test_the_office_can_be_closed_before_it_shows_anything(page: Page, app: App) -> None:
    page.route("**/api/stand", lambda _: None)  # Die Antwort kommt nie.
    with page.expect_request("**/api/stand"):
        page.goto(app.demo_at(62))
    page.get_by_role("button", name="Büro schließen").click()
    page.get_by_role("button", name="Weiterlaufen lassen und schließen").click()
    expect(page.locator("#ended")).to_be_visible()
    assert app.ended() == 0


def box(page: Page, selector: str) -> FloatRect:
    found = page.locator(selector).bounding_box()
    assert found, selector
    return found


def apart(one: FloatRect, other: FloatRect) -> bool:
    return (
        one["x"] + one["width"] <= other["x"]
        or other["x"] + other["width"] <= one["x"]
        or one["y"] + one["height"] <= other["y"]
        or other["y"] + other["height"] <= one["y"]
    )


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_everybody_has_a_sign_that_covers_no_other_and_stays_inside(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    signs = page.locator("[data-person]")
    expect(signs).to_have_count(6)
    # Erst mit der eigenen Schrift stehen Breite und Platz der Schilder fest.
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    boxes: list[FloatRect] = []
    for sign in signs.all():
        expect(sign).to_be_visible()
        found = sign.bounding_box()
        assert found
        boxes.append(found)
    room = box(page, "#office")
    for found in [*boxes, box(page, ".sign")]:
        assert found["x"] >= room["x"]
        assert found["y"] >= room["y"]
        assert found["x"] + found["width"] <= room["x"] + room["width"]
        assert found["y"] + found["height"] <= room["y"] + room["height"]
    assert all(apart(one, other) for one, other in combinations(boxes, 2))
    assert page.evaluate("[document.body.scrollWidth, document.body.scrollHeight]") == [
        width,
        height,
    ]
    assert errors == []


@pytest.mark.parametrize("scale", [1, 1.25, 1.5])
def test_the_picture_has_a_dot_for_every_dot_of_the_screen(
    browser: Browser, app: App, scale: float
) -> None:
    context = browser.new_context(
        viewport={"width": 1536, "height": 864}, device_scale_factor=scale
    )
    page = context.new_page()
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]").first).to_be_visible()
    room = box(page, "#office")
    size = page.locator("canvas").evaluate("canvas => [canvas.width, canvas.height]")
    assert size == pytest.approx([room["width"] * scale, room["height"] * scale], abs=1)
    context.close()


def test_the_switch_goes_before_the_system_and_is_remembered(
    page: Page, app: App, errors: list[str]
) -> None:
    page.emulate_media(color_scheme="light")
    page.goto(app.demo_at(62))
    body = page.locator("body")
    day, evening = "rgb(244, 246, 246)", "rgb(18, 25, 27)"
    expect(page.get_by_label("System")).to_be_checked()
    expect(body).to_have_css("background-color", day)
    with page.expect_response("**/api/einstellungen/helligkeit"):
        page.locator("#theme").get_by_text("Dunkel", exact=True).click()
    expect(body).to_have_css("background-color", evening)
    page.reload()
    expect(page.locator("#theme").get_by_label("Dunkel")).to_be_checked()
    expect(body).to_have_css("background-color", evening)
    page.get_by_text("System", exact=True).click()
    expect(body).to_have_css("background-color", day)
    page.emulate_media(color_scheme="dark")
    expect(body).to_have_css("background-color", evening)
    # Gezeichnet wird erst im nächsten Bild; ein Fehler dabei soll hier noch auffallen.
    page.evaluate("() => new Promise(done => requestAnimationFrame(() => setTimeout(done)))")
    assert errors == []


def picture(page: Page) -> str:
    """Das Bild auf dem Canvas; zwei gleiche Bilder sind derselbe Text."""
    return str(page.locator("canvas").evaluate("canvas => canvas.toDataURL()"))


def still(page: Page) -> bool:
    """Ob sich eine halbe Sekunde lang nichts bewegt."""
    before = picture(page)
    page.wait_for_timeout(500)
    return picture(page) == before


def test_the_office_moves_although_the_system_asks_for_less_motion(
    page: Page, app: App, errors: list[str]
) -> None:
    page.emulate_media(reduced_motion="reduce")
    switch = page.get_by_role("group", name="Bewegung")
    page.goto(app.demo_at(62))
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches")
    expect(page.locator("[data-person]")).to_have_count(6)
    expect(switch.get_by_label("An", exact=True)).to_be_checked()
    assert not still(page)
    # Nur der eigene Schalter stellt es ruhig, und er wird gemerkt.
    with page.expect_response("**/api/einstellungen/bewegung"):
        switch.get_by_text("Aus", exact=True).click()
    page.wait_for_timeout(200)
    assert still(page)
    page.reload()
    expect(page.locator("[data-person]")).to_have_count(6)
    expect(switch.get_by_label("Aus", exact=True)).to_be_checked()
    page.wait_for_timeout(500)
    assert still(page)
    switch.get_by_text("An", exact=True).click()
    page.wait_for_timeout(200)
    assert not still(page)
    assert errors == []


def test_somebody_who_goes_to_work_crosses_the_room(
    page: Page, app: App, errors: list[str]
) -> None:
    """Der Tester kommt erst nach 13 Sekunden: Die Vorführung läuft schon, während die Seite noch
    lädt, und wer beim Öffnen da ist, sitzt schon."""
    page.goto(app.start("--vorfuehrung"))
    sign = page.locator("[data-person=mondhafen-tester]")
    expect(sign).to_be_visible(timeout=30_000)
    places: list[float] = []
    for _ in range(50):
        found = sign.bounding_box()
        if found:
            places.append(found["x"])
        page.wait_for_timeout(100)
    # Von der Tür ganz rechts zum Tisch des Testers links, Schritt für Schritt statt in einem Sprung
    assert max(places) - min(places) > 400
    assert len({round(place) for place in places}) > 10
    assert errors == []


def test_the_office_opens_when_the_browser_blocks_its_storage(
    page: Page, app: App, errors: list[str]
) -> None:
    page.add_init_script(
        """Object.defineProperty(window, "localStorage", {
            get() { throw new DOMException("gesperrt", "SecurityError"); },
        });"""
    )
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.locator("#theme").get_by_text("Dunkel", exact=True).click()
    expect(page.locator("body")).to_have_css("background-color", "rgb(18, 25, 27)")
    assert errors == []


def test_an_office_without_team_files_has_its_own_sign_and_a_task_wall_too(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Vereinsseite 2 arbeiten").click()
    expect(page.get_by_role("heading", name="Vereinsseite")).to_be_visible()
    expect(page.locator("[data-person]")).to_have_count(2)
    expect(page.get_by_text("Aufgaben", exact=True)).to_be_visible()
    expect(page.get_by_text("Schwarzes Brett")).to_be_visible()
    page.get_by_role("button", name="Mondhafen 3 arbeiten").click()
    expect(page.get_by_role("heading", name="Mondhafen")).to_be_visible()
    expect(page.get_by_text("Aufgaben", exact=True)).to_be_visible()
    assert errors == []


def post(page: Page, path: str, body: object = None) -> tuple[int, Any]:
    """Der Browser schickt seinen eigenen `Origin`, das Kennzeichen steht in der Seite."""
    status, text = page.evaluate(
        """async ([path, body]) => {
            const token = document.querySelector('meta[name="kennzeichen"]').content;
            const answer = await fetch(path, {
                method: "POST",
                headers: {
                    "Content-Type": "application/json",
                    "X-Officorama-Kennzeichen": token,
                },
                body: JSON.stringify(body),
            });
            return [answer.status, await answer.text()];
        }""",
        [f"/api/{path}", body],
    )
    return status, json.loads(text) if text else None


def shown(page: Page, person: str) -> dict[str, Any]:
    """Diese Person, wie sie im Stand steht."""
    state = page.evaluate("async () => (await fetch('/api/stand')).json()")
    people = [person for office in state["bueros"] for person in office["personen"]]
    [found] = [each for each in people if each["id"] == person]
    return found


def wait_until(page: Page, look: Callable[[], object], wanted: object) -> None:
    for _ in range(50):
        if look() == wanted:
            return
        page.wait_for_timeout(100)
    assert look() == wanted


def test_the_page_may_give_somebody_a_role(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))

    def give(role: str | None) -> int:
        return post(page, "personen/mondhafen-tester/rolle", {"rolle": role})[0]

    def seat() -> tuple[str | None, str | None]:
        tester = shown(page, "mondhafen-tester")
        return tester["rolle"], tester["tisch"]

    assert seat() == ("Tester", "tester")
    assert give("Ton") == 204
    wait_until(page, seat, ("Ton", "frei_1"))
    assert give(None) == 204
    wait_until(page, seat, ("Tester", "tester"))
    assert errors == []


def test_the_page_may_write_to_a_session_and_take_it_back(
    page: Page, app: App, errors: list[str]
) -> None:
    """Die Zeit steht: Wer arbeitet, wird mit dem Schritt nie fertig, wer frei ist, liest sofort."""
    page.goto(app.demo_at(62))

    def letters(person: str) -> list[tuple[str, bool]]:
        return [(row["text"], row["zugestellt"] is not None) for row in shown(page, person)["post"]]

    def write(path: str, text: str) -> tuple[int, Any]:
        return post(page, f"{path}/nachrichten", {"text": text})

    status, answer = write("personen/mondhafen-spiel", "Nimm Grün")
    assert status == 201
    wait_until(page, lambda: letters("mondhafen-spiel"), [("Nimm Grün", False)])
    withdraw = f"personen/mondhafen-spiel/nachrichten/{answer['id']}/zurueckziehen"
    assert post(page, withdraw) == (204, None)
    wait_until(page, lambda: letters("mondhafen-spiel"), [])
    status, answer = write("bueros/mondhafen", "Gleich ist Meeting")
    assert (status, answer["nicht_erreicht"]) == (200, [])
    assert set(answer["nachrichten"]) == STEERABLE
    wait_until(page, lambda: letters("mondhafen-spiel"), [("Gleich ist Meeting", False)])
    wait_until(page, lambda: letters("mondhafen-leitung"), [("Gleich ist Meeting", True)])
    assert errors == []


def test_the_page_may_hold_one_an_office_and_everybody(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    free, busy, club = "mondhafen-leitung", "mondhafen-spiel", "vereinsseite-startseite"

    def look() -> list[tuple[str, str | None]]:
        people = [shown(page, person) for person in (free, busy, club)]
        return [(person["zustand"], person["hold"]) for person in people]

    def reaches(path: str) -> set[str]:
        status, answer = post(page, path)
        assert status == 200
        assert answer["nicht_erreicht"] == []
        return set(answer["personen"])

    nobody = [("frei", None), ("arbeitet", None), ("arbeitet", None)]
    stands, stops = ("hold", "angehalten"), ("arbeitet", "haelt_an")
    assert look() == nobody
    assert post(page, f"personen/{free}/hold") == (204, None)
    wait_until(page, look, [stands, *nobody[1:]])
    assert post(page, f"personen/{free}/weiter") == (204, None)
    wait_until(page, look, nobody)
    assert reaches("bueros/mondhafen/hold") == STEERABLE
    wait_until(page, look, [stands, stops, nobody[2]])
    assert reaches("bueros/mondhafen/weiter") == STEERABLE
    wait_until(page, look, nobody)
    assert reaches("hold") == {*STEERABLE, club}
    wait_until(page, look, [stands, stops, stops])
    assert reaches("weiter") == {*STEERABLE, club}
    wait_until(page, look, nobody)
    assert errors == []


def test_what_cannot_be_steered_is_refused(page: Page, app: App) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(62))
    _, answer = post(page, "personen/mondhafen-leitung/nachrichten", {"text": "Guten Tag"})
    letters = "personen/mondhafen-leitung/nachrichten"
    delivered = f"{letters}/{answer['id']}/zurueckziehen"
    wait_until(
        page,
        lambda: [row["zugestellt"] is None for row in shown(page, "mondhafen-leitung")["post"]],
        [False],
    )
    expected = {
        "personen/mondhafen-tester/hold": 409,
        "personen/mondhafen-tester/weiter": 409,
        "personen/mondhafen-tester/nachrichten": 409,
        "personen/niemand/hold": 404,
        "bueros/keines/hold": 404,
        delivered: 409,
        f"{letters}/000009-1/zurueckziehen": 404,
    }
    body = {"text": "Hallo"}
    assert {path: post(page, path, body)[0] for path in expected} == expected
    assert post(page, letters, {"text": "  "})[0] == 422


def read(page: Page, path: str) -> tuple[int, Any]:
    status, text = page.evaluate(
        """async (path) => {
            const answer = await fetch(path);
            return [answer.status, await answer.text()];
        }""",
        f"/api/bueros/{path}",
    )
    return status, json.loads(text)


def test_the_page_may_change_the_board(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))

    def change(path: str, body: object = None, wanted: int = 200) -> Any:
        status, answer = post(page, f"bueros/mondhafen/{path}", body)
        assert status == wanted, (path, answer)
        return answer

    def look(path: str = "board") -> Any:
        status, answer = read(page, f"mondhafen/{path}")
        assert status == 200
        return answer

    def ideas() -> list[int]:
        """Von oben nach unten."""
        return [card["nummer"] for card in look()["karten"] if card["spalte"] == "ideen"]

    def tally() -> dict[str, int]:
        state = page.evaluate("async () => (await fetch('/api/stand')).json()")
        [office] = [each for each in state["bueros"] if each["id"] == "mondhafen"]
        return office["board"]

    wait_until(page, lambda: tally()["aenderung"], look()["aenderung"])
    before, others = tally(), ideas()
    card = change("karten", {"titel": "Fähre", "beschreibung": "Sie legt ab."}, wanted=201)
    path = f"karten/{card['nummer']}"
    assert (card["spalte"], card["fassung"], card["fuer"]) == ("ideen", 1, None)
    edited = change(path, {"fassung": 1, "titel": "Fähre zum Leuchtturm"})
    assert (edited["titel"], edited["beschreibung"]) == ("Fähre zum Leuchtturm", "Sie legt ab.")
    assert change(f"{path}/fuer", {"fuer": {"name": "Spiel"}})["fuer"]["name"] == "Spiel"

    # Dringendes liegt oben; gezogen wird es auch vor eine andere oder ganz ans Ende.
    assert change(f"{path}/prioritaet", {"prioritaet": "dringend"})["prioritaet"] == "dringend"
    assert ideas() == [card["nummer"], *others]
    change(f"{path}/verschieben", {"spalte": "ideen", "nach": others[-1]})
    assert ideas() == [*others, card["nummer"]]
    change(f"{path}/verschieben", {"spalte": "ideen", "vor": others[-1]})
    assert ideas() == [*others[:-1], card["nummer"], others[-1]]
    planned = change(f"{path}/verschieben", {"spalte": "als_naechstes"})
    assert planned["spalte"] == "als_naechstes"

    commented = change(f"{path}/kommentare", {"text": "Erst nach dem <b>Kran</b>."})
    assert [each["text"] for each in commented["kommentare"]] == ["Erst nach dem <b>Kran</b>."]
    assert change(f"{path}/ausblenden")["ausgeblendet"] is True
    assert card["nummer"] not in [each["nummer"] for each in look()["karten"]]
    assert card["nummer"] in [each["nummer"] for each in look("board?ausgeblendet=true")["karten"]]
    shown_again = change(f"{path}/einblenden")
    assert (shown_again["ausgeblendet"], look(path)) == (False, shown_again)

    [question, other] = look()["fragen"]
    asked = f"fragen/{question['nummer']}"
    assert (question["nummer"], question["antwort"]) == (11, None)
    answered = change(f"{asked}/antwort", {"antwort": "Nur bei Tag", "fassung": 1})
    assert answered["antwort"] == "Nur bei Tag"
    assert change(f"{asked}/ausblenden")["ausgeblendet"] is True
    assert look()["fragen"] == [other]
    assert change(f"{asked}/einblenden")["ausgeblendet"] is False
    [question, _] = look()["fragen"]
    assert (question["antwort"], question["ausgeblendet"]) == ("Nur bei Tag", False)

    # Der Stand zählt nach: eine Karte mehr eingeplant, eine Frage weniger offen.
    assert look()["aenderung"] > before["aenderung"]
    after = before | {
        "als_naechstes": before["als_naechstes"] + 1,
        "fragen": before["fragen"] - 1,
    }
    # Die Antwort geht währenddessen noch hinaus, und auch das zählt als Änderung.
    wait_until(page, lambda: tally() == after | {"aenderung": look()["aenderung"]}, True)
    assert errors == []


def test_what_the_board_does_not_allow_is_refused(page: Page, app: App) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(62))
    _, card = post(page, "bueros/mondhafen/karten", {"titel": "Fähre"})
    path = f"bueros/mondhafen/karten/{card['nummer']}"
    _, edited = post(page, path, {"fassung": 1, "titel": "Fähre zum Leuchtturm"})
    for goal, body, wanted, words in [
        ("bueros/mondhafen/karten/999/ausblenden", None, 404, "Die Nummer 999 gibt es"),
        ("bueros/keines/karten", {"titel": "Fähre"}, 404, "Dieses Büro gibt es nicht."),
        (f"{path}/verschieben", {"spalte": "fertig"}, 409, "Von dort geht das nicht"),
        ("bueros/mondhafen/karten", {"titel": " "}, 422, "Der Titel fehlt."),
    ]:
        status, answer = post(page, goal, body)
        assert (status, words in answer["detail"]) == (wanted, True), answer
    status, answer = post(page, path, {"fassung": 1, "titel": "Zu spät"})
    assert (status, answer["karte"]) == (409, edited)
    answers = [
        post(page, "bueros/mondhafen/fragen/11/antwort", {"antwort": each, "fassung": 1})
        for each in ("Ja", "Nein")
    ]
    assert [status for status, _ in answers] == [200, 409]
    assert answers[1][1]["frage"] == answers[0][1]
    assert [read(page, goal)[0] for goal in ("keines/board", "mondhafen/karten/999")] == [404, 404]
    # Keine Absage hat etwas geändert.
    assert read(page, f"mondhafen/karten/{card['nummer']}") == (200, edited)


def test_without_the_demo_the_page_says_what_is_missing(
    page: Page, app: App, errors: list[str], tmp_path: Path
) -> None:
    app.at_home(tmp_path)
    page.goto(app.start())
    expect(page.get_by_role("heading", name="Eröffne dein erstes Büro")).to_be_visible()
    outages = page.get_by_role("button", name="Personen: lassen sich nur unter Windows finden")
    expect(outages).to_be_visible()
    assert errors == []


def test_the_page_reconnects_after_the_server_was_gone(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    connection = page.get_by_role("status")
    expect(connection).to_have_text("Verbunden")
    app.stop()
    expect(connection).to_have_text(re.compile("Getrennt"))
    app.demo_at(120)
    expect(connection).to_have_text("Verbunden", timeout=15_000)
    expect(page.locator("#clock")).to_have_text("16:00 Uhr")


def test_the_button_closes_the_office_and_the_page_says_so(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.get_by_role("button", name="Büro schließen").click()
    page.get_by_role("button", name="Weiterlaufen lassen und schließen").click()
    # In einem Fenster, das schon anderes gezeigt hat, darf die Seite sich nicht selbst schließen.
    expect(page.get_by_role("heading", name="Das Büro ist geschlossen")).to_be_visible()
    expect(page.locator("header, main, footer")).to_have_count(3)
    for part in page.locator("header, main, footer").all():
        expect(part).to_be_hidden()
    expect(page).to_have_title("Büro geschlossen")
    assert app.ended() == 0
    # Sie versucht auch nicht, sich wieder zu verbinden.
    page.wait_for_timeout(1500)
    assert errors == []


def test_what_arrives_after_closing_changes_nothing(
    page: Page, app: App, errors: list[str]
) -> None:
    """Eine Antwort von vorher kann noch unterwegs sein, wenn das Büro schon geschlossen ist."""
    held: list[tuple[Route, APIResponse]] = []
    page.route(
        re.compile(r"/api/bueros/[^/]+/board$"), lambda route: held.append((route, route.fetch()))
    )
    page.goto(app.demo_at(62))
    expect(page.locator("[data-person]")).to_have_count(6)
    page.get_by_role("button", name="Büro schließen").click()
    page.get_by_role("button", name="Weiterlaufen lassen und schließen").click()
    expect(page).to_have_title("Büro geschlossen")
    assert held
    for route, answer in held:
        route.fulfill(response=answer)
    page.wait_for_timeout(500)
    expect(page).to_have_title("Büro geschlossen")
    assert app.ended() == 0
    assert errors == []


def test_a_page_from_before_a_restart_says_what_to_do(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    app.stop()
    app.demo_at(62)
    expect(page.get_by_role("status")).to_have_text("Verbunden", timeout=10_000)
    page.get_by_role("button", name="Büro schließen").click()
    page.get_by_role("button", name="Weiterlaufen lassen und schließen").click()
    expect(page.get_by_role("status")).to_contain_text("neu laden")
    page.reload()
    page.get_by_role("button", name="Büro schließen").click()
    page.get_by_role("button", name="Weiterlaufen lassen und schließen").click()
    expect(page.get_by_role("heading", name="Das Büro ist geschlossen")).to_be_visible()
    assert app.ended() == 0
