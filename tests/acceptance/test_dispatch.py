"""Nächste Aufgabe von selbst (Spec 8): der Knopf, der Schalter und was das Board dazu zeigt.

Der erste Test wartet den Weg in der laufenden Vorführung ab, die anderen zeigen einen Stand.
"""

from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, Change, pretend
from tests.acceptance.test_kanban import card, lane, title
from tests.acceptance.test_page import wait_until

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
GAME = "mondhafen-spiel"
INDUSTRY = "mondhafen-industrie"
CARD_18 = 'li[data-key="mondhafen:18"]'
SHELVED = "Die Anzeige braucht Licht, erst sollen die Laternen stehen."
GIVE, SWITCH = "Nächste Karte geben", "Nächste Aufgabe von selbst"


def open_everyone(page: Page) -> None:
    page.locator("#everyone").click()
    expect(page.locator("#everyone-list")).to_be_visible()


def sign(page: Page, person: str) -> None:
    page.locator(f"[data-person={person}]").get_by_role("button").click()


def dispatching(**more: Any) -> Change:
    """Setzt dem ersten Büro diese Einstellung."""

    def change(state: dict[str, Any]) -> None:
        chosen = {"an": True, "zugleich": 4, "woche": 90, "halt": None}
        state["bueros"][0]["zustellen"] |= chosen | more

    return change


def test_the_button_gives_the_card_and_the_board_shows_it(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(106))
    sign(page, GAME)
    part = page.locator("#card .next-card")
    expect(part).to_contain_text("20 „Laternen am Kai“")
    expect(part).to_contain_text("Zum Prüfen.")
    part.get_by_role("button", name=GIVE).click()
    expect(part).to_contain_text("Karte 20 ist zugestellt")
    expect(part.get_by_role("button", name=GIVE)).to_be_hidden()
    expect(page.locator("#card")).to_contain_text("Nächste Karte: 20")
    assert errors == []


def test_the_switch_delivers_by_itself_and_rests_after_work(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(120))
    open_everyone(page)
    part = page.locator("#everyone-list .dispatch")
    expect(part).to_contain_text("Aus:")
    part.get_by_role("spinbutton", name="Bis Wochenlimit in %").fill("80")
    part.get_by_role("checkbox", name=SWITCH).check()
    expect(part).to_contain_text("Eine neue Session startet dafür nie")

    def delivered() -> bool:
        [office, *_rest] = page.request.get(f"{app.url}/api/stand").json()["bueros"]
        return any(each["id"] == GAME and each["zugestellt"] for each in office["personen"])

    for _ in range(50):
        if delivered():
            break
        page.wait_for_timeout(100)
    assert delivered()
    page.keyboard.press("Escape")
    page.locator("#evening-bar").click()
    page.locator("#evening").get_by_role("button", name="Bescheid geben").click()
    page.keyboard.press("Escape")
    open_everyone(page)
    expect(part).to_contain_text("Ruht seit dem Feierabend.")
    part.get_by_role("button", name="Weiter zustellen").click()
    expect(part).to_contain_text("Eine neue Session startet dafür nie")
    expect(part.get_by_role("spinbutton", name="Bis Wochenlimit in %")).to_have_value("80")
    assert errors == []


@pytest.mark.parametrize(
    ("more", "line"),
    [
        ({"halt": "wochenlimit", "woche": 85}, "85 % des Wochenlimits"),
        ({"halt": "voll", "zugleich": 3}, "Es arbeiten schon 3 Personen."),
        ({"an": True, "halt": None}, "Das Wochenlimit ist auf diesem PC nicht bekannt"),
    ],
)
def test_a_limit_says_so_and_nothing_sticks_out(
    page: Page, app: App, more: dict[str, Any], line: str
) -> None:
    app.demo_at(120)
    change = dispatching(**more)

    def without_a_week(state: dict[str, Any]) -> None:
        change(state)
        state["limits"] = None

    pretend(page, app, change if more["halt"] else without_a_week)
    open_everyone(page)
    part = page.locator("#everyone-list .dispatch")
    expect(part).to_contain_text(line)
    part.scroll_into_view_if_needed()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()


def test_the_board_says_what_became_free(page: Page, app: App) -> None:
    page.goto(app.demo_at(120))
    tasks(page)
    meanwhile(page, app, "karten/18", {"fassung": 1, "braucht": [12]})
    expect(lane(page, "Als Nächstes").locator(CARD_18)).to_contain_text("Frei: 12 ist fertig")


def meanwhile(page: Page, app: App, path: str, body: dict[str, Any]) -> None:
    """Der Nutzer wählt es, ohne dass der Test den Weg durch die Ansichten geht."""
    token = page.locator('meta[name="kennzeichen"]').get_attribute("content") or ""
    headers = {"Origin": app.url, "X-Officorama-Kennzeichen": token}
    answer = page.request.post(f"{app.url}/api/bueros/mondhafen/{path}", data=body, headers=headers)
    assert answer.ok, answer.text()


def people(page: Page, app: App) -> list[dict[str, Any]]:
    return page.request.get(f"{app.url}/api/stand").json()["bueros"][0]["personen"]


def out(page: Page, app: App) -> dict[int, str]:
    """Welche Karten gerade zugestellt sind, und an welche Rolle."""
    rows = [each for each in people(page, app) if each["zugestellt"]]
    return {each["zugestellt"]["nummer"]: each["rolle"] for each in rows}


def until_out(page: Page, app: App, wanted: dict[int, str]) -> None:
    for _ in range(100):
        if out(page, app) == wanted:
            return
        page.wait_for_timeout(100)
    assert out(page, app) == wanted


def tasks(page: Page) -> None:
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    expect(page.locator("#tasks .kanban")).to_be_visible()


def fits(page: Page) -> None:
    page.evaluate("Promise.all(document.getAnimations().map(({ finished }) => finished))")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()


def test_the_lead_puts_a_card_back_and_it_goes_out_after_the_one_it_needs(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(130))
    tasks(page)
    expect(lane(page, "Ideen").locator(CARD_18)).to_contain_text(
        f"Von der Leitung zurückgestellt: {SHELVED}"
    )
    fits(page)
    page.goto("about:blank")
    app.stop()

    page.goto(app.demo_at(137))
    tasks(page)
    expect(lane(page, "Als Nächstes").locator(CARD_18)).to_contain_text("steuerung.gd; 20")
    title(page, 18).click()
    detail = page.locator("#tasks .kanban").get_by_role("complementary")
    detail.get_by_text("Verlauf", exact=True).click()
    expect(detail.locator(".history")).to_contain_text(SHELVED)
    choice = {"an": True, "zugleich": 20, "woche": 100}
    meanwhile(page, app, "zustellen", choice)
    # Leveldesign ist frei und bekommt sie trotzdem erst, wenn die Laternen fertig sind.
    until_out(page, app, {20: "Coder"})
    expect(card(page, 20)).to_contain_text("Prüft: Kevin")
    assert {each["id"]: each["zustand"] for each in people(page, app)}[INDUSTRY] == "frei"
    # Karte 26 wartet nur, weil 20 dieselbe Datei ändert, und ginge danach vor 18 hinaus.
    meanwhile(page, app, "karten/26/verschieben", {"spalte": "ideen"})
    # Der Nutzer urteilt selbst: Die ungelesene Nachricht kommt zurück. Auf den Hauptbranch will er
    # nicht warten und nimmt die Voraussetzungen weg, erst dann geht 18 hinaus.
    meanwhile(page, app, "karten/20/verschieben", {"spalte": "fertig"})
    waits = lane(page, "Als Nächstes").locator(CARD_18)
    expect(waits).to_contain_text("20: geprüft, aber noch nicht im Hauptbranch")
    fits(page)
    version = page.request.get(f"{app.url}/api/bueros/mondhafen/karten/18").json()["fassung"]
    meanwhile(page, app, "karten/18", {"fassung": version, "braucht": []})
    until_out(page, app, {18: "Leveldesign"})
    [game] = [each for each in people(page, app) if each["id"] == GAME]
    assert not any("Karte 20 " in each["text"] for each in game["nachrichten"])
    assert errors == []


def test_what_the_tester_built_goes_to_another_role_but_never_to_the_examiner(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(145))
    tasks(page)
    expect(card(page, 16)).to_contain_text("Der Tester hat selbst daran gebaut, sie wartet auf")
    meanwhile(page, app, "sitzungen", {"rolle": "Prüfer"})
    # Erst wenn er da ist, zeigt sich, dass er nichts bekommt.
    wait_until(page, lambda: any(each["rolle"] == "Prüfer" for each in people(page, app)), True)
    for role in ("Coder", "Performance"):
        meanwhile(page, app, "mitpruefen", {"rolle": role, "an": False})
    meanwhile(page, app, "zustellen", {"an": True, "zugleich": 20, "woche": 100})
    until_out(page, app, {20: "Leveldesign"})
    [examiner] = [each for each in people(page, app) if each["rolle"] == "Prüfer"]
    assert (examiner["naechste_karte"], examiner["zugestellt"]) == (None, None)
    meanwhile(page, app, "mitpruefen", {"rolle": "Coder", "an": True})
    until_out(page, app, {20: "Leveldesign", 16: "Coder"})
    expect(card(page, 16)).to_contain_text("Der Tester hat selbst daran gebaut, es prüft: Kevin")
    fits(page)
    assert errors == []


def test_the_team_says_who_checks_along(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(145))
    meanwhile(page, app, "sitzungen", {"rolle": "Prüfer"})
    page.get_by_role("button", name="Team", exact=True).click()
    view = page.locator("#crew")

    def checks(role: str) -> Locator:
        return view.get_by_role(
            "checkbox", name=f"{role} prüft Karten mit, wenn der Tester nicht kann"
        )

    expect(checks("Grafik")).to_be_checked()
    expect(checks("Prüfer")).to_be_disabled()
    expect(checks("Prüfer")).not_to_be_checked()
    expect(checks("Tester")).to_be_hidden()
    checks("Grafik").uncheck()
    expect(checks("Grafik")).to_be_enabled()
    page.reload()
    page.get_by_role("button", name="Team", exact=True).click()
    expect(checks("Grafik")).not_to_be_checked()
    expect(checks("Leveldesign")).to_be_checked()
    fits(page)
    assert errors == []


def test_cards_for_the_same_file_go_out_one_after_the_other(
    page: Page, app: App, errors: list[str]
) -> None:
    """Die zweite erst, wenn die erste fertig ist, die dritte schon vorher (ADR 0091)."""
    page.goto(app.demo_at(120))
    tasks(page)
    expect(card(page, 26)).to_contain_text("Wartet: Karte 20 ändert game/hafen/lampen.gd")
    expect(card(page, 18).get_by_text("Dateien unbekannt")).to_be_visible()
    expect(card(page, 26).get_by_text("Dateien unbekannt")).to_be_hidden()
    # Sonst bekäme Leveldesign eine davon: In der angehaltenen Vorführung bekommt jeder nur eine.
    for number, column in ((18, "ideen"), (26, "ideen"), (20, "fertig")):
        meanwhile(page, app, f"karten/{number}/verschieben", {"spalte": column})
    lock, radio = "game/hafen/schleuse.gd", "game/schiffe/funk.gd"
    cards = (("Schleuse", "Coder", lock), ("Tor", "Leveldesign", lock), ("Funk", "Coder", radio))
    for name, role, file in cards:
        about = {"titel": name, "fuer": {"name": role}, "dateien": [file]}
        meanwhile(page, app, "karten", {"spalte": "als_naechstes", **about})
    first, second, third = (27, 28, 29)
    meanwhile(page, app, f"karten/{first}/verschieben", {"spalte": "in_arbeit"})
    meanwhile(page, app, "zustellen", {"an": True, "zugleich": 20, "woche": 100})
    until_out(page, app, {third: "Coder"})
    waits = f"Wartet: Karte {first} ändert {lock}"
    expect(card(page, second)).to_contain_text(waits)
    fits(page)
    title(page, second).click()
    detail = page.locator("#tasks .kanban").get_by_role("complementary")
    expect(detail).to_contain_text(waits)
    detail.get_by_text("Verlauf", exact=True).click()
    expect(detail.locator(".history")).to_contain_text("jemand dieselben Dateien ändert")
    fits(page)
    # Leveldesign ist die ganze Zeit frei.
    assert {each["id"]: each["zustand"] for each in people(page, app)}[INDUSTRY] == "frei"
    assert out(page, app) == {third: "Coder"}
    for column in ("pruefen", "fertig"):
        meanwhile(page, app, f"karten/{first}/verschieben", {"spalte": column})
    until_out(page, app, {third: "Coder", second: "Leveldesign"})
    expect(card(page, second)).not_to_contain_text("Wartet")
    assert errors == []
