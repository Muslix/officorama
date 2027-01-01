"""Verbrauch, Kontext und Limit: Ansicht, Leiste und Karte (Spec 3.7)."""

import re
from typing import Any

import pytest
from playwright.sync_api import Page, Request, expect

from tests.acceptance.conftest import App, pretend


def opened(page: Page, app: App) -> None:
    """Sekunde 36: Der Kontext von „Kräne steuern“ ist fast voll."""
    page.goto(app.demo_at(36))
    expect(page.locator("[data-person=mondhafen-spiel]")).to_be_visible()


def test_v_shows_what_the_team_used_and_whether_the_limit_lasts(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    view, button = page.locator("#spending"), page.locator("#spending-button")
    expect(button).to_contain_text(re.compile(r"Team heute 17,9\sMio\."))
    expect(button).to_contain_text(re.compile(r"Woche 42\s%"))
    page.keyboard.press("v")
    expect(view.get_by_role("heading", name="Verbrauch")).to_be_visible()
    for text in (
        "Bei diesem Tempo Mittwoch gegen 15 Uhr aufgebraucht.",
        "Reicht bei diesem Tempo.",
        "neu Donnerstag, 09:00 Uhr",
    ):
        expect(view.get_by_text(text)).to_be_visible()
    expect(view).to_contain_text("Gilt für das ganze Konto")
    rows = view.get_by_role("table", name="Mondhafen heute").get_by_role("row")
    expect(rows.nth(1)).to_contain_text(re.compile(r"Kräne steuern30\s%5,4\sMio\.170"))
    expect(rows).to_have_count(8)
    page.keyboard.press("v")
    expect(view).to_be_hidden()
    button.click()
    expect(view).to_be_visible()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    assert errors == []


def test_every_number_in_the_overview_opens_its_people(page: Page, app: App) -> None:
    opened(page, app)
    page.keyboard.press("v")
    view = page.locator("#spending")
    overview = view.get_by_role("table", name="Verbrauch je Büro")
    heading, people = view.locator("#spending-people"), view.locator("table.people tbody")
    overview.get_by_role("button", name="Alle Büros, 7 Tage").click()
    expect(heading).to_have_text("Alle Büros in den letzten 7 Tagen")
    expect(people.get_by_role("rowheader", name="Startseite umbauen")).to_be_visible()
    expect(people.get_by_role("rowheader", name="Kräne steuern")).to_be_visible()
    # In diesem Büro gab es noch keinen Rückblick.
    expect(overview.get_by_role("button", name="Vereinsseite, Seit Rückblick: –")).to_be_disabled()
    overview.get_by_role("button", name="Mondhafen, Seit Rückblick").press("Enter")
    expect(heading).to_contain_text("Mondhafen seit dem Rückblick (")
    # Beim nächsten Öffnen steht wieder da, was gerade läuft.
    page.keyboard.press("v")
    page.keyboard.press("v")
    expect(heading).to_have_text("Mondhafen heute")


def test_it_shows_what_each_card_cost(page: Page, app: App) -> None:
    opened(page, app)
    page.keyboard.press("v")
    table = page.get_by_role("table", name="Je Karte in den letzten 7 Tagen")
    rows = table.get_by_role("row")
    expect(rows).to_have_count(10)
    expect(rows.nth(1)).to_contain_text("in Arbeit")
    done = table.get_by_role("row", name=re.compile("^8 Schiffe legen am richtigen Kai an"))
    expect(done).to_contain_text(re.compile(r"Kräne steuern23\.12\. 15:00.*15,3\sMio\.486"))


def test_it_shows_what_was_read_before_the_first_work(page: Page, app: App) -> None:
    opened(page, app)
    page.keyboard.press("v")
    rows = page.get_by_role("table", name="Bis zur ersten Arbeit").get_by_role("row")
    expect(rows.nth(1)).to_contain_text(re.compile(r"Leitung46\sTsd\.32\sTsd\.docs/STATUS\.md"))
    expect(rows).to_have_count(7)


def test_codex_stands_on_its_own_with_its_own_limit(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(70))
    expect(page.locator("[data-person=mondhafen-spiel]")).to_be_visible()
    page.keyboard.press("v")
    codex = page.locator("#spending .codex")
    expect(codex.get_by_role("heading", name="Codex")).to_be_visible()
    rows = codex.get_by_role("listitem")
    expect(rows.nth(0)).to_contain_text(re.compile(r"Woche25\s%"))
    expect(rows.nth(1)).to_contain_text(re.compile(r"5 Stunden19\s%"))
    expect(codex).to_contain_text(re.compile(r"Heute 3 Aufträge mit [\d.,]+\s(Mio\.|Tsd\.) Tokens"))
    expect(codex).to_contain_text("Codex läuft mit einem eigenen Abo.")
    assert codex.evaluate("each => each.scrollWidth <= each.clientWidth")
    assert errors == []


def test_without_codex_nothing_is_said_about_it(page: Page, app: App) -> None:
    def forgets(state: dict[str, Any]) -> None:
        state["codex_limits"] = None
        for office in state["bueros"]:
            office["codex_heute"] = None

    app.demo_at(36)
    pretend(page, app, forgets)
    expect(page.locator("[data-person=mondhafen-spiel]")).to_be_visible()
    page.keyboard.press("v")
    expect(page.get_by_role("table", name="Bis zur ersten Arbeit")).to_be_visible()
    expect(page.locator("#spending .codex")).to_be_hidden()


@pytest.mark.parametrize(("key", "name"), [("l", "load"), ("a", "tasks")])
def test_the_view_makes_room_for_the_big_ones(
    page: Page, app: App, errors: list[str], key: str, name: str
) -> None:
    opened(page, app)
    view, big = page.locator("#spending"), page.locator(f"#{name}")
    page.keyboard.press("v")
    expect(view).to_be_visible()
    page.keyboard.press(key)
    expect(big).to_be_visible()
    expect(view).to_be_hidden()
    # Darüber geht der Verbrauch auf, und `Esc` schließt erst ihn.
    page.keyboard.press("v")
    expect(view).to_be_visible()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    expect(big).to_be_visible()
    page.keyboard.press("Escape")
    expect(big).to_be_hidden()
    assert errors == []


def test_before_the_building_it_is_about_all_offices(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    view, button = page.locator("#spending"), page.locator("#spending-button")
    heading, building = view.locator("#spending-people"), page.locator("#building")
    page.keyboard.press("0")
    expect(building).to_be_visible()
    expect(button).to_contain_text(re.compile(r"Alle Büros heute \d+,\d\sMio\."))
    page.keyboard.press("v")
    expect(heading).to_have_text("Alle Büros heute")
    people = view.locator("table.people")
    expect(people.get_by_role("rowheader", name="Startseite umbauen")).to_be_visible()
    # `Esc` schließt erst die Ansicht, dann das Gebäude.
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    expect(building).to_be_visible()
    page.keyboard.press("Escape")
    expect(building).to_be_hidden()
    expect(button).to_contain_text(re.compile(r"Team heute 17,9\sMio\."))
    # `0` führt vor das Gebäude und nimmt die Ansicht weg, wie bei der Last.
    page.keyboard.press("v")
    expect(heading).to_have_text("Mondhafen heute")
    page.keyboard.press("0")
    expect(view).to_be_hidden()
    expect(building).to_be_visible()
    assert errors == []


def test_offices_come_and_go(page: Page, app: App, errors: list[str]) -> None:
    opened(page, app)
    view, button = page.locator("#spending"), page.locator("#spending-button")
    overview = view.get_by_role("table", name="Verbrauch je Büro")

    def change(way: str, **body: str) -> None:
        token = page.locator('meta[name="kennzeichen"]').get_attribute("content") or ""
        answer = page.request.post(
            f"{app.url}/api/{way}",
            data=body,
            headers={"X-Officorama-Kennzeichen": token, "Origin": app.url},
        )
        assert answer.ok, answer.text()

    running = set[Request]()
    page.on("request", lambda each: running.add(each) if "/api/bueros/" in each.url else None)
    page.on("requestfinished", running.discard)
    page.on("requestfailed", running.discard)

    # Ein neues Büro hat nichts verbraucht. Das ist bekannt, also bleibt auch die Summe stehen.
    change("bueros", ordner="E:\\Projekte\\Neu hier")
    page.keyboard.press("v")
    expect(overview.get_by_role("button", name="Neu hier, Heute: 0")).to_be_enabled()
    expect(overview.get_by_role("button", name="Alle Büros, Heute")).to_be_enabled()
    # Eins nach dem anderen: Schließt das nächste, während die Seite noch etwas daraus holt, gibt
    # es das nicht mehr, und der Browser beklagt sich zu Recht.
    for office in page.request.get(f"{app.url}/api/stand").json()["bueros"]:
        change(f"bueros/{office['id']}/schliessen")
        today = re.compile(f"^{re.escape(office['name'])}, Heute")
        expect(overview.get_by_role("button", name=today)).to_have_count(0)
        for _ in range(100):
            if not running:
                break
            page.wait_for_timeout(50)
        assert not running
    expect(view.get_by_text("Sobald es ein Büro gibt, steht hier sein Verbrauch.")).to_be_visible()
    expect(overview).to_be_hidden()
    expect(view.get_by_text("Reicht bei diesem Tempo.")).to_be_visible()
    expect(button).to_contain_text("Team heute –")
    assert errors == []


def test_the_card_shows_how_full_the_context_is(page: Page, app: App) -> None:
    opened(page, app)
    page.keyboard.press("2")
    card = page.locator("#card")
    expect(card).to_contain_text(re.compile(r"335\sTsd\. von 345\sTsd\. \(97\s%\)"))
    expect(card).to_contain_text("Gute Stelle für eine Übergabe und eine frische Sitzung.")
    expect(card).to_contain_text(re.compile(r"5,4\sMio\., 30\s% des Teams"))
    page.keyboard.press("1")
    expect(card.get_by_role("heading", level=2)).to_have_text("Leitung")
    expect(card).not_to_contain_text("Gute Stelle für eine Übergabe")
