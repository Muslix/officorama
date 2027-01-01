"""Der Nutzer gibt beim Starten einen ersten Auftrag mit, aus einer Vorlage oder selbst geschrieben.

Bei Sekunde 82 sind im Mondhafen die drei freien Tische leer. Dort gibt es eine eigene Vorlage.
"""

import re
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_language import choose as speak
from tests.acceptance.test_models import desk, expect_choice, sent, sign
from tests.acceptance.test_offices import SIZES, accessible, ready, tab
from tests.acceptance.test_panels import LONG_TEXT, LONG_WORD, PROTRUDING

NEW = "mondhafen-neu-1"
OWN = "Hafen bei Nacht prüfen"


@pytest.fixture
def dialog(page: Page) -> Locator:
    return page.locator("#start-list")


def template(dialog: Locator, name: str) -> Locator:
    return dialog.locator(".templates").get_by_role("button", name=name, exact=True)


def names(dialog: Locator) -> Locator:
    return dialog.locator(".templates").get_by_role("button")


def task(dialog: Locator) -> Locator:
    return dialog.get_by_role("textbox", name="Erster Auftrag")


def topic(dialog: Locator) -> Locator:
    return dialog.get_by_role("textbox", name="Worum geht es?")


def save(dialog: Locator, name: str) -> None:
    dialog.get_by_role("button", name="Als Vorlage speichern").click()
    dialog.get_by_role("textbox", name="Name der Vorlage").fill(name)
    dialog.get_by_role("button", name="Speichern", exact=True).click()


def test_ideas_are_collected_with_a_changed_task(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    posts = sent(page)
    desk(page).click()
    expect(task(dialog)).to_have_value("")
    expect(topic(dialog)).to_be_hidden()
    template(dialog, "Ideen sammeln").click()
    expect(template(dialog, "Ideen sammeln")).to_have_attribute("aria-pressed", "true")
    expect_choice(dialog, "sonnet", "medium")
    expect(task(dialog)).to_have_value(re.compile("fünf bis zehn Ideen"))
    expect(dialog).to_contain_text("Verhindern kann das Büro es nicht.")
    topic(dialog).fill("nur Grafik")
    whole = task(dialog).input_value() + '\n\nUnd "bitte" kurz & knapp 🚀'
    assert "nur Grafik" in whole
    task(dialog).fill(whole)
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_be_hidden()
    expect(sign(page, NEW)).to_contain_text("Ideen (Mondhafen)")
    choice = {"modell": "sonnet", "aufwand": "medium"}
    start = {"rolle": "Ideen", "fortsetzen": None, "trotzdem": False, "mit": choice}
    # Die Wahl der Rolle bleibt, wie sie war: Es ging nur diese eine Anfrage hinaus.
    assert posts == [("sitzungen", start | {"auftrag": whole})]
    sign(page, NEW).click()
    expect(page.locator("#card")).to_contain_text('Und "bitte" kurz & knapp 🚀')
    assert errors == []


def test_every_ready_template_starts_somebody_at_a_free_desk(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    for number, (name, role) in enumerate(
        (
            ("Ideen sammeln", "Ideen"),
            ("Projekt durchsehen", "Durchsicht"),
            ("Erklär mir den Stand", "Auskunft"),
        ),
        start=1,
    ):
        desk(page).click()
        template(dialog, name).click()
        expect(dialog.locator(".known strong")).to_have_text([role])
        expect(task(dialog)).to_have_value(re.compile("Ändere keine Dateien"))
        dialog.get_by_role("button", name="Neu beginnen").click()
        expect(dialog).to_be_hidden()
        expect(sign(page, f"mondhafen-neu-{number}")).to_contain_text(f"{role} (Mondhafen)")
    assert errors == []


def test_looking_at_templates_loses_nothing(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    desk(page).click()
    task(dialog).fill("Mein Text")
    template(dialog, OWN).click()
    expect(dialog.get_by_role("button", name="Tester")).to_have_attribute("aria-pressed", "true")
    expect_choice(dialog, "haiku", "high")
    expect(dialog.get_by_role("checkbox", name="Nur für diese Session")).to_be_checked()
    template(dialog, OWN).click()
    # Noch einmal geklickt ist sie abgewählt, und alles ist wieder wie beim Öffnen.
    expect(task(dialog)).to_have_value("Mein Text")
    expect(dialog.get_by_role("button", name="Prüfer")).to_have_attribute("aria-pressed", "true")
    expect_choice(dialog, "opus", "xhigh")
    assert errors == []


def test_what_the_user_wrote_stays_until_somebody_starts_with_it(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    ideas = template(dialog, "Ideen sammeln")
    desk(page).click()
    # Nur angesehen: Beim nächsten Mal ist das Fenster wie neu.
    ideas.click()
    page.mouse.click(20, 300)
    expect(dialog).to_be_hidden()
    desk(page).click()
    expect(ideas).to_have_attribute("aria-pressed", "false")
    expect(task(dialog)).to_have_value("")
    task(dialog).fill("Mein Text")
    ideas.click()
    task(dialog).fill("Such drei Ideen.")
    topic(dialog).fill("nur Grafik")
    whole = task(dialog).input_value()
    page.mouse.click(20, 300)
    expect(dialog).to_be_hidden()
    # Jedes Büro hat seinen eigenen Entwurf.
    tab(page, "Vereinsseite").click()
    desk(page).click()
    expect(task(dialog)).to_have_value("")
    page.keyboard.press("Escape")
    tab(page, "Mondhafen").click()
    desk(page).click()
    expect(ideas).to_have_attribute("aria-pressed", "true")
    expect(task(dialog)).to_have_value(whole)
    expect(topic(dialog)).to_have_value("nur Grafik")
    expect(dialog.locator(".known strong")).to_have_text(["Ideen"])
    expect_choice(dialog, "sonnet", "medium")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(sign(page, NEW)).to_contain_text("Ideen (Mondhafen)")
    # Damit ist jemand gestartet. Der andere Text wartet noch.
    desk(page).click()
    expect(ideas).to_have_attribute("aria-pressed", "false")
    expect(task(dialog)).to_have_value("Mein Text")
    expect(topic(dialog)).to_have_value("")
    assert errors == []


def test_after_the_question_the_text_in_the_window_counts(
    page: Page, app: App, dialog: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    posts = sent(page)
    question = dialog.get_by_role("group", name="Trotzdem starten?")
    desk(page).click()
    dialog.get_by_role("button", name="Coder").click()
    task(dialog).fill("Bau den Kran")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(question).to_be_visible()
    task(dialog).fill("Bau nur den Kranhaken")
    topic(dialog).fill("ohne Seil")
    whole = task(dialog).input_value()
    question.get_by_role("button", name="Trotzdem starten").click()
    expect(dialog).to_be_hidden()
    assert whole.startswith("Bau nur den Kranhaken")
    assert "ohne Seil" in whole
    assert [(body["trotzdem"], body["auftrag"]) for _, body in posts] == [
        (False, "Bau den Kran"),
        (True, whole),
    ]
    # Angekommen ist genau der eine.
    sign(page, NEW).click()
    expect(page.locator("#card")).to_contain_text("Bau nur den Kranhaken")
    expect(page.locator("#card")).not_to_contain_text("Bau den Kran")


def test_a_template_is_deleted_only_after_a_question(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    desk(page).click()
    template(dialog, OWN).click()
    drop = dialog.get_by_role("button", name="Vorlage löschen")
    drop.click()
    expect(template(dialog, OWN)).to_be_visible()
    dialog.get_by_role("button", name="Wirklich löschen").click()
    expect(names(dialog)).to_have_count(3)
    expect(dialog).to_contain_text(f"Die Vorlage „{OWN}“ ist gelöscht.")
    # Der Text bleibt stehen, falls es ein Versehen war.
    expect(task(dialog)).not_to_have_value("")
    assert errors == []


def test_an_own_template_is_there_after_a_restart(
    page: Page, app: App, dialog: Locator, tmp_path: Path
) -> None:
    """In der echten App: Nur sie schreibt auf die Platte. Ohne `errors`: Frühere Sitzungen gibt es
    hier nicht, und der Browser beklagt das."""
    app.at_home(tmp_path / "Nutzer")
    project = tmp_path / "Mein Hafen"
    project.mkdir()
    page.goto(app.start())
    page.get_by_role("textbox", name="Pfad").fill(str(project))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    desk(page).click()
    template(dialog, "Ideen sammeln").click()
    task(dialog).fill('Such "drei" Ideen.\nNur zum Ton.')
    save(dialog, "Ideen zum Ton")
    expect(template(dialog, "Ideen zum Ton")).to_have_attribute("aria-pressed", "true")
    app.stop()
    page.goto(app.start())
    desk(page).click()
    template(dialog, "Ideen zum Ton").click()
    expect(task(dialog)).to_have_value('Such "drei" Ideen.\nNur zum Ton.')
    expect(dialog.locator(".known strong")).to_have_text(["Ideen"])
    expect_choice(dialog, "sonnet", "medium")
    # Unter demselben Namen gespeichert ist es dieselbe, geändert.
    task(dialog).fill("Such eine Idee.")
    save(dialog, "Ideen zum Ton")
    expect(dialog).to_contain_text("Die Vorlage „Ideen zum Ton“ ist gespeichert.")
    expect(names(dialog)).to_have_count(4)
    assert list(project.iterdir()) == []


def crowded(state: dict[str, Any]) -> None:
    [harbour, _] = state["bueros"]
    [own] = harbour["vorlagen"]
    harbour["vorlagen"] = [
        own | {"name": f"{LONG_WORD[:36]} {number}", "auftrag": f"{LONG_WORD * 3} {LONG_TEXT * 9}"}
        for number in range(12)
    ]


@SIZES
@pytest.mark.parametrize("language", ["DE", "EN"])
def test_the_window_is_tidy_and_accessible(
    page: Page, app: App, dialog: Locator, width: int, height: int, language: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(82)
    pretend(page, app, crowded)
    if language == "EN":  # Deutsch ist schon gewählt.
        speak(page, language)
    desks = page.get_by_role("list", name=re.compile("Leere Tische|Empty desks"))
    desks.get_by_role("button").first.click()
    for number in (None, 0, 14):
        if number is not None:
            names(dialog).nth(number).click()
            dialog.locator(".handles button").first.click()
        ready(page)
        assert page.evaluate(PROTRUDING) == []
        accessible(page)
