"""„Neue Rolle“ von überall, wo man sie sucht, und womit eine Rolle startet (Spec 10)."""

import re
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import accessible, ready, tab
from tests.acceptance.test_panels import PROTRUDING

WINDOWS = pytest.mark.parametrize(
    ("width", "height"), [(1136, 1048), (1300, 800)], ids=lambda size: str(size)
)
"""So groß ist das Fenster des Nutzers, und ein flaches daneben."""


@pytest.fixture
def crew(page: Page) -> Locator:
    return page.locator("#crew")


@pytest.fixture
def dialog(page: Page) -> Locator:
    return page.get_by_role("group", name="Jemanden starten")


def fill(form: Locator, name: str, task: str) -> None:
    """Der Cursor steht schon im Namen."""
    expect(form.get_by_role("textbox", name="Name")).to_be_focused()
    form.page.keyboard.type(name)
    form.page.keyboard.press("Tab")
    form.page.keyboard.type(task)


def awake(page: Page) -> None:
    """Tasten zählen erst, wenn das Büro da ist."""
    expect(
        page.get_by_role("list", name="Leere Tische").get_by_role("button").first
    ).to_be_visible()


def sent(page: Page, end: str) -> list[dict[str, Any]]:
    posts: list[dict[str, Any]] = []

    def note(request: Any) -> None:
        if request.method == "POST" and request.url.endswith(end):
            posts.append(request.post_data_json)

    page.on("request", note)
    return posts


@WINDOWS
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_it_is_in_sight_everywhere(
    page: Page, app: App, crew: Locator, dialog: Locator, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(82))

    def check(button: Locator, form: Locator) -> None:
        expect(button).to_be_in_viewport(ratio=1)
        button.click()
        form.get_by_role("textbox", name="Name").fill("Putzkraft")
        form.get_by_role("textbox", name="Was sie macht").fill("löscht alte Branches")
        form.get_by_role("combobox", name="Modell").select_option("")
        ready(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        accessible(page)
        expect(form.get_by_role("button", name="Anlegen")).to_be_in_viewport(ratio=1)
        page.keyboard.press("Escape")
        expect(form).to_be_hidden()

    page.get_by_role("list", name="Leere Tische").get_by_role("button").first.click()
    check(dialog.get_by_role("button", name="Neue Rolle …"), dialog.locator(".new-role"))
    expect(dialog.get_by_role("button", name="Neue Rolle …")).to_be_focused()
    page.keyboard.press("Escape")
    expect(dialog).to_be_hidden()
    page.get_by_role("button", name="Team", exact=True).click()
    check(crew.get_by_role("button", name="Neue Rolle"), crew.locator(".new-role"))
    page.keyboard.press("Escape")
    expect(crew).to_be_hidden()
    page.get_by_role("button", name="Team starten").click()
    squads = page.locator("#squads")
    check(squads.get_by_role("button", name="Neue Rolle …"), squads.locator(".new-role"))
    page.keyboard.press("e")
    settings = page.locator("#settings")
    settings.locator(".areas").get_by_role("button", name="Mondhafen").click()
    expect(settings.get_by_role("button", name="Neue Rolle")).to_be_in_viewport(ratio=1)


def test_from_the_view_it_joins_with_the_keyboard_and_starts_at_once(
    page: Page, app: App, crew: Locator, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    added, started = sent(page, "/rollen"), sent(page, "/sitzungen")
    page.get_by_role("button", name="Team", exact=True).click()
    crew.get_by_role("button", name="Neue Rolle").press("Enter")
    form = crew.locator(".new-role")
    ask = form.get_by_role("checkbox", name="Vor jedem Löschen den Nutzer fragen")
    fill(form, "Putzkraft", "zählt")
    expect(ask).to_be_hidden()
    page.keyboard.type(" und löscht alte Branches.")
    expect(ask).to_be_checked()
    form.get_by_role("combobox", name="Modell").select_option("sonnet")
    form.get_by_role("combobox", name="Aufwand").select_option("low")
    outfit = form.get_by_role("combobox", name="Auf dem Tisch")
    expect(outfit).to_have_value("reinigung")
    outfit.select_option("texte")
    form.get_by_role("textbox", name="Name").press("Enter")

    begin = crew.get_by_role("button", name="Putzkraft jetzt starten")
    expect(begin).to_be_focused()
    expect(crew.get_by_role("status")).to_have_text("„Putzkraft“ ist dabei.")
    task = "zählt und löscht alte Branches. Vor jedem Löschen den Nutzer fragen"
    choice = {"modell": "sonnet", "aufwand": "low"}
    assert added == [{"name": "Putzkraft", "aufgabe": task, "mit": choice, "ausstattung": "texte"}]
    expect(crew.get_by_role("combobox", name="Modell von Putzkraft")).to_have_value("sonnet")
    expect(crew.get_by_role("combobox", name="Aufwand von Putzkraft")).to_have_value("low")
    page.keyboard.press("Enter")
    expect(crew).to_be_hidden()
    expect(dialog.get_by_role("button", name="Putzkraft")).to_have_attribute("aria-pressed", "true")
    expect(dialog.get_by_role("button", name="Neu beginnen")).to_be_in_viewport(ratio=0.9)
    page.keyboard.press("Enter")
    expect(dialog).to_be_hidden()
    expect(page.get_by_role("button", name="Putzkraft (Mondhafen) frei")).to_be_visible()
    assert [(each["rolle"], each["mit"]) for each in started] == [("Putzkraft", choice)]
    assert errors == []


def test_a_role_starts_with_what_the_view_says(
    page: Page, app: App, crew: Locator, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    chosen, started = sent(page, "/modell"), sent(page, "/sitzungen")
    page.get_by_role("button", name="Team", exact=True).click()
    rows = crew.get_by_role("list", name="Rollen", exact=True).locator("> li")
    model = crew.get_by_role("combobox", name="Modell von Prüfer")
    effort = crew.get_by_role("combobox", name="Aufwand von Prüfer")
    expect(model.locator(":checked")).to_have_text("Wie für alle (Opus, xhigh)")
    expect(effort).to_be_hidden()
    # Wer gerade läuft, behält sein Modell bis zum nächsten Start.
    expect(rows.filter(has_text="Spiel")).to_contain_text("Gilt ab dem nächsten Start")
    expect(rows.filter(has_text="Prüfer").get_by_text("Gilt ab dem")).to_be_hidden()

    model.select_option("")
    exact = crew.get_by_role("textbox", name="Kennung des Modells von Prüfer")
    expect(exact).to_be_focused()
    for _ in range(2):  # Über den Aufwand hinaus.
        page.keyboard.press("Tab")
    expect(exact).to_be_hidden()  # Ohne Kennung gilt weiter, was galt.
    model.select_option("sonnet")
    effort.select_option("medium")
    expect(crew.get_by_role("combobox", name="Modell von Tester")).to_have_value("sonnet")
    # Was der Prüfer eben bekam, kann noch unterwegs sein, seine letzte Wahl sogar erst danach.
    with page.expect_response(lambda answer: "Tester" in (answer.request.post_data or "")):
        crew.get_by_role("combobox", name="Modell von Tester").select_option("alle")
    expect(crew.get_by_role("combobox", name="Aufwand von Tester")).to_be_hidden()
    for_tester = [each for each in chosen if each["rolle"] == "Tester"]
    assert for_tester == [{"rolle": "Tester", "modell": "opus", "aufwand": "xhigh"}]

    page.keyboard.press("Escape")
    page.get_by_role("list", name="Leere Tische").get_by_role("button").first.click()
    dialog.get_by_role("button", name="Prüfer").click()
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_be_hidden()
    choice = {"modell": "sonnet", "aufwand": "medium"}
    assert [(each["rolle"], each["mit"]) for each in started] == [("Prüfer", choice)]
    assert errors == []


def test_a_model_that_does_not_exist_is_refused_and_the_old_one_stays(
    page: Page, app: App, crew: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    page.get_by_role("button", name="Team", exact=True).click()
    model = crew.get_by_role("combobox", name="Modell von Tester")
    model.select_option("")
    exact = crew.get_by_role("textbox", name="Kennung des Modells von Tester")
    exact.fill("nichts")
    exact.press("Tab")
    expect(crew.get_by_role("status")).to_have_class(re.compile("trouble"))
    expect(crew.get_by_role("status")).not_to_be_empty()
    expect(model).to_have_value("sonnet")


def test_the_settings_lead_to_the_open_form(
    page: Page, app: App, crew: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    awake(page)
    page.keyboard.press("e")
    settings = page.locator("#settings")
    settings.locator(".areas").get_by_role("button", name="Vereinsseite").click()
    settings.get_by_role("button", name="Neue Rolle").press("Enter")
    expect(settings).to_be_hidden()
    expect(crew).to_contain_text("Vereinsseite")
    fill(crew.locator(".new-role"), "Regatten", "pflegt die Termine")
    page.keyboard.press("Enter")
    expect(crew.get_by_role("button", name="Regatten jetzt starten")).to_be_focused()
    assert errors == []


def test_at_a_free_desk_the_new_role_is_chosen_and_starts(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    started = sent(page, "/sitzungen")
    page.get_by_role("list", name="Leere Tische").get_by_role("button").first.click()
    more = dialog.get_by_role("button", name="Neue Rolle …")
    # Zu einer fertigen Vorlage gehört ihre eigene Rolle.
    dialog.get_by_role("button", name="Ideen sammeln").click()
    expect(more).to_be_hidden()
    dialog.get_by_role("button", name="Ideen sammeln").click()
    more.press("Enter")
    expect(dialog.get_by_role("button", name="Neu beginnen")).to_be_hidden()
    fill(dialog.locator(".new-role"), "Lotse", "weist Schiffe ein")
    page.keyboard.press("Enter")
    expect(dialog.get_by_role("button", name="Lotse")).to_have_attribute("aria-pressed", "true")
    expect(dialog.get_by_role("button", name="Neu beginnen")).to_be_focused()
    written = sent(page, "/nachrichten")
    page.keyboard.press("Enter")
    expect(dialog).to_be_hidden()
    assert [each["rolle"] for each in started] == ["Lotse"]
    # Sie weiß sofort, was sie macht, und die Leitung muss dafür nichts eintragen.
    page.get_by_role("button", name=re.compile(r"^Lotse \(Mondhafen\)")).click()
    card = page.locator("#card")
    expect(card.get_by_role("heading", name="Lotse", level=2)).to_be_visible()
    expect(card).to_contain_text("weist Schiffe ein")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Team", exact=True).click()
    crew = page.locator("#crew")
    expect(crew.get_by_role("list", name="Rollen", exact=True)).to_contain_text("Lotse")
    expect(crew.locator(".sheet")).not_to_contain_text("Lotse")
    assert written == []
    assert errors == []


def test_in_a_squad_the_new_role_is_ticked_and_comes_along(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    view = page.locator("#squads")
    page.get_by_role("button", name="Team starten").click()
    view.get_by_role("button", name="Neue Rolle …").press("Enter")
    form = view.locator(".new-role")
    expect(form).to_contain_text("Sie kommt auch in das Team „Alle“.")
    fill(form, "Lotse", "weist Schiffe ein")
    page.keyboard.press("Enter")
    expect(view.get_by_role("status")).to_have_text("„Lotse“ gehört jetzt zu „Alle“.")
    expect(view.get_by_role("checkbox", name="Lotse")).to_be_checked()
    for other in ("Tester", "Prüfer"):
        view.get_by_role("checkbox", name=other).uncheck()

    # Auch in einem Team, das gerade erst entsteht.
    view.get_by_role("button", name="Neues Team").click()
    view.get_by_role("textbox", name="Name").fill("Hafenschicht")
    view.get_by_role("button", name="Neue Rolle …").click()
    fill(form, "Fähre", "pendelt")
    page.keyboard.press("Enter")
    expect(view.get_by_role("checkbox", name="Fähre")).to_be_focused()
    expect(view.get_by_role("checkbox", name="Fähre")).to_be_checked()
    expect(view.get_by_role("textbox", name="Name")).to_have_value("Hafenschicht")
    view.get_by_role("button", name="Speichern").click()
    expect(view.get_by_role("heading", name="Hafenschicht")).to_be_visible()
    view.get_by_role("button", name="Eine Sitzung starten").click()
    expect(view.get_by_role("heading", name="„Hafenschicht“ ist da")).to_be_visible()
    assert errors == []


def test_a_role_that_exists_is_refused_and_the_form_stays(
    page: Page, app: App, crew: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    page.get_by_role("button", name="Team", exact=True).click()
    crew.get_by_role("button", name="Neue Rolle").click()
    form = crew.locator(".new-role")
    fill(form, "tester", "prüft")
    page.keyboard.press("Enter")
    expect(crew.get_by_role("status")).to_have_text("Die Rolle „Tester“ gibt es hier schon.")
    expect(form.get_by_role("textbox", name="Was sie macht")).to_have_value("prüft")
    expect(crew.get_by_role("button", name=re.compile("jetzt starten"))).to_be_hidden()
    # In einem anderen Büro ist es wieder zu.
    tab(page, "Vereinsseite").click()
    page.get_by_role("button", name="Team", exact=True).click()
    expect(form).to_be_hidden()


def test_before_a_running_session_changes_its_role_the_card_says_who_will_be_missing(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    awake(page)
    page.keyboard.press("3")
    card = page.locator("#card")
    expect(card.get_by_role("heading", name="Grafik", level=2)).to_be_visible()
    card.get_by_role("button", name="Rolle ändern").click()
    expect(card).to_contain_text("Wechselt sie die Rolle, hat „Grafik“ danach niemand mehr.")
    card.get_by_role("button", name="Neue Sitzung starten …").click()
    expect(dialog).to_be_visible()
    expect(dialog.get_by_role("button", name="Neue Rolle …")).to_be_visible()
    assert errors == []
