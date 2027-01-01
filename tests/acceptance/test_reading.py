"""Der Nutzer liest in der Karte jeden Text ganz: Nachrichten, eigene Zettel und Titel von Commits.

Die Zeit steht bei Sekunde 62: Der „Tester“ hat „Kräne steuern“ eben ausführlich geschrieben, und
„Leitung“ ist frei und nimmt alles sofort an.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Request, Route, expect

from officorama.buero.adapters.demo import SCRIPT
from tests.acceptance.conftest import App, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LEADER, READER, WRITER = "mondhafen-leitung", "mondhafen-spiel", "mondhafen-tester"
SIZES = [(1600, 900), (1280, 720)]
SEES_THE_END = """() => {
  const whole = document.querySelector(".fold .whole");
  const text = whole.firstChild;
  const range = document.createRange();
  range.setStart(text, text.length - 1);
  range.setEnd(text, text.length);
  const last = range.getBoundingClientRect();
  const area = whole.closest(".body").getBoundingClientRect();
  return last.height > 0 && last.top >= area.top && last.bottom <= area.bottom;
}"""

# Rollt so weit, dass davon oben nur noch das Ende zu sehen ist.
NEARLY_GONE = """(node) => {
  const body = node.closest(".body");
  const { top } = body.getBoundingClientRect();
  body.scrollTop += node.getBoundingClientRect().bottom - top - 25;
}"""


def told() -> str:
    """Was der Tester in der Vorführung schreibt, wie es in der Datei steht."""
    script = json.loads(SCRIPT.read_text(encoding="utf-8"))
    [step] = [
        step
        for office in script["bueros"]
        for step in office.get("ablauf", ())
        if step["was"] == "nachricht" and step["wer"] == "tester"
    ]
    return step["satz"]


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def body(card: Locator) -> Locator:
    return card.locator(".body")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def write(card: Locator, text: str) -> None:
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    field.fill(text)
    field.press("Control+Enter")
    expect(field).to_have_value("")


def top(node: Locator) -> float:
    box = node.bounding_box()
    assert box
    return box["y"]


@pytest.mark.parametrize(("width", "height"), SIZES)
@pytest.mark.parametrize("person", [READER, WRITER])
def test_a_long_message_can_be_read_to_its_end(
    page: Page, app: App, body: Locator, errors: list[str], person: str, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    asked: list[str] = []

    def note(request: Request) -> None:
        if "/texte/" in request.url:
            asked.append(request.url)

    page.on("request", note)
    page.goto(app.demo_at(62))
    sign(page, person).click()
    head = body.get_by_role("button", name="Nach dem Laden lässt der Kran")
    whole = body.locator(".fold .whole")
    expect(head).to_have_attribute("aria-expanded", "false")
    expect(whole).to_be_hidden()
    assert asked == []
    head.click()
    expect(whole).to_be_visible()
    text = told()
    assert len(text) >= 1500
    assert "\n\n" in text
    # Mit Absätzen und Listen, so wie es geschrieben wurde.
    assert whole.inner_text() == text
    assert len(asked) == 1
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    # Er beginnt oben und lässt sich bis zum letzten Wort rollen.
    opened = body.get_by_role("button", expanded=True)
    area = body.bounding_box()
    assert area
    assert abs(top(opened) - area["y"]) < 40
    body.hover()
    for _ in range(60):
        if page.evaluate(SEES_THE_END):
            break
        page.mouse.wheel(0, 60)
        page.wait_for_timeout(30)
    else:
        raise AssertionError("bis zum letzten Wort lässt sich nicht rollen")
    # Ein Klick auf den Text klappt ihn wieder zu, und die Nachricht bleibt zu sehen.
    whole.click(position={"x": 60, "y": whole.bounding_box()["height"] - 10})  # pyright: ignore[reportOptionalSubscript]
    expect(whole).to_be_hidden()
    expect(head).to_have_attribute("aria-expanded", "false")
    expect(head).to_be_in_viewport()
    assert errors == []


@pytest.mark.parametrize(("width", "height"), SIZES)
def test_the_keyboard_opens_and_closes_a_message(
    page: Page, app: App, body: Locator, errors: list[str], width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    expect(sign(page, READER)).to_be_visible()
    page.keyboard.press("2")
    expect(body).to_be_focused()
    # Vor den Texten stehen Helfer, Gespräch, Übergabe und womit man Modell und Aufwand ändert.
    for helper in ("Tests arbeitet seit", "Explore fertig"):
        page.keyboard.press("Tab")
        expect(body.get_by_role("button", name=helper)).to_be_focused()
    page.keyboard.press("Tab")
    expect(body.get_by_role("button", name="Groß stellen")).to_be_focused()
    page.keyboard.press("Tab")
    expect(body.get_by_role("region", name="Gespräch")).to_be_focused()
    page.keyboard.press("Tab")
    offer = body.get_by_role("button", name="Übergeben und frisch weitermachen")
    expect(offer).to_be_focused()
    page.keyboard.press("Tab")
    expect(body.get_by_role("button", name="Modell und Aufwand ändern")).to_be_focused()
    page.keyboard.press("Tab")
    whole = body.locator(".fold .whole")
    for key in ("Enter", " "):
        page.keyboard.press(key)
        expect(whole).to_be_visible()
        assert whole.inner_text() == told()
        expect(body.get_by_role("button", expanded=True)).to_be_focused()
        page.keyboard.press(key)
        expect(whole).to_be_hidden()
        head = body.get_by_role("button", name="von Tester")
        expect(head).to_have_attribute("aria-expanded", "false")
        expect(head).to_be_focused()
    assert errors == []


def test_text_can_be_marked_without_closing_it(
    page: Page, app: App, body: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, READER).click()
    body.get_by_role("button", name="Nach dem Laden").click()
    whole = body.locator(".fold .whole")
    whole.dblclick(position={"x": 20, "y": 10})
    page.wait_for_timeout(400)
    expect(whole).to_be_visible()
    assert page.evaluate("getSelection().toString().trim()") == "Nach"
    # Der nächste Klick hebt die Markierung auf, erst der danach klappt zu.
    whole.click(position={"x": 60, "y": 50})
    page.wait_for_timeout(400)
    expect(whole).to_be_visible()
    whole.click(position={"x": 60, "y": 50})
    expect(whole).to_be_hidden()
    assert errors == []


def test_the_text_of_a_session_is_never_html(
    page: Page, app: App, card: Locator, body: Locator, errors: list[str]
) -> None:
    evil = (
        "<img src=/boese.png onerror=\"document.title='boese'\">\n"
        "<script>document.title='boese'</script>\n\n"
        "<b>fett</b> &amp; <a href=javascript:alert(1)>hier</a> <style>*{display:none}</style>\n"
    ) + "Und noch viel mehr davon. " * 20
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    write(card, evil)
    for part, count in ((body, 1), (card.locator(".foot"), 1)):
        folds = part.locator(".fold").filter(has_text="onerror")
        expect(folds).to_have_count(count)
        folds.get_by_role("button").click()
        whole = folds.locator(".whole")
        expect(whole).to_be_visible()
        assert whole.text_content() == evil.strip()
        assert whole.locator("*").count() == 0
    assert "boese" not in page.title()
    assert [url for url in asked if "boese" in url or not url.startswith(app.url)] == []
    assert errors == []


def test_new_messages_do_not_move_what_somebody_reads(
    page: Page, app: App, card: Locator, body: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    long = "\n".join(f"Zeile {number} vom Hafen" for number in range(60))
    write(card, long)
    body.get_by_role("button", name="Zeile 0 vom Hafen").click()
    whole = body.locator(".fold .whole")
    expect(whole).to_be_visible()
    body.hover()
    page.mouse.wheel(0, 300)
    page.wait_for_timeout(300)
    before = top(whole)
    # Zehn neuere: Sie stehen darüber, und die gelesene fiele aus den letzten acht heraus.
    for number in range(10):
        write(card, f"Neu {number}")
        expect(body).to_contain_text(f"Neu {number}")
        assert abs(top(whole) - before) < 1, f"nach „Neu {number}“ verschoben"
    assert whole.inner_text() == long
    rows = body.get_by_role("listitem").filter(has_text="von dir")
    expect(rows).to_have_count(9)
    # Zugeklappt ist sie weg, und der Fokus geht nicht verloren.
    opened = body.get_by_role("button", expanded=True)
    opened.focus()
    page.keyboard.press("Enter")
    expect(rows).to_have_count(8)
    expect(body).to_be_focused()
    assert errors == []


def test_with_several_open_the_one_somebody_reads_stays(
    page: Page, app: App, card: Locator, body: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    write(card, "\n".join(f"Zeile {number} vom Hafen" for number in range(60)))
    write(card, "Die Kiste steht am Tor. " * 12)
    # Die ältere zuerst: In der Liste steht sie trotzdem unter der neueren.
    body.get_by_role("button", name="Zeile 0 vom Hafen").click()
    body.get_by_role("button", name="Die Kiste steht am Tor").click()
    wholes = body.locator(".fold .whole")
    older, newer = wholes.filter(has_text="Zeile 0"), wholes.filter(has_text="Die Kiste")
    expect(older).to_be_visible()
    expect(newer).to_be_visible()
    # Oben ist noch das Ende der neueren zu sehen, gelesen wird die ältere darunter.
    newer.evaluate(NEARLY_GONE)
    before = top(older), top(newer)
    for number in range(10):
        write(card, f"Neu {number}")
        expect(body).to_contain_text(f"Neu {number}")
        assert abs(top(older) - before[0]) < 1, f"nach „Neu {number}“ verschoben"
        assert abs(top(newer) - before[1]) < 1, f"nach „Neu {number}“ vertauscht"
    assert errors == []


def show_changing(page: Page, app: App) -> dict[str, Any]:
    """Öffnet die Karte des „Spiels“ mit einem langen Commit. Liefert die Person aus dem Stand.

    Was der Test an ihr ändert, zeigt die Seite kurz darauf: Der Strom endet gleich wieder, darum
    fragt sie jede Sekunde nach dem Stand.
    """
    app.demo_at(62)
    state = page.request.get(f"{app.url}/api/stand").json()
    long_commit(state)
    title = {"text": "Greifer des Krans umgebaut " * 9}
    page.route("**/texte/c0ffee", lambda route: route.fulfill(json=title))
    page.route("**/api/stand", lambda route: route.fulfill(json=state))
    page.route("**/api/strom", lambda route: route.fulfill(content_type="text/event-stream"))
    page.goto(app.url)
    sign(page, READER).click()
    [reader] = [one for one in state["bueros"][0]["personen"] if one["id"] == READER]
    return reader


def tell(reader: dict[str, Any], text: str) -> None:
    news = {"id": text, "text": text, "gekuerzt": False}
    reader["nachrichten"].insert(0, {**reader["nachrichten"][0], **news})


def test_an_open_commit_above_does_not_push_the_message_away(
    page: Page, app: App, body: Locator, errors: list[str]
) -> None:
    reader = show_changing(page, app)
    commit = body.get_by_role("listitem").filter(has_text="Greifer des Krans")
    commit.get_by_role("button").click()
    body.get_by_role("button", name="Nach dem Laden").click()
    message = body.locator(".fold .whole").filter(has_text="Nach dem Laden")
    expect(message).to_be_visible()
    commit.evaluate(NEARLY_GONE)
    expect(commit).to_be_in_viewport()
    before = top(message)
    for number in range(3):
        tell(reader, f"Neu {number}")
        expect(body).to_contain_text(f"Neu {number}")
        assert abs(top(message) - before) < 1, f"nach „Neu {number}“ verschoben"
    assert errors == []


def test_what_could_not_be_held_is_not_made_up_for_later(
    page: Page, app: App, body: Locator, errors: list[str]
) -> None:
    # Hoch genug, dass der Commit schon zu sehen ist, ohne zu rollen.
    page.set_viewport_size({"width": 1600, "height": 1800})
    reader = show_changing(page, app)
    reader["satz"] = "Der Kran steht wieder. " * 8
    expect(body).to_contain_text("Der Kran steht wieder.")
    commit = body.get_by_role("listitem").filter(has_text="Greifer des Krans")
    commit.get_by_role("button").click()
    whole = commit.locator(".whole")
    expect(whole).to_be_visible()
    body.evaluate("(body) => { body.scrollTop = 0; }")
    expect(whole).to_be_in_viewport(ratio=1)
    before = top(whole)
    # Ganz oben lässt sich nicht weiter zurückrollen: Der Text rückt mit nach oben.
    reader["satz"] = "Fertig."
    expect(body).to_contain_text("Fertig.")
    assert top(whole) < before - 20
    # Hat der Nutzer seitdem gerollt, bleibt es dabei.
    body.evaluate("(body) => { body.scrollTop = 80; }")
    assert body.evaluate("(body) => body.scrollTop") == 80
    before = top(whole)
    tell(reader, "Taucht eben auf")
    expect(body).to_contain_text("Taucht eben auf")
    assert abs(top(whole) - before) < 1
    assert errors == []


def test_several_can_be_open_and_another_card_starts_closed(
    page: Page, app: App, card: Locator, body: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    for name in ("Erste", "Zweite"):
        write(card, f"{name} Nachricht. " * 20)
        body.get_by_role("button", name=f"{name} Nachricht").click()
    card.locator(".foot").get_by_role("button", name="Zweite Nachricht").click()
    wholes = card.locator(".fold .whole")
    expect(wholes.filter(visible=True)).to_have_count(3)
    sign(page, READER).click()
    expect(wholes.filter(visible=True)).to_have_count(0)
    assert body.evaluate("(body) => body.scrollTop") == 0
    sign(page, LEADER).click()
    expect(wholes).to_have_count(3)
    expect(wholes.filter(visible=True)).to_have_count(0)
    # Auch wer dieselbe Karte schließt und wieder öffnet, findet alles zugeklappt.
    for part in (body, card.locator(".foot")):
        part.get_by_role("button", name="Zweite Nachricht").click()
    expect(wholes.filter(visible=True)).to_have_count(2)
    card.get_by_role("button", name="Karte schließen").click()
    expect(card).to_be_hidden()
    sign(page, LEADER).click()
    expect(wholes).to_have_count(3)
    expect(wholes.filter(visible=True)).to_have_count(0)
    assert errors == []


def test_folding_an_own_letter_that_goes_away_keeps_the_focus(
    page: Page, app: App, card: Locator, body: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    write(card, "Erst der Kran, dann die Kiste. " * 5)
    letters = card.get_by_role("list", name="Deine letzten Nachrichten")
    letters.get_by_role("button", name="Erst der Kran").click()
    write(card, "Kurz")
    # Unten steht nur die zuletzt zugestellte und was der Nutzer gerade ganz liest.
    rows = letters.get_by_role("listitem")
    expect(rows).to_have_count(2)
    opened = letters.get_by_role("button", expanded=True)
    opened.focus()
    page.keyboard.press("Enter")
    # Ohne Neues kommt der nächste Stand erst nach zehn Sekunden.
    expect(rows).to_have_count(1, timeout=12_000)
    expect(body).to_be_focused()
    assert errors == []


def test_the_own_letter_can_be_read_whole_while_it_waits(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, READER).click()
    write(card, "Kurz")
    letters = card.get_by_role("list", name="Deine letzten Nachrichten")
    expect(letters).to_contain_text("Kurz")
    expect(letters.locator(".unfold")).to_have_count(0)
    text = "Erst der Kran.\n- dann die Kiste\n- dann das Band\n" + "Und dann weiter. " * 20
    write(card, text)
    letters.get_by_role("button", name="Erst der Kran").click()
    whole = letters.locator(".fold .whole")
    expect(whole).to_be_visible()
    assert whole.inner_text() == text.strip()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    row = letters.get_by_role("listitem").filter(has_text="Erst der Kran")
    row.get_by_role("button", name="Zurückziehen").click()
    expect(row).to_have_count(0)
    assert errors == []


def long_commit(state: dict[str, Any]) -> None:
    title = "Greifer des Krans umgebaut " * 5 + "…"
    for person in state["bueros"][0]["personen"]:
        person["commits_heute"] = [
            {"id": "c0ffee", "titel": title, "gekuerzt": True, "zeit": "2026-12-28T14:54:00+01:00"}
        ]


def test_a_long_commit_opens_too_and_the_card_says_when_the_rest_is_gone(
    page: Page, app: App, body: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    app.demo_at(62)
    pretend(page, app, long_commit)
    sign(page, READER).click()
    commit = body.get_by_role("listitem").filter(has_text="Greifer des Krans")
    # Die Vorführung kennt diesen Commit nicht, so wie das Büro einen von gestern.
    commit.get_by_role("button").click()
    expect(commit).to_contain_text("Der Rest ist nicht mehr zu finden.")
    expect(commit).to_contain_text("Greifer des Krans umgebaut")
    commit.get_by_role("button").click()
    expect(commit).not_to_contain_text("nicht mehr zu finden")

    def answer(route: Route) -> None:
        route.fulfill(json={"text": "Greifer des Krans umgebaut " * 9})

    page.route("**/texte/c0ffee", answer)
    commit.get_by_role("button").click()
    expect(commit.locator(".whole")).to_have_text("Greifer des Krans umgebaut " * 9)
    expect(commit.get_by_role("button")).to_have_text("Commit", use_inner_text=True)


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, card: Locator, body: Locator, theme: str
) -> None:
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(62))
    sign(page, WRITER).click()
    body.get_by_role("button", name="Nach dem Laden").click()
    expect(body.locator(".fold .whole")).to_be_visible()
    card.get_by_role("button", name="Nicht vom Büro gestartet").click()
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
