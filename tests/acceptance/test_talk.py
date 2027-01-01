"""Der Nutzer redet mit einer Sitzung, ohne ins Terminal zu sehen.

Bei Sekunde 62 ist „Leitung“ frei und hat gestern schon viel geredet, „Industrie“ braucht eine
Freigabe, und den „Tester“ hat das Büro nicht gestartet.
"""

import json
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Request, Route, expect

from tests.acceptance.conftest import App

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LEADER, APPROVAL, FOREIGN = "mondhafen-leitung", "mondhafen-industrie", "mondhafen-tester"
FIRST = "Runde 12 ist durch. Was haben wir geschafft"
NASTY = """Fertig. <script>window.hacked = true</script><img src=x onerror="window.hacked = true">

[Klick](https://example.org/weg) und ![Bild](https://example.org/bild.png)

| Teil | <b>Stand</b> |
| --- | --- |
| Kran | **läuft** |
"""

TYPED = """**Heute zuerst:**
- den Kran in E:\\Hafen\\.kran prüfen
- *.gd und __init__.py aufräumen

#34 kann warten"""


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def talk(card: Locator) -> Locator:
    return card.get_by_role("region", name="Gespräch")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def said(text: str, kind: str = "sitzung", enclosures: int = 0) -> dict[str, Any]:
    return {
        "teile": [
            {
                "id": "a:1",
                "art": kind,
                "zeit": "2026-12-28T15:01:00+01:00",
                "bis": None,
                "text": text,
                "anzahl": enclosures,
            }
        ],
        "aelter": None,
        "neuer": "a:2",
        "von_vorn": False,
    }


def at_the_end(roller: Locator) -> bool:
    return roller.evaluate("(n) => n.scrollHeight - n.scrollTop - n.clientHeight < 2")


def test_the_user_writes_and_reads_the_answer(
    page: Page, app: App, card: Locator, talk: Locator, errors: list[str]
) -> None:
    page.goto(app.start("--vorfuehrung"))
    sign(page, LEADER).click(timeout=15_000)
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    field.fill("Der Hafen hat heute Vorrang")
    field.press("Control+Enter")
    # Sie liest noch. Mit dem Ende des Schritts kommt es an, gleich danach die Antwort.
    expect(talk.locator(".du").last).to_contain_text("Der Hafen hat heute Vorrang", timeout=40_000)
    expect(talk.locator(".sitzung").last).to_contain_text("Ist angekommen", timeout=15_000)
    assert at_the_end(talk)
    assert errors == []


@pytest.mark.parametrize("theme", ["dark", "light"])
def test_what_the_user_writes_looks_like_an_answer(
    page: Page, app: App, card: Locator, talk: Locator, errors: list[str], theme: str
) -> None:
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.start("--vorfuehrung"))
    sign(page, LEADER).click(timeout=15_000)
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    field.fill(TYPED)
    with page.expect_request(lambda request: request.method == "POST") as sent:
        field.press("Control+Enter")
    assert TYPED in json.loads(sent.value.post_data or "{}").values(), (
        "sie bekommt nicht, was er schrieb"
    )
    own = talk.locator(".du").last
    expect(own.get_by_role("listitem")).to_have_text(
        ["den Kran in E:\\Hafen\\.kran prüfen", "*.gd und __init__.py aufräumen"], timeout=40_000
    )
    expect(own.locator("strong")).to_have_text("Heute zuerst:")
    expect(own.locator(".by")).to_contain_text("Du")
    for size in ("Groß stellen", "Klein stellen"):
        page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
        assert own.evaluate("(n) => getComputedStyle(n).borderLeftWidth") == "2px"
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()
        card.get_by_role("button", name=size).click()
    assert errors == []


def test_what_the_user_typed_stays_as_it_is_and_never_becomes_a_page(
    page: Page, app: App, talk: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    text = "<b>Kran</b> <img src=x onerror='window.hacked = true'>\n[Klick](https://example.org)\n\tE:\\.kran"
    page.route("**/gespraech*", lambda route: route.fulfill(json=said(text, "du", 2)))
    sign(page, LEADER).click()
    own = talk.locator(".du")
    # Umbruch und Einzug stehen auch so da, nicht nur im Quelltext.
    expect(own.locator(".by + p")).to_be_attached()
    assert own.locator(".by + p").evaluate("(n) => n.innerText") == text
    expect(own.locator("p").last).to_have_text("2 Anhänge")
    expect(own.locator("a, img, b")).to_have_count(0)
    assert page.evaluate("window.hacked") is None
    assert errors == []


def test_enlarging_leaves_the_room_and_the_field(
    page: Page, app: App, card: Locator, talk: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    expect(talk).to_contain_text("Alles ist verteilt")
    expect(talk.get_by_role("cell", name="Förderband am Kai")).to_be_attached()
    task = card.get_by_role("heading", name="Aufgabe")
    expect(task).to_be_visible()
    small = card.bounding_box()
    card.get_by_role("button", name="Groß stellen").click()
    expect(task).to_be_hidden()
    expect(card.get_by_role("textbox", name="Nachricht schreiben")).to_be_visible()
    large, stage = card.bounding_box(), page.locator("#stage").bounding_box()
    assert small
    assert large
    assert stage
    assert large["width"] > small["width"] * 1.5
    assert stage["x"] + stage["width"] <= large["x"], "die Karte liegt über dem Raum"
    assert stage["width"] > 400
    assert at_the_end(talk)
    # Es bleibt groß, auch bei der nächsten Person. Esc stellt erst klein, dann schließt es.
    page.keyboard.press("6")
    expect(talk).to_contain_text("Kiste fallen")
    expect(card.get_by_role("button", name="Klein stellen")).to_be_visible()
    page.keyboard.press("Escape")
    expect(card.get_by_role("button", name="Groß stellen")).to_be_visible()
    expect(card).to_be_visible()
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    assert errors == []


def test_scrolling_up_brings_what_was_said_before(
    page: Page, app: App, card: Locator, talk: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    card.get_by_role("button", name="Groß stellen").click()
    newest = card.get_by_role("button", name="Zum Neuesten")
    expect(talk).to_contain_text("Alles ist verteilt")
    expect(newest).to_be_hidden()
    expect(talk).not_to_contain_text(FIRST)
    earlier = talk.get_by_role("button", name="Früheres laden")
    for _ in range(8):
        if not earlier.is_visible():
            break
        key = talk.locator(".part").first.get_attribute("data-key") or ""
        kept = talk.locator(f'[data-key="{key}"]')
        talk.evaluate("(n) => { n.scrollTop = 0; }")
        before = kept.bounding_box()
        expect(talk.locator(".part").first).not_to_have_attribute("data-key", key)
        after = kept.bounding_box()
        assert before
        assert after
        assert abs(after["y"] - before["y"]) < 40, "die Stelle ist weggesprungen"
    expect(earlier).to_be_hidden()
    talk.evaluate("(n) => { n.scrollTop = 0; }")
    expect(talk.get_by_text(FIRST)).to_be_in_viewport()
    expect(talk.locator(".neubeginn")).to_have_count(1)
    newest.click()
    expect(newest).to_be_hidden()
    assert at_the_end(talk)
    assert errors == []


def paged(url: str) -> dict[str, Any]:
    """Sechs Seiten, von denen jede mitten in den Schritten beginnt und endet, wie echte oft."""
    asked = parse_qs(urlparse(url).query)
    if "nach" in asked:
        return {"teile": [], "aelter": None, "neuer": asked["nach"][0], "von_vorn": False}
    number = int(asked["vor"][0].removeprefix("a:")) if "vor" in asked else 5
    time = f"2026-12-28T1{number}:00:00+01:00"
    row = {"zeit": time, "bis": None, "text": "", "anzahl": 0}
    steps = row | {"art": "schritte", "bis": time, "anzahl": 6}
    texts = [
        row | {"id": f"a:{number}-{line}", "art": "sitzung", "text": f"Seite {number}, Satz {line}"}
        for line in range(30)
    ]
    return {
        "teile": [steps | {"id": f"a:{number}-oben"}, *texts, steps | {"id": f"a:{number}-unten"}],
        "aelter": f"a:{number - 1}" if number else None,
        "neuer": "a:6",
        "von_vorn": False,
    }


def test_the_place_stays_when_a_page_begins_in_the_middle_of_the_steps(
    page: Page, app: App, talk: Locator, errors: list[str]
) -> None:
    older: list[str] = []
    page.on("request", lambda request: older.append(request.url) if "vor=" in request.url else None)
    page.goto(app.demo_at(62))
    page.route("**/gespraech*", lambda route: route.fulfill(json=paged(route.request.url)))
    sign(page, LEADER).click()
    # Die Seite davor holt die Karte von selbst.
    for number in (4, 3, 2):
        first = talk.get_by_text(f"Seite {number}, Satz 0", exact=True)
        expect(first).to_be_attached()
        assert len(older) == 5 - number
        talk.evaluate("(n) => { n.scrollTop = 0; }")
        before = first.bounding_box()
        expect(talk.get_by_text(f"Seite {number - 1}, Satz 0", exact=True)).to_be_attached()
        after = first.bounding_box()
        assert before
        assert after
        assert abs(after["y"] - before["y"]) < 40, "die Stelle ist weggesprungen"
        page.wait_for_timeout(300)
        assert len(older) == 6 - number, "ohne Zutun kam noch mehr"
    expect(talk.get_by_text("12 Schritte").first).to_be_attached()
    assert errors == []


def test_what_is_asked_for_while_the_page_looks_for_news_comes_right_after(
    page: Page, app: App, talk: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    held: list[Route] = []
    slow = False

    def answer(route: Route) -> None:
        if slow and "nach=" in route.request.url:
            held.append(route)
        else:
            route.fulfill(json=paged(route.request.url))

    page.route("**/gespraech*", answer)
    sign(page, LEADER).click()
    expect(talk.get_by_text("Seite 4, Satz 0", exact=True)).to_be_attached()
    slow = True
    # Nicht `expect_request`: War die Frage schon unterwegs, hörte das sie nicht mehr, und solange
    # sie offen ist, fragt die Seite kein zweites Mal.
    while not held:
        page.wait_for_timeout(20)
    talk.evaluate("(n) => { n.scrollTop = 0; }")
    talk.get_by_role("button", name="Früheres laden").click()
    page.wait_for_timeout(300)
    expect(talk.get_by_text("Seite 3, Satz 0", exact=True)).to_have_count(0)
    slow = False
    for route in held:
        route.fulfill(json=paged(route.request.url))
    expect(talk.get_by_text("Seite 3, Satz 0", exact=True)).to_be_attached(timeout=900)
    page.wait_for_timeout(1500)
    expect(talk.get_by_text("Seite 2, Satz 0", exact=True)).to_have_count(0)
    assert errors == []


def test_what_a_session_writes_never_becomes_a_page_of_its_own(
    page: Page, app: App, talk: Locator, errors: list[str]
) -> None:
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto(app.demo_at(62))
    page.route("**/gespraech*", lambda route: route.fulfill(json=said(NASTY)))
    sign(page, LEADER).click()
    expect(talk).to_contain_text("<script>window.hacked = true</script>")
    expect(talk).to_contain_text("Klick (https://example.org/weg)")
    expect(talk.get_by_role("columnheader").last).to_have_text("<b>Stand</b>")
    expect(talk.locator("strong")).to_have_text("läuft")
    expect(talk.locator("a, img, script, b, iframe")).to_have_count(0)
    assert page.evaluate("window.hacked") is None
    assert [url for url in asked if not url.startswith(app.url)] == []
    assert errors == []


def test_an_approval_leads_to_the_window_and_is_never_given_here(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    asked: list[Request] = []
    page.on("request", lambda request: asked.append(request) if request.method == "POST" else None)
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    need = card.locator(".now").get_by_role("button", name="Terminal zeigen")
    expect(need).to_be_hidden()
    sign(page, APPROVAL).click()
    for size in ("Groß stellen", "Klein stellen"):
        expect(need).to_be_in_viewport()
        card.get_by_role("button", name=size).click()
    need.click()
    expect(card.locator(".foot .said")).to_contain_text("Mit /exit beendest du die Sitzung.")
    assert [url.url.removeprefix(app.url) for url in asked] == [f"/api/personen/{APPROVAL}/fenster"]
    assert errors == []


def test_whom_the_office_cannot_write_to_can_still_be_read(
    page: Page, app: App, card: Locator, talk: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, FOREIGN).click()
    expect(talk).to_contain_text("Nach dem Laden lässt der Kran die Kiste fallen")
    expect(card.get_by_role("textbox")).to_be_hidden()
    expect(card.get_by_role("button", name="Nicht vom Büro gestartet")).to_be_visible()
    assert errors == []


def test_a_new_answer_is_marked_until_it_was_seen(
    page: Page, app: App, card: Locator, talk: Locator, errors: list[str]
) -> None:
    # Auch in einem kleinen Fenster steht das Ende gleich da, ohne zu rollen.
    page.set_viewport_size({"width": 1280, "height": 720})
    begin = json.dumps({"begin": "2026-12-28T14:30:00+01:00", "seen": []})
    page.add_init_script(f"localStorage.gelesen ??= {json.dumps(begin)}")
    page.goto(app.demo_at(62))
    leader = sign(page, LEADER)
    below = page.locator("#loads").get_by_role("button", name="Leitung")
    for place in (leader, below):
        expect(place.get_by_role("img", name="Neue Antwort")).to_be_visible()
    # Darauf wartet niemand, also zählt es oben nicht mit.
    expect(page).to_have_title("● 2 warten auf dich, 2 Fragen · Officorama")
    leader.click()
    expect(talk).to_contain_text("Alles ist verteilt")
    for place in (leader, below):
        expect(place.get_by_role("img", name="Neue Antwort")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    expect(leader.get_by_role("img", name="Neue Antwort")).to_be_hidden()
    page.reload()
    expect(leader).to_be_visible()
    expect(leader.get_by_role("img", name="Neue Antwort")).to_be_hidden()
    assert errors == []


def test_a_transcript_that_cannot_be_read_says_so_and_comes_back(
    page: Page, app: App, card: Locator, talk: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(62))
    refusal = {"detail": "Das Protokoll dieser Sitzung ist gerade nicht zu lesen."}

    def refuse(route: Route) -> None:
        route.fulfill(status=503, json=refusal)

    page.route("**/gespraech*", refuse)
    sign(page, LEADER).click()
    expect(card).to_contain_text(refusal["detail"])
    page.unroute("**/gespraech*", refuse)
    expect(talk).to_contain_text("Alles ist verteilt")
    expect(card).not_to_contain_text(refusal["detail"])


@pytest.mark.parametrize(
    ("width", "height", "theme"),
    [(1280, 720, "dark"), (1440, 900, "light"), (1920, 1080, "dark")],
)
def test_everything_fits_and_is_readable(
    page: Page, app: App, card: Locator, talk: Locator, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.add_init_script(
        """localStorage.gelesen = '{"begin":"2026-12-28T13:00:00+01:00","seen":[]}'"""
    )
    page.goto(app.demo_at(62))
    for person in (LEADER, APPROVAL):
        sign(page, person).click()
        expect(talk.locator(".sitzung").first).to_be_attached()
        for size in ("Groß stellen", "Klein stellen"):
            page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
            assert "\n".join(page.evaluate(PROTRUDING)) == ""
            result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
            assert result.violations_count == 0, result.generate_report()
            card.get_by_role("button", name=size).click()
