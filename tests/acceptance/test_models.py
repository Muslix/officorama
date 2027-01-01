"""Der Nutzer wählt Modell und Aufwand: je Rolle, für alle oder nur für einen Start.

Bei Sekunde 82 läuft „Ruckler finden“ mit Sonnet und `medium`, so wie für ihre Rolle gewählt. Für
den „Tester“, der eben gegangen ist, ist etwas anderes gewählt, als er benutzt hat.
"""

import json
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Request, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_language import choose as speak

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
GAME, SPEED, TESTER = "mondhafen-spiel", "mondhafen-performance", "mondhafen-tester"


@pytest.fixture
def dialog(page: Page) -> Locator:
    return page.get_by_role("group", name="Jemanden starten")


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def desk(page: Page) -> Locator:
    return page.get_by_role("list", name="Leere Tische").get_by_role("button").first


def fields(place: Locator) -> tuple[Locator, Locator]:
    model = place.get_by_role("combobox", name="Modell", exact=True)
    return model, place.get_by_role("combobox", name="Aufwand", exact=True)


def expect_choice(place: Locator, model: str, effort: str) -> None:
    expect(fields(place)[0]).to_have_value(model)
    expect(fields(place)[1]).to_have_value(effort)


def choose(place: Locator, model: str, effort: str) -> None:
    fields(place)[0].select_option(model)
    fields(place)[1].select_option(effort)


def sent(page: Page) -> list[tuple[str, Any]]:
    """Was die Seite von jetzt an schickt: Weg und Inhalt."""
    found: list[tuple[str, Any]] = []

    def note(request: Request) -> None:
        if request.method == "POST":
            found.append((request.url.rpartition("/")[2], request.post_data_json))

    page.on("request", note)
    return found


def test_the_choice_of_a_role_survives_a_restart(
    page: Page, app: App, dialog: Locator, tmp_path: Path
) -> None:
    """In der echten App: Nur sie schreibt ihre Einstellungen auf die Platte.

    Ohne `errors`: Frühere Sitzungen gibt es hier nicht, und der Browser beklagt das.
    """
    home, project = app.at_home(tmp_path / "Nutzer"), tmp_path / "Mein Hafen"
    claude = home / ".claude" / "settings.json"
    claude.parent.mkdir(parents=True)
    claude.write_text('{"model": "haiku"}', encoding="utf-8")
    project.mkdir()
    # Ein Spiel: Dann gehört „Spiel“ auch ohne eingerichtetes Team zur Auswahl.
    (game := project / "project.godot").write_text("", encoding="utf-8")
    page.goto(app.start())
    page.get_by_role("textbox", name="Pfad").fill(str(project))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    desk(page).click()
    dialog.get_by_role("button", name="Spiel").click()
    expect_choice(dialog, "opus", "xhigh")
    office = page.request.get(f"{app.url}/api/stand").json()["bueros"][0]["id"]

    def choose_over_http() -> int:
        """Unter Linux startet die echte App niemanden, die Karte dazu gibt es also nicht."""
        return page.evaluate(
            """async ([office, body]) => (await fetch(`/api/bueros/${office}/modell`, {
                method: "POST", body: JSON.stringify(body), headers: {
                    "Content-Type": "application/json",
                    "X-Officorama-Kennzeichen":
                        document.querySelector("[name=kennzeichen]").content,
                }})).status""",
            [office, {"rolle": "Spiel", "modell": "sonnet", "aufwand": "medium"}],
        )

    assert choose_over_http() == 204
    app.stop()
    page.goto(app.start())
    desk(page).click()
    dialog.get_by_role("button", name="Spiel").click()
    expect_choice(dialog, "sonnet", "medium")
    dialog.get_by_role("button", name="Grafik").click()
    expect_choice(dialog, "opus", "xhigh")
    saved = json.loads(next(home.rglob("einstellungen.json")).read_text(encoding="utf-8"))
    chosen = {"modell": "sonnet", "aufwand": "medium"}
    assert saved["bueros"][0]["modelle"] == {"rollen": {"Spiel": chosen}}
    # Die Einstellungen von Claude Code gehören dem Nutzer.
    assert claude.read_text(encoding="utf-8") == '{"model": "haiku"}'
    assert [path.name for path in claude.parent.iterdir()] == [claude.name]
    assert list(project.iterdir()) == [game]


def test_somebody_starts_with_another_model_and_the_role_keeps_it(
    page: Page, app: App, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    posts = sent(page)
    desk(page).click()
    expect_choice(dialog, "opus", "xhigh")
    expect(dialog.get_by_role("checkbox", name="Nur für diese Sitzung")).to_be_hidden()
    choose(dialog, "sonnet", "medium")
    # Zu jedem Namen steht die Version, die zuletzt lief, und wofür er gut ist.
    expect(fields(dialog)[0].locator(":checked")).to_have_text(
        "Sonnet 5.6: schneller und sparsamer"
    )
    expect(dialog).to_contain_text("Sonst gilt es ab jetzt für „Prüfer“.")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_be_hidden()
    desk(page).click()
    dialog.get_by_role("button", name="Prüfer").click()
    expect_choice(dialog, "sonnet", "medium")
    choice = {"modell": "sonnet", "aufwand": "medium"}
    start = {"rolle": "Prüfer", "fortsetzen": None, "trotzdem": False, "mit": choice, "auftrag": ""}
    assert posts == [("sitzungen", start), ("modell", {"rolle": "Prüfer", **choice})]
    assert errors == []


def test_only_this_session_changes_nothing_for_the_role(
    page: Page, app: App, dialog: Locator, card: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    posts = sent(page)
    desk(page).click()
    dialog.get_by_role("button", name="Tester").click()
    expect_choice(dialog, "sonnet", "high")
    talks = dialog.get_by_role("listitem").get_by_role("button")
    expect(talks.first).to_contain_text("zuletzt mit Opus 5.6")
    reread = dialog.get_by_text("liest sie ihren ganzen Verlauf einmal neu ein")
    expect(reread).to_be_visible()
    choose(dialog, "", "low")
    fields(dialog)[0].focus()
    fields(dialog)[0].select_option("haiku")
    fields(dialog)[0].select_option("")
    exact = dialog.get_by_role("textbox", name="Kennung")
    expect(exact).to_be_focused()
    exact.fill("claude-opus-4-6")
    dialog.get_by_role("checkbox", name="Nur für diese Sitzung").check()
    talks.first.click()
    expect(dialog).to_be_hidden()
    assert [path for path, _ in posts] == ["sitzungen"]
    assert posts[0][1]["mit"] == {"modell": "claude-opus-4-6", "aufwand": "low"}
    # Am Schild und in der Karte steht, was wirklich läuft, dort auch, was als Nächstes gilt.
    expect(sign(page, TESTER)).to_contain_text("Opus, low")
    sign(page, TESTER).click()
    expect(card).to_contain_text("Opus 4.6, low")
    expect(card).to_contain_text("Gewählt ist Sonnet, high. Das gilt ab dem nächsten Start.")
    assert errors == []


@pytest.mark.parametrize("once", [True, False])
def test_after_the_question_counts_what_the_window_shows(
    page: Page, app: App, dialog: Locator, once: bool
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    posts = sent(page)
    desk(page).click()
    dialog.get_by_role("button", name="Spiel").click()
    choose(dialog, "sonnet", "medium")
    dialog.get_by_role("button", name="Neu beginnen").click()
    question = dialog.get_by_role("group", name="Trotzdem starten?")
    expect(question).to_be_visible()
    # Solange die Frage offen ist, lässt sich noch alles ändern.
    choose(dialog, "haiku", "low")
    dialog.get_by_role("checkbox", name="Nur für diese Sitzung").set_checked(once)
    question.get_by_role("button", name="Trotzdem starten").click()
    expect(dialog).to_be_hidden()
    expect(sign(page, "mondhafen-neu-1")).to_contain_text("Spiel (Mondhafen)")
    choice = {"modell": "haiku", "aufwand": "low"}
    start = {"rolle": "Spiel", "fortsetzen": None, "auftrag": ""}
    asked = {"modell": "sonnet", "aufwand": "medium"}
    assert posts == [
        ("sitzungen", start | {"trotzdem": False, "mit": asked}),
        ("sitzungen", start | {"trotzdem": True, "mit": choice}),
        *([] if once else [("modell", {"rolle": "Spiel", **choice})]),
    ]


def test_a_choice_that_could_not_be_kept_is_said_and_the_session_runs(
    page: Page, app: App, dialog: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    trouble = "Das ließ sich gerade nicht speichern."
    page.route("**/modell", lambda route: route.fulfill(status=503, json={"detail": trouble}))
    page.goto(app.demo_at(82))
    desk(page).click()
    choose(dialog, "sonnet", "medium")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#steered")).to_have_text(
        f"Prüfer startet. Modell und Aufwand hat sich das Büro nicht gemerkt: {trouble}"
    )
    expect(sign(page, "mondhafen-neu-1")).to_contain_text("Prüfer (Mondhafen)")
    desk(page).click()
    dialog.get_by_role("button", name="Prüfer").click()
    expect_choice(dialog, "opus", "xhigh")


def test_the_card_changes_the_role_and_offers_the_command(
    page: Page, app: App, card: Locator, errors: list[str]
) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(app.demo_at(82))
    expect(sign(page, SPEED)).to_contain_text("Sonnet, medium")
    expect(sign(page, GAME)).not_to_contain_text("Opus")
    sign(page, GAME).click()
    expect(card).to_contain_text("Opus 5.6, xhigh")
    expect(card).not_to_contain_text("ab dem nächsten Start")
    change = card.get_by_role("button", name="Modell und Aufwand ändern")
    change.click()
    expect_choice(card, "opus", "xhigh")
    page.keyboard.press("Escape")
    expect(change).to_be_focused()
    change.click()
    choose(card, "sonnet", "medium")
    card.get_by_role("button", name="Merken").click()
    expect(change).to_be_focused()
    expect(card).to_contain_text("Gewählt ist Sonnet, medium. Das gilt ab dem nächsten Start.")
    # Was läuft, ändert das Büro nie.
    expect(card).to_contain_text("Opus 5.6, xhigh")
    card.get_by_role("button", name="/model sonnet kopieren").click()
    expect(card).to_contain_text("„/model sonnet“ ist kopiert.")
    assert page.evaluate("navigator.clipboard.readText()") == "/model sonnet"
    expect(card.get_by_role("button", name="/effort medium kopieren")).to_be_visible()
    assert errors == []


def test_one_press_is_enough_for_the_whole_office(
    page: Page, app: App, card: Locator, dialog: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    sign(page, GAME).click()
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    choose(card, "haiku", "low")
    everyone = card.get_by_role("button", name="Für alle in diesem Büro")
    everyone.click()
    expect(card).to_contain_text("Gilt für alle in diesem Büro ab dem nächsten Start.")
    expect(everyone).to_be_hidden()
    # Mit dem Knopf geht der Fokus nicht verloren: `Esc` schließt erst die Felder, dann die Karte.
    expect(fields(card)[0]).to_be_focused()
    page.keyboard.press("Escape")
    expect(fields(card)[0]).to_be_hidden()
    expect(card).to_be_visible()
    page.keyboard.press("Escape")
    expect(card).to_be_hidden()
    desk(page).click()
    # Auch für die Rolle, die etwas Eigenes hatte, aber nicht im anderen Büro.
    for role in ("Performance", "Leitung"):
        dialog.get_by_role("button", name=role).click()
        expect_choice(dialog, "haiku", "low")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Vereinsseite").first.click()
    desk(page).click()
    expect_choice(dialog, "opus", "xhigh")
    assert errors == []


def test_without_a_role_only_the_choice_for_everybody_is_there(
    page: Page, app: App, card: Locator
) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Vereinsseite").first.click()
    sign(page, "vereinsseite-startseite").click()
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    expect(card).to_contain_text("Ohne Rolle gilt, was für alle in diesem Büro gewählt ist.")
    expect(card.get_by_role("button", name="Merken")).to_be_hidden()
    choose(card, "sonnet", "low")
    expect(card.get_by_role("button", name="Für alle in diesem Büro")).to_be_visible()


def test_a_model_the_office_does_not_know_is_refused_in_words(
    page: Page, app: App, dialog: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    desk(page).click()
    fields(dialog)[0].select_option("")
    dialog.get_by_role("textbox", name="Kennung").fill("opus & del")
    dialog.get_by_role("button", name="Neu beginnen").click()
    expect(dialog).to_contain_text("Dieses Modell kennt das Büro nicht.")
    expect(sign(page, "mondhafen-neu-1")).to_have_count(0)


def test_what_the_card_could_not_keep_stays_there_to_be_corrected(
    page: Page, app: App, card: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(82))
    sign(page, GAME).click()
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    choose(card, "", "low")
    exact = card.get_by_role("textbox", name="Kennung")
    exact.fill("opus & del")
    card.get_by_role("button", name="Merken").click()
    expect(card).to_contain_text("Dieses Modell kennt das Büro nicht.")
    expect(exact).to_have_value("opus & del")
    expect(fields(card)[1]).to_have_value("low")
    exact.fill("claude-opus-5-6")
    card.get_by_role("button", name="Merken").click()
    expect(exact).to_be_hidden()
    expect(card).to_contain_text("Das gilt ab dem nächsten Start.")


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_both_places_speak_english_and_keep_what_was_set(
    page: Page, app: App, card: Locator, errors: list[str], width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(82))
    sign(page, GAME).click()
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    choose(card, "haiku", "max")
    speak(page, "EN")
    model = card.get_by_role("combobox", name="Model", exact=True)
    expect(model).to_have_value("haiku")
    expect(model.locator("option:checked")).to_have_text("Haiku: the fastest, for simple things")
    effort = card.get_by_role("combobox", name="Effort", exact=True)
    expect(effort.locator("option:checked")).to_have_text("max: for the hardest work, uses a lot")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    card.get_by_role("button", name="Remember", exact=True).click()
    expect(card).to_contain_text("Haiku, max is chosen. It applies from the next start.")
    expect(card.get_by_role("button", name="Copy /model haiku")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("Escape")
    page.get_by_role("list", name="Empty desks").get_by_role("button").first.click()
    start = page.locator("#start-list")
    start.get_by_role("button", name="Tester").click()
    start.get_by_role("combobox", name="Model", exact=True).select_option("fable")
    expect(start).to_contain_text("Otherwise it now applies to “Tester”.")
    expect(start).to_contain_text("last with Opus 5.6")
    expect(start).to_contain_text("it reads its whole history again once")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    assert errors == []


def longest(state: dict[str, Any]) -> None:
    """Die längste Kennung, die das Büro nimmt, bei allen."""
    model = "claude-" + "x" * 53
    for office in state["bueros"]:
        office["modelle"]["alle"] = {"modell": model, "aufwand": "medium"}
        office["modelle"]["rollen"] = []
        for person in office["personen"]:
            person["modell"] = {"kennung": model.replace("x", "w"), "aufwand": "xhigh"}


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_protrudes_however_long_the_model_is_called(
    page: Page, app: App, card: Locator, dialog: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    app.demo_at(82)
    pretend(page, app, longest)
    sign(page, GAME).click()
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    expect(card.get_by_role("textbox", name="Kennung")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    desk(page).click()
    expect(dialog.get_by_role("textbox", name="Kennung")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_to_complain_about(
    page: Page, app: App, card: Locator, dialog: Locator, theme: str
) -> None:
    def check() -> None:
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(82))
    sign(page, GAME).click()
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    choose(card, "sonnet", "low")
    card.get_by_role("button", name="Merken").click()
    expect(card).to_contain_text("ab dem nächsten Start")
    card.get_by_role("button", name="Modell und Aufwand ändern").click()
    check()
    desk(page).click()
    choose(dialog, "", "max")
    check()
