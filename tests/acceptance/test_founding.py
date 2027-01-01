"""„Team einrichten“: Rollen und Regeln wählen, einrichten. Echter Ordner und Vorführung."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import Actor, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.meetings import Conclusion
from officorama.board.domain.rules import Draft
from officorama.shared.language import Language, speaking
from officorama.shared.office import office_id
from tests.acceptance.conftest import App
from tests.acceptance.test_language import choose
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready, tab
from tests.acceptance.test_panels import PROTRUDING

GERMAN_RULE = re.compile("^Eine Karte geht erst zum Prüfen, wenn")
ENGLISH_RULE = re.compile("^A card goes to checking only once")

LONGEST = "Hafenkranführerausbildungsverordnungsamt"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#founding")


@pytest.fixture
def project(page: Page, app: App, tmp_path: Path) -> Path:
    """Die echte App mit einem Büro, dessen Ordner noch leer ist."""
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Häfen & Größen" / "Mein Hafen"
    folder.mkdir(parents=True)
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#office h2")).to_have_text("Mein Hafen")
    return folder


def offer(page: Page) -> Locator:
    return page.get_by_role("button", name="Team einrichten …")


def add_role(view: Locator, name: str, task: str = "macht Krach") -> None:
    view.get_by_role("textbox", name="Eigene Rolle").fill(name)
    view.get_by_role("textbox", name="Was sie macht").fill(task)
    view.get_by_role("button", name="Dazu").click()


def chosen(view: Locator) -> list[str]:
    """Die Rollen, die gerade angehakt sind."""
    return view.locator(".team-roles li:has(input:checked) strong").all_text_contents()


def boxes(view: Locator) -> Locator:
    """Je Rolle ein Haken. Die Regeln haben eigene."""
    return view.locator(".choosing").get_by_role("checkbox")


def rules(view: Locator) -> Locator:
    return view.get_by_role("list", name="Regeln zum Anfangen").get_by_role("listitem")


def establish(view: Locator) -> Locator:
    return view.get_by_role("button", name="Team einrichten", exact=True)


NOT_HERE = re.compile(r"Spiel|Industrie")
"""Was es in einem Projekt ohne Spiel nicht geben soll. „Beispiel“ ist erlaubt."""


def test_a_website_gets_its_team_with_a_role_of_its_own(
    page: Page, project: Path, view: Locator, errors: list[str]
) -> None:
    (project / "package.json").write_bytes(b"{}")
    verdicts = project / "docs" / "team" / "PRUEFUNG.md"
    verdicts.parent.mkdir(parents=True)
    verdicts.write_bytes(b"# Unsere Urteile\r\n\r\nvon Hand")
    before = {verdicts, project / "package.json"}
    offer(page).click()
    expect(view).to_be_focused()
    expect(view.get_by_role("combobox")).to_have_value("programm")
    expect(view).to_contain_text("eine Webseite oder ein Programm, weil hier „package.json“ liegt")
    expect(boxes(view)).to_have_count(5)
    boxes(view).and_(view.get_by_label("Gestaltung")).uncheck()
    add_role(view, "Ton und Musik", "macht Klänge | *leise* Musik")
    expect(boxes(view)).to_have_count(6)
    for field in ("Eigene Rolle", "Was sie macht"):
        expect(view.get_by_role("textbox", name=field, exact=True)).to_have_value("")
    own = view.get_by_role("textbox", name="Was Ton und Musik macht")
    expect(own).to_have_value("macht Klänge | *leise* Musik")
    view.get_by_role("textbox", name="Was Leitung macht").fill("hält alles zusammen")
    # Auch die Regeln stehen da, bevor etwas entsteht, und er ändert sie, wie er will.
    first, second = rules(view).nth(0), rules(view).nth(1)
    kept = first.get_by_role("textbox").input_value()
    dropped = second.get_by_role("textbox").input_value()
    changed = rules(view).nth(2).get_by_role("textbox")
    changed.fill("Vor jedem Push einmal die Seite öffnen.")
    second.get_by_role("checkbox").uncheck()
    assert not any(map(NOT_HERE.search, view.locator(".team-roles li").all_inner_texts()))
    assert {path for path in project.rglob("*") if path.is_file()} == before

    establish(view).dblclick()
    expect(view.get_by_role("heading", name="Das Team ist eingerichtet")).to_be_visible()
    expect(view.locator(".greeting")).to_have_text("Du bist „Leitung“.")
    expect(view).to_contain_text("„Ton und Musik“ erkennt das Büro nicht am ersten Satz.")
    assert not NOT_HERE.search(view.inner_text())
    # Im Projekt entsteht nichts, und was dort von früher liegt, bleibt, wie es ist.
    assert {path for path in project.rglob("*") if path.is_file()} == before
    assert verdicts.read_bytes() == b"# Unsere Urteile\r\n\r\nvon Hand"

    # Das Büro kennt sein Team sofort, und niemand beklagt sich.
    expect(page.locator("#meeting")).to_have_text("Meeting zum Feierabend")
    expect(offer(page)).to_be_hidden()
    view.get_by_role("button", name="Zum Büro").click()
    expect(view).to_be_hidden()
    expect(page.locator("#office")).to_be_visible()
    expect(page.get_by_role("button", name="Aufgaben", exact=True)).to_be_visible()
    expect(page.locator("#outages")).not_to_contain_text("Team")
    page.get_by_role("button", name="Team", exact=True).click()
    crew = page.locator("#crew")
    crew.get_by_role("button", name="Arbeitsregeln", exact=True).click()
    valid = crew.locator(".guidelines .valid")
    expect(valid).to_contain_text(kept)
    expect(valid).to_contain_text("Vor jedem Push einmal die Seite öffnen.")
    expect(valid).not_to_contain_text(dropped)
    page.keyboard.press("Escape")
    assert errors == []
    # Beim Starten steht dabei, was jede Rolle hier macht, so wie es der Nutzer schrieb. Frühere
    # Sitzungen findet das Büro nur unter Windows, das beklagt der Browser hier in der Konsole.
    page.get_by_role("button", name="Hier jemanden starten: Leitung", exact=True).click()
    roles = page.get_by_role("group", name="Jemanden starten").locator(".known")
    expect(roles).to_contain_text("hält alles zusammen")
    expect(roles).to_contain_text("macht Klänge | *leise* Musik")
    assert not NOT_HERE.search(roles.inner_text())


def test_another_kind_changes_the_proposal_but_not_what_was_changed(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    offer(page).click()
    tested = rules(view).get_by_role("textbox").nth(1)
    expect(tested).to_have_value(re.compile("prüft die Rolle Test"))
    website = ["Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer"]
    assert chosen(view) == website
    add_role(view, "Regatten", "")
    expect(view.get_by_role("status")).to_have_text("Schreib dazu, was die Rolle „Regatten“ macht.")
    add_role(view, "Regatten", "pflegt die Termine")
    does = view.get_by_role("textbox", name="Was Regatten macht")
    expect(does).to_have_value("pflegt die Termine")
    # Nur eine eigene Rolle sucht sich aus, was auf ihrem Tisch steht.
    outfit = view.get_by_role("combobox", name="Auf dem Tisch von Regatten")
    expect(view.get_by_role("combobox")).to_have_count(2)
    outfit.select_option("Bücher und Manuskript")
    view.get_by_role("checkbox", name="Prüfer").uncheck()
    view.get_by_role("textbox", name="Was Leitung macht").fill("hält alles zusammen")

    view.get_by_role("combobox", name="Was entsteht hier?").select_option("Texte oder Recherche")
    expect(view).to_contain_text("Diese Art hast du gewählt.")
    research = view.get_by_role("textbox", name="Was Recherche macht")
    expect(research).to_have_value(re.compile("^sucht und prüft, was in die Texte gehört"))
    lead = view.get_by_role("textbox", name="Was Leitung macht")
    expect(lead).to_have_value("hält alles zusammen")
    expect(tested).to_have_value(re.compile("prüft eine andere Rolle"))
    assert chosen(view) == ["Leitung", "Recherche", "Texte", "Regatten"]
    expect(view.get_by_role("checkbox", name="Prüfer")).not_to_be_checked()

    view.get_by_role("button", name="Zu zweit anfangen: Leitung und Texte").click()
    expect(establish(view)).to_be_enabled()
    assert chosen(view) == ["Leitung", "Texte"]
    view.get_by_role("button", name="Doch das ganze Team vorschlagen").click()
    expect(establish(view)).to_be_enabled()
    assert chosen(view) == ["Leitung", "Recherche", "Texte", "Prüfer", "Regatten"]

    # Nach dem Schließen steht alles noch da.
    page.keyboard.press("Escape")
    offer(page).click()
    expect(view.get_by_role("combobox", name="Was entsteht hier?")).to_have_value("texte")
    expect(outfit).to_have_value("texte")
    assert chosen(view) == ["Leitung", "Recherche", "Texte", "Prüfer", "Regatten"]
    assert [each for each in errors if "422" not in each] == []


@pytest.mark.parametrize(
    ("folder", "why", "roles"),
    [
        (
            "Leuchtturm",
            "Vorschlag für ein Spiel, weil hier „project.godot“ liegt.",
            ["Leitung", "Spiel", "Grafik", "Ton", "Test", "Prüfer"],
        ),
        (
            "Rezepte für jeden Tag",
            "weil hier fast nur Dokumente liegen.",
            ["Leitung", "Recherche", "Texte", "Prüfer"],
        ),
        (
            "Fähre über den Süden",
            "Der Ordner ist noch leer.",
            ["Leitung", "Programmierung", "Test", "Prüfer"],
        ),
    ],
)
def test_every_project_gets_the_team_that_fits(
    page: Page, app: App, view: Locator, folder: str, why: str, roles: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Büro eröffnen").click()
    page.locator("#opening-list").get_by_role("button", name=folder).click()
    offer(page).click()
    expect(view).to_contain_text(why)
    expect(view.locator(".team-roles strong")).to_have_text(roles)
    assert chosen(view) == roles


def test_every_chosen_role_can_be_started_afterwards(
    page: Page, app: App, view: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    offer(page).click()
    add_role(view, "Ton und Musik")
    establish(view).click()
    view.get_by_role("button", name="Zum Büro").click()

    desks = page.get_by_role("list", name="Leere Tische")
    dialog = page.get_by_role("group", name="Jemanden starten")
    begin = dialog.get_by_role("button", name="Neu beginnen")
    # Wo eine Rolle ihren Tisch hat, ist sie dort schon gewählt.
    seated = ["Leitung", "Programmierung", "Gestaltung", "Test"]
    for role in seated:
        desks.get_by_role("button", name=f"Hier jemanden starten: {role}", exact=True).click()
        roles = dialog.locator(".known").get_by_role("button")
        expect(roles.locator("strong")).to_have_text([*seated, "Prüfer", "Ton und Musik"])
        expect(dialog.get_by_role("button", name=role, exact=True)).to_have_attribute(
            "aria-pressed", "true"
        )
        begin.click()
        expect(dialog).to_be_hidden()
    for role in ("Ton und Musik", "Prüfer"):
        desks.get_by_role("button", name="Hier jemanden starten", exact=True).first.click()
        dialog.get_by_role("button", name=role, exact=True).click()
        begin.click()
        expect(dialog).to_be_hidden()
    for role in (*seated, "Ton und Musik", "Prüfer"):
        page.locator("#loads").get_by_role("button", name=f"{role} (Vereinsseite)").click()
        expect(page.locator("#card .role")).to_contain_text(role)
    assert errors == []


def test_a_role_that_cannot_be_is_refused_and_stays_in_the_field(
    page: Page, app: App, view: Locator
) -> None:
    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    # Auch die leere Aufgabenwand sagt, wie man zu einem Team kommt.
    page.keyboard.press("a")
    expect(page.locator("#tasks > .nothing")).to_contain_text(
        "„Team einrichten“ oben in der Leiste"
    )
    page.keyboard.press("Escape")
    offer(page).click()
    add_role(view, "Ton & Musik")
    expect(view.get_by_role("status")).to_contain_text("Buchstaben und Ziffern")
    expect(view.get_by_role("textbox", name="Eigene Rolle")).to_have_value("Ton & Musik")
    expect(boxes(view)).to_have_count(5)
    for box in boxes(view).all():
        box.uncheck()
    expect(view.get_by_role("status")).to_contain_text("mindestens eine")
    expect(establish(view)).to_be_disabled()
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    expect(offer(page)).to_be_focused()
    # Ein Büro mit Team braucht keines, und seine Ansicht hat nichts von diesem hier.
    tab(page, "Mondhafen").click()
    expect(offer(page)).to_be_hidden()


@SIZES
def test_the_open_view_changes_its_language_and_keeps_the_choice(
    page: Page, app: App, view: Locator, errors: list[str], width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})

    def tidy() -> None:
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""

    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    offer(page).click()
    add_role(view, "Ton", "macht Klänge für die Regatta")
    view.get_by_role("checkbox", name="Gestaltung").uncheck()
    expect(establish(view)).to_be_enabled()
    choose(page, "EN")
    expect(view.get_by_role("heading", name="Set up team")).to_be_visible()
    expect(page.locator("#found")).to_have_text("Set up team …")
    lead = view.get_by_role("textbox", name="What Leitung does")
    expect(lead).to_have_value("verteilt Aufgaben und leitet den Rückblick")
    expect(view).to_contain_text("Suggested for a website or program, because “package.json”")
    expect(view.get_by_role("checkbox", name="Gestaltung")).not_to_be_checked()
    expect(view.get_by_role("checkbox", name="Ton")).to_be_checked()
    # Was die Sitzungen lesen, folgt dem Büro und nicht der Oberfläche (ADR 0061).
    starting = view.get_by_role("list", name="Rules to start with")
    expect(starting.get_by_role("textbox").first).to_have_value(GERMAN_RULE)
    tidy()
    accessible(page)
    view.get_by_role("textbox", name="Your own role").fill("Ton & Musik")
    view.get_by_role("textbox", name="What it does", exact=True).fill("noise")
    view.get_by_role("button", name="Add").click()
    expect(view.get_by_role("status")).to_contain_text("letters and digits")
    view.get_by_role("button", name="Set up team", exact=True).click()
    expect(view.get_by_role("heading", name="The team is set up")).to_be_visible()
    expect(view.locator(".greeting")).to_have_text("Du bist „Leitung“.")
    tidy()
    accessible(page)
    choose(page, "DE")
    expect(view.get_by_role("heading", name="Das Team ist eingerichtet")).to_be_visible()
    expect(view).to_contain_text("„Ton“ erkennt das Büro nicht am ersten Satz.")
    view.get_by_role("button", name="Zum Büro").click()
    expect(view).to_be_hidden()
    # Nur die Absage von oben, denn die meldet der Browser auch in der Konsole.
    assert [each for each in errors if "422" not in each] == []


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
    tab(page, "Vereinsseite").click()
    offer(page).click()
    expect(rules(view).first).to_be_visible()
    check()
    for name in (LONGEST, *(f"Rolle {number}" for number in range(6))):
        add_role(view, name)
        expect(view.get_by_role("checkbox", name=name)).to_be_checked()
    add_role(view, "Eine zu viel")
    add_role(view, "Noch eine zu viel")
    expect(view.get_by_role("status")).to_contain_text("Mehr als 12")
    check()
    page.locator("#loads").get_by_role("button", name=re.compile("Startseite")).click()
    expect(page.locator("#card")).to_be_visible()
    check()
    page.keyboard.press("Escape")
    establish(view).click()
    expect(view.get_by_role("heading", name="Das Team ist eingerichtet")).to_be_visible()
    check()


@SIZES
def test_an_english_project_gets_an_english_team(
    page: Page, app: App, view: Locator, errors: list[str], width: int, height: int
) -> None:
    """Die Oberfläche bleibt deutsch, nur das Büro spricht mit den Sitzungen Englisch."""
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    tab(page, "Vereinsseite").click()
    offer(page).click()
    expect(view.get_by_role("checkbox", name="Leitung")).to_be_checked()
    page.locator("#open-settings").click()
    settings = page.locator("#settings")
    settings.get_by_role("button", name="Vereinsseite").click()
    settings.get_by_role("combobox", name="Sprache im Projekt").select_option("English")
    settings.locator(".shut").click()
    offer(page).click()
    lead = view.get_by_role("textbox", name="Was Lead macht")
    expect(lead).to_have_value("hands out tasks and leads the review")
    expect(view.get_by_role("checkbox", name="Leitung")).to_have_count(0)
    expect(rules(view).get_by_role("textbox").first).to_have_value(ENGLISH_RULE)
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    establish(view).click()
    expect(view.get_by_role("heading", name="Das Team ist eingerichtet")).to_be_visible()
    expect(view).to_contain_text("You are “Lead”.")
    accessible(page)
    assert errors == []


def offered(page: Page) -> Locator:
    """Wer an einem leeren Tisch zur Wahl steht, mit dem Satz dazu."""
    page.get_by_role("list", name="Leere Tische").get_by_role("button").first.click()
    dialog = page.get_by_role("group", name="Jemanden starten")
    expect(dialog).to_be_visible()
    return dialog.locator(".known").get_by_role("button")


def test_a_website_offers_the_same_roles_without_a_team(
    page: Page, app: App, tmp_path: Path
) -> None:
    """Ohne `errors`: Nach früheren Gesprächen fragt die Seite hier umsonst, sie gibt es nur unter
    Windows."""
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Ruderverein"
    (folder / "demo").mkdir(parents=True)
    (folder / "package.json").write_bytes(b"{}")
    (folder / "demo" / "project.godot").touch()  # Was weiter oben liegt, geht vor.
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#office h2")).to_have_text("Ruderverein")
    roles = offered(page)
    website = ["Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer"]
    expect(roles.locator("strong")).to_have_text(website)
    expect(roles.nth(2)).to_have_accessible_description("entwirft Aussehen und Bedienung")
    page.keyboard.press("Escape")
    assert not NOT_HERE.search(page.locator("body").inner_text())
    offer(page).click()
    # Die Ansicht holt ihren Vorschlag erst, wenn sie aufgeht.
    expect(page.locator("#founding .team-roles li:has(input:checked) strong")).to_have_text(website)
    assert sorted(path.name for path in folder.iterdir()) == ["demo", "package.json"]


@pytest.mark.parametrize(
    ("name", "roles", "wanted"),
    [
        (
            "Café am Kai",
            ["Leitung", "Programmierung", "Gestaltung", "Test", "Prüfer"],
            "Gestaltung",
        ),
        ("Rezepte für jeden Tag", ["Leitung", "Recherche", "Texte", "Prüfer"], "Recherche"),
    ],
)
def test_somebody_starts_with_a_role_that_fits_the_project(
    page: Page, app: App, errors: list[str], name: str, roles: list[str], wanted: str
) -> None:
    """Ohne „Team einrichten“."""
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Büro eröffnen").click()
    page.get_by_role("button", name=re.compile(name)).click()
    expect(page.locator("#office h2")).to_have_text(name)
    choice = offered(page)
    expect(choice.locator("strong")).to_have_text(roles)
    for role in choice.all():
        expect(role).not_to_contain_text("steht noch nirgends")
    choice.nth(roles.index(wanted)).click()
    page.get_by_role("button", name="Neu beginnen").click()
    expect(page.locator("#steered")).to_have_text(f"{wanted} startet.")
    expect(page.locator("#office")).to_contain_text(f"{wanted} ({name})")
    assert errors == []


def test_a_team_works_from_the_first_card_to_the_meeting_without_a_file(
    page: Page, app: App, project: Path, view: Locator, errors: list[str]
) -> None:
    """Fenster für Sitzungen gehen nur unter Windows auf. Hier tut der Test, was sie mit ihren
    Werkzeugen täten, am selben Board; den Knopf zum Starten prüft die Vorführung (oben)."""
    offer(page).click()
    establish(view).click()
    expect(view.get_by_role("heading", name="Das Team ist eingerichtet")).to_be_visible()
    view.get_by_role("button", name="Zum Büro").click()

    assert app.home

    def now() -> datetime:
        return datetime.now(UTC)

    board, office = Board(BoardFile(app.home / "Officorama"), now), office_id(str(project))
    say = speaking(Language.GERMAN)

    def session(role: str) -> ToolDesk:
        return ToolDesk(board, office, Actor(f"p-{role}", role, role), say, now)

    lead, builder, tester = map(session, ("Leitung", "Programmierung", "Test"))
    # Jede weiß beim Start, wonach hier gearbeitet wird, und muss dafür keine Datei lesen.
    for desk in (lead, builder, tester):
        entry = desk.begin()
        assert "Eine Karte geht erst zum Prüfen" in entry
        assert "ABLAUF" not in entry
    lead.create(Draft(Texts("Erster Steg"), Column.NEXT, meant_for=Meant("Programmierung")))
    builder.take(1)
    builder.submit(1, "Der Steg trägt.", proof="Zehnmal darübergelaufen.")
    tester.check(1, good=True)

    board.meetings.open(office)
    listed = page.locator("#meeting-list")
    page.locator("#meeting").click()
    expect(listed).to_contain_text("Meeting 1 läuft")
    examiner = Actor("p-pruefer", "Prüfer", "Prüfer")
    board.meetings.conclude(office, Conclusion("Der erste Steg kam ohne Rückfrage."), (), examiner)
    expect(listed).not_to_contain_text("läuft")
    listed.get_by_role("button", name="Als Text lesen").click()
    expect(page.locator("#minutes")).to_contain_text("Der erste Steg kam ohne Rückfrage.")
    assert list(project.iterdir()) == []

    # Auch nach einem Neustart ist es ein Team.
    app.stop()
    app.start()
    page.reload()
    expect(page.get_by_role("button", name="Team", exact=True)).to_be_visible()
    expect(offer(page)).to_be_hidden()
    assert list(project.iterdir()) == []
    assert [each for each in errors if "ERR_" not in each] == []
