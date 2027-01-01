"""Die Ansicht „Team“: Rollen dazunehmen, ändern, ausblenden. Echter Ordner und Vorführung."""

import re
from collections.abc import Mapping
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_founding import LONGEST
from tests.acceptance.test_language import choose
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready, tab
from tests.acceptance.test_panels import PROTRUDING
from tests.acceptance.test_rooms import SOMEBODY, desks, office

PROCEDURE = """# Ablauf

| Rolle | Aufgabe | Ordner |
| --- | --- | --- |
| Leitung | verteilt die Aufgaben | docs/leitung/ |
| Netze | flickt Netze | docs/netze/ |
"""


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#crew")


def opener(page: Page) -> Locator:
    return page.get_by_role("button", name="Team", exact=True)


def names(view: Locator) -> Locator:
    return view.get_by_role("list", name="Rollen", exact=True).locator("strong")


def new_role(view: Locator) -> Locator:
    """Das Formular; ist es noch zu, öffnet es der Knopf oben."""
    form = view.locator(".new-role")
    if not form.is_visible():
        view.get_by_role("button", name="Neue Rolle").click()
    expect(form).to_be_visible()
    return form


def add_role(view: Locator, name: str, task: str) -> None:
    form = new_role(view)
    form.get_by_role("textbox", name="Name").fill(name)
    form.get_by_role("textbox", name="Was sie macht").fill(task)
    form.get_by_role("button", name="Anlegen").click()


def outfit_of(view: Locator, role: str) -> Locator:
    return view.get_by_role("combobox", name=f"Auf dem Tisch von {role}", exact=True)


def offered(page: Page) -> Locator:
    """Die Rollen, die „Jemanden starten“ an einem leeren Tisch anbietet."""
    page.get_by_role("list", name="Leere Tische").get_by_role("button").first.click()
    return page.get_by_role("group", name="Jemanden starten").locator(".known strong")


def test_a_role_joins_another_hides_and_both_survive_a_restart(
    page: Page, app: App, view: Locator, tmp_path: Path
) -> None:
    app.watchful = True
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Häfen & Größen" / "Mein Hafen"
    procedure = folder / "docs" / "team" / "ABLAUF.md"
    procedure.parent.mkdir(parents=True)
    procedure.write_bytes(PROCEDURE.encode())
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    opener(page).click()
    expect(view).to_be_focused()
    expect(names(view)).to_have_text(["Leitung", "Netze"])
    # Einmal übernommen. Die Tabelle nimmt die Leitung heraus, das Büro ändert die Datei nie.
    expect(view).to_contain_text("übernommen: „Leitung“ und „Netze“")
    sheet = view.locator(".sheet")
    expect(sheet).to_contain_text("Die Rollen stehen in Officorama.")
    # Hier läuft keine Leitung, der man schreiben könnte.
    expect(view.get_by_role("button", name="Text kopieren")).to_be_visible()

    add_role(view, "netze", "noch einmal")
    expect(view.get_by_role("status")).to_contain_text("Netze")
    expect(names(view)).to_have_count(2)
    add_role(view, "Leuchtfeuer", "hält das Licht am Brennen")
    expect(view.get_by_role("status")).to_have_text("„Leuchtfeuer“ ist dabei.")
    expect(names(view)).to_have_text(["Leitung", "Netze", "Leuchtfeuer"])
    expect(sheet).not_to_contain_text("Leuchtfeuer")  # Niemand muss sie eintragen.
    assert not (folder / "docs" / "leuchtfeuer").exists()
    assert procedure.read_bytes() == PROCEDURE.encode()

    view.get_by_role("button", name="Netze ausblenden").click()
    expect(names(view)).to_have_text(["Leitung", "Leuchtfeuer"])
    away = view.get_by_role("list", name="Ausgeblendet")
    expect(away.locator("strong")).to_have_text(["Netze"])

    app.stop()
    app.start()
    page.reload()
    expect(offered(page)).to_have_text(["Leitung", "Leuchtfeuer"])
    page.keyboard.press("Escape")
    opener(page).click()
    expect(names(view)).to_have_text(["Leitung", "Leuchtfeuer"])
    view.get_by_role("button", name="Netze zurückholen").click()
    expect(names(view)).to_have_text(["Leitung", "Netze", "Leuchtfeuer"])
    expect(away).to_be_hidden()

    # Steht später doch eine andere Tabelle da, gilt sie erst, wenn er sie übernimmt.
    line = "| Lotse | weist Schiffe ein | docs/lotse/ |\n"
    procedure.write_bytes((PROCEDURE + line).encode())
    take = view.get_by_role("button", name="Übernehmen", exact=True)
    expect(take).to_be_visible(timeout=10_000)
    expect(sheet).to_have_text("„Lotse“: weist Schiffe ein")
    expect(names(view)).to_have_text(["Leitung", "Netze", "Leuchtfeuer"])
    take.click()
    expect(names(view)).to_have_text(["Leitung", "Netze", "Leuchtfeuer", "Lotse"])
    expect(take).to_be_hidden()

    # Hat die Leitung die Tabelle ersetzt, ist nichts mehr zu tun.
    procedure.write_bytes(b"# Ablauf\n\nDie Rollen stehen in Officorama.\n")
    expect(sheet).to_be_hidden(timeout=10_000)
    expect(view).to_contain_text("Jede Änderung gilt sofort")
    expect(names(view)).to_have_text(["Leitung", "Netze", "Leuchtfeuer", "Lotse"])


def test_what_he_puts_on_a_desk_stands_in_the_room_and_goes_along_with_a_new_name(
    page: Page, app: App, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Mein Hafen"
    procedure = folder / "docs" / "team" / "ABLAUF.md"
    procedure.parent.mkdir(parents=True)
    procedure.write_bytes(PROCEDURE.encode())
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()

    def room(desks_now: Mapping[str, tuple[str | None, str | None]], *seated: str) -> None:
        """Schließt die Ansicht, denn sie liegt über dem Raum, und öffnet sie danach wieder."""
        page.keyboard.press("Escape")
        expect(view).to_be_hidden()
        for role in seated:
            desk = page.get_by_role("button", name=f"{SOMEBODY}: {role}", exact=True)
            expect(desk).to_be_visible(timeout=10_000)
        assert desks(office(page, "Mein Hafen")) == desks_now
        opener(page).click()

    lead = ("leitung", "leitung")
    opener(page).click()
    # Die Leitung bringt mit, was auf ihrem Tisch steht.
    expect(outfit_of(view, "Netze")).to_have_value("")
    expect(outfit_of(view, "Leitung")).to_be_hidden()
    outfit_of(view, "Netze").select_option("Ordner und Lupe")
    outfit_of(view, "Netze").select_option("Bücher und Manuskript")

    # Beim Dazunehmen steht bei einer bekannten Rolle da, was sie mitbringt.
    form = new_role(view)
    choice = form.get_by_role("combobox", name="Auf dem Tisch", exact=True)
    choice.select_option("Zweiter Bildschirm mit Code")
    typed = form.get_by_role("textbox", name="Name")
    typed.fill("ton")
    expect(choice).to_be_disabled()
    expect(choice).to_have_value("ton")
    add_role(view, "Leuchtfeuer", "hält das Licht am Brennen")
    expect(view.get_by_role("status")).to_have_text("„Leuchtfeuer“ ist dabei.")
    expect(outfit_of(view, "Leuchtfeuer")).to_have_value("programmierung")
    expect(form).to_be_hidden()
    now = {"Leitung": lead, "Netze": ("spiel", "texte")}
    lights = {"Leuchtfeuer": ("grafik", "programmierung")}
    room({**now, **lights}, "Netze", "Leuchtfeuer")

    # Umbenannt ist sie sofort, was auch immer in der Datei steht. Der Tisch bleibt derselbe.
    view.get_by_role("button", name="Netze ändern").click()
    view.locator("li form:visible").get_by_role("textbox", name="Name").fill("Segel")
    page.keyboard.press("Enter")
    expect(names(view)).to_have_text(["Leitung", "Segel", "Leuchtfeuer"])
    expect(outfit_of(view, "Segel")).to_have_value("texte")
    renamed = {"Leitung": lead, "Segel": ("spiel", "texte"), **lights}
    room(renamed, "Segel")

    app.stop()
    app.start()
    page.reload()
    opener(page).click()
    room(renamed, "Segel", "Leuchtfeuer")
    expect(outfit_of(view, "Segel")).to_have_value("texte")
    view.get_by_role("button", name="Segel ausblenden").click()
    expect(names(view)).to_have_text(["Leitung", "Leuchtfeuer"])
    room({"Leitung": lead, **lights}, "Leuchtfeuer")
    view.get_by_role("button", name="Segel zurückholen").click()
    expect(names(view)).to_have_text(["Leitung", "Segel", "Leuchtfeuer"])
    room(renamed, "Segel")
    assert [each for each in errors if "ERR_" not in each] == []


def test_the_message_lands_in_the_field_of_the_lead_and_is_not_sent(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    opener(page).click()
    # Eine Rolle, die jemand hat, lässt sich nicht ausblenden.
    taken = view.get_by_role("button", name="Spiel ausblenden")
    expect(taken).to_have_attribute("aria-disabled", "true")
    expect(taken).to_have_attribute("title", re.compile("Hat gerade jemand"))
    view.get_by_role("button", name="Grafik ändern").click()
    row = view.get_by_role("list", name="Rollen", exact=True).locator("li:has(form:visible)")
    expect(row.get_by_role("textbox", name="Name")).to_have_value("Grafik")
    row.get_by_role("textbox", name="Name").fill("Malerei")
    row.get_by_role("textbox", name="Was sie macht").fill("malt Wasser und Rauch")
    row.get_by_role("button", name="Übernehmen").click()
    expect(view.get_by_role("status")).to_have_text("„Malerei“ ist geändert.")
    expect(names(view)).to_contain_text(["Malerei"])
    expect(view).to_contain_text("malt Wasser und Rauch")
    expect(view.get_by_role("button", name="Malerei ändern")).to_be_focused()
    expect(view.locator(".sheet")).not_to_contain_text("Malerei")

    view.get_by_role("button", name="Der Leitung ins Feld legen").click()
    card = page.locator("#card")
    expect(card.get_by_role("heading", name="Leitung")).to_be_visible()
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    expect(field).to_have_value(re.compile("Die Rollen stehen in Officorama"))
    assert errors == []


def test_without_team_files_everything_counts_at_once(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    opener(page).click()
    expect(view).to_contain_text("Jede Änderung gilt sofort")
    expect(view.locator(".sheet")).to_be_hidden()
    view.get_by_role("button", name="Test zurückholen").press("Enter")
    expect(names(view)).to_contain_text(["Test"])
    expect(view.locator(".choosing")).to_be_focused()  # Der Knopf ist mit seiner Zeile weg.
    view.get_by_role("button", name="Gestaltung ändern").click()
    view.locator("li form:visible").get_by_role("textbox", name="Name").fill("Tempo")
    page.keyboard.press("Enter")
    view.get_by_role("button", name="Programmierung ausblenden").click()
    add_role(view, "Regatten", "pflegt die Termine")
    now = ["Leitung", "Tempo", "Test", "Prüfer", "Putzkraft", "Regatten"]
    expect(names(view)).to_have_text(now)
    # Umbenannt behält sie ihren Tisch, wie er ist, und sucht sich ab jetzt selbst etwas aus.
    expect(outfit_of(view, "Tempo")).to_have_value("gestaltung")
    outfit_of(view, "Tempo").select_option("Neutraler Tisch")
    outfit_of(view, "Regatten").select_option("Bücher und Manuskript")
    expect(outfit_of(view, "Prüfer")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    expect(opener(page)).to_be_focused()
    # Neu geöffnet zeigt die Ansicht, was im Büro gilt, nicht mehr, was eben gewählt wurde.
    opener(page).click()
    expect(outfit_of(view, "Tempo")).to_have_value("")
    expect(outfit_of(view, "Regatten")).to_have_value("texte")
    page.keyboard.press("Escape")
    expect(offered(page)).to_have_text(now)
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

    page.goto(app.demo_at(62))
    check()
    opener(page).click()
    check()
    for name in (LONGEST, *(f"Rolle {number}" for number in range(4))):
        add_role(view, name, "macht Krach und räumt danach wieder auf " * 4)
        expect(names(view).get_by_text(name, exact=True)).to_be_visible()
        # Der neue Stand kann vor der Antwort da sein. Erst mit ihr geht das Formular zu.
        expect(view.locator(".new-role")).to_be_hidden()
    add_role(view, "Eine zu viel", "macht Krach")
    expect(view.get_by_role("status")).to_contain_text("12")
    check()
    page.keyboard.press("Escape")
    expect(view.locator(".new-role")).to_be_hidden()
    expect(view.get_by_role("button", name="Neue Rolle")).to_be_focused()
    view.get_by_role("button", name=f"{LONGEST} ändern").click()
    check()
    # Auch bei einer langen Nachricht bleibt ihr Knopf im Bild.
    send = view.get_by_role("button", name="Der Leitung ins Feld legen")
    expect(send).to_be_in_viewport(ratio=1)
    send.click()
    opener(page).click()
    expect(page.locator("#card")).to_be_visible()
    expect(send).to_be_in_viewport(ratio=1)
    check()
    page.keyboard.press("Escape")
    tab(page, "Vereinsseite").click()
    opener(page).click()
    expect(view.get_by_role("list", name="Ausgeblendet")).to_be_visible()
    choose(page, "EN")
    expect(view.get_by_role("list", name="Hidden")).to_be_visible()
    check()
