"""Tagesverlauf (T), Suche und der Streifen „Während du weg warst“."""

import re
from itertools import pairwise
from pathlib import Path

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_language import choose
from tests.acceptance.test_panels import LONG_TEXT, LONG_WORD, exaggerate
from tests.acceptance.test_reading import told

PROTRUDING = (Path(__file__).parent / "protruding.js").read_text(encoding="utf-8")
AWAY = "2026-12-28T14:30:00+01:00"
# Je Spalte des Streifens ihre Höhe und je Eintrag Anfang, Ende, eigene Höhe und die des Inhalts.
ENTRIES = """lists => lists.map((list) => {
  const { top, height } = list.getBoundingClientRect();
  const rows = [...list.querySelectorAll("button")].map((entry) => {
    const box = entry.getBoundingClientRect();
    const [own, content] = [entry.clientHeight, entry.scrollHeight];
    return { top: box.top - top, bottom: box.bottom - top, own, content };
  });
  return { height, rows };
})"""


@pytest.fixture
def day(page: Page) -> Locator:
    return page.locator("#day")


def leave_at(page: Page, time: str) -> None:
    """Als hätte der Nutzer die Seite zuletzt um diese Zeit gesehen."""
    page.add_init_script(
        f"localStorage.getItem('zuletzt-da') ?? localStorage.setItem('zuletzt-da', '{time}')"
    )


def open_day(page: Page, app: App) -> None:
    page.goto(app.demo_at(120))
    expect(page.locator("#clock")).to_have_text("16:00 Uhr")  # Vorher gilt keine Taste.
    page.keyboard.press("t")
    expect(page.locator("#day .line").first).to_be_visible()


def names(day: Locator) -> Locator:
    return day.locator(".line").locator("button.name:visible, span.name:visible")


def test_today_has_a_band_for_everybody_with_what_happened(
    page: Page, app: App, day: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(120))
    page.get_by_role("button", name="Tagesverlauf").click()
    expect(day).to_be_focused()
    expect(day.locator(".date")).to_have_text("Montag, 28. Dezemberheute")
    expect(names(day)).to_have_text(
        [
            "Team",
            "Sophie",
            "Kevin",
            "Greta",
            "Jonas",
            "Nia",
            "Walter",
        ]
    )
    expect(
        day.get_by_role("img", name=re.compile("^Greta: arbeitet .*, wartet auf dich"))
    ).to_be_visible()
    for sign in (
        "Commit von Sophie",
        "Zusammenfassung 4 des Kontexts",
        "angehalten bis",
        "Das Meeting beginnt",
        "Walter an",
    ):
        expect(day.get_by_role("button", name=re.compile(sign)).first).to_be_visible()

    # Zeichen über dem Band, Nachrichten darunter.
    line = day.locator(".line", has_text="Kevin")
    above, band, below = (
        line.locator(part).bounding_box() for part in (".signs", ".band", ".messages")
    )
    assert above
    assert band
    assert below
    assert above["y"] + above["height"] <= band["y"]
    assert band["y"] + band["height"] <= below["y"]

    tip = day.locator(".tip")
    day.get_by_role("button", name=re.compile("Greifer des Krans")).hover()
    expect(tip).to_have_text(re.compile(r"^14:54 Commit von Kevin: Greifer des Krans"))
    day.get_by_role("img", name=re.compile("^Walter")).hover(position={"x": 200, "y": 6})
    expect(tip).to_contain_text(re.compile(r"\d\d:\d\d bis \d\d:\d\d Uhr arbeitet, "))

    day.get_by_role("button", name="Greta", exact=True).click()
    expect(page.locator("#card")).to_be_visible()
    expect(day).to_be_visible()
    page.keyboard.press("Escape")
    page.keyboard.press("t")
    expect(day).to_be_hidden()
    assert errors == []


def test_the_arrow_keys_go_from_mark_to_mark(page: Page, app: App, day: Locator) -> None:
    open_day(page, app)
    first = day.get_by_role("button", name=re.compile("Zusammenfassung 4"))
    first.focus()
    page.keyboard.press("ArrowRight")
    expect(day.locator(".sign:focus")).to_have_accessible_name(re.compile("Greifer des Krans"))
    expect(day.locator(".tip")).to_contain_text("Greifer des Krans")
    page.keyboard.press("ArrowLeft")
    expect(first).to_be_focused()


def test_a_day_with_a_gap_and_a_day_without_data(
    page: Page, app: App, day: Locator, errors: list[str]
) -> None:
    open_day(page, app)
    back = day.get_by_role("button", name="Einen Tag zurück")
    on = day.get_by_role("button", name="Einen Tag vor")
    expect(on).to_be_disabled()
    expect(day.locator(".plot .gap")).to_have_count(0)

    back.click()
    expect(day.locator(".date")).to_have_text("Sonntag, 27. Dezembergestern")
    gap = day.locator(".plot .gap").first
    expect(gap).to_be_visible()
    # 14:39 bis 15:15 Uhr von drei Stunden: ein Fünftel der Breite, und dort arbeitet niemand.
    hole, field = gap.bounding_box(), day.locator(".under").bounding_box()
    assert hole
    assert field
    assert hole["width"] / field["width"] == pytest.approx(0.2, abs=0.02)
    band = day.get_by_role("img", name=re.compile("^Sophie"))
    whole = band.bounding_box()
    assert whole
    band.hover(position={"x": hole["x"] + hole["width"] / 2 - whole["x"], "y": 6})
    expect(day.locator(".tip")).to_be_hidden()

    back.click()
    expect(day.locator(".date")).to_have_text("Samstag, 26. Dezember")
    expect(
        day.get_by_text("Für diesen Tag ist nichts aufgezeichnet: Das Büro war zu.")
    ).to_be_visible()
    expect(day.locator(".line:visible")).to_have_count(0)

    back.click()
    expect(day.locator(".line").first).to_be_visible()
    expect(back).to_be_disabled()  # Davor gab es das Büro noch nicht.
    day.get_by_role("button", name="Zurück zu heute").click()
    expect(day.locator(".date")).to_contain_text("heute")
    assert errors == []


def test_the_search_leads_to_the_day_and_the_message(
    page: Page, app: App, day: Locator, errors: list[str]
) -> None:
    open_day(page, app)
    search = day.get_by_role("searchbox")
    search.fill("kiste fallen")
    hits = day.locator(".hit")
    # Heute und am 25. Dezember. Gestern war das Büro um diese Zeit zu.
    expect(hits).to_have_count(2)
    expect(hits.first).to_contain_text("28.12. 14:52")
    hits.last.get_by_role("button", name="25.12.").click()
    expect(day.locator(".date")).to_contain_text("Freitag, 25. Dezember")
    expect(day.locator(".sign:focus")).to_have_accessible_name(re.compile("Kiste fallen"))
    expect(day.locator(".tip")).to_contain_text("Kiste fallen")

    search.fill("Seeungeheuer")
    expect(day.get_by_text("Nichts gefunden.")).to_be_visible()
    search.press("Escape")
    expect(day.locator(".line").first).to_be_visible()
    search.press("Escape")
    expect(day).to_be_hidden()
    assert errors == []


@pytest.mark.parametrize(("width", "height"), [(1600, 900), (1280, 720)])
@pytest.mark.parametrize("back", [0, 3])
def test_a_long_message_unfolds_with_the_mouse(
    page: Page, app: App, day: Locator, errors: list[str], back: int, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    open_day(page, app)
    for _ in range(back):
        day.get_by_role("button", name="Einen Tag zurück").click()
    mark = day.locator(".sign").and_(page.get_by_role("button", name=re.compile("Kiste fallen")))
    mark.click()
    tip = day.locator(".tip")
    head = tip.get_by_role("button", name=re.compile("Nach dem Laden"))
    whole = tip.locator(".fold .whole")
    expect(head).to_have_attribute("aria-expanded", "false")
    assert [url for url in asked if "/nachrichten/" in url] == []
    head.click()
    expect(whole).to_be_visible()
    text = told()
    assert len(text) >= 1500
    assert "\n\n" in text
    assert whole.inner_text() == text
    assert len([url for url in asked if "/nachrichten/" in url]) == 1
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    # Er beginnt oben, liegt ganz in der Ansicht und lässt sich bis zum Ende rollen.
    expect(tip.get_by_role("button", expanded=True)).to_be_in_viewport()
    inner, outer = tip.bounding_box(), day.bounding_box()
    assert inner
    assert outer
    assert inner["y"] >= outer["y"]
    assert inner["y"] + inner["height"] <= outer["y"] + outer["height"]
    tip.hover()
    for _ in range(40):
        page.mouse.wheel(0, 100)
    expect(tip).to_be_visible()
    assert tip.evaluate("(tip) => tip.scrollHeight - tip.clientHeight - tip.scrollTop") <= 1
    whole.click(position={"x": 60, "y": whole.bounding_box()["height"] - 10})  # pyright: ignore[reportOptionalSubscript]
    expect(whole).to_be_hidden()
    expect(tip).to_be_visible()
    # Daneben gedrückt, ist es weg, und beim nächsten Mal wieder zugeklappt.
    head.click()
    expect(whole).to_be_visible()
    day.locator(".legend").click()
    expect(tip).to_be_hidden()
    mark.click()
    expect(head).to_have_attribute("aria-expanded", "false")
    assert errors == []


def test_a_long_message_unfolds_with_the_keyboard(
    page: Page, app: App, day: Locator, errors: list[str]
) -> None:
    open_day(page, app)
    mark = day.locator(".sign").and_(page.get_by_role("button", name=re.compile("Kiste fallen")))
    mark.focus()
    page.keyboard.press("Enter")
    tip = day.locator(".tip")
    whole = tip.locator(".fold .whole")
    head = tip.locator(".unfold")
    expect(head).to_be_focused()
    expect(whole).to_be_hidden()
    page.keyboard.press("Enter")
    expect(whole).to_be_visible()
    assert whole.inner_text() == told()
    page.keyboard.press("Enter")
    expect(whole).to_be_hidden()
    expect(head).to_be_focused()
    # Zurück zur Marke, erst danach schließt `Esc` die Ansicht.
    page.keyboard.press("Escape")
    expect(mark).to_be_focused()
    expect(day).to_be_visible()
    page.keyboard.press("Escape")
    expect(day).to_be_hidden()
    assert errors == []


def test_a_hit_unfolds_and_stays_open_while_more_is_typed(
    page: Page, app: App, day: Locator, errors: list[str]
) -> None:
    open_day(page, app)
    search = day.get_by_role("searchbox")
    search.fill("kiste")
    hits = day.locator(".hit")
    message = hits.filter(has_text="Nach dem Laden").first
    head, whole = message.locator(".unfold"), message.locator(".whole")
    # Wo nichts fehlt, gibt es nichts aufzuklappen.
    short = hits.filter(has_text="Der Kran hält die Kiste jetzt.").first
    expect(short).to_be_visible()
    expect(short.locator(".unfold")).to_have_count(0)
    head.focus()
    page.keyboard.press("Enter")
    expect(whole).to_be_visible()
    assert whole.inner_text() == told()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    search.fill("kiste fallen")
    expect(hits).to_have_count(2)
    expect(whole).to_be_visible()
    head.click()
    expect(whole).to_be_hidden()
    assert errors == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_of_a_message_that_is_gone_the_beginning_stays(
    page: Page, app: App, day: Locator, theme: str
) -> None:
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    open_day(page, app)
    sentence = "Mehr ist davon nicht zu finden, nur dieser Anfang ist gespeichert."
    page.route(
        "**/api/verlauf/nachrichten/*",
        lambda route: route.fulfill(status=404, json={"detail": sentence}),
    )
    day.get_by_role("button", name=re.compile("Kiste fallen")).click()
    tip = day.locator(".tip")
    head = tip.locator(".unfold")
    head.click()
    expect(tip.get_by_role("status")).to_have_text(sentence)
    expect(head).to_contain_text("Nach dem Laden")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()


def test_the_text_of_a_message_is_never_html(
    page: Page, app: App, day: Locator, errors: list[str]
) -> None:
    evil = "<img src=/boese.png onerror=\"document.title='boese'\">\n\n<b>fett</b> " * 9
    asked: list[str] = []
    page.on("request", lambda request: asked.append(request.url))
    page.route("**/api/verlauf/nachrichten/*", lambda route: route.fulfill(json={"text": evil}))
    open_day(page, app)
    day.get_by_role("button", name=re.compile("Kiste fallen")).click()
    tip = day.locator(".tip")
    tip.locator(".unfold").click()
    whole = tip.locator(".fold .whole")
    expect(whole).to_be_visible()
    assert whole.text_content() == evil
    assert whole.locator("*").count() == 0
    assert "boese" not in page.title()
    assert [url for url in asked if "boese" in url] == []
    assert errors == []


def test_in_front_of_the_building_all_offices_are_there(page: Page, app: App, day: Locator) -> None:
    open_day(page, app)
    page.locator("#building-tab").click()
    expect(day).to_be_hidden()
    page.keyboard.press("t")
    expect(day.locator("h3")).to_have_text(["Mondhafen", "Vereinsseite"])


def test_after_a_break_it_says_what_happened_meanwhile(
    page: Page, app: App, errors: list[str]
) -> None:
    leave_at(page, AWAY)
    page.goto(app.demo_at(120))
    strip = page.get_by_role("region", name="Während du weg warst")
    expect(strip).to_contain_text("seit 14:30 Uhr, 1\u00a0h 30\u00a0min")
    expect(strip.get_by_role("list", name="3 Aufgaben fertig")).to_contain_text(
        "Der Kran hält die Kiste auch über dem Wasser"
    )
    expect(strip.get_by_role("list", name="1 neue Frage an dich")).to_contain_text("Bootshaus")
    warnings = strip.get_by_role("list", name="4 Warnungen").get_by_role("listitem")
    expect(warnings.filter(has_text="Der PC ist fast voll")).to_contain_text("erledigt")
    expect(warnings.filter(has_text="Dreht sich im Kreis")).to_contain_text("erledigt")
    expect(warnings.filter(has_text="dieselben Dateien")).to_contain_text("erledigt")
    expect(warnings.filter(has_text="Abgerissen")).not_to_contain_text("erledigt")
    expect(strip).to_contain_text(re.compile(r"Verbrauch seitdem: [\d,]+\s(Mio|Tsd)\."))
    # Er liegt nicht über dem Raum.
    above, room = strip.bounding_box(), page.locator("#office").bounding_box()
    assert above
    assert room
    assert above["y"] + above["height"] <= room["y"]

    strip.get_by_role("button", name=re.compile("Bootshaus")).click()
    expect(page.get_by_role("heading", name="Vereinsseite")).to_be_visible()
    expect(page.locator("#card")).to_be_visible()

    page.reload()
    expect(strip).to_be_visible()  # Noch nicht gelesen.
    strip.get_by_role("button", name="Tagesverlauf").click()
    expect(page.locator("#day")).to_be_visible()
    strip.get_by_role("button", name="Verstanden").click()
    expect(strip).to_be_hidden()
    page.reload()
    expect(page.locator("#clock")).to_have_text("16:00 Uhr")
    expect(strip).to_be_hidden()
    assert errors == []


@pytest.mark.parametrize("time", ["2026-12-28T15:45:00+01:00", "2026-12-29T09:00:00+01:00"])
def test_after_a_short_break_it_says_nothing(page: Page, app: App, time: str) -> None:
    leave_at(page, time)
    page.goto(app.demo_at(120))
    expect(page.locator("[data-person]")).to_have_count(6)
    expect(page.locator("#absence")).to_be_hidden()


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_nothing_protrudes_and_axe_has_no_complaint(
    page: Page, app: App, day: Locator, theme: str, width: int, height: int
) -> None:
    def check() -> None:
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    leave_at(page, AWAY)
    page.goto(app.demo_at(120))
    expect(page.locator("#absence .news").first).to_be_visible()
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    check()
    page.keyboard.press("t")
    expect(day.locator(".line").first).to_be_visible()
    check()
    page.get_by_role("button", name="Verstanden").click()
    day.get_by_role("button", name="Einen Tag zurück").click()
    expect(day.locator(".plot .gap").first).to_be_visible()
    signs = day.locator(".sign")
    for sign in (signs.first, signs.last):  # Links und rechts am Rand.
        sign.click()
        expect(day.locator(".tip")).to_be_visible()
        check()
    day.get_by_role("searchbox").fill("kiste fallen")
    day.locator(".hit .unfold").first.click()
    expect(day.locator(".hit .unfolded .whole")).to_be_visible()
    check()
    day.get_by_role("searchbox").fill("kran")
    day.locator(".hit").first.hover()  # Auch hinterlegt bleibt die ruhige Schrift lesbar.
    check()


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_no_entry_of_the_strip_lies_on_the_next(
    page: Page, app: App, theme: str, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    leave_at(page, AWAY)
    page.goto(app.demo_at(120))
    expect(page.locator("#absence li")).to_have_count(8)
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    columns = page.locator("#absence ul").evaluate_all(ENTRIES)
    assert [len(column["rows"]) for column in columns] == [3, 1, 4]
    for column in columns:
        rows = column["rows"]
        for row in rows:
            assert row["own"] >= row["content"] > 0, column
        for above, below in pairwise(rows):
            assert below["top"] >= above["bottom"] - 0.5, column
        # Zwei stehen ganz da. Passt der dritte nicht mehr, ist er angeschnitten zu sehen, und wer
        # rollt, findet die übrigen.
        assert all(row["bottom"] <= column["height"] + 0.5 for row in rows[:2]), column
        assert all(row["top"] + 12 <= column["height"] for row in rows[2:3]), column


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_the_day_and_the_strip_speak_english_too(
    page: Page, app: App, day: Locator, errors: list[str], width: int, height: int
) -> None:
    def check() -> None:
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
        assert result.violations_count == 0, result.generate_report()

    page.set_viewport_size({"width": width, "height": height})
    leave_at(page, AWAY)
    page.goto(app.demo_at(120))
    expect(page.get_by_role("region", name="Während du weg warst")).to_be_visible()
    choose(page, "EN")
    strip = page.get_by_role("region", name="While you were away")
    expect(strip).to_contain_text("since 14:30, 1\u00a0h 30\u00a0min")
    expect(strip.get_by_role("list", name="3 tasks done")).to_contain_text("Der Kran hält")
    expect(strip).to_contain_text("Usage since then:")

    # Zum ersten Mal geöffnet, nachdem die Sprache gewechselt hat.
    page.get_by_role("button", name="Timeline").first.click()
    expect(day.locator(".date")).to_have_text("Monday 28 Decembertoday")
    expect(day.locator(".legend")).to_contain_text("Context summary")
    expect(day.get_by_role("button", name=re.compile("context summary 4")).first).to_be_visible()
    check()
    strip.get_by_role("button", name="Got it").click()
    day.get_by_role("searchbox", name="Search the messages").fill("kiste fallen")
    expect(day.locator(".hit").first).to_contain_text("28 Dec, 14:52")
    check()

    # Offen umgeschaltet, steht alles gleich auf Deutsch da, auch die Treffer.
    choose(page, "DE")
    expect(day.locator(".hit").first).to_contain_text("28.12. 14:52")
    expect(day.get_by_placeholder("Nachrichten und Commits")).to_be_visible()
    assert errors == []


def crowded(route: Route) -> None:
    """Ein Tag mit vierzehn Personen, langen Namen und Marken bis zum letzten Augenblick."""
    day = route.fetch().json()
    office = day["bueros"][0]
    [first, *_] = office["personen"]
    office["personen"] = [first | {"id": f"p{number}"} for number in range(14)]
    begin = day["aufgezeichnet"][0]["von"][:11]
    commit = {"art": "commit", "person": "p1", "text": LONG_TEXT}
    message = {"art": "nachricht", "von": "p1", "an": "fort", "text": LONG_TEXT, "gekuerzt": True}
    office["marken"] = [
        each | {"id": f"{minute}", "zeit": f"{begin}{14 + minute // 60}:{minute % 60:02}:00+01:00"}
        for minute in range(181)
        for each in (commit, message)
    ]
    day["namen"] = {f"p{number}": LONG_WORD for number in range(14)}
    route.fulfill(json=day)


def eventful(route: Route) -> None:
    absence = route.fetch().json()
    for kind in ("fertig", "fragen", "warnungen"):
        [entry, *_] = absence[kind]
        texts = {key: LONG_TEXT for key in ("titel", "text") if key in entry}
        absence[kind] = [entry | texts | {"person": f"p{number}"} for number in range(12)]
    absence["verbrauch"] = {"gewichtet": 999_900_000_000, "antworten": 999_999}
    route.fulfill(json=absence)


@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_nothing_protrudes_however_much_happened(
    page: Page, app: App, day: Locator, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    leave_at(page, AWAY)
    page.route("**/api/verlauf?*", crowded)
    page.route("**/api/abwesenheit?*", eventful)
    app.demo_at(120)
    pretend(page, app, exaggerate)
    expect(page.locator("#absence .news")).to_have_count(36)
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("t")
    expect(day.locator(".line")).to_have_count(14)
    page.route(
        "**/api/verlauf/nachrichten/*",
        lambda route: route.fulfill(json={"text": f"{LONG_TEXT}\n\n" * 20 + LONG_WORD * 9}),
    )
    last = day.locator(".sign").last
    last.click()
    expect(day.locator(".tip")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    day.locator(".tip .unfold").last.click()
    expect(day.locator(".tip .unfolded")).to_be_visible()
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
