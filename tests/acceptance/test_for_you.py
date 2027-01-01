"""„Für dich“: was in allen Büros auf den Nutzer wartet, und was er von dort aus tun kann.

Sekunde 52: eine Rückfrage und eine Warnung für den ganzen PC. Sekunde 75: „Fabriken“ dreht sich
im Kreis. Sekunde 90: Dazu ändern „Grafik“ und „Fabriken“ dieselben Dateien. Sekunde 100: „Termine
eintragen“, nicht vom Büro gestartet, ist abgerissen. Sekunde 125: Dazu fragt „Startseite umbauen“
etwas. Sekunde 150: Fünf Paare von Branches stoßen zusammen. Die Frage am Board steht immer da.
"""

import re
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, expect

from officorama.shared.language import Language, sentence, speaking
from tests.acceptance.conftest import App, Change, pretend

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")


@pytest.fixture
def listed(page: Page) -> Locator:
    return page.get_by_role("group", name="Für dich")


@pytest.fixture
def entries(listed: Locator) -> Locator:
    return listed.get_by_role("list").get_by_role("listitem")


def open_list(page: Page) -> None:
    expect(page.locator("#overview")).to_be_visible()
    page.keyboard.press("f")


def current_office(page: Page) -> Locator:
    return page.locator('#tabs [aria-current="page"]')


def test_the_oldest_comes_first_and_the_window_says_how_much_there_is(
    page: Page, app: App, listed: Locator, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(52))
    expect(page).to_have_title("● 1 wartet auf dich, 2 Fragen, 1 Warnung · Officorama")
    press = page.get_by_role("button", name="Für dich 6")
    press.click()
    expect(entries).to_contain_text(
        [
            "Soll der Hafen auch bei Sturm geöffnet bleiben?",
            "Dürfen die alten Möwen aus dem Spiel?",
            "Soll der Leuchtturm rot oder weiß werden?",
            "3 neue Ideen",
            "3 neue Einträge in der Mediathek",
            # Warnungen stehen immer darunter, auch ältere.
            "Mehr als vier Sitzungen arbeiten zugleich",
        ]
    )
    expect(entries.nth(2)).to_contain_text("Rückfrage")
    expect(entries.nth(2)).to_contain_text("Mondhafen")
    # Was den ganzen PC betrifft, führt nirgendwohin und lässt sich niemandem schreiben.
    expect(entries.last.get_by_role("button")).to_have_text(["Verstanden"])
    page.keyboard.press("f")
    expect(listed).to_be_hidden()
    page.keyboard.press("F")
    expect(listed).to_be_visible()
    page.keyboard.press("Escape")
    expect(listed).to_be_hidden()
    expect(press).to_be_focused()
    assert errors == []


@pytest.mark.parametrize("before", ["", "l", "0"], ids=["Raum", "Last", "Gebäude"])
def test_an_entry_from_the_other_office_leads_to_the_person_there(
    page: Page, app: App, listed: Locator, entries: Locator, errors: list[str], before: str
) -> None:
    page.goto(app.demo_at(125))
    expect(current_office(page)).to_contain_text("Mondhafen")
    if before:
        page.keyboard.press(before)
    open_list(page)
    entries.get_by_role("button", name="Startseite umbauen").click()
    expect(current_office(page)).to_contain_text("Vereinsseite")
    card = page.get_by_role("complementary", name="Startseite umbauen")
    expect(card).to_be_visible()
    expect(card.get_by_role("group", name="Startseite umbauen")).to_be_focused()
    expect(page.locator("[data-person=vereinsseite-startseite]")).to_be_visible()
    for covering in (listed, page.locator("#load"), page.locator("#building")):
        expect(covering).to_be_hidden()
    assert errors == []


def test_a_question_from_the_tasks_leads_to_the_tasks_of_its_office(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(10))
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    expect(current_office(page)).to_contain_text("Vereinsseite")
    open_list(page)
    entries.first.get_by_role("button", name="Frage aus den Aufgaben").click()
    expect(current_office(page)).to_contain_text("Mondhafen")
    expect(page.locator("#tasks")).to_be_visible()
    expect(page.locator("#tasks")).to_contain_text("Soll der Hafen auch bei Sturm geöffnet")
    assert errors == []


def test_an_answered_question_goes_away_by_itself(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    app.demo_at(125)

    def answered(state: dict[str, Any]) -> None:
        state["fuer_dich"] = [each for each in state["fuer_dich"] if each["art"] != "frage"]

    pretend(page, app, lambda _: None, answered)
    expect(page.get_by_role("button", name="Für dich 5")).to_be_visible()
    open_list(page)
    expect(entries).to_have_count(5)
    expect(entries.filter(has_text="Startseite umbauen")).to_have_count(0)
    # Der erfundene Strom reißt immer wieder ab; das ist hier kein Fehler.
    assert [error for error in errors if "strom" not in error] == []


def test_an_understood_warning_stays_away(
    page: Page, app: App, listed: Locator, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(100))
    expect(page).to_have_title("2 Fragen, 1 Warnung · Officorama")
    open_list(page)
    warning = entries.filter(has_text="Abgerissen")
    warning.get_by_role("button", name="Verstanden").click()
    expect(warning).to_have_count(0)
    expect(listed).to_be_focused()
    expect(page).to_have_title("2 Fragen · Officorama")
    page.reload()
    open_list(page)
    expect(entries).to_have_count(4)
    assert errors == []


def test_the_user_reads_a_nudge_before_it_goes_out(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(75))
    page.locator("[data-person=mondhafen-industrie]").get_by_role("button").click()
    field = page.locator("#card").get_by_role("textbox", name="Nachricht schreiben")
    letters = page.locator("#card .letters").get_by_role("listitem")
    field.fill("Nimm den kurzen Weg.")
    sent = letters.count()
    page.keyboard.press("Escape")
    open_list(page)
    warning = entries.filter(has_text="Dreht sich im Kreis")
    warning.get_by_role("button", name="Anstupsen").click()
    expect(field).to_be_focused()
    assert field.input_value().startswith("Nimm den kurzen Weg.\n\nDu drehst dich im Kreis")
    expect(page.locator("#card .foot")).to_contain_text("Lies es durch und schick es ab.")
    expect(letters).to_have_count(sent)
    field.press("Control+Enter")
    expect(letters).to_have_count(sent + 1)
    expect(field).to_have_value("")
    assert errors == []


def test_a_foreign_session_gets_its_nudge_by_copy_and_its_window_comes(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    page.goto(app.demo_at(100))
    open_list(page)
    warning = entries.filter(has_text="Abgerissen")
    expect(warning.get_by_role("button", name="Anstupsen")).to_have_count(0)
    warning.get_by_role("button", name="Text kopieren und Fenster nach vorn").click()
    expect(warning).to_contain_text("Gemeint ist „Termine eintragen“.")
    expect(warning).to_contain_text("Strg+V")
    copied = page.evaluate("navigator.clipboard.readText()")
    assert copied.startswith("Dein letzter Zug ist mit einem Fehler abgerissen.")
    assert errors == []


def test_two_with_the_same_files_and_the_lead_is_asked(
    page: Page, app: App, listed: Locator, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(90))
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    expect(current_office(page)).to_contain_text("Vereinsseite")
    page.keyboard.press("l")
    open_list(page)
    warning = entries.filter(has_text="dieselben Dateien")
    expect(warning).to_contain_text("Grafik (leuchtturm)")
    expect(warning).to_contain_text("game/hafen/kai.gd und 3 weitere.")
    expect(warning.get_by_role("button")).to_have_text(
        [re.compile("Mondhafen"), "Leitung fragen", "Verstanden"]
    )
    warning.get_by_role("button", name="Leitung fragen").click()
    # Sie sitzt im anderen Büro, und nichts liegt mehr davor.
    expect(current_office(page)).to_contain_text("Mondhafen")
    for covering in (listed, page.locator("#load")):
        expect(covering).to_be_hidden()
    card = page.get_by_role("complementary", name="Leitung")
    field = card.get_by_role("textbox", name="Nachricht schreiben")
    letters = card.locator(".letters").get_by_role("listitem")
    expect(field).to_be_focused()
    expect(field).to_have_value(re.compile("^Zwei ändern gerade dieselben Dateien: Grafik"))
    expect(card.locator(".foot")).to_contain_text("Lies es durch und schick es ab.")
    sent = letters.count()
    field.press("Control+Enter")
    expect(letters).to_have_count(sent + 1)
    assert errors == []


def test_many_pairs_of_branches_are_one_entry_below_the_questions(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(150))
    open_list(page)
    warning = entries.filter(has_text="Paare von Branches")
    expect(warning).to_have_count(1)
    expect(entries.last).to_contain_text(
        "5 Paare von Branches stoßen zusammen, am häufigsten prototyp-schleuse."
    )
    pairs = warning.get_by_role("list").get_by_role("listitem")
    expect(pairs).to_have_count(0)
    warning.get_by_text("Paare zeigen").click()
    expect(pairs).to_have_count(5)
    expect(pairs.last).to_have_text(
        "der Branch prototyp-schleuse und der Branch werft: game/hafen/kai.gd"
    )
    warning.get_by_role("button", name="Leitung fragen").click()
    field = page.locator("#card").get_by_role("textbox", name="Nachricht schreiben")
    expect(field).to_be_focused()
    assert field.input_value().count("prototyp-schleuse") == 4
    page.get_by_role("button", name="Für dich").click()
    warning.get_by_role("button", name="Verstanden").click()
    expect(warning).to_have_count(0)
    assert errors == []


def test_without_a_lead_the_warning_offers_to_start_one(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    app.demo_at(90)

    def leaderless(state: dict[str, Any]) -> None:
        state["bueros"][0]["personen"][0]["zustand"] = "weg"

    pretend(page, app, leaderless)
    open_list(page)
    entries.filter(has_text="dieselben Dateien").get_by_role("button", name="Leitung").click()
    expect(page.locator("#start-list")).to_contain_text("läuft gerade keine Leitung")
    assert [error for error in errors if "strom" not in error] == []


def test_both_cards_name_the_other_and_the_files(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(90))
    shared = page.locator("#card section", has_text="Dieselben Dateien")
    page.locator("[data-person=mondhafen-grafik]").get_by_role("button").click()
    expect(shared).to_contain_text("dahinter (foerderband) ändert gerade:")
    expect(shared.get_by_role("listitem")).to_have_text(
        [
            "game/hafen/ampel.gd",
            "game/hafen/boje.gd",
            "game/hafen/einfahrt.gd",
            "game/hafen/einfahrt.tscn",
            "game/hafen/kai.gd",
            "und 3 weitere",
        ]
    )
    page.locator("[data-person=mondhafen-industrie]").get_by_role("button").click()
    expect(shared).to_contain_text("Auch Grafik (leuchtturm) ändert gerade:")
    page.locator("[data-person=mondhafen-spiel]").get_by_role("button").click()
    expect(page.get_by_role("complementary", name="Kräne steuern")).to_be_visible()
    expect(shared).to_be_hidden()
    assert errors == []


COUNT_TONES = """
  window.tones = 0;
  const Real = AudioContext;
  window.AudioContext = class extends Real { constructor() { super(); window.tones += 1; } };
"""


def test_nobody_hears_a_tone_who_did_not_ask_for_it(
    page: Page, app: App, entries: Locator, errors: list[str]
) -> None:
    page.context.add_init_script(COUNT_TONES)
    page.goto(app.start("--vorfuehrung"))
    open_list(page)
    expect(entries.filter(has_text="Mehr als vier")).to_be_visible(timeout=20_000)
    page.wait_for_timeout(1_500)
    assert page.evaluate("tones") == 0
    assert errors == []


def test_a_tone_only_for_something_new_and_in_one_window_only(
    page: Page, app: App, listed: Locator, entries: Locator, errors: list[str]
) -> None:
    page.context.add_init_script(COUNT_TONES)
    url = app.start("--vorfuehrung")
    other = page.context.new_page()
    for each in (other, page):
        each.goto(url)
        open_list(each)
    choice = listed.get_by_role("group", name="Ton, wenn etwas dazukommt")
    expect(choice.get_by_role("radio", name="Aus")).to_be_checked()
    assert page.evaluate("tones") == 0
    # Wer ihn einschaltet, hört ihn einmal zur Probe.
    choice.get_by_text("An", exact=True).click()
    assert page.evaluate("tones") == 1
    # Er gilt für alle Fenster, zur Probe klingt nur dieses.
    expect(other.locator("#sound").get_by_role("radio", name="An")).to_be_checked()
    assert other.evaluate("tones") == 0
    # Nach zwölf Sekunden arbeiten mehr als vier zugleich.
    expect(entries.filter(has_text="Mehr als vier")).to_be_visible(timeout=20_000)
    page.wait_for_timeout(1_500)
    # Beide Fenster sehen es, eines davon klingt.
    expect(other.locator("#for-you-items").get_by_text("Mehr als vier")).to_be_visible()
    assert page.evaluate("tones") + other.evaluate("tones") == 2
    page.reload()
    open_list(page)
    expect(choice.get_by_role("radio", name="An")).to_be_checked()
    assert page.evaluate("tones") == 0
    assert errors == []


COLLECT_NOTICES = """
  window.notices = [];
  window.Notification = class extends EventTarget {
    static permission = "granted";
    constructor(title, options) {
      super();
      window.notices.push(Object.assign(this, { title, ...options }));
    }
    close() {}
  };
"""


def test_windows_tells_who_waits_while_the_user_is_elsewhere(
    page: Page, app: App, listed: Locator, errors: list[str]
) -> None:
    app.demo_at(52)
    page.add_init_script(COLLECT_NOTICES)
    # Ein anderes Programm liegt davor.
    page.add_init_script("document.hasFocus = () => false")
    arrived: list[dict[str, Any]] = []

    def quiet(state: dict[str, Any]) -> None:
        arrived[:] = state["fuer_dich"]
        state["fuer_dich"] = []
        state["einstellungen"] |= {"mitteilungen": True, "aenderung": 1}

    def everything_arrives(state: dict[str, Any]) -> None:
        state["fuer_dich"] = arrived
        state["zeit"] = (datetime.fromisoformat(state["zeit"]) + timedelta(minutes=1)).isoformat()

    pretend(page, app, quiet, everything_arrives)
    page.wait_for_function("() => notices.length >= 3")
    # Zwei Fragen am Board und eine Rückfrage. Ideen, Mediathek und die Warnung melden sich nicht.
    assert page.evaluate("notices.map(({ title }) => title)") == [
        "Mondhafen: Frage aus den Aufgaben",
        "Mondhafen: Frage aus den Aufgaben",
        "Grafik: Rückfrage",
    ]
    assert page.evaluate("new Set(notices.map(({ tag }) => tag)).size") == 3
    page.evaluate("notices[2].dispatchEvent(new Event('click'))")
    expect(page.locator("#card")).to_contain_text("Soll der Leuchtturm rot oder weiß werden?")
    expect(listed).to_be_hidden()
    assert errors == []


def usual(state: dict[str, Any]) -> None:
    assert len(state["fuer_dich"]) == 5


def nothing(state: dict[str, Any]) -> None:
    state["fuer_dich"] = []


def crowd(state: dict[str, Any]) -> None:
    """Viel und lang, auch ohne Stelle zum Trennen."""
    office = state["bueros"][0]
    office["personen"][0]["name"] = "Hafenverwaltungsgebäudeplanung und was sonst noch anfällt"
    office["name"] = "Mondhafen mit einem sehr langen Namen"
    for number in range(12):
        person = office["personen"][number % 2]
        entry = {
            "id": f"{number}",
            "art": ["frage", "freigabe", "warnung"][number % 3],
            "buero": office["id"],
            "person": person["id"],
            "text": "Darf ich E:/Erfunden/" + "sehrlangerordner" * 8 + " löschen?",
            "seit": state["zeit"],
            "vorschlag": "Schau nach." if number % 3 == 2 else None,
        }
        state["fuer_dich"].append(entry)


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(1280, 720), (1920, 1080)], ids=["klein", "groß"])
@pytest.mark.parametrize("change", [usual, nothing, crowd], ids=["üblich", "leer", "voll"])
def test_the_list_fits_and_can_be_read(
    page: Page,
    app: App,
    listed: Locator,
    entries: Locator,
    change: Change,
    size: tuple[int, int],
    theme: str,
) -> None:
    page.set_viewport_size({"width": size[0], "height": size[1]})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    app.demo_at(100)
    pretend(page, app, change)
    open_list(page)
    expect(listed).to_be_visible()
    if change is nothing:
        expect(listed).to_contain_text("Gerade wartet nichts auf dich.")
        expect(page).to_have_title("Officorama")
        expect(page.locator("#overview")).to_contain_text("Niemand wartet auf dich")
    assert page.evaluate(PROTRUDING) == []
    # Nichts ist zu einer Spalte aus Buchstaben geworden.
    height = (
        "entry.firstElementChild.offsetHeight"  # Darunter stehen Knöpfe, je nach Eintrag viele.
    )
    tallest = f"(entries) => Math.max(0, ...entries.map((entry) => {height}))"
    assert entries.evaluate_all(tallest) < 200
    result = Axe().run(page, context="header")  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()


def stays(state: dict[str, Any]) -> None:
    """Drei gehen zum Feierabend nicht, alle aus demselben Grund (TB-175)."""
    office = state["bueros"][0]
    why = sentence("fresh.why_dialog")
    names = sentence("evening.names", names="Spiel, Grafik", last="Performance")
    state["fuer_dich"] = [
        {
            "id": f"geht_nicht:{office['id']}:{why.key}:20261228T165000",
            "art": "warnung",
            "buero": office["id"],
            "person": None,
            "text": speaking(Language.GERMAN)(sentence("evening.staying", names=names, why=why)),
            "seit": state["zeit"],
            "vorschlag": None,
        }
    ]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_who_does_not_go_home_is_listed_with_the_way_by_hand(
    page: Page, app: App, listed: Locator, entries: Locator, theme: Any
) -> None:
    page.set_viewport_size({"width": 1280, "height": 720})
    page.emulate_media(color_scheme=theme)
    app.demo_at(100)
    pretend(page, app, stays)
    open_list(page)
    expect(entries).to_have_count(1)
    expect(entries).to_contain_text("Spiel, Grafik und Performance gehen nicht nach Hause")
    expect(entries).to_contain_text("tipp dort /exit und drück die Eingabetaste")
    expect(listed.get_by_role("button", name="Verstanden")).to_be_visible()
    assert page.evaluate(PROTRUDING) == []
