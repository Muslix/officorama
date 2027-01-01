"""Die Arbeitsregeln (Spec 6) an ihrer Tafel: der Nutzer legt eine an, und wer startet, nennt sie.
Wer arbeitet, erfährt jede Änderung, und die Leitung, wie viele zugleich arbeiten sollen."""

import re
import time
from collections.abc import Callable

import pytest
from playwright.sync_api import Locator, Page, expect

from officorama.board.application.board import Board
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.rule import Decision
from tests.acceptance.conftest import App, drawn
from tests.acceptance.test_dispatch import SWITCH, open_everyone, sign
from tests.acceptance.test_meeting_at_board import (
    GRAFIK,
    INDUSTRIE,
    Clock,
    boards,
    clock,
    entry_of,
)
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_panels import PROTRUDING

__all__ = ["boards", "clock"]

LEAD = Actor("mondhafen-leitung", "Leitung", "Leitung")
RULE = "Wer eine Karte abgibt, legt ein Bild dazu."
SUGGESTED = "spielt danach eine Entladung bei Sturm durch"


def opened(page: Page) -> Locator:
    page.get_by_role("button", name="Regeln", exact=True).click()
    part = page.locator("#rules")
    expect(part.get_by_role("heading", name="Arbeitsregeln")).to_be_in_viewport()
    return part


def listed(part: Locator, whom: str | None = None) -> Locator:
    """Die Regeln, die gelten, alle oder nur die einer Gruppe."""
    if whom is None:
        return part.locator(".valid > li")
    return part.get_by_role("list", name=whom, exact=True).locator(":scope > li")


def groups(part: Locator) -> Locator:
    return part.locator(".groups h3")


def test_who_starts_names_the_rule_and_the_lead_hears_the_number(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    page.goto(clock.url)
    part = opened(page)
    part.get_by_role("button", name="Neue Regel").click()
    part.get_by_role("textbox", name="Was gelten soll").fill(RULE)
    part.get_by_role("checkbox", name="Grafik").check()
    part.get_by_role("button", name="Anlegen").click()
    expect(groups(part)).to_have_text(["Für alle", "Grafik"])
    expect(listed(part, "Grafik").last).to_contain_text(RULE)
    expect(listed(part, "Grafik").last).to_contain_text("Von dir, seit")

    [board] = boards
    for actor, applies in ((GRAFIK, True), (INDUSTRIE, False)):
        assert (RULE in entry_of(board, actor)) is applies

    page.keyboard.press("Escape")
    open_everyone(page)
    choice = page.locator("#everyone-list .dispatch")
    choice.get_by_role("spinbutton", name="Höchstens zugleich").fill("2")
    choice.get_by_role("checkbox", name=SWITCH).check()
    page.keyboard.press("Escape")
    sign(page, LEAD.id)
    told = page.locator("#card").get_by_text("Zugleich arbeiten höchstens 2 Sitzungen")
    clock.runs_until(told)
    assert "Zugleich arbeiten höchstens 2 Sitzungen" in entry_of(board, LEAD)
    assert errors == []


def test_changed_ordered_ended_and_all_of_it_stays_readable(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    part = opened(page)
    expect(listed(part)).to_have_count(3)
    first = listed(part).first
    words = first.locator(".rule-text").inner_text()
    first.get_by_role("button", name=re.compile("weiter nach unten")).click()
    expect(listed(part).nth(1)).to_contain_text(words)

    row = listed(part).nth(1)
    row.get_by_role("button", name=re.compile("ändern$")).click()
    expect(row.get_by_role("textbox")).to_have_value(words)
    row.get_by_role("textbox").fill(RULE)
    row.get_by_role("button", name="Übernehmen").click()
    expect(row.locator(".rule-text")).to_have_text(RULE)
    row.get_by_text("Verlauf").click()
    expect(row.locator(".story")).to_contain_text(f"Vorher: {words}")

    row.get_by_role("button", name=re.compile("abschaffen$")).click()
    expect(listed(part)).to_have_count(2)
    part.get_by_text("Gilt nicht mehr", exact=True).click()
    expect(part.locator(".former")).to_contain_text(RULE)
    page.reload()
    expect(listed(opened(page))).to_have_count(2)
    assert errors == []


def test_what_changed_meanwhile_is_never_overwritten(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    """Das Formular ist offen, und die Regel ändert sich in einem anderen Fenster."""
    page.goto(clock.url)
    part = opened(page)
    row = listed(part).first
    old = row.locator(".rule-text").inner_text()
    row.get_by_role("button", name=re.compile("ändern$")).click()
    field, save = row.get_by_role("textbox"), row.get_by_role("button", name="Übernehmen")

    [board] = boards
    rule = board.guidelines.look("mondhafen").guidelines[0]
    board.guidelines.change("mondhafen", rule.number, RULE, rule.roles, rule.version, USER)
    expect(row.locator(".rule-text")).to_have_text(RULE)
    expect(field).to_have_value(old)
    for _ in range(2):
        save.click()
        expect(part.locator(".said")).to_contain_text("hat sich inzwischen geändert")
        expect(save).to_be_enabled()
    assert board.guidelines.look("mondhafen").guidelines[0].text == RULE
    expect(field).to_have_value(old)

    row.get_by_role("button", name=re.compile("ändern$")).click()
    expect(field).to_have_value(RULE)
    field.fill(f"{RULE} Und einen Satz.")
    save.click()
    expect(row.locator(".rule-text")).to_have_text(f"{RULE} Und einen Satz.")
    assert [each for each in errors if "409" not in each] == []


def test_what_the_lead_suggests_waits_for_a_yes(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(162))
    page.locator("#for-you").click()
    entry = page.locator("#for-you-items > li").filter(has_text=SUGGESTED)
    expect(entry).to_contain_text("Arbeitsregel, vorgeschlagen")
    expect(entry).to_contain_text("Für Spiel und Tester")
    expect(entry.locator(".text strong")).to_have_text("Sturmprobe:")
    entry.get_by_role("button", name="Ändern", exact=True).click()
    expect(entry.get_by_role("textbox")).to_have_value(re.compile(r"^\*\*Sturmprobe:\*\* Wer"))
    entry.locator(".go").click()
    part = page.locator("#rules")
    expect(part.locator(".proposed")).to_be_in_viewport()
    expect(part.locator(".proposed .rule-text strong")).to_have_text("Sturmprobe:")
    part.locator(".proposed").get_by_role("button", name="So machen", exact=True).click()
    expect(part.locator(".proposed")).to_be_hidden()
    expect(listed(part, "Spiel und Tester")).to_contain_text(SUGGESTED)
    assert errors == []


AMBER = (165, 93, 0)
"""`WAITING` aus `room/colours.mjs`, im Hellen."""

LOOK = """([left, top, width, height]) => {
  const canvas = document.querySelector("#office canvas");
  const ratio = canvas.width / canvas.clientWidth;
  const context = canvas.getContext("2d");
  const area = [left, top, width, height].map((each) => Math.round(each * ratio));
  const { data } = context.getImageData(...area);
  const points = [];
  for (let at = 0; at < data.length; at += 4) points.push([data[at], data[at + 1], data[at + 2]]);
  return points;
}"""


def on_the_wall(page: Page) -> tuple[int, int]:
    """Wie viele Punkte der Tafel im Raum dunkler sind als sie selbst und wie viele bernsteinfarben.

    Ein schmaler Streifen unter der Überschrift, der an keiner Stelle über die Tafel hinausragt."""
    heading = page.get_by_role("button", name="Regeln", exact=True)
    room, title = page.locator("#office canvas").bounding_box(), heading.bounding_box()
    assert room
    assert title
    wide = title["width"]
    left, top = title["x"] - room["x"] + 0.1 * wide, title["y"] - room["y"] + 0.85 * wide
    points = page.evaluate(LOOK, [left, top, 0.8 * wide, 0.65 * wide])
    amber = sum(all(abs(a - b) < 12 for a, b in zip(p, AMBER, strict=True)) for p in points)
    return sum(sum(point) < 600 for point in points) - amber, amber


def test_the_board_in_the_room_follows_the_rules_and_leads_to_them(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    """Ohne Neuladen: eine Regel mehr, ein Vorschlag der Leitung und das Ja des Nutzers."""
    page.set_viewport_size({"width": 1920, "height": 1080})
    page.goto(clock.url)
    drawn(page)
    heading = page.get_by_role("button", name="Regeln", exact=True)
    expect(heading).to_have_attribute("title", "Alle Arbeitsregeln lesen")

    def becomes(changed: Callable[[tuple[int, int]], bool]) -> tuple[int, int]:
        end = time.monotonic() + 8
        while not changed(seen := on_the_wall(page)):
            assert time.monotonic() < end, seen
            page.wait_for_timeout(50)
        return seen

    dark, amber = becomes(lambda seen: seen[0] > 0)
    assert amber == 0
    [board] = boards
    for number in range(4):
        board.guidelines.add("mondhafen", f"Regel {number}", (), USER)
    more, _ = becomes(lambda seen: seen[0] > dark)

    board.guidelines.add("mondhafen", RULE, (), LEAD)
    expect(heading).to_have_attribute("title", re.compile("1 Vorschlag wartet auf dich$"))
    becomes(lambda seen: seen[1] > 20)

    heading.focus()
    page.keyboard.press("Enter")
    part = page.locator("#rules")
    expect(part).to_be_focused()
    expect(part.get_by_role("heading", name="Arbeitsregeln")).to_be_in_viewport()
    part.locator(".proposed").get_by_role("button", name="So machen", exact=True).click()
    expect(part.locator(".proposed")).to_be_hidden()
    page.keyboard.press("Escape")
    expect(heading).to_be_focused()
    expect(heading).to_have_attribute("title", "Alle Arbeitsregeln lesen")
    becomes(lambda seen: seen[1] == 0 and seen[0] > more)
    assert errors == []


MARKED = "**Melden:** Erst `npm test`, *dann* schreiben:\n- was fehlt\n- wer es **braucht**"
HTML = "<b>Nie</b> auf main <img src=x onerror=alert(1)>"


def test_a_rule_reads_as_it_is_meant_and_stays_as_it_was_written(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    [board] = boards
    for text in (MARKED, HTML):
        board.guidelines.add("mondhafen", text, (), USER)
    page.goto(clock.url)
    part = opened(page)
    ours = listed(part, "Für alle")
    plain, marked, nasty = ours.first, ours.nth(2), ours.nth(3)
    expect(plain.locator(".rule-text > p")).to_have_count(1)
    expect(plain.locator(".rule-text p *")).to_have_count(0)
    wording = marked.locator(".rule-text")
    expect(wording.locator("strong").first).to_have_text("Melden:")
    expect(wording.locator("code")).to_have_text("npm test")
    expect(wording.locator("em")).to_have_text("dann")
    expect(wording.locator("li")).to_have_text(["was fehlt", "wer es braucht"])
    expect(wording).not_to_contain_text("*")
    expect(nasty.locator(".rule-text")).to_have_text(HTML)
    expect(nasty.locator(".rule-text :is(b, img)")).to_have_count(0)

    # Im Feld stehen die Zeichen, und wer nichts ändert, ändert nichts.
    marked.get_by_role("button", name=re.compile("^„Melden: Erst npm test.*ändern$")).click()
    expect(marked.get_by_role("textbox")).to_have_value(MARKED)
    marked.get_by_role("button", name="Übernehmen").click()
    expect(marked.locator("form")).to_be_hidden()
    assert MARKED in [each.text for each in board.guidelines.look("mondhafen").guidelines]
    assert MARKED in entry_of(board, LEAD)

    # Auch, wenn sie nicht mehr gilt.
    marked.get_by_role("button", name=re.compile("abschaffen$")).click()
    part.get_by_text("Gilt nicht mehr", exact=True).click()
    expect(part.locator(".former .rule-text strong").first).to_have_text("Melden:")
    assert errors == []


def reach(page: Page, target: Locator) -> None:
    """Nur mit der Tabulatortaste dorthin."""
    for _ in range(150):
        if target.evaluate("node => node === document.activeElement"):
            return
        page.keyboard.press("Tab")
    raise AssertionError(target)


def press(page: Page, target: Locator, key: str = "Enter") -> None:
    reach(page, target)
    page.keyboard.press(key)


def focus_is_on(page: Page, name: str) -> None:
    expect(page.locator(":focus")).to_have_accessible_name(re.compile(name))


def test_all_of_it_works_with_the_keyboard_alone(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    [board] = boards
    board.guidelines.add("mondhafen", "Abends aufräumen.", (), LEAD)
    page.goto(clock.url)
    press(page, page.get_by_role("button", name="Regeln", exact=True))
    part = page.locator("#rules")
    expect(part).to_be_focused()

    # Anlegen
    press(page, part.get_by_role("button", name="Neue Regel"))
    page.keyboard.type(RULE)
    press(page, part.get_by_role("button", name="Anlegen"))
    ours = listed(part, "Für alle")
    expect(ours).to_have_count(3)
    expect(ours.last).to_contain_text(RULE)

    # Verschieben, bis es nicht weitergeht: Der Fokus bleibt an der Regel, auch am Rand.
    press(page, ours.last.get_by_role("button", name=re.compile("nach oben$")))
    expect(ours.nth(1)).to_contain_text(RULE)
    focus_is_on(page, f"{RULE}“ weiter nach oben")
    page.keyboard.press("Enter")
    expect(ours.first).to_contain_text(RULE)
    focus_is_on(page, f"{RULE}“ weiter nach unten")
    expect(ours.first.get_by_role("button", name=re.compile("nach oben$"))).to_be_disabled()
    expect(ours.last.get_by_role("button", name=re.compile("nach unten$"))).to_be_disabled()
    drawing = listed(part, "Grafik")
    for way in ("oben", "unten"):
        expect(drawing.get_by_role("button", name=re.compile(f"nach {way}$"))).to_be_disabled()
    assert board.guidelines.look("mondhafen").listed[0].text == RULE

    # Ändern
    press(page, ours.first.get_by_role("button", name=re.compile("ändern$")))
    page.keyboard.press("End")
    page.keyboard.type(" Immer.")
    press(page, ours.first.get_by_role("button", name="Übernehmen"))
    expect(ours.first.locator(".rule-text")).to_have_text(f"{RULE} Immer.")
    focus_is_on(page, "ändern$")

    # Abschaffen
    press(page, ours.first.get_by_role("button", name=re.compile("abschaffen$")))
    expect(ours).to_have_count(2)
    expect(part.get_by_role("button", name="Neue Regel")).to_be_focused()

    # Über den Vorschlag entscheiden
    press(page, part.locator(".proposed").get_by_role("button", name="So machen"))
    expect(part.locator(".proposed")).to_be_hidden()
    expect(part).to_be_focused()
    expect(ours.last).to_contain_text("Abends aufräumen.")

    # Zuletzt, was noch in den Dateien steht
    press(page, part.get_by_role("button", name="Aufs Board holen"))
    bringing = page.locator("#bringing")
    expect(bringing).to_be_focused()
    before = len(board.guidelines.look("mondhafen").listed)
    press(page, bringing.locator(".main-button"))
    expect(part).to_be_focused()
    expect(part.locator("> .body > .said")).to_contain_text("Übernommen")
    assert len(board.guidelines.look("mondhafen").listed) > before
    page.keyboard.press("Escape")
    expect(part).to_be_hidden()
    expect(page.get_by_role("button", name="Regeln", exact=True)).to_be_focused()
    assert errors == []


TYPED = "Erst nachsehen, dann malen"


def test_what_is_half_written_survives_every_change_of_the_board(
    page: Page, clock: Clock, boards: list[Board], errors: list[str]
) -> None:
    [board] = boards
    page.goto(clock.url)
    part = opened(page)
    listed(part, "Grafik").get_by_role("button", name=re.compile("ändern$")).click()
    field = part.locator(".valid form:visible").get_by_role("textbox")
    field.fill(TYPED)

    # Die Regel gilt jetzt für andere: Sie zieht um, und wer schreibt, schreibt weiter.
    rule = board.guidelines.look("mondhafen").guidelines[2]
    board.guidelines.change("mondhafen", rule.number, rule.text, (), rule.version, USER)
    expect(listed(part, "Für alle")).to_have_count(3)
    expect(groups(part)).to_have_text(["Für alle"])
    expect(field).to_be_focused()
    page.keyboard.type("!")
    expect(field).to_have_value(f"{TYPED}!")

    # Es gibt sie nicht mehr: Der Text steht jetzt bei „Neue Regel“.
    board.guidelines.decide("mondhafen", rule.number, Decision.DROP, USER)
    expect(listed(part)).to_have_count(2)
    fresh = part.locator(".writing").first.get_by_role("textbox")
    expect(fresh).to_have_value(f"{TYPED}!")
    expect(fresh).to_be_focused()
    expect(part.locator("> .body > .said")).to_contain_text("Dein Text steht jetzt")

    # Dasselbe bei einem Vorschlag, über den er anderswo entschied. Beides bleibt.
    made = board.guidelines.add("mondhafen", "Abends aufräumen.", (), LEAD)
    proposed = part.locator(".proposed")
    proposed.get_by_role("button", name="Ändern", exact=True).click()
    proposed.get_by_role("textbox").fill("Abends gemeinsam aufräumen.")
    board.guidelines.decide("mondhafen", made.number, Decision.DECLINE, USER)
    expect(proposed).to_be_hidden()
    expect(fresh).to_have_value(f"{TYPED}!\n\nAbends gemeinsam aufräumen.")

    # Auch wer zwischendurch in den Raum sieht, findet es wieder.
    part.locator(".shut").click()
    expect(opened(page).locator(".writing").first.get_by_role("textbox")).to_have_value(
        re.compile(TYPED)
    )
    assert errors == []


def test_the_team_only_points_to_the_board(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="Team", exact=True).click()
    crew = page.locator("#crew")
    line = crew.locator(".rules-line")
    expect(line).to_be_in_viewport()
    expect(line).to_contain_text("3 Arbeitsregeln hängen an der Tafel.")
    expect(crew).not_to_contain_text("Jede Karte bekommt einen eigenen Branch")
    line.get_by_role("button", name="Zur Tafel").click()
    expect(crew).to_be_hidden()
    expect(listed(page.locator("#rules"))).to_have_count(3)
    assert errors == []


CUT = """(roll) => {
  const edge = roll.getBoundingClientRect();
  return [...roll.querySelectorAll(".rule-text, .rule-text *")].filter((node) => {
    const box = node.getBoundingClientRect();
    return node.scrollWidth > node.clientWidth + 1 && getComputedStyle(node).display !== "inline"
      || box.left < edge.left || box.right > edge.right;
  }).map((node) => node.textContent);
}"""


@SIZES
def test_sixty_rules_stay_readable_and_say_whom_they_are_for(
    page: Page, clock: Clock, boards: list[Board], errors: list[str], width: int, height: int
) -> None:
    [board] = boards
    whom: tuple[tuple[str, ...], ...] = ((), ("Grafik",), ("Leitung", "Grafik"))
    for number in range(57):
        words = f"Regel {number}: {RULE} " + "Sie gilt am Kai. " * (number % 9)
        board.guidelines.add("mondhafen", words, whom[number % 3], USER)
    page.set_viewport_size({"width": width, "height": height})
    page.goto(clock.url)
    part = opened(page)
    expect(listed(part)).to_have_count(60)
    expect(groups(part)).to_have_text(["Für alle", "Grafik", "Leitung und Grafik"])
    roll = part.locator(".roll")
    assert roll.evaluate(CUT) == []
    for name in ("Für alle", "Grafik", "Leitung und Grafik"):
        rows = listed(part, name)
        for row in (rows.nth(5), rows.last):
            row.scroll_into_view_if_needed()
            heading = part.get_by_role("heading", name=name, exact=True)
            expect(heading).to_be_in_viewport(ratio=1)
    assert errors == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_everything_fits_and_everybody_can_use_it(
    page: Page, app: App, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(162))
    part = opened(page)
    part.locator(".proposed").get_by_role("button", name="Ändern", exact=True).click()
    part.get_by_role("button", name="Neue Regel").click()
    part.get_by_role("textbox", name="Was gelten soll").first.fill("Hafenkranführer" * 40)
    part.get_by_role("button", name="Anlegen").click()
    expect(listed(part)).to_have_count(4)
    listed(part).first.get_by_role("button", name=re.compile("ändern$")).click()
    listed(part).nth(1).get_by_text("Verlauf").click()
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)
