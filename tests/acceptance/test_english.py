"""Die englische Vorführung: In keiner Ansicht steht noch ein deutscher Text des Programms.

Gesucht wird im ganzen Dokument, auch in Versteckten, in Tooltips und in dem, was nur
Bildschirmleser hören.
"""

import json
import re
from collections.abc import Iterator
from functools import cache
from pathlib import Path
from typing import cast

import pytest
from playwright.sync_api import Locator, Page, expect

from officorama.buero.adapters.demo import SCRIPT
from tests.acceptance.conftest import App
from tests.acceptance.test_panels import PROTRUDING, sign

SIZES = pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
SOURCES = Path(__file__).parents[2] / "src" / "officorama"
CATALOGUES = (
    SOURCES / "buero" / "adapters" / "static" / "texts",
    SOURCES / "shared" / "texts",
)
WORDS_TO_SEARCH = 3
"""Ab so vielen Wörtern suchen wir einen Text auch mitten in einem anderen. Einzelne Wörter wie
„Last“ gibt es auf Englisch auch."""
TEXTS = r"""() => {
  const found = new Set([document.title]);
  const nodes = document.createTreeWalker(document.documentElement, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT);
  while (nodes.nextNode()) {
    const node = nodes.currentNode;
    if (node.nodeType === Node.TEXT_NODE) {
      if (!node.parentElement.closest("script, style")) found.add(node.data);
    } else for (const name of ["title", "aria-label", "placeholder", "alt", "aria-description", "aria-valuetext"]) {
      found.add(node.getAttribute(name) ?? "");
    }
  }
  return [...found].map((text) => text.replace(/\s+/g, " ").trim()).filter(Boolean);
}"""  # noqa: E501 (JavaScript)


def entries(language: str) -> Iterator[str]:
    for folder in CATALOGUES:
        catalogue = json.loads((folder / f"{language}.json").read_text(encoding="utf-8"))
        for entry in cast("dict[str, str | dict[str, str]]", catalogue).values():
            yield from entry.values() if isinstance(entry, dict) else (entry,)


@cache
def german() -> tuple[tuple[str, re.Pattern[str]], ...]:
    """Jeder deutsche Text, der auf Englisch anders heißt, mit Platz für seine Werte."""
    people = json.loads(SCRIPT.with_suffix(".en.json").read_text(encoding="utf-8"))
    found: list[tuple[str, re.Pattern[str]]] = []
    for text in {*entries("de"), *people} - {*entries("en")}:
        fixed = re.split(r"\{\w+\}", " ".join(text.split()))
        if len(re.findall(r"\w", "".join(fixed))) < 3:
            continue
        pattern = ".+?".join(re.escape(part) for part in fixed)
        whole = len(re.findall(r"\w+", " ".join(fixed))) < WORDS_TO_SEARCH
        # Hinter dem Namen eines Programms steht oft, wie viele es sind oder was sie brauchen.
        found.append((text, re.compile(rf"^{pattern}(?: \(?\d.*)?$" if whole else pattern)))
    return tuple(found)


def speaks_english(page: Page, place: str, *names: str) -> None:
    """`names` sind Namen, die nur hier zufällig ein deutscher Text sind."""
    left = {
        f"{place}: {shown[:120]!r} ist {text[:60]!r}"
        for shown in page.evaluate(TEXTS)
        if shown not in names
        for text, pattern in german()
        if pattern.search(shown)
    }
    assert left == set()


def check(page: Page, place: str, *names: str) -> None:
    """Kein deutscher Text, und nichts ragt über seinen Rand."""
    speaks_english(page, place, *names)
    page.evaluate(
        "Promise.all(document.getAnimations().map((each) => each.finished.catch(() => 0)))"
    )
    assert "\n".join(page.evaluate(PROTRUDING)) == "", place


def unfold(place: Locator) -> None:
    """Klappt alles auf, was sich aufklappen lässt."""
    folded = place.locator("[aria-expanded=false]:visible, details:not([open]) > summary:visible")
    for _ in range(folded.count()):
        if not folded.count():
            break
        folded.first.click()


def begin(page: Page, app: App, second: int, width: int, height: int, *more: str) -> None:
    page.set_viewport_size({"width": width, "height": height})
    url = app.start("--vorfuehrung", "--sprache", "en", "--zeit", str(second), *more)
    page.set_default_timeout(8000)
    page.goto(url)
    # Eine laufende Bewegung hielte die Prüfung auf, und die Schilder stünden jedes Mal woanders.
    page.locator("#motion").get_by_text("Off", exact=True).click()
    expect(page.locator("#connection")).to_have_text("Connected")
    page.evaluate("document.fonts.ready.then(() => null)")
    check(page, "Büro")


def pops_up(page: Page, button: str, popover: str) -> Locator:
    page.locator(button).click()
    opened = page.locator(popover)
    expect(opened).to_be_visible()
    check(page, popover)
    return opened


def covers(page: Page, button: str, name: str) -> Locator:
    page.locator(button).click()
    view = page.locator(name)
    expect(view).to_be_visible()
    expect(view.get_by_role("heading").first).to_be_visible()
    check(page, name)
    return view


@SIZES
@pytest.mark.parametrize("second", [62, 88, 150])
def test_the_office_and_every_card(
    page: Page, app: App, errors: list[str], second: int, width: int, height: int
) -> None:
    begin(page, app, second, width, height)
    for person in ("leitung", "spiel", "grafik", "industrie", "performance", "tester"):
        sign(page, f"mondhafen-{person}").click()
        card = page.locator("#card")
        expect(card).to_be_visible()
        check(page, person)
        page.keyboard.press("Escape")
    page.keyboard.press("0")
    expect(page.locator("#building")).to_be_visible()
    check(page, "Gebäude")
    page.locator("#tabs").get_by_role("button", name="Club Website").click()
    expect(page.locator("#office h2")).to_have_text("Club Website")
    check(page, "Vereinsseite")
    assert errors == []


@SIZES
def test_every_list_that_pops_up(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    begin(page, app, 88, width, height)
    for button, popover in (
        ("#for-you", "#for-you-list"),
        ("#closing", "#closing-list"),
        ("#meeting", "#meeting-list"),
        ("#everyone", "#everyone-list"),
        ("#edit", "#edit-list"),
        ("#open", "#opening-list"),
        ("#spending-button", "#spending"),
    ):
        unfold(pops_up(page, button, popover))
        check(page, popover)
        page.keyboard.press("Escape")
        expect(page.locator(popover)).to_be_hidden()
    page.get_by_role("list", name="Empty desks").get_by_role("button").first.click()
    dialog = page.locator("#start-list")
    for role in dialog.locator(".known").get_by_role("button").all():
        role.click()
        check(page, "Jemanden starten")
    # Die letzte hat der Nutzer in der Vorführung selbst geschrieben.
    for template in dialog.locator(".templates").get_by_role("button").all():
        template.click()
        dialog.locator(".handles").get_by_role("button", name="Save as a template").click()
        check(page, "Vorlage")
    assert errors == []


@SIZES
def test_every_view_over_the_office(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    begin(page, app, 62, width, height)
    page.keyboard.press("a")
    tasks = page.locator("#tasks")
    tasks.locator('li[data-key="mondhafen:12"] .card-title').click()
    detail = tasks.get_by_role("complementary")
    expect(detail).to_be_visible()
    unfold(detail)
    check(page, "Karte am Board")
    detail.get_by_role("button", name="Edit").click()
    check(page, "Karte bearbeiten")
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(tasks).to_be_hidden()
    for key, name in (("l", "#load"), ("t", "#day")):
        page.keyboard.press(key)
        view = page.locator(name)
        expect(view).to_be_visible()
        check(page, name)
        unfold(view)
        check(page, f"{name} aufgeklappt")
        page.keyboard.press(key)
        expect(view).to_be_hidden()
    covers(page, "#open-crew", "#crew")
    crew = page.locator("#crew")
    crew.get_by_role("button", name="Change Coder").click()
    check(page, "Rolle ändern")
    crew.get_by_role("button", name="Open the rules").click()
    rules = page.locator("#rules")
    expect(rules.locator(".valid > li").first).to_be_visible()
    unfold(rules)
    check(page, "Arbeitsregeln")
    rules.locator(".shut").click()
    numbers = covers(page, "#open-numbers", "#numbers")
    numbers.locator(".reforms .row").nth(1).click()
    check(page, "Änderung am Ablauf")
    numbers.locator(".shut").click()
    backups = covers(page, "#open-backups", "#backups")
    backups.locator(".day").nth(2).click()
    check(page, "Stand einer Sicherung")
    backups.locator(".shut").click()
    slim = covers(page, "#open-slim", "#slim")
    slim.locator(".member").nth(3).click()
    check(page, "Schlanke Session")
    slim.locator(".shut").click()
    diagnosis = covers(page, "#open-diagnosis", "#diagnosis")
    expect(diagnosis.locator("pre")).to_contain_text("# Officorama, diagnosis")
    expect(diagnosis.locator("tbody tr")).to_have_count(12)
    unfold(diagnosis)
    check(page, "Diagnose")
    diagnosis.locator(".shut").click()
    page.keyboard.press("m")
    media = page.locator("#media")
    expect(media.locator(".thing").first).to_be_visible()
    media.locator(".group").nth(1).click()
    unfold(media)
    check(page, "Mediathek")
    media.get_by_role("button", name="Tidy up", exact=True).click()
    expect(media.locator(".finding").first).to_be_visible()
    check(page, "Aufräumen")
    page.keyboard.press("Escape")
    for kind in ("Pictures", "Sounds", "Films"):
        media.get_by_text(kind, exact=True).click()
        media.locator(".group").first.click()
        media.locator(".sound-name" if kind == "Sounds" else ".thing").first.click()
        expect(media.locator("dd:visible").nth(4)).to_be_visible()
        check(page, kind)
        # Aus der Liste der Klänge führt `Esc` ganz hinaus.
        if kind != "Sounds":
            page.keyboard.press("Escape")
    assert errors == []


@SIZES
def test_a_newer_version_after_a_crash(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    begin(page, app, 62, width, height, "--neuere-version", "--nach-absturz")
    pops_up(page, "#outages", "#outage-list")
    page.keyboard.press("Escape")
    pops_up(page, "#for-you", "#for-you-list")
    page.keyboard.press("Escape")
    diagnosis = covers(page, "#open-diagnosis", "#diagnosis")
    expect(diagnosis.locator(".findings li")).to_have_count(2)
    unfold(diagnosis)
    check(page, "Diagnose mit Befunden")
    assert errors == []


@SIZES
def test_a_saved_team(page: Page, app: App, errors: list[str], width: int, height: int) -> None:
    """Zusammenstellen, starten und in der Mitte eines leeren Büros."""
    begin(page, app, 82, width, height)
    squads = covers(page, "#squads-bar", "#squads")
    expect(squads.get_by_role("list", name="Who is coming")).to_contain_text("First task:")
    check(page, "Wer kommt")
    squads.get_by_role("button", name="New team").click()
    expect(squads.get_by_role("textbox", name="Name")).to_be_visible()
    check(page, "Neues Team")
    squads.get_by_role("button", name="Everyone").click()
    squads.get_by_role("button", name=re.compile(r"^Start 2 sessions")).click()
    expect(squads.get_by_role("heading", name=re.compile("“Everyone”"))).to_be_visible()
    check(page, "Das Team kommt")
    page.keyboard.press("Escape")
    # Ein eben eröffnetes Büro, in dem noch niemand sitzt.
    pops_up(page, "#open", "#opening-list").locator(".folder").first.click()
    covers(page, "#squads-middle", "#squads")
    assert errors == []


@SIZES
def test_with_an_empty_board(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    """Das Angebot, `AUFGABEN.md` aufs Board zu holen, das Brett und das Meeting zum Nachlesen."""
    begin(page, app, 120, width, height, "--ohne-board")
    moving = page.locator("#moving")
    expect(moving.locator(".items .item").first).to_be_visible()
    page.keyboard.press("a")
    expect(page.locator("#tasks")).to_be_visible()
    check(page, "Aufgaben")
    page.get_by_role("button", name=re.compile("^Move .* from AUFGABEN.md to the board …")).click()
    for number in (0, 3):
        moving.locator(".items .item").nth(number).click()
        check(page, "Aufs Board holen")
    moving.get_by_role("button", name="Move to the board", exact=True).click()
    expect(moving.get_by_role("heading", name="Now the project")).to_be_visible()
    check(page, "Übernommen")
    page.keyboard.press("Escape")
    expect(moving).to_be_hidden()
    page.get_by_role("button", name="Notice board").click()
    expect(page.locator("#board")).to_be_visible()
    check(page, "Schwarzes Brett")
    page.keyboard.press("Escape")
    pops_up(page, "#meeting", "#meeting-list").get_by_role("button", name="Read as text").click()
    expect(page.locator("#minutes")).to_be_visible()
    check(page, "Meeting als Text")
    assert errors == []


@SIZES
def test_the_club_its_new_team_and_the_end(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    begin(page, app, 88, width, height)
    page.locator("#tabs").get_by_role("button", name="Club Website").click()
    for person in ("startseite", "termine"):
        sign(page, f"vereinsseite-{person}").click()
        check(page, person)
        page.keyboard.press("Escape")
    founding = covers(page, "#found", "#founding")
    expect(founding.get_by_role("button", name="Set up team", exact=True)).to_be_visible()
    check(page, "Team einrichten")
    founding.locator(".shut").click()
    for left in (1, 0):
        pops_up(page, "#edit", "#edit-list").get_by_role("button", name="Take off the list").click()
        expect(page.locator("#tabs li")).to_have_count(left)
        expect(page.locator("#edit-list")).to_be_hidden()
    expect(page.get_by_role("heading", name="Open your first office")).to_be_visible()
    # Die Ordner darin stehen mit Absicht acht Punkte über, damit ihre Namen bündig sind.
    speaks_english(page, "Willkommen")
    # Zwei Sitzungen laufen im Hintergrund weiter, danach fragt es noch.
    page.locator("#end").click()
    expect(page.locator("#hidden-list")).to_be_visible()
    speaks_english(page, "Fenster bleiben versteckt")
    page.locator("#hidden-list").get_by_role("button").first.click()
    expect(page.locator("#ended")).to_be_visible()
    check(page, "Beendet")
    assert app.ended() == 0


@SIZES
@pytest.mark.parametrize("lacks", ["bereit", "ohne-claude", "ohne-anmeldung", "ohne-ordner"])
def test_the_first_start(
    page: Page, app: App, errors: list[str], lacks: str, width: int, height: int
) -> None:
    begin(page, app, 62, width, height, "--erster-start", lacks)
    expect(page.locator(".first-steps")).to_be_visible()
    check(page, "Erster Start")
    page.get_by_role("button", name="See the demo").click()
    expect(page.locator("#visit")).to_be_visible()
    check(page, "Vorführung daneben")
    assert errors == []
