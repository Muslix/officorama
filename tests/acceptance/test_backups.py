"""„Sicherung“: zurück zu einem früheren Tag, Ordner, Kopie zum Lesen. Echte App und Vorführung."""

import json
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import APIResponse, Locator, Page, Route, expect

from officorama.board.adapters.snapshots import snapshot
from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready
from tests.acceptance.test_page import post
from tests.acceptance.test_panels import PROTRUDING

SAME = "Genau so sieht das Board jetzt aus."


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#backups")


@pytest.fixture
def project(page: Page, app: App, tmp_path: Path) -> Path:
    """Die echte App mit einem Büro, an dessen Board eine Karte hängt."""
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Häfen & Größen" / "Mein Hafen"
    folder.mkdir(parents=True)
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#office h2")).to_have_text("Mein Hafen")
    pin(page, "Kran")
    return folder


def pin(page: Page, title: str) -> None:
    """Hängt eine Karte ans Board, ohne es dafür zu öffnen."""
    [office] = page.evaluate("async () => (await (await fetch('/api/stand')).json()).bueros")
    status, _ = post(page, f"bueros/{office['id']}/karten", {"titel": title})
    assert status == 201


def titles(page: Page) -> list[str]:
    """Was am Board hängt."""
    return page.evaluate(
        """async () => {
            const [office] = (await (await fetch("/api/stand")).json()).bueros;
            const board = await (await fetch(`/api/bueros/${office.id}/board`)).json();
            return board.karten.map(({titel}) => titel).sort();
        }"""
    )


def opened(page: Page) -> None:
    page.get_by_role("button", name="Sicherung", exact=True).click()


def test_back_to_an_earlier_board_and_forth_again(
    page: Page, project: Path, view: Locator, errors: list[str]
) -> None:
    opened(page)
    expect(view).to_be_focused()
    days = view.get_by_role("list", name="Sicherungen, die neueste zuerst").get_by_role("button")
    expect(days).to_have_count(1)
    expect(view).to_contain_text("Zuletzt gesichert: heute")
    expect(view).to_contain_text(SAME)
    restore = view.get_by_role("button", name="Diesen Stand wiederherstellen")
    expect(restore).to_be_hidden()

    # Ändert sich das Board, während die Ansicht offen ist, steht es von selbst da.
    pin(page, "Kai")
    changes = view.get_by_role("list", name="Das ändert sich").get_by_role("listitem")
    expect(changes).to_have_text(["2 · KaiWird ausgeblendet, damals hing sie nicht am Board."])
    restore.click()
    expect(view.get_by_role("status").filter(has_text="Zurückgeholt.")).to_be_visible()
    assert titles(page) == ["Kran"]
    expect(days).to_have_count(2)

    before = days.filter(has_text="vor dem Wiederherstellen")
    before.click()
    expect(before).to_have_attribute("aria-current", "true")
    expect(changes).to_have_text(["2 · KaiHängt dann wieder am Board."])
    restore.click()
    expect(days).to_have_count(3)
    assert titles(page) == ["Kai", "Kran"]
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    assert errors == []


def test_a_damaged_board_comes_back(
    page: Page, app: App, project: Path, view: Locator, tmp_path: Path
) -> None:
    opened(page)
    expect(view).to_contain_text(SAME)
    page.keyboard.press("Escape")
    file = tmp_path / "Nutzer" / "Officorama" / "board.db"
    file.write_bytes(b"kaputt " * 1000)
    opened(page)
    expect(view).to_contain_text("board.db ist beschädigt oder fehlt.")
    expect(view.get_by_role("listitem").filter(has_text="Mein Hafen")).to_contain_text("1 Karte")
    view.get_by_role("button", name="Diesen Stand wiederherstellen").click()
    expect(view.get_by_role("status").filter(has_text="Zurückgeholt.")).to_be_visible()
    assert titles(page) == ["Kran"]


def test_comments_lost_with_the_board_come_back(
    page: Page, project: Path, view: Locator, tmp_path: Path
) -> None:
    opened(page)
    expect(view).to_contain_text(SAME)
    page.keyboard.press("Escape")
    own = tmp_path / "Nutzer" / "Officorama"
    [first] = (own / "sicherungen").iterdir()
    [office] = page.evaluate("async () => (await (await fetch('/api/stand')).json()).bueros")
    comments = f"bueros/{office['id']}/karten/1/kommentare"
    status, _ = post(page, comments, {"text": "Hält die Kiste"})
    assert status < 300
    # Eine spätere Sicherung, und danach ist nur noch der Stand der ersten da.
    later = first.with_name(first.name.replace("-taeglich", "-aufbau"))
    later.write_bytes(snapshot(own / "board.db", patience=5))
    (own / "board.db").write_bytes(b"kaputt " * 1000)
    opened(page)
    restore = view.get_by_role("button", name="Diesen Stand wiederherstellen")
    expect(view).to_contain_text("board.db ist beschädigt oder fehlt.")
    days = view.locator(".day")
    days.filter(has_not_text="vor einem Update").click()
    restore.click()
    expect(view.get_by_role("status").filter(has_text="Zurückgeholt.")).to_be_visible()
    days.filter(has_text="vor einem Update").click()
    expect(view).to_contain_text("Ein Eintrag aus Kommentaren und Verlauf fehlt hier")
    expect(view).not_to_contain_text(SAME)
    restore.click()
    expect(view).to_contain_text(SAME)
    card = page.evaluate(
        "async (id) => (await fetch(`/api/bueros/${id}/karten/1`)).json()", office["id"]
    )
    assert [each["text"] for each in card["kommentare"]] == ["Hält die Kiste"]


def test_it_says_why_there_is_nothing_to_see(page: Page, project: Path, view: Locator) -> None:
    lost = "**/api/bueros/*/sicherungen"
    page.route(lost, lambda route: route.fulfill(status=503, json={"detail": "Gerade nicht."}))
    opened(page)
    expect(view.locator(".standing")).to_have_text("Gerade nicht.")
    page.unroute(lost)
    page.keyboard.press("Escape")
    opened(page)
    expect(view.locator(".standing")).to_contain_text("Zuletzt gesichert: heute")


def test_the_folder_and_what_is_wrong_with_it(
    page: Page, project: Path, view: Locator, tmp_path: Path
) -> None:
    opened(page)
    expect(view).to_contain_text("Das ist dasselbe Laufwerk wie das Board.")
    # Den Dialog gibt es nur unter Windows.
    expect(view.get_by_role("button", name="Anderer Ordner …")).to_be_hidden()
    path = view.get_by_role("textbox", name="Pfad einfügen")
    path.fill(str(tmp_path / "gibt es nicht"))
    path.press("Enter")
    expect(view.get_by_role("status").filter(has_text="gibt es nicht")).to_be_visible()
    drive = tmp_path / "Laufwerk"
    drive.mkdir()
    page.wait_for_timeout(1100)  # Der Name einer Sicherung kennt nur ganze Sekunden.
    path.fill(str(drive))
    path.press("Enter")
    expect(view).to_contain_text("Dort liegt jetzt die erste Sicherung.")
    expect(view.locator(".target")).to_have_text(str(drive))
    [kept] = drive.iterdir()
    assert kept.name.startswith("board-")
    assert kept.name.endswith("-taeglich.db")
    expect(view.locator(".day")).to_contain_text(["", "beim Büro, nicht im gewählten Ordner"])
    view.get_by_role("button", name="Wieder beim Büro").click()
    expect(view.locator(".target")).to_contain_text("sicherungen")
    assert kept.is_file()


def test_the_copy_in_the_project_and_as_a_download(
    page: Page, project: Path, view: Locator
) -> None:
    opened(page)
    paper = project / "docs" / "team" / "BOARD.md"
    paper.parent.mkdir(parents=True)
    paper.write_text("# Unser Board\n", encoding="utf-8")
    switch = view.get_by_role("checkbox", name="Kopie ins Projekt legen")
    expect(switch).not_to_be_checked()
    switch.click()
    expect(view.get_by_role("status").filter(has_text="stammt nicht vom Büro")).to_be_visible()
    expect(switch).not_to_be_checked()
    assert paper.read_text(encoding="utf-8") == "# Unser Board\n"

    paper.unlink()
    switch.click()
    expect(view.get_by_role("status").filter(has_text="An. Die Datei")).to_be_visible()
    expect(switch).to_be_checked()
    assert "wird erzeugt, nicht bearbeiten" in paper.read_text(encoding="utf-8")

    ours = paper.read_text(encoding="utf-8")
    paper.write_text(f"{ours}Meins\n", encoding="utf-8")
    stuck = view.get_by_role("status").filter(has_text="Gerade nicht aktuell")
    pin(page, "Kai")
    expect(stuck).to_be_visible()
    paper.write_text(ours, encoding="utf-8")
    pin(page, "Mole")
    expect(stuck).to_be_hidden()

    with page.expect_download() as text:
        view.get_by_role("link", name="Als Markdown").click()
    assert text.value.suggested_filename == "Mein Hafen.md"
    assert text.value.path().read_text(encoding="utf-8").startswith("# Board von Mein Hafen\n")
    with page.expect_download() as everything:
        view.get_by_role("link", name="Alles als JSON").click()
    cards = json.loads(everything.value.path().read_bytes())["karten"]
    assert [card["titel"] for card in cards] == ["Kran", "Kai", "Mole"]


def test_the_switch_for_the_copy_keeps_the_choice_while_others_answer(
    page: Page, project: Path, view: Locator
) -> None:
    previews: list[Route] = []
    choices: list[Route] = []
    page.route("**/sicherungen/*", previews.append)
    page.route("**/kopie", choices.append)
    with page.expect_request("**/sicherungen/*"):
        opened(page)
    switch = view.get_by_role("checkbox", name="Kopie ins Projekt legen")
    with page.expect_request("**/kopie"):
        switch.click()
    # Die Vorschau kommt an, während noch gespeichert wird.
    page.unroute("**/sicherungen/*")
    for request in previews:
        request.continue_()
    expect(view).to_contain_text(SAME)
    expect(switch).to_be_checked()
    [saving] = choices
    saving.continue_()
    expect(view.get_by_role("status").filter(has_text="An. Die Datei")).to_be_visible()
    expect(switch).to_be_checked()

    # Was vor dem Speichern gelesen wurde, kommt erst danach an.
    page.unroute("**/kopie")
    late: list[tuple[Route, APIResponse]] = []

    def answer_late(route: Route) -> None:
        if late:
            route.continue_()
        else:
            late.append((route, route.fetch()))

    page.route("**/sicherungen", answer_late)
    with page.expect_request("**/sicherungen"):
        pin(page, "Kai")
    switch.click()
    expect(view.get_by_role("status").filter(has_text="Aus.")).to_be_visible()
    [(route, stale)] = late
    route.fulfill(response=stale)
    page.wait_for_timeout(200)
    expect(switch).not_to_be_checked()


def test_an_answer_from_before_does_not_turn_the_switch_back(
    page: Page, project: Path, view: Locator
) -> None:
    opened(page)
    switch = view.get_by_role("checkbox", name="Kopie ins Projekt legen")
    expect(switch).not_to_be_checked()
    held: list[tuple[Route, APIResponse]] = []
    page.route("**/sicherungen", lambda route: held.append((route, route.fetch())), times=1)
    pin(page, "Kai")  # Die Ansicht fragt neu, die Antwort lässt auf sich warten.
    while not held:
        page.wait_for_timeout(20)
    switch.click()
    expect(view.get_by_role("status").filter(has_text="An. Die Datei")).to_be_visible()
    with page.expect_response("**/sicherungen/*"):  # Danach lädt sie die Vorschau.
        for route, answer in held:
            route.fulfill(response=answer)
    expect(view.get_by_role("list", name="Das ändert sich")).to_contain_text("Kai")
    expect(switch).to_be_checked()


def test_the_warning_leads_to_it(page: Page, app: App, view: Locator) -> None:
    app.demo_at(62)
    text = "Die letzte gute Sicherung des Boards ist 4 Tage alt."

    def too_old(state: dict[str, Any]) -> None:
        alert = {"id": "sicherung:1", "art": "warnung", "buero": None, "person": None}
        more = {"text": text, "seit": state["zeit"], "vorschlag": None, "an": None}
        state["fuer_dich"] = [alert | more]

    pretend(page, app, too_old)
    page.keyboard.press("0")  # Auch von vor dem Gebäude.
    expect(page.locator("#building")).to_be_visible()
    page.keyboard.press("f")
    page.locator("#for-you-items").get_by_role("button", name=text).click()
    expect(view).to_be_visible()
    expect(view.locator(".day")).to_have_count(5)


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("language", ["de", "en"])
def test_it_is_tidy_and_accessible(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.start("--vorfuehrung", "--zeit", "62", "--sprache", language))
    page.locator("#open-backups").click()

    def check() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)

    expect(view.locator(".day")).to_have_count(5)
    check()
    for number in (1, 3):
        view.locator(".day").nth(number).click()
        expect(view.locator(".changes li")).not_to_have_count(0)
        check()
    page.keyboard.press("1")  # Eine Karte daneben nimmt der Ansicht Platz weg.
    expect(page.locator("#card")).to_be_visible()
    check()
