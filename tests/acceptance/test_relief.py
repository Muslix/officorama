"""Übergeben und mit einer frischen Sitzung weitermachen (Spec 8).

Der erste Test wartet den ganzen Weg in der laufenden Vorführung ab, die anderen zeigen einen Stand.
"""

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, Change, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
LEADER, NEW = "mondhafen-leitung", "mondhafen-neu-1"
OFFER, SEND = "Übergeben und frisch weitermachen", "Nachricht senden"
START, CANCEL = "Frische Sitzung starten", "Abbrechen"
SONNET = {"modell": "sonnet", "aufwand": "medium"}
LACKING = [
    "Leitung arbeitet noch.",
    "Nach der Übergabe kam noch ein Commit. Sie muss neuer sein.",
    "Leitung hat im Hauptordner eine Änderung noch nicht committet.",
]


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def part(card: Locator) -> Locator:
    return card.locator(".relief")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def press(part: Locator, name: str) -> None:
    part.get_by_role("button", name=name).click()


def relief(step: str, **more: Any) -> dict[str, Any]:
    found: dict[str, Any] = {
        "schritt": step,
        "seit": "2026-12-28T14:55:00+01:00",
        "fehlt": [],
        "hinweis": None,
        "mit": {"modell": "opus", "aufwand": "xhigh"},
    }
    return found | more


def leader(**more: Any) -> Change:
    """Setzt der Leitung diese Felder."""

    def change(state: dict[str, Any]) -> None:
        for person in state["bueros"][0]["personen"]:
            if person["id"] == LEADER:
                person.update(more)

    return change


def desk_of(page: Page, app: App, person: str) -> str | None:
    state = page.request.get(f"{app.url}/api/stand").json()
    people = state["bueros"][0]["personen"]
    return next((each["tisch"] for each in people if each["id"] == person), None)


def test_the_old_one_clears_the_desk_and_the_fresh_one_comes_in(
    page: Page, app: App, card: Locator, part: Locator, errors: list[str]
) -> None:
    page.goto(app.start("--vorfuehrung"))
    sign(page, LEADER).click()
    press(part, OFFER)
    message = part.get_by_role("textbox", name="Nachricht an Leitung")
    expect(message).to_be_focused()
    assert "`uebergabe` an jede deiner Karten" in message.input_value()
    press(part, SEND)
    expect(part).to_contain_text("Es fehlt noch:")
    expect(part.get_by_role("listitem").first).to_be_visible()
    # Von selbst startet niemand: Erst sagt das Büro, dass alles da ist.
    start = part.get_by_role("button", name=START)
    expect(start).to_be_visible(timeout=30_000)
    expect(sign(page, LEADER)).to_contain_text("Hat übergeben")
    expect(sign(page, NEW)).to_have_count(0)
    assert desk_of(page, app, LEADER) == "leitung"
    start.click()
    # Die Neue kommt zur Tür herein, die Alte bleibt da, ohne Rolle.
    expect(sign(page, NEW)).to_contain_text("Leitung (Mondhafen)")
    expect(part).to_contain_text("Mit /exit in ihrem Terminal beendest du sie.")
    expect(card).to_contain_text("Ohne Rolle")
    expect(sign(page, LEADER)).to_contain_text("Ist abgelöst")
    assert desk_of(page, app, NEW) == "leitung"
    assert str(desk_of(page, app, LEADER)).startswith("frei")
    # Sie sitzt an ihrem Tisch und beginnt mit der Übergabe.
    expect(sign(page, NEW)).to_contain_text("Liest die Übergabe", timeout=15_000)
    assert errors == []


def test_nothing_is_sent_before_the_user_says_so(
    page: Page, app: App, part: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.method))
    sign(page, LEADER).click()
    offer = part.get_by_role("button", name=OFFER)
    for leave in (
        lambda: page.keyboard.press("Escape"),
        lambda: press(part, CANCEL),
    ):
        offer.click()
        expect(part.get_by_role("textbox")).to_be_focused()
        leave()
        expect(part.get_by_role("textbox")).to_be_hidden()
        expect(offer).to_be_focused()
    assert "POST" not in asked
    assert errors == []


def test_the_form_opens_in_the_language_chosen_meanwhile(
    page: Page, app: App, part: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    press(part, OFFER)
    press(part, CANCEL)
    page.locator("#language").get_by_text("EN", exact=True).click()
    press(part, "Hand over and continue fresh")
    expect(part.get_by_role("textbox", name="Message to Leitung")).to_be_focused()
    expect(part).to_contain_text("You start the fresh session yourself.")
    for name in ("Send message", "Cancel"):
        expect(part.get_by_role("button", name=name)).to_be_visible()
    assert errors == []


def test_it_can_be_called_off_while_the_office_waits(
    page: Page, app: App, part: Locator, errors: list[str]
) -> None:
    """Die Uhr steht: Was gebeten ist, bleibt offen, bis der Nutzer abbricht."""
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    press(part, OFFER)
    press(part, SEND)
    expect(part).to_contain_text("Es fehlt noch:")
    press(part, CANCEL)
    expect(part.get_by_role("button", name=OFFER)).to_be_visible()
    expect(part.get_by_text("Es fehlt noch:")).to_be_hidden()
    assert errors == []


def test_everything_that_is_missing_is_listed(page: Page, app: App, part: Locator) -> None:
    app.demo_at(62)
    pretend(page, app, leader(abloesung=relief("wartet", fehlt=LACKING)))
    sign(page, LEADER).click()
    expect(part.get_by_role("listitem")).to_have_text(LACKING)
    expect(part.get_by_role("button", name=START)).to_be_hidden()


def test_a_full_context_makes_the_offer_stand_out(page: Page, app: App, card: Locator) -> None:
    full = {"tokens": 280_000, "voll_bei": 310_000, "cache_warm_bis": None}
    app.demo_at(62)
    pretend(page, app, leader(kontext=full))
    sign(page, LEADER).click()
    expect(card).to_contain_text("Gute Stelle für eine Übergabe")
    expect(card.get_by_role("button", name=OFFER)).to_have_class("choice")


def test_a_taken_role_asks_first_and_the_chosen_model_goes_along(
    page: Page, app: App, part: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    sent: list[Any] = []
    taken = {"detail": "Mit dieser Rolle läuft hier schon eine Sitzung."}

    def change(state: dict[str, Any]) -> None:
        leader(abloesung=relief("bereit"))(state)
        state["bueros"][0]["modelle"]["rollen"] = [{"rolle": "Leitung", **SONNET}]

    def answer(route: Any) -> None:
        sent.append(route.request.post_data_json)
        route.fulfill(**({"status": 204} if len(sent) == 3 else {"status": 428, "json": taken}))

    page.route("**/abloesen", answer)
    app.demo_at(62)
    pretend(page, app, change)
    sign(page, LEADER).click()
    question = part.get_by_role("group", name="Trotzdem starten?")
    press(part, START)
    expect(question).to_contain_text(taken["detail"])
    question.get_by_role("button", name="Lieber nicht").click()
    expect(part.get_by_role("button", name=START)).to_be_focused()
    part.get_by_role("checkbox", name="Lieber mit Sonnet, medium").check()
    press(part, START)
    question.get_by_role("button", name="Trotzdem starten").click()
    expect(part).to_contain_text("liest zuerst die Übergabe")
    assert sent == [
        {"trotzdem": False, "mit": None},
        {"trotzdem": False, "mit": SONNET},
        {"trotzdem": True, "mit": SONNET},
    ]


def test_a_refusal_says_why_and_the_button_stays(page: Page, app: App, part: Locator) -> None:
    refusal = {"detail": "Leitung arbeitet noch."}
    page.route("**/abloesen", lambda route: route.fulfill(status=409, json=refusal))
    app.demo_at(62)
    pretend(page, app, leader(abloesung=relief("bereit")))
    sign(page, LEADER).click()
    press(part, START)
    expect(part.locator(".said")).to_have_text(refusal["detail"])
    expect(part.get_by_role("button", name=START)).to_be_enabled()


READY = relief("bereit", hinweis="In ihrem Ordner sind noch 3 Änderungen nicht committet.")
STATES: dict[str, Callable[[], dict[str, Any]]] = {
    "offen": lambda: {},
    "wartet": lambda: {"abloesung": relief("wartet", fehlt=LACKING)},
    "bereit": lambda: {"abloesung": READY},
    "abgeloest": lambda: {
        "abloesung": relief("abgeloest", hinweis="Fragt Claude nach dem Worktree, behalte ihn."),
        "rolle": None,
        "tisch": "frei-1",
    },
}


@pytest.mark.parametrize("step", STATES)
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_every_step_fits_and_axe_finds_nothing_to_complain_about(
    page: Page, app: App, part: Locator, theme: str, step: str
) -> None:
    page.set_viewport_size({"width": 1280, "height": 720})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    app.demo_at(62)
    pretend(page, app, leader(**STATES[step]()))
    sign(page, LEADER).click()
    expect(part).to_be_visible()
    if step == "offen":
        press(part, OFFER)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
