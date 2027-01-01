"""Aufs Board holen, was in `AUFGABEN.md` und `BRETT.md` steht: Angebot, Vorschau, ändern,
übernehmen, Nachricht und weiterarbeiten. Echter Ordner und Vorführung."""

import re
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_language import choose
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready
from tests.acceptance.test_panels import PROTRUDING

GROWN = Path(__file__).parents[1] / "team_files" / "gewachsen"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#moving")


def open_wall(page: Page) -> None:
    page.get_by_role("button", name="Aufgaben", exact=True).click()


def opener(page: Page) -> Locator:
    """Der Weg aufs Board oder zur Leitung. Daneben steht immer „Wiederkehrende Karten …“."""
    words = re.compile("aufs Board holen|Nachricht an die Leitung")
    return page.locator("#tasks .title").get_by_role("button", name=words)


def take(view: Locator) -> Locator:
    return view.get_by_role("button", name="Aufs Board holen", exact=True)


def lane(page: Page, name: str) -> Locator:
    return page.locator("#tasks .lane").filter(has=page.get_by_role("heading", name=name))


def attach(page: Page, app: App, folder: Path) -> None:
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()


def item(view: Locator, title: str) -> Locator:
    return view.locator(".items li").filter(has=view.page.get_by_role("button", name=title))


def passage(view: Locator, words: str) -> Locator:
    return view.locator(".staying .passages li").filter(has_text=words)


def test_a_project_with_a_task_file_moves_to_the_board_and_works_on_there(
    page: Page, app: App, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Häfen & Größen" / "Mein Hafen"
    sheet = folder / "docs" / "team" / "AUFGABEN.md"
    sheet.parent.mkdir(parents=True)
    old = (GROWN / "docs" / "team" / "AUFGABEN.md").read_bytes()
    sheet.write_bytes(old)
    attach(page, app, folder)

    # Das Angebot öffnet sich von selbst. Wer es schließt, findet ein leeres Board und den Knopf.
    expect(view).to_be_focused()
    expect(view).to_contain_text("Aufs Board kommen: 10 Karten, 2 Fragen an dich")
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    open_wall(page)
    expect(page.locator("#tasks")).to_contain_text("In AUFGABEN.md stehen noch 12 Aufgaben")
    expect(page.locator("#tasks .cards li")).to_have_count(0)
    page.reload()
    open_wall(page)
    expect(view).to_be_hidden()
    expect(opener(page)).to_have_text("12 aus AUFGABEN.md aufs Board holen …")
    opener(page).click()
    expect(view.locator(".staying")).to_contain_text("Nie zwei Leute in derselben Szene.")

    # Der Nutzer entscheidet, was unklar ist, und wohin ein Absatz gehört.
    lamp = item(view, "Laterne auf dem Leuchtturm")
    lamp.get_by_role("button").click()
    # Der Prüfer bekommt nie eine Karte, also schlägt ihn niemand vor.
    offered = page.locator("#moving-roles option")
    expect(offered.and_(page.locator("[value='Leitung']"))).to_have_count(1)
    expect(offered.and_(page.locator("[value='Prüfer']"))).to_have_count(0)
    lamp.get_by_role("combobox", name="Spalte").select_option("ideen")
    expect(view.locator(".group.ideen")).to_contain_text("Laterne auf dem Leuchtturm")
    passage(view, "Nie zwei Leute").get_by_role("combobox").select_option("idee")
    expect(view.locator(".group.ideen")).to_contain_text("Nie zwei Leute in derselben Szene")
    expect(view).to_contain_text("Aufs Board kommen: 11 Karten, 2 Fragen an dich")

    # Kommt darüber eine Aufgabe dazu, sagt es die Ansicht, und jeder Wunsch bleibt, wo er war.
    row = b"| 5b |"
    grown = old.replace(row, b"| 98 | Boje streichen | Grafik | | |\n" + row, 1)
    sheet.write_bytes(grown)
    buoy = item(view, "Boje streichen")
    take(view).click()
    expect(buoy).to_be_visible()
    expect(view).to_contain_text("eben noch etwas geändert")
    ideas = view.locator(".group.ideen .item")
    expect(ideas.filter(has_text="Laterne auf dem Leuchtturm")).to_have_count(1)
    expect(ideas.filter(has_text="Boje streichen")).to_have_count(0)
    sheet.write_bytes(old)
    passage(view, "Schiffe hupen").get_by_role("combobox").select_option("idee")
    expect(buoy).to_be_hidden()
    expect(view).to_contain_text("das hier ist die neue Vorschau")
    expect(item(view, "Schiffe hupen")).to_be_visible()

    take(view).dblclick()
    expect(view.get_by_role("heading", name="Jetzt noch das Projekt")).to_be_visible()
    expect(view.locator(".letter").first).to_contain_text("Ersetz den ganzen Inhalt")
    given = view.locator(".aside .file").text_content()
    assert given
    page.keyboard.press("Escape")
    open_wall(page)
    expect(lane(page, "Ideen")).to_contain_text("(5a)")

    # Ab hier geht es am Board weiter, und die Datei bleibt, wie sie war.
    tasks = page.locator("#tasks")
    tasks.get_by_role("textbox", name="Titel der neuen Karte").fill("Möwen zählen")
    tasks.get_by_role("button", name="Anlegen").click()
    expect(lane(page, "Als Nächstes")).to_contain_text("Möwen zählen")
    assert sheet.read_bytes() == old

    # Bis die Leitung die Datei ersetzt, erinnert der Knopf an die Nachricht.
    expect(opener(page)).to_have_text("Nachricht an die Leitung …")
    opener(page).click()
    expect(view.locator(".letter").first).to_be_visible()

    # Legt sie die neue Datei ins Projekt, ist nichts mehr zu tun. Einen Weg zurück gibt es nicht.
    # Nach der Datei sieht das Büro nur jede Minute, beim Start sofort.
    sheet.write_text(given, encoding="utf-8", newline="\n")
    page.goto("about:blank")
    app.stop()
    page.goto(app.start())
    open_wall(page)
    expect(lane(page, "Als Nächstes")).to_contain_text("Möwen zählen")
    expect(opener(page)).to_be_hidden()
    expect(lane(page, "Als Nächstes")).to_contain_text("Möwen zählen")
    assert sheet.read_text(encoding="utf-8") == given
    # Die Absage von eben schreibt der Browser selbst in die Konsole.
    assert [each for each in errors if "409" not in each] == []


def test_notes_alone_move_to_the_knowledge_without_a_letter(
    page: Page, app: App, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Mein Hafen"
    notes = folder / "docs" / "team" / "BRETT.md"
    notes.parent.mkdir(parents=True)
    old = (GROWN.with_name("ordentlich") / "docs" / "team" / "BRETT.md").read_bytes()
    notes.write_bytes(old)
    attach(page, app, folder)
    expect(view.locator(".insights li").first).to_be_visible()
    take(view).click()
    expect(view).to_contain_text("steht nichts, was noch aufs Board gehört")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Schwarzes Brett").click()
    expect(page.locator("#board .cards li").first).to_be_visible()
    assert notes.read_bytes() == old
    assert errors == []


def test_a_note_that_is_too_long_is_named_where_the_button_is(
    page: Page, app: App, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Mein Hafen"
    notes = folder / "docs" / "team" / "BRETT.md"
    notes.parent.mkdir(parents=True)
    rows = (
        "| Datum | Von | Technik | Beleg | Für wen |",
        "| --- | --- | --- | --- | --- |",
        f"| 28.12.2026 | Grafik | Nebel {'zieht langsam auf ' * 50} | | |",
        "| 28.12.2026 | Grafik | Erst drehen | | |",
    )
    notes.write_text("\n".join(rows) + "\n", encoding="utf-8", newline="\n")
    attach(page, app, folder)
    expect(view.locator(".insights li")).to_have_count(2)
    take(view).click()
    expect(view.locator(".trouble")).to_contain_text("Zu lang fürs Wissen")
    # Die Vorschau zeigt danach nur noch, was übrig ist, und der Satz bleibt.
    expect(view.locator(".insights li")).to_have_count(1)
    expect(view.locator(".trouble")).to_contain_text("„Nebel zieht")
    assert errors == []


def test_what_did_not_come_along_stays_in_sight(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    hint = "Die Aufgaben hängen am Board, nur das Wissen kam nicht mit: Probe."

    def without_knowledge(route: Route) -> None:
        answer = route.fetch()
        route.fulfill(response=answer, json=answer.json() | {"hinweis": hint})

    page.route("**/umzug", without_knowledge)
    page.goto(app.with_task_file(70))
    take(view).click()
    expect(view.locator(".trouble")).to_have_text(hint)
    expect(view.get_by_role("button", name="Der Leitung ins Feld legen").first).to_be_enabled()
    expect(view.locator(".trouble")).to_have_text(hint)
    page.keyboard.press("Escape")
    open_wall(page)
    opener(page).click()
    expect(view).to_be_visible()
    expect(view.locator(".trouble")).to_have_count(0)
    assert errors == []


def test_while_the_tasks_are_on_their_way_nobody_asks_for_a_preview(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    """Merkt sich das Büro dabei etwas am Board, ändert sich nur dessen Zahl. Für eine Vorschau ist
    es dann oft schon zu spät, und der Server lehnt sie ab."""
    held: list[Route] = []
    asked: list[str] = []
    page.route("**/umzug", held.append)
    page.goto(app.with_task_file(70))
    expect(view.locator(".items li .item").first).to_be_visible()
    page.wait_for_timeout(2000)  # Bis dahin steht am Board, wie viele zugleich arbeiten sollen.
    page.on("request", lambda request: asked.append(request.url))
    take(view).click()
    token = page.locator('meta[name="kennzeichen"]').get_attribute("content") or ""
    answer = page.request.post(
        f"{app.url}/api/bueros/mondhafen/zustellen",
        data={"an": True, "zugleich": 7, "woche": 100},
        headers={"X-Officorama-Kennzeichen": token, "Origin": app.url},
    )
    assert answer.ok, answer.text()
    page.wait_for_timeout(2000)
    [request] = held
    request.continue_()
    expect(view.get_by_role("button", name="Der Leitung ins Feld legen").first).to_be_enabled()
    assert [url for url in asked if url.endswith("/vorschau")] == []
    assert errors == []


def test_the_letter_and_the_file_land_in_the_field_of_the_lead_and_are_not_sent(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.with_task_file(70))
    expect(view.locator(".unrest")).to_contain_text("„")
    unclear = view.get_by_role("button", name=re.compile("ansehen|zeigen", re.IGNORECASE)).first
    shown = view.locator(".items li .item")
    many = shown.count()
    unclear.click()
    expect(shown).not_to_have_count(many)
    unclear.click()
    expect(shown).to_have_count(many)
    take(view).click()
    view.get_by_role("button", name="Der Leitung ins Feld legen").first.click()
    card = page.locator("#card")
    expect(card.get_by_role("textbox").first).to_have_value(re.compile("beigelegte Datei"))
    expect(card).to_contain_text("AUFGABEN.md")
    assert errors == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_the_view_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    page.goto(app.with_task_file(70))
    expect(view.locator(".items li").first).to_be_visible()
    check()
    page.keyboard.press("Escape")
    open_wall(page)
    check()
    opener(page).click()
    expect(view.locator(".items li").first).to_be_visible()
    check()
    view.locator(".items .item").nth(3).click()
    check()
    go = take(view)
    expect(go).to_be_in_viewport(ratio=1)
    go.click()
    expect(view.get_by_role("heading", name="Jetzt noch das Projekt")).to_be_visible()
    check()
    choose(page, "EN")
    expect(view.locator(".letter").first).to_contain_text("Officorama")
    check()
