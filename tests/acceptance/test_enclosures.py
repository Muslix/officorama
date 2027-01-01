"""Der Nutzer zeigt jemandem ein Bild: einfügen oder hineinziehen, ansehen, abschicken.

Wie in `test_steering.py` steht die Zeit bei Sekunde 62: „Kräne steuern“ arbeitet und wird mit dem
Schritt nie fertig, den „Tester“ hat das Büro nicht gestartet.
"""

import base64
import json
import re
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from axe_playwright_python.sync_playwright import Axe  # pyright: ignore[reportMissingTypeStubs]
from playwright.sync_api import Locator, Page, Request, Route, expect

from tests.acceptance.conftest import App, pretend
from tests.acceptance.test_language import choose

PROTRUDING = Path(__file__).with_name("protruding.js").read_text(encoding="utf-8")
BUSY, LEADER, FOREIGN = "mondhafen-spiel", "mondhafen-leitung", "mondhafen-tester"

COPY = """async (data) => {
  const bytes = Uint8Array.from(atob(data), (sign) => sign.charCodeAt(0));
  const picture = new Blob([bytes], { type: "image/png" });
  await navigator.clipboard.write([new ClipboardItem({ "image/png": picture })]);
}"""
TRANSFER = """(files) => {
  const transfer = new DataTransfer();
  for (const [name, type, size] of files) {
    transfer.items.add(new File([new Uint8Array(size)], name, { type }));
  }
  return transfer;
}"""
COLOURS = """(canvas) => {
  const { data } = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);
  return new Set(new Uint32Array(data.buffer)).size;
}"""

IN_ORDER = """(tile) => {
  const [view, name, shut] = [...tile.children].map((part) => part.getBoundingClientRect());
  const inside = shut.left > view.left && shut.right < view.right && shut.bottom < view.bottom;
  const size = document.createRange();
  size.selectNodeContents(tile.firstElementChild);
  const free = tile.querySelector("canvas") || size.getBoundingClientRect().top >= shut.bottom;
  return inside && free && name.top >= view.bottom && view.width > 90;
}"""

type File = tuple[str, str, int]
"""Name, Art und Größe."""


@pytest.fixture
def card(page: Page) -> Locator:
    return page.locator("#card")


@pytest.fixture
def field(card: Locator) -> Locator:
    return card.get_by_role("textbox", name="Nachricht schreiben")


@pytest.fixture
def tiles(card: Locator) -> Locator:
    return card.get_by_role("list", name="Anhänge").get_by_role("listitem")


@pytest.fixture
def letters(card: Locator) -> Locator:
    return card.get_by_role("list", name="Deine letzten Nachrichten").get_by_role("listitem")


def sign(page: Page, person: str) -> Locator:
    return page.locator(f"[data-person={person}]").get_by_role("button")


def paste_picture(page: Page, app: App, field: Locator) -> None:
    """Ein Bildschirmfoto, wie nach Win+Umschalt+S: aus der echten Zwischenablage."""
    page.context.grant_permissions(["clipboard-read", "clipboard-write"], origin=app.url)
    page.evaluate(COPY, base64.b64encode(page.screenshot()).decode())
    field.press("Control+V")


def drop(place: Locator, *files: File) -> None:
    transfer = place.page.evaluate_handle(TRANSFER, files)
    for kind in ("dragenter", "dragover", "drop"):
        place.dispatch_event(kind, {"dataTransfer": transfer})


def test_a_pasted_picture_is_seen_first_and_then_sent(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, letters: Locator,
    errors: list[str],
) -> None:  # fmt: skip
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    send = card.get_by_role("button", name="Senden")
    expect(send).to_be_disabled()
    paste_picture(page, app, field)
    expect(tiles).to_have_count(1)
    preview = tiles.get_by_role("img", name="Vorschau von image.png")
    expect(preview).to_be_visible()
    assert preview.evaluate(COLOURS) > 100, "die Vorschau ist leer"
    expect(field).to_be_focused()
    expect(field).to_have_value("")
    sent: list[Request] = []
    page.on("request", lambda request: sent.append(request) if request.method == "POST" else None)
    send.click()  # Ohne ein Wort dazu.
    expect(letters).to_have_count(1)
    expect(letters).to_contain_text("Ohne Text")
    expect(letters).to_contain_text("wartet, ein Anhang")
    expect(tiles).to_have_count(0)
    enclosed, written = sent
    assert parse_qs(urlsplit(enclosed.url).query) == {"name": ["image.png"]}
    [name] = json.loads(written.post_data or "")["anhaenge"]
    assert name.endswith(".png"), "beim Server kam kein Bild an"
    assert "image" not in name
    letters.get_by_role("button", name="Zurückziehen").click()
    expect(letters).to_have_count(0)
    assert errors == []


def test_dropped_files_can_be_removed_and_the_rest_is_delivered(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, letters: Locator,
    errors: list[str],
) -> None:  # fmt: skip
    page.goto(app.demo_at(62))
    sign(page, LEADER).click()
    field.fill("Hier hakt es")
    drop(
        field,
        ("Fehler im Menü.png", "image/png", 2000),  # Kein Bild, heißt nur so.
        ("ausgabe.log", "text/plain", 3_500_000),
        ("falsch.txt", "text/plain", 10),
    )
    expect(tiles).to_have_text(["2 KBFehler im Menü.png", "4 MBausgabe.log", "1 KBfalsch.txt"])
    tiles.get_by_role("button", name="falsch.txt entfernen").click()
    expect(tiles).to_have_count(2)
    expect(field).to_be_focused()
    field.press("Control+Enter")
    expect(letters).to_contain_text("Hier hakt es")
    expect(letters).to_contain_text("zugestellt um 15:02, 2 Anhänge")
    expect(tiles).to_have_count(0)
    # Neben dem Feld losgelassen geschieht nichts, vor allem öffnet der Browser die Datei nicht.
    drop(page.locator("#stage"), ("daneben.txt", "text/plain", 10))
    expect(tiles).to_have_count(0)
    assert page.url == f"{app.url}/"
    assert errors == []


def test_what_cannot_go_says_why(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    drop(field, ("film.mp4", "video/mp4", 26 * 1024**2), ("leer.txt", "text/plain", 0))
    expect(card).to_contain_text("„film.mp4“ hat 26 MB. Mehr als 25 MB gehen nicht.")
    expect(card).to_contain_text("„leer.txt“ ist leer.")
    drop(field, *((f"{number}.txt", "text/plain", 10) for number in range(6)))
    expect(tiles).to_have_count(5)
    expect(card).to_contain_text("Mehr als 5 Anhänge gehen nicht an eine Nachricht.")
    sign(page, FOREIGN).click()
    expect(field).to_be_hidden()
    expect(tiles).to_have_count(0)
    sign(page, BUSY).click()  # Anhänge bleiben bei ihrem Entwurf.
    expect(tiles).to_have_count(5)
    assert errors == []


def test_enclosures_stay_when_the_office_can_no_longer_write(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, errors: list[str]
) -> None:
    app.demo_at(62)
    states: list[dict[str, Any]] = []
    pretend(page, app, lambda _: None, states.append)
    sign(page, LEADER).click()
    drop(field, ("eins.txt", "text/plain", 10))
    expect(tiles).to_have_count(1)
    for person in states[0]["bueros"][0]["personen"]:
        person["steuerbar"] = person["steuerbar"] and person["id"] != LEADER
    expect(card.get_by_role("button", name="Senden")).to_be_hidden()
    # Der Entwurf besteht nur aus dem Anhang und ist trotzdem noch da, dazu kommt nichts.
    expect(tiles).to_have_count(1)
    drop(field, ("bild.png", "image/png", 10))
    expect(card).to_contain_text("Füg das Bild in ihrem Fenster ein.")
    expect(tiles).to_have_count(1)
    tiles.get_by_role("button", name="eins.txt entfernen").click()
    expect(tiles).to_have_count(0)
    expect(field).to_be_focused()
    card.locator(".body").focus()
    expect(field).to_be_hidden()
    assert errors == []


def test_after_a_failure_the_enclosures_are_still_there(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, letters: Locator
) -> None:
    """Ohne `errors`: Der Browser beklagt jede Antwort ab 400 in der Konsole."""
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    refusal = {"detail": "Das ließ sich gerade nicht speichern."}
    enclosed: list[str] = []

    def note(route: Route) -> None:
        enclosed.append(route.request.url)
        route.continue_()

    page.route("**/api/anhaenge?*", note)
    page.route("**/nachrichten", lambda route: route.fulfill(status=503, json=refusal))
    drop(field, ("eins.txt", "text/plain", 10))
    field.press("Control+Enter")
    expect(card).to_contain_text(refusal["detail"])
    expect(tiles).to_have_count(1)
    page.unroute("**/nachrichten")
    field.press("Control+Enter")
    expect(letters).to_contain_text("wartet, ein Anhang")
    expect(tiles).to_have_count(0)
    assert len(enclosed) == 1, "der Anhang ging zweimal hinaus"


def test_a_picture_for_everybody_in_the_office(
    page: Page, app: App, letters: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    page.locator("#everyone").click()
    everyone = page.locator("#everyone-list")
    paste_picture(page, app, everyone.get_by_role("textbox"))
    expect(everyone.get_by_role("img", name="Vorschau von image.png")).to_be_visible()
    everyone.get_by_role("button", name="Senden").click()
    expect(everyone).to_contain_text("Geht an 5 Personen.")
    expect(everyone.get_by_role("listitem")).to_have_count(0)
    page.keyboard.press("Escape")
    sign(page, BUSY).click()
    expect(letters).to_contain_text("wartet, ein Anhang")
    assert errors == []


def test_the_language_changes_while_a_file_is_attached(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, letters: Locator,
    errors: list[str],
) -> None:  # fmt: skip
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    paste_picture(page, app, field)
    expect(tiles.get_by_role("img", name="Vorschau von image.png")).to_be_visible()
    choose(page, "EN")
    english = card.get_by_role("list", name="Attachments").get_by_role("listitem")
    expect(english).to_have_count(1)
    expect(english.get_by_role("img", name="Preview of image.png")).to_be_visible()
    expect(english.get_by_role("button", name="Remove image.png")).to_have_attribute(
        "title", "Remove"
    )
    area = card.locator("textarea")
    expect(area).to_have_attribute("placeholder", re.compile("paste with Ctrl\\+V"))
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    area.press("Control+Enter")
    letters = card.get_by_role("list", name="Your latest messages").get_by_role("listitem")
    expect(letters).to_contain_text("No text")
    expect(letters).to_contain_text("1 attachment")
    assert errors == []


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize(("width", "height"), [(1920, 1080), (1280, 720)])
def test_five_enclosures_fit_and_can_be_read(
    page: Page, app: App, card: Locator, field: Locator, tiles: Locator, width: int, height: int,
    theme: str,
) -> None:  # fmt: skip
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.set_viewport_size({"width": width, "height": height})
    page.goto(app.demo_at(62))
    sign(page, BUSY).click()
    paste_picture(page, app, field)
    long = "Hafenkranführerausbildungsverordnungsentwurf" * 3
    drop(field, *((f"{long}{number}.log", "text/plain", 900_000) for number in range(4)))
    expect(tiles).to_have_count(5)
    field.fill("Ein langer Entwurf. " * 40)
    page.mouse.move(5, 300)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    body = card.locator(".body").bounding_box()
    assert body
    assert body["height"] > 90, "über dem Fuß ist kein Platz mehr"
    for tile in tiles.all():
        assert tile.evaluate(IN_ORDER), "Bild, Name und Knopf überlagern sich"
    result = Axe().run(page)  # pyright: ignore[reportUnknownMemberType]
    assert result.violations_count == 0, result.generate_report()
