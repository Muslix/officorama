"""Die Mediathek der Vorführung: im Raum, als große Ansicht und über ihre Schnittstelle."""

import re
from io import BytesIO
from typing import Any

import pytest
from PIL import Image
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_page import post, read, wait_until
from tests.acceptance.test_panels import PROTRUDING

LIBRARY = "mondhafen/mediathek"
DOT = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="9" height="9">'
    '<rect width="9" height="9"/></svg>'
)


def fetched(page: Page, path: str, range: str | None = None) -> dict[str, Any]:
    """So bekommt die Seite eine Datei. Ein Bild zeichnet der Browser gleich, wie in `<img>`."""
    return page.evaluate(
        """async ([path, range]) => {
            const answer = await fetch(path, {headers: range ? {Range: range} : {}});
            const data = await answer.blob();
            const picture = data.type.startsWith("image/") && !range
                ? await createImageBitmap(data) : null;
            return {
                status: answer.status, size: data.size, type: data.type,
                part: answer.headers.get("Content-Range"),
                edge: picture && Math.max(picture.width, picture.height),
            };
        }""",
        [f"/api/bueros/{path}", range],
    )


def test_the_page_gets_the_media_of_an_office(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    status, found = read(page, LIBRARY)
    assert (status, found["vollstaendig"], found["ausgeblendet"]) == (200, True, [])
    entries = {entry["name"]: entry for group in found["gruppen"] for entry in group["eintraege"]}
    assert {entry["art"] for entry in entries.values()} == {"bild", "sprite", "klang", "film"}

    status, rover = read(page, f"{LIBRARY}/eintraege/{entries['rover']['id']}")
    assert (status, rover["commit"]["rolle"], rover["uncommittet"]) == (200, "Grafik", False)
    sheet = rover["dateien"][0]
    whole = fetched(page, f"{LIBRARY}/dateien/{sheet['id']}")
    assert (whole["status"], whole["type"]) == (200, "image/png")
    assert whole["edge"] == max(sheet["breite"], sheet["hoehe"])
    small = fetched(page, f"{LIBRARY}/dateien/{sheet['id']}/vorschau")
    assert (small["status"], small["type"]) == (200, "image/webp")
    assert small["edge"] == min(320, whole["edge"])

    [film] = entries["rover_faehrt"]["dateien"]
    part = fetched(page, f"{LIBRARY}/dateien/{film['id']}", "bytes=100-199")
    assert (part["status"], part["size"], part["type"]) == (206, 100, "video/webm")
    assert part["part"] == f"bytes 100-199/{film['groesse']}"
    assert errors == []


def test_the_page_hides_a_group_and_shows_it_again(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))

    def groups(kind: str = "gruppen") -> list[str]:
        status, found = read(page, LIBRARY)
        assert status == 200
        return [group["name"] for group in found[kind]]

    before = groups()
    [sounds] = [each for each in read(page, LIBRARY)[1]["gruppen"] if each["name"] == "klaenge"]
    file = f"{LIBRARY}/dateien/{sounds['eintraege'][0]['dateien'][0]['id']}"
    assert fetched(page, file)["status"] == 200
    assert post(page, f"bueros/{LIBRARY}/gruppen/{sounds['id']}/ausblenden")[0] == 204
    wait_until(page, lambda: groups("ausgeblendet"), ["klaenge"])
    assert groups() == [name for name in before if name != "klaenge"]
    assert post(page, f"bueros/{LIBRARY}/gruppen/{sounds['id']}/einblenden")[0] == 204
    wait_until(page, groups, before)
    assert groups("ausgeblendet") == []
    assert errors == []


def test_an_office_without_media(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    status, found = read(page, "vereinsseite/mediathek")
    assert (status, found["gruppen"], found["ausgeblendet"], found["fehlt"]) == (200, [], [], [])
    assert errors == []


@pytest.fixture(autouse=True)
def patience(page: Page) -> None:
    page.set_default_timeout(8000)


def shown(page: Page, app: App) -> Locator:
    """Die Ansicht, frisch geöffnet, in einem Büro mit Medien."""
    page.goto(app.demo_at(62))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    page.keyboard.press("m")
    media = page.locator("#media")
    expect(media.locator(".thing")).to_have_count(23)
    return media


def tile(media: Locator, name: str) -> Locator:
    return media.locator(".thing").filter(has=media.page.get_by_text(name, exact=True))


def group(media: Locator, name: str) -> Locator:
    return media.get_by_role("list", name="Gruppen").get_by_role(
        "button", name=re.compile(rf"^{re.escape(name)}\b")
    )


def row(media: Locator, name: str) -> Locator:
    """Die Zeile eines Klangs, ohne die Knöpfe seiner Varianten."""
    return media.locator(".sound-name").filter(has=media.page.get_by_text(name, exact=True))


def title(media: Locator) -> Locator:
    return media.locator(".single h3")


def click_in_the_room(page: Page, button: Locator, across: float = 0.5) -> None:
    """Klickt auf den Raum, wo dieser Knopf liegt: Die Maus geht durch ihn hindurch.

    Er liegt schräg wie die linke Wand, von links unten nach rechts oben.
    """
    x, y = button.evaluate(
        """(node, across) => {
            const box = node.getBoundingClientRect();
            return [
                box.left + box.width * across,
                box.bottom - node.offsetHeight / 2 - (box.width * across) / 2,
            ];
        }""",
        across,
    )
    page.mouse.click(x, y)


def test_from_the_shelf_to_a_picture_and_back(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    shelf = page.get_by_role("button", name="Mediathek: 11 Bilder, 8 Klänge, 4 Filme")
    expect(shelf).to_be_visible()
    ready(page)
    click_in_the_room(page, shelf, 0.12)
    media = page.locator("#media")
    expect(media.get_by_role("heading", name="Mediathek", exact=True)).to_be_visible()
    expect(media.locator(".thing")).to_have_count(23)

    group(media, "gebaeude").click()
    expect(media.locator(".thing strong")).to_have_text(["kuppel", "kuppel_build", "kuppel_work"])
    media.get_by_role("searchbox", name="Suchen").fill("work")
    expect(media.locator(".thing strong")).to_have_text(["kuppel_work"])
    media.get_by_role("searchbox").fill("")

    tile(media, "kuppel").click()
    expect(title(media)).to_have_text("kuppel")
    expect(media.locator(".position")).to_have_text("1 von 3")
    expect(media.locator(".lying.ready")).to_be_visible()
    expect(media.locator("dl:visible")).to_contain_text("Pixel")
    page.keyboard.press("ArrowRight")
    expect(title(media)).to_have_text("kuppel_build")
    media.get_by_role("button", name="Zurück (Pfeil links)").click()
    media.get_by_role("button", name="Zurück (Pfeil links)").click()
    expect(title(media)).to_have_text("kuppel_work")

    media.get_by_role("button", name="Zurück zur Übersicht").click()
    expect(tile(media, "kuppel_work")).to_be_focused()
    media.get_by_role("button", name="Mediathek schließen").click()
    expect(media).to_be_hidden()
    assert errors == []


def test_a_frame_on_the_sill_opens_its_picture(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    frames = page.get_by_role("button", name=re.compile("^Neu: "))
    expect(frames).to_have_count(3)
    ready(page)
    click_in_the_room(page, page.get_by_role("button", name="Neu: hafen_bei_nacht"))
    media = page.locator("#media")
    expect(title(media)).to_have_text("hafen_bei_nacht")
    page.keyboard.press("Escape")
    expect(media.locator(".thing")).to_have_count(23)
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    # Mit der Tastatur ist der Rahmen selbst der Knopf.
    page.get_by_role("button", name="Neu: rover").press("Enter")
    expect(title(media)).to_have_text("rover")
    assert errors == []


def test_without_media_the_shelf_is_only_a_shelf(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    expect(page.locator(".on-shelf").first).to_be_visible()
    with page.expect_response(re.compile("vereinsseite/mediathek/regal")) as asked:
        page.get_by_role("navigation", name="Büros").get_by_role(
            "button", name=re.compile("^Vereinsseite")
        ).click()
    assert asked.value.json()["neueste"] == []
    expect(page.locator("#office h2")).to_have_text("Vereinsseite")
    for button in page.locator(".on-shelf").all():
        expect(button).to_be_hidden()
    page.keyboard.press("m")
    media = page.locator("#media")
    expect(media).to_contain_text("Hier gibt es noch keine Bilder, Klänge oder Filme.")
    expect(media.get_by_role("searchbox")).to_be_hidden()
    assert errors == []


def test_everything_works_with_the_keyboard(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    first = media.locator(".thing").first
    for _ in range(22):
        page.keyboard.press("Tab")
        if first.evaluate("(node) => node === document.activeElement"):
            break
    expect(first).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(tile(media, "landung")).to_be_focused()
    page.keyboard.press("ArrowDown")
    expect(tile(media, "funkfeuer")).to_be_focused()
    page.keyboard.press("ArrowRight")
    expect(tile(media, "hafen_bei_nacht")).to_be_focused()
    page.keyboard.press("End")
    page.keyboard.press("Home")
    expect(first).to_be_focused()
    page.keyboard.press("Enter")
    expect(title(media)).to_have_text("kiste")

    share = media.locator(".share")
    expect(share).to_have_text(re.compile(r"\d"))
    whole = share.inner_text()
    page.keyboard.press("+")
    page.keyboard.press("+")
    expect(share).not_to_have_text(whole)
    image = media.locator(".lying img")
    before = image.bounding_box()
    page.keyboard.press("Shift+ArrowDown")
    after = image.bounding_box()
    assert before
    assert after
    assert after["y"] < before["y"]
    media.get_by_role("button", name="Einpassen").click()
    expect(share).to_have_text(whole)
    page.keyboard.press("Escape")
    expect(first).to_be_focused()
    page.keyboard.press("m")
    expect(media).to_be_hidden()
    assert errors == []


def test_the_wheel_zooms_and_the_mouse_moves(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    tile(media, "hafen_bei_nacht").click()
    field = media.locator(".lying")
    expect(media.locator(".lying.ready")).to_be_visible()
    box, image = field.bounding_box(), media.locator(".lying img")
    assert box
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(x, y)
    small = image.bounding_box()
    for _ in range(6):
        page.mouse.wheel(0, -300)
    expect(media.locator(".lying.movable")).to_be_visible()
    large = image.bounding_box()
    assert small
    assert large
    assert large["width"] > small["width"] * 2
    page.mouse.down()
    page.mouse.move(x + 80, y + 30, steps=4)
    page.mouse.up()
    moved = image.bounding_box()
    assert moved
    assert moved["x"] == pytest.approx(large["x"] + 80, abs=2)

    # Der Hintergrund bleibt, auch nach dem Neuladen.
    expect(field).to_have_attribute("data-ground", "schachbrett")
    media.get_by_text("Dunkel", exact=True).click()
    expect(field).to_have_attribute("data-ground", "dunkel")
    page.reload()
    expect(page.locator("#office h2")).to_be_visible()
    page.keyboard.press("m")
    tile(media, "kiste").click()
    expect(field).to_have_attribute("data-ground", "dunkel")
    assert errors == []


def test_filter_and_order(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    media.get_by_text("Filme", exact=True).click()
    expect(media.locator(".thing")).to_have_count(4)
    expect(group(media, "gebaeude")).to_contain_text("0")
    media.locator(".thing").first.click()
    expect(media.get_by_role("button", name="Abspielen", exact=True)).to_be_visible()
    page.keyboard.press("Escape")
    media.get_by_text("Alles", exact=True).last.click()
    media.get_by_role("combobox", name="Reihenfolge").select_option("neueste")
    expect(media.locator(".thing strong").first).to_have_text("hafen_bei_nacht")
    media.get_by_role("searchbox").fill("gibt es nicht")
    expect(media).to_contain_text("Dazu passt nichts.")
    assert errors == []


def test_groups_are_renamed_hidden_and_shown(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    group(media, "klaenge").click()
    media.get_by_text("Ordnen", exact=True).click()
    media.get_by_role("textbox", name="Name der Gruppe").fill("Hafengeräusche")
    media.get_by_role("button", name="Umbenennen").click()
    expect(group(media, "Hafengeräusche")).to_be_visible()
    media.get_by_role("button", name="Gruppe ausblenden").click()
    expect(group(media, "Hafengeräusche")).to_have_count(0)
    expect(media.locator(".thing")).to_have_count(15)
    media.get_by_role("button", name="Hafengeräusche wieder zeigen").click()
    expect(media.locator(".thing")).to_have_count(23)
    # Einen Ordner, den es nicht gibt, nimmt sie nicht. Der Browser beklagt die Antwort 4xx.
    media.get_by_role("textbox", name="Pfad des Ordners").fill("/gibt/es/nicht")
    media.get_by_role("button", name="Dazunehmen").click()
    expect(media.locator(".order .said")).to_contain_text("nimmt die Mediathek nicht dazu")
    assert all("Failed to load resource" in error for error in errors)


def test_path_and_folder(page: Page, app: App, errors: list[str]) -> None:
    page.context.grant_permissions(["clipboard-read", "clipboard-write"])
    media = shown(page, app)
    tile(media, "logo").click()
    media.get_by_role("button", name="Pfad kopieren").click()
    expect(media.locator(".side:visible > .said")).to_have_text(
        "Der Pfad liegt in der Zwischenablage."
    )
    copied = page.evaluate("navigator.clipboard.readText()")
    assert re.fullmatch(r"[A-Z]:\\.+\\entwuerfe\\logo\.svg", copied), copied
    assert errors == []
    # In der Vorführung gibt es keinen Explorer, und das steht dann da.
    media.get_by_role("button", name="Im Ordner zeigen").click()
    expect(media.locator(".side:visible > .said")).to_have_text(
        "Der Explorer ließ sich hier nicht öffnen."
    )


@pytest.mark.parametrize("new", [False, True])
def test_only_what_git_knows_as_new_was_never_committed(
    page: Page, app: App, errors: list[str], new: bool
) -> None:
    """Ohne Git kennt der Server keinen Commit und meldet auch nichts Uncommittetes."""

    def without_commit(route: Route) -> None:
        answer = route.fetch()
        route.fulfill(json=answer.json() | {"commit": None, "uncommittet": new})

    page.route(re.compile(r"/mediathek/eintraege/[^/?]+$"), without_commit)
    media = shown(page, app)
    tile(media, "logo").click()
    facts = media.locator("dl:visible")
    expect(facts).to_contain_text("logo.svg")
    never = facts.locator("div", has_text="Zuletzt committet")
    if new:
        expect(never).to_contain_text("noch nie")
    else:
        expect(never).to_have_count(0)
        expect(facts).not_to_contain_text("noch nie")
    assert errors == []


def test_after_a_visit_the_shelf_shows_what_is_new(page: Page, app: App, errors: list[str]) -> None:
    """Als das Regal fragte, gab es noch nichts. Der Nutzer sieht die Bilder in der Mediathek."""
    nothing: dict[str, Any] = {"bilder": 0, "klaenge": 0, "filme": 0, "neueste": []}
    page.route("**/mediathek/regal", lambda route: route.fulfill(json=nothing), times=1)
    page.goto(app.demo_at(62))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    ready(page)
    expect(page.locator(".on-shelf").first).to_be_hidden()
    page.keyboard.press("m")
    expect(page.locator("#media .thing")).to_have_count(23)
    page.keyboard.press("m")
    expect(page.get_by_role("button", name=re.compile("^Neu: "))).to_have_count(3)
    assert errors == []


def test_an_old_list_says_why_it_is_old(page: Page, app: App) -> None:
    # Nachgefragt wird alle fünf Sekunden.
    media = shown(page, app)
    asks = re.compile(r"/mediathek\?stand=")
    page.route(asks, lambda route: route.fulfill(status=503, json={"detail": "Git schweigt."}))
    expect(media.locator(".all .lacks")).to_have_text(
        "Git schweigt. Zu sehen ist der letzte Stand.", timeout=12_000
    )
    expect(media.locator(".thing")).to_have_count(23)
    page.unroute(asks)
    expect(media.locator(".all .lacks")).to_be_empty(timeout=12_000)


def test_closing_lets_go_of_a_large_picture(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    image = media.locator(".lying img")
    for close in ("m", None):
        tile(media, "hafen_bei_nacht").click()
        expect(image).to_have_attribute("src", re.compile("/dateien/"))
        if close:
            page.keyboard.press(close)
        else:
            media.get_by_role("button", name="Mediathek schließen").click()
        expect(media).to_be_hidden()
        expect(image).not_to_have_attribute("src", re.compile(""))
        page.keyboard.press("m")
        expect(media.locator(".all")).to_be_visible()
    assert errors == []


def test_a_drawing_without_a_size_has_no_measures(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    tile(media, "logo").click()
    expect(media.locator(".lying.ready")).to_be_visible()
    expect(media.locator("dl:visible")).to_contain_text("logo.svg")
    page.wait_for_timeout(200)
    expect(media.locator("dl:visible")).not_to_contain_text("Pixel")

    page.route(
        re.compile(r"/dateien/[^/]+$"),
        lambda route: route.fulfill(content_type="image/svg+xml", body=DOT),
    )
    page.keyboard.press("Escape")
    tile(media, "logo").click()
    expect(media.locator("dl:visible")).to_contain_text("9 × 9 Pixel")
    assert errors == []


def frame(media: Locator) -> Locator:
    return media.locator(".playing .frame")


def drawing(media: Locator) -> str:
    """Was auf der Fläche gemalt ist."""
    return media.locator(".lying canvas").evaluate("(node) => node.toDataURL()")


def test_a_sprite_moves_stops_and_turns(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    tile(media, "lotse").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    # Die Bewegung des Büros ist aus: Von selbst läuft hier nichts.
    play = media.get_by_role("button", name="Abspielen")
    expect(play).to_be_visible()
    page.wait_for_timeout(400)
    expect(frame(media)).to_have_text("Bild 1 von 4")
    media.get_by_role("button", name="Gehen").click()
    expect(media.get_by_role("button", name="Gehen")).to_have_attribute("aria-pressed", "true")
    expect(frame(media)).to_have_text("Bild 1 von 8")

    # Der Knopf geht immer, die Leertaste hält an.
    play.click()
    expect(frame(media)).not_to_have_text("Bild 1 von 8")
    page.keyboard.press("Space")
    expect(play).to_be_visible()
    stopped = frame(media).inner_text()
    page.wait_for_timeout(300)
    expect(frame(media)).to_have_text(stopped)

    media.get_by_role("slider", name="Bild im Ablauf").fill("2")
    expect(frame(media)).to_have_text("Bild 3 von 8")
    before = drawing(media)
    page.keyboard.press(".")
    expect(frame(media)).to_have_text("Bild 4 von 8")
    assert drawing(media) != before
    page.keyboard.press(",")
    expect(frame(media)).to_have_text("Bild 3 von 8")
    assert drawing(media) == before

    # Ziehen dreht, und eine andere Teamfarbe ist zu sehen.
    turn = media.get_by_role("slider", name="Richtung")
    expect(turn).to_have_value("0")
    box = media.locator(".lying").bounding_box()
    assert box
    page.mouse.move(box["x"] + 100, box["y"] + 50)
    page.mouse.down()
    page.mouse.move(box["x"] + 220, box["y"] + 50, steps=4)
    page.mouse.up()
    expect(turn).to_have_value("2")
    turned = drawing(media)
    assert turned != before
    media.get_by_title("Teamfarbe Blau").click()
    assert drawing(media) != turned

    one = media.locator(".lying canvas").evaluate("(node) => node.width")
    media.get_by_role("button", name="Alle Richtungen").click()
    many = media.locator(".lying canvas").evaluate("(node) => node.width")
    assert many > one
    assert errors == []


def test_a_sprite_plays_by_itself_only_when_the_office_moves(
    page: Page, app: App, errors: list[str]
) -> None:
    media = shown(page, app)
    lotse = tile(media, "lotse")
    # Ob sich etwas bewegt, fragt die Seite erst, wenn die Kachel zu sehen ist.
    lotse.scroll_into_view_if_needed()
    expect(lotse.locator(".thumb.moves")).to_be_visible()
    lotse.hover()
    page.wait_for_timeout(400)
    expect(media.locator(".thumb.plays")).to_have_count(0)
    page.locator("#motion").get_by_text("An", exact=True).click()
    lotse.hover()
    expect(lotse.locator(".thumb.plays canvas")).to_be_visible()
    tile(media, "preview").hover()
    expect(media.locator(".thumb.plays")).to_have_count(0)

    lotse.click()
    expect(frame(media)).to_have_text(re.compile("Bild [234] von 4"))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    expect(media.get_by_role("button", name="Abspielen")).to_be_visible()
    canvas = media.locator(".lying canvas").element_handle()
    page.keyboard.press("m")
    expect(media).to_be_hidden()
    # Geschlossen behält die Fläche keinen Speicher und hängt auch nicht mehr in der Seite.
    assert canvas.evaluate("(node) => node.width") == 0
    expect(media.locator(".lying canvas")).to_have_count(0)
    assert errors == []


def test_sheets_parts_and_reasons(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    tile(media, "rover").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    # Wer fährt, ersetzt den Rumpf; der Turm bleibt darauf.
    body, turret = (
        media.get_by_role("button", name=name, exact=True) for name in ("Rumpf", "Turm")
    )
    expect(body).to_have_attribute("aria-pressed", "false")
    expect(turret).to_have_attribute("aria-pressed", "true")
    before = drawing(media)
    turret.click()
    expect(turret).to_have_attribute("aria-pressed", "false")
    assert drawing(media) != before
    day = drawing(media)
    media.locator(".beside").get_by_text("Nacht", exact=True).click()
    wait_until(page, lambda: drawing(media) != day, True)

    # Jede Datei ist auch für sich zu sehen, und zurück.
    media.get_by_role("button", name="body, team").click()
    expect(media.locator(".lying.ready img")).to_be_visible()
    expect(media.locator(".beside")).to_be_hidden()
    media.get_by_role("button", name="Zusammengesetzt").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    expect(turret).to_have_attribute("aria-pressed", "false")

    # Der fertige Vorschaubogen steht beim Sprite, auch wenn die Suche ihn nicht zeigt.
    page.keyboard.press("Escape")
    media.get_by_role("searchbox").fill("walk")
    tile(media, "lotse").click()
    media.locator(".parts").get_by_role("button", name="preview").click()
    expect(title(media)).to_have_text("preview")
    assert errors == []


def scene(page: Page, app: App) -> Locator:
    media = shown(page, app)
    tile(media, "kuppel_work").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    return media


def test_the_work_follows_its_progress(page: Page, app: App, errors: list[str]) -> None:
    media = scene(page, app)
    progress = media.get_by_role("slider", name="Fortschritt")
    running = media.locator(".running")
    play = media.get_by_role("button", name="Abspielen")
    # Bei 0 wird nicht gearbeitet, und von selbst läuft nichts.
    expect(progress).to_have_value("0")
    expect(running).to_contain_text("Leerlauf")
    expect(play).to_be_visible()
    resting = drawing(media)

    progress.fill("40")
    expect(running).to_have_text("Stufe 2, Einstieg, Bild 35 im Bogen")
    expect(frame(media)).to_have_text("Bild 1 von 11")
    assert drawing(media) != resting
    # Bild für Bild: Nach dem Einstieg kommt die Schleife.
    media.get_by_role("slider", name="Bild im Ablauf").fill("10")
    expect(running).to_have_text("Stufe 2, Einstieg, Bild 45 im Bogen")
    media.locator(".lying").focus()
    page.keyboard.press(".")
    expect(running).to_have_text(re.compile(r"Stufe 2, Bild \d+ im Bogen"))
    page.keyboard.press("Space")
    expect(media.get_by_role("button", name="Anhalten")).to_be_visible()
    # Zurück geht es ohne Einstieg.
    progress.fill("20")
    expect(running).to_have_text(re.compile(r"Stufe 1, Bild \d+ im Bogen"))
    media.locator(".lying").focus()
    page.keyboard.press("Space")
    expect(play).to_be_visible()
    stopped = running.inner_text()
    page.wait_for_timeout(400)
    expect(running).to_have_text(stopped)

    # Der ganze Vorgang schiebt den Regler selbst und beginnt vorn.
    media.get_by_role("button", name="Alles ablaufen lassen").click()
    media.locator(".playing .switch").get_by_text("2", exact=True).click()
    expect(running).to_contain_text("Stufe 1", timeout=10_000)
    expect(running).to_contain_text("Stufe 3", timeout=20_000)
    assert int(progress.input_value()) >= 75
    media.get_by_role("button", name="Anhalten").click()
    assert errors == []


def test_single_scenes_repeat_with_their_sound(page: Page, app: App, errors: list[str]) -> None:
    page.add_init_script(HEARD)
    media = scene(page, app)
    gag = media.get_by_role("button", name="Stufe 2, Einlage 1")
    gag.click()
    expect(gag).to_have_attribute("aria-pressed", "true")
    expect(frame(media)).to_have_text(re.compile("Bild [2-6] von 6"))
    # Zu hören ist erst etwas, wenn der Nutzer es will.
    sound = media.get_by_role("button", name="Mit Klang")
    expect(sound).to_have_attribute("aria-pressed", "false")
    page.wait_for_timeout(600)
    assert started(page) == 0
    sound.click()
    wait_until(page, lambda: started(page) >= 2, True)
    page.keyboard.press("Space")
    expect(media.get_by_role("button", name="Abspielen")).to_be_visible()
    before = started(page)
    page.wait_for_timeout(1200)
    assert started(page) == before
    game = media.get_by_role("button", name="Wie im Spiel")
    game.click()
    expect(game).to_have_attribute("aria-pressed", "true")
    expect(gag).to_have_attribute("aria-pressed", "false")
    # Geschlossen klingt nichts mehr.
    gag.click()
    page.keyboard.press("Escape")
    expect(media.locator(".all")).to_be_visible()
    before = started(page)
    page.wait_for_timeout(900)
    assert started(page) == before
    assert errors == []


def test_rest_building_and_work_stand_side_by_side(page: Page, app: App, errors: list[str]) -> None:
    media = scene(page, app)
    tabs = media.locator(".tabs")
    expect(tabs.get_by_role("button")).to_have_text(["Ruhe", "Bau", "Arbeit"])
    expect(tabs.get_by_role("button", name="Arbeit")).to_have_attribute("aria-pressed", "true")
    # Unter der Arbeit liegt das ruhende Gebäude, und nebenbei lässt sich entladen.
    whole = drawing(media)
    unload = media.locator(".together").get_by_role("button", name="Entladen")
    unload.click()
    wait_until(page, lambda: drawing(media) != whole, True)
    unload.click()
    wait_until(page, lambda: drawing(media) == whole, True)
    media.locator(".together").get_by_role("button", name="Ruhe").click()
    wait_until(page, lambda: drawing(media) != whole, True)

    tabs.get_by_role("button", name="Bau").click()
    expect(title(media)).to_have_text("kuppel_build")
    expect(media.get_by_role("slider", name="Fortschritt")).to_have_value("0")
    expect(media.locator(".scenes")).to_be_hidden()
    tabs.get_by_role("button", name="Ruhe").click()
    expect(title(media)).to_have_text("kuppel")
    page.keyboard.press("Escape")
    tile(media, "rover").click()
    expect(tabs).to_be_hidden()
    assert errors == []


def test_unloading_does_not_need_the_resting_building(
    page: Page, app: App, errors: list[str]
) -> None:
    def alone(route: Route) -> None:
        build = route.fetch().json()
        sheets = [sheet for sheet in build["boegen"] if sheet["name"] != "idle"]
        route.fulfill(json=build | {"boegen": sheets, "hinweis": "„kuppel“ fehlt darunter."})

    page.route(re.compile("/aufbau$"), alone)
    media = scene(page, app)
    beside = media.locator(".together").get_by_role("button")
    expect(beside).to_have_text(["Entladen"])
    before = drawing(media)
    beside.click()
    expect(beside).to_have_attribute("aria-pressed", "true")
    wait_until(page, lambda: drawing(media) != before, True)
    assert errors == []


def test_an_unknown_structure_shows_the_whole_sheet(
    page: Page, app: App, errors: list[str]
) -> None:
    media = shown(page, app)

    def unknown(route: Route) -> None:
        build = route.fetch().json()
        why = "Das ist eine Arbeitsszene, deren Aufbau das Büro nicht kennt."
        for sheet in build["boegen"]:
            sheet |= {"grund": why, "szenen": None}
        route.fulfill(json=build | {"grund": why})

    page.route(re.compile("/aufbau$"), unknown)
    tile(media, "kuppel_work").click()
    expect(media.locator(".why")).to_contain_text("Das ist eine Arbeitsszene")
    expect(media.locator(".lying.ready img")).to_be_visible()
    expect(media.locator(".below")).to_be_hidden()
    assert errors == []


def test_a_damaged_sheet_shows_what_is_left(page: Page, app: App) -> None:
    media = shown(page, app)
    _, found = read(page, LIBRARY)
    [rover] = [
        entry
        for each in found["gruppen"]
        for entry in each["eintraege"]
        if entry["name"] == "rover"
    ]
    [broken] = [file for file in rover["dateien"] if file["name"] == "drive_shadow.png"]
    page.route(
        re.compile(f"/dateien/{broken['id']}\\?"), lambda route: route.fulfill(body="kaputt")
    )
    tile(media, "rover").click()
    expect(media.locator(".why")).to_contain_text("Ein Bogen fehlt oder ist beschädigt")
    expect(media.locator(".lying.ready img")).to_be_visible()


PAINTED = """(node) => {
    const {data} = node.getContext("2d").getImageData(0, 0, node.width, node.height);
    const shown = data.filter((_, at) => at % 4 === 3);
    return shown.filter((each) => each > 8).length / shown.length;
}"""
"""Welcher Teil der Fläche bemalt ist."""


def test_masks_and_light_without_transparency_leave_no_black_box(
    page: Page, app: App, errors: list[str]
) -> None:
    """So kommen sie aus Blender: Schwarz heißt „hier ist nichts“."""
    media = shown(page, app)

    def painted() -> float:
        tile(media, "rover").click()
        media.locator(".beside").get_by_text("Nacht", exact=True).click()
        expect(media.locator(".lying.ready canvas")).to_be_visible()
        page.wait_for_timeout(300)
        return media.locator(".lying canvas").evaluate(PAINTED)

    before = painted()
    assert 0 < before < 0.8
    _, found = read(page, LIBRARY)
    [rover] = [
        entry
        for each in found["gruppen"]
        for entry in each["eintraege"]
        if entry["name"] == "rover"
    ]

    def solid(route: Route) -> None:
        picture = Image.open(BytesIO(route.fetch().body())).convert("RGBA")
        whole = Image.new("RGBA", picture.size, "black")
        whole.alpha_composite(picture)
        data = BytesIO()
        whole.convert("RGB").save(data, "PNG")
        route.fulfill(body=data.getvalue(), content_type="image/png")

    for each in rover["dateien"]:
        if each["ebene"] in ("team", "glow"):
            page.route(re.compile(f"/dateien/{each['id']}\\?"), solid)
    page.reload()
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    page.keyboard.press("m")
    assert painted() == pytest.approx(before, abs=0.03)
    assert errors == []


def test_layers_without_a_json_say_so(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    tile(media, "kuppel").click()
    expect(media.locator(".why")).to_contain_text("Daneben liegt keine JSON")
    expect(media.locator(".lying.ready img")).to_be_visible()
    # Ein gewöhnliches Bild braucht keine Erklärung.
    page.keyboard.press("Escape")
    tile(media, "hafen_bei_nacht").click()
    expect(media.locator(".lying.ready img")).to_be_visible()
    expect(media.locator(".why")).to_be_empty()
    assert errors == []


def test_while_a_movement_loads_the_old_picture_stays(
    page: Page, app: App, errors: list[str]
) -> None:
    media = shown(page, app)
    _, found = read(page, LIBRARY)
    [walk] = [
        file
        for each in found["gruppen"]
        for entry in each["eintraege"]
        for file in entry["dateien"]
        if file["name"] == "walk_color.png"
    ]
    held: list[Route] = []
    page.route(re.compile(f"/dateien/{walk['id']}\\?"), held.append)
    tile(media, "lotse").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    before = drawing(media)
    media.get_by_role("button", name="Gehen").click()
    wait_until(page, lambda: len(held), 1)
    media.get_by_title("Teamfarbe Blau").click()
    media.get_by_role("slider", name="Richtung").fill("3")
    assert drawing(media) == before
    held[0].continue_()
    wait_until(page, lambda: drawing(media) != before, True)
    assert errors == []


def test_a_new_rendering_leaves_the_chosen_file_open(
    page: Page, app: App, errors: list[str]
) -> None:
    media = shown(page, app)
    _, found = read(page, LIBRARY)
    [lotse] = [
        entry
        for each in found["gruppen"]
        for entry in each["eintraege"]
        if entry["name"] == "lotse"
    ]
    image = media.locator(".lying img")
    chosen = media.get_by_role("button", name="walk, shadow")
    tile(media, "lotse").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    media.get_by_role("button", name="Gehen").click()
    chosen.click()
    expect(image).to_be_visible()
    before = image.get_attribute("src")

    # Das Team rendert alles neu: Die Liste nennt beim nächsten Nachsehen neue Zeiten.
    late = "2027-01-01T10:00:00+01:00"
    lotse |= {"geaendert": late, "beschrieben": late}
    for file in lotse["dateien"]:
        file["geaendert"] = late
    page.route(
        re.compile(r"/mediathek\?stand="),
        lambda route: route.fulfill(json=found | {"stand": "neu"}),
        times=1,
    )
    with page.expect_response("**/aufbau", timeout=12_000):
        pass
    expect(image).to_have_attribute("src", re.compile("v=2027"))
    expect(chosen).to_have_attribute("aria-pressed", "true")
    expect(image).to_be_visible()
    expect(media.locator(".lying canvas")).to_be_hidden()
    assert image.get_attribute("src") != before
    # Zurück beim Sprite ist es noch dieselbe Bewegung.
    media.get_by_role("button", name="Zusammengesetzt").click()
    expect(media.locator(".lying.ready canvas")).to_be_visible()
    expect(media.get_by_role("button", name="Gehen")).to_have_attribute("aria-pressed", "true")
    assert errors == []


def test_without_an_answer_the_view_says_why_and_asks_again(page: Page, app: App) -> None:
    media = shown(page, app)
    # Erst die Kachel, dann die Ansicht: Beide bekommen keine Antwort.
    silent = re.compile("/aufbau$")
    page.route(silent, lambda route: route.fulfill(status=503, json={"detail": "Schweigen."}))
    tile(media, "lotse").click()
    expect(media.locator(".why")).to_have_text("Schweigen.")
    expect(media.locator(".lying.ready img")).to_be_visible()
    page.unroute(silent)
    expect(media.locator(".lying.ready canvas")).to_be_visible(timeout=12_000)
    expect(media.locator(".why")).to_be_empty()


def test_only_what_is_in_sight_is_loaded(page: Page, app: App, errors: list[str]) -> None:
    """Ein Spiel hat Tausende Bilder. Wer sie öffnet, soll nicht alle laden."""
    page.goto(app.demo_at(62))
    _, found = read(page, LIBRARY)
    [group_of_pictures] = [each for each in found["gruppen"] if each["name"] == "gebaeude"]
    picture = group_of_pictures["eintraege"][0]
    found["gruppen"] = [
        group_of_pictures
        | {
            "eintraege": [
                picture
                | {"id": f"e{nr}", "name": f"bild_{nr:04}"}
                | {"dateien": [picture["dateien"][0] | {"id": f"d{nr}"}]}
                for nr in range(3600)
            ]
        }
    ]
    asked: set[str] = set()

    def preview(route: Route) -> None:
        asked.add(route.request.url)
        route.fulfill(content_type="image/svg+xml", body=DOT)

    page.route(re.compile(r"/mediathek(\?.*)?$"), lambda route: route.fulfill(json=found))
    page.route("**/vorschau*", preview)
    page.keyboard.press("m")
    media = page.locator("#media")
    expect(media.locator(".thumb.ready").first).to_be_visible()
    expect(media.locator(".found")).to_have_text("3.600 Einträge")
    page.wait_for_timeout(300)
    assert 0 < len(asked) < 150
    assert media.locator(".thing").count() < 600

    # Wer sucht, findet auch, was noch nicht dasteht, und wer weiterrollt, bekommt mehr.
    media.get_by_role("searchbox").fill("bild_3599")
    expect(media.locator(".thing strong")).to_have_text(["bild_3599"])
    media.get_by_role("searchbox").fill("")
    before = media.locator(".thing").count()
    media.locator(".roll").evaluate("(node) => node.scrollTo(0, node.scrollHeight)")
    expect(media.locator(".thing").nth(before)).to_be_attached()
    # Das letzte Bild öffnen und zurück: Die Übersicht steht wieder bei ihm.
    media.locator(".thing").first.click()
    media.get_by_role("button", name="Zurück (Pfeil links)").click()
    expect(title(media)).to_have_text("bild_3599")
    page.keyboard.press("Escape")
    expect(tile(media, "bild_3599")).to_be_focused()
    # Das große Bild zu einer erfundenen Kennung gibt es nicht, sonst ist alles gut.
    assert all("404" in error for error in errors)


def tidied(page: Page, app: App) -> Locator:
    """„Aufräumen“, frisch gesucht."""
    media = shown(page, app)
    media.get_by_role("button", name="Aufräumen", exact=True).click()
    expect(finding(media, "logo")).to_be_visible()
    return media


def finding(media: Locator, name: str) -> Locator:
    return media.locator(".finding").filter(has=media.page.get_by_text(name, exact=True))


def test_what_is_to_tidy_up_goes_to_the_lead(page: Page, app: App, errors: list[str]) -> None:
    media = tidied(page, app)
    for kind in ("Vermutlich unbenutzt", "Doppelt", "Auffällig groß", "Unvollständig"):
        expect(media.get_by_role("heading", name=re.compile(f"^{kind}"))).to_be_visible()
    expect(finding(media, "kuppel_work")).to_have_count(0)
    send = media.get_by_role("button", name="Aufräumen lassen")
    expect(send).to_be_disabled()
    media.get_by_role("checkbox", name="logo auswählen").check()
    media.get_by_role("checkbox", name="funkspruch.wav auswählen").check()
    expect(media.locator(".how-chosen")).to_have_text("2 ausgewählt")
    send.click()
    expect(media).to_be_hidden()
    words = page.locator("#card textarea")
    expect(words).to_have_value(re.compile(r"- `entwuerfe/logo\.svg`\n"))
    expect(words).to_have_value(re.compile(r"`funkspruch\.wav`, genannt in `spiel/klaenge\.gd`"))
    assert "kiste" not in words.input_value()
    assert errors == []


def test_a_finding_that_is_fine_stays_away(page: Page, app: App, errors: list[str]) -> None:
    media = tidied(page, app)
    media.get_by_role("button", name="ui_klick ist in Ordnung").click()
    expect(finding(media, "ui_klick")).to_have_count(0)
    page.reload()
    expect(page.locator("#office h2")).to_be_visible()
    page.keyboard.press("m")
    media.get_by_role("button", name="Aufräumen", exact=True).click()
    expect(finding(media, "logo")).to_be_visible()
    expect(finding(media, "ui_klick")).to_have_count(0)
    media.get_by_text("In Ordnung: 1 Eintrag").click()
    media.get_by_role("button", name="ui_klick wieder in die Liste").click()
    expect(finding(media, "ui_klick")).to_be_visible()
    assert errors == []


def test_chosen_here_and_settled_in_a_second_window(
    page: Page, app: App, errors: list[str]
) -> None:
    media = tidied(page, app)
    for name in ("logo", "funkspruch.wav"):
        media.get_by_role("checkbox", name=f"{name} auswählen").check()
    second = page.context.new_page()
    second.goto(page.url)
    expect(second.locator("#office h2")).to_be_visible()
    second.keyboard.press("m")
    there = second.locator("#media")
    there.get_by_role("button", name="Aufräumen", exact=True).click()
    there.get_by_role("button", name="logo ist in Ordnung").click()
    expect(finding(there, "logo")).to_have_count(0)
    second.close()
    media.get_by_role("button", name="Noch einmal nachsehen").click()
    expect(finding(media, "logo")).to_have_count(0)
    expect(media.locator(".how-chosen")).to_have_text("1 ausgewählt")
    media.get_by_role("checkbox", name="funkspruch.wav auswählen").uncheck()
    expect(media.get_by_role("button", name="Aufräumen lassen")).to_be_disabled()
    assert errors == []


def test_leaving_while_it_searches(page: Page, app: App, errors: list[str]) -> None:
    """Bei einem großen Projekt dauert es Sekunden: Wer wiederkommt, wartet auf dieselbe Suche."""
    media = shown(page, app)
    waiting: list[Route] = []
    page.route("**/mondhafen/mediathek/aufraeumen", waiting.append)
    begin = media.get_by_role("button", name="Aufräumen", exact=True)
    looking = media.get_by_text("Das Büro liest den Code")
    begin.click()
    expect(looking).to_be_visible()
    page.keyboard.press("Escape")
    begin.click()
    expect(looking).to_be_visible()
    assert len(waiting) == 1
    waiting.pop().continue_()
    expect(finding(media, "logo")).to_be_visible()
    expect(looking).to_have_count(0)
    # Ein anderes Büro sucht für sich, auch wenn die alte Suche noch läuft.
    media.get_by_role("button", name="Noch einmal nachsehen").click()
    expect(looking).to_be_visible()
    same = page.request.get(f"{app.url}/api/bueros/mondhafen/mediathek").json()
    page.route("**/vereinsseite/mediathek*", lambda route: route.fulfill(json=same))
    page.route(
        "**/vereinsseite/mediathek/{dateien,eintraege}/**",
        lambda route: route.fulfill(content_type="image/svg+xml", body=DOT),
    )
    nothing = '{"vollstaendig": true, "code": true, "befunde": []}'
    page.route("**/vereinsseite/mediathek/aufraeumen", lambda route: route.fulfill(body=nothing))
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    if media.is_hidden():
        page.keyboard.press("m")
    begin.click()
    done = media.get_by_text("Hier gibt es nichts aufzuräumen.")
    expect(done).to_be_visible()
    with page.expect_response("**/mondhafen/mediathek/aufraeumen"):
        waiting.pop().continue_()
    expect(done).to_be_visible()
    expect(media.locator(".finding")).to_have_count(0)
    assert errors == []


def test_from_a_finding_to_its_picture_and_back(page: Page, app: App, errors: list[str]) -> None:
    media = tidied(page, app)
    name = finding(media, "logo").get_by_role("button", name="logo", exact=True)
    name.click()
    expect(title(media)).to_have_text("logo")
    page.keyboard.press("Escape")
    expect(name).to_be_focused()
    page.keyboard.press("Escape")
    expect(media.locator(".thing")).to_have_count(23)
    expect(media.get_by_role("button", name="Aufräumen", exact=True)).to_be_focused()
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    assert errors == []


def test_a_sound_to_tidy_up_plays_in_the_list_of_sounds_and_leads_back(
    page: Page, app: App, errors: list[str]
) -> None:
    page.add_init_script(HEARD)
    media = tidied(page, app)
    looked: list[str] = []
    page.on("request", lambda sent: looked.append(sent.url) if "aufraeumen" in sent.url else None)
    media.get_by_role("checkbox", name="logo auswählen").check()
    sound = finding(media, "ui_klick").get_by_role("button", name="ui_klick", exact=True)
    begin = media.get_by_role("button", name="Aufräumen", exact=True)
    for back in ("Esc", "Aufräumen"):
        sound.click()
        expect(media.locator(".player strong")).to_have_text("ui_klick")
        expect(row(media, "ui_klick")).to_be_focused()
        expect(media.locator(".finding").first).to_be_hidden()
        media.get_by_role("button", name="Wiederholen").click()
        row(media, "music_hafen").click()
        wait_until(page, lambda: lengths(page), [6])
        if back == "Esc":
            page.keyboard.press("Escape")
        else:
            begin.click()
        # Es ist still, und Auswahl und Funde stehen noch da, ohne neue Suche.
        expect(sound).to_be_focused()
        assert lengths(page) == []
        expect(media.locator(".how-chosen")).to_have_text("1 ausgewählt")
    before = started(page)
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Space")
    expect(media.locator(".how-chosen")).to_have_text("2 ausgewählt")
    assert started(page) == before
    assert looked == []
    # Die Übersicht dahinter zeigt wieder alles, nicht nur Klänge.
    page.keyboard.press("Escape")
    expect(media.locator(".thing")).to_have_count(23)
    # Wer beim Anhören eine andere Art wählt, ist mit dem Aufräumen fertig.
    begin.click()
    sound.click()
    media.get_by_text("Bilder", exact=True).click()
    expect(tile(media, "kuppel")).to_be_visible()
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    assert errors == []


def test_tidying_up_from_the_sounds_makes_it_quiet(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    sounds.get_by_role("button", name="Wiederholen").click()
    row(sounds, "music_hafen").click()
    wait_until(page, lambda: lengths(page), [6])
    sounds.get_by_role("button", name="Aufräumen", exact=True).click()
    expect(finding(sounds, "logo")).to_be_visible()
    assert lengths(page) == []
    page.locator("#media .tidying .kinds h4").first.click()
    page.keyboard.press("Space")
    page.keyboard.press("ArrowDown")
    page.wait_for_timeout(200)
    assert lengths(page) == []
    page.keyboard.press("Escape")
    expect(sounds.locator(".sound")).to_have_count(8)
    expect(sounds.locator(".player")).to_be_visible()
    assert errors == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_accessible_and_nothing_protrudes(
    page: Page, app: App, errors: list[str], theme: str, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(62))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    expect(page.locator(".on-shelf").first).to_be_visible()
    ready(page)
    accessible(page)
    page.keyboard.press("m")
    media = page.locator("#media")
    group(media, "gebaeude").click()
    media.get_by_text("Ordnen", exact=True).click()
    for look in ("lotse", "kuppel_work", "rover_faehrt", None):
        if look:
            group(media, "Alles").click()
            tile(media, look).click()
            expect(media.locator("dl:visible")).to_contain_text("Pfad")
        ready(page)
        accessible(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
        page.keyboard.press("Escape")
        if look:
            expect(media.locator(".all")).to_be_visible()
    page.keyboard.press("m")
    media.get_by_role("button", name="Aufräumen", exact=True).click()
    expect(finding(media, "logo")).to_be_visible()
    ready(page)
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    # Mit Klängen: noch keiner gewählt, einer mit Varianten im Vergleich, einer, der nicht geht.
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    expect(media.locator(".sound")).to_have_count(8)
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    for name in ("loop_wind", "schleuse", "funk_ansage"):
        row(media, name).click()
        expect(media.locator("dl:visible")).to_contain_text("Pfad")
        if name == "loop_wind":
            media.get_by_role("button", name="Vergleichen", exact=True).click()
        accessible(page)
        assert "\n".join(page.evaluate(PROTRUDING)) == ""
    # Neben einer offenen Karte ist es enger.
    page.keyboard.press("1")
    expect(page.locator("#card")).to_be_visible()
    media.get_by_role("button", name="schleuse, Variante 2").click()
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    level = media.get_by_role("slider", name="Lautstärke").bounding_box()
    wave = media.locator(".wave").bounding_box()
    assert level
    assert wave
    assert level["x"] + level["width"] <= wave["x"] + wave["width"] + 1
    assert errors == []


HEARD = """
    window.heard = [];
    const start = AudioBufferSourceNode.prototype.start;
    AudioBufferSourceNode.prototype.start = function (when, at) {
        const sound = {node: this, at, on: true};
        heard.push(sound);
        this.addEventListener("ended", () => { sound.on = false; });
        return start.call(this, when, at);
    };
    const stop = AudioBufferSourceNode.prototype.stop;
    AudioBufferSourceNode.prototype.stop = function () {
        heard.find(({node}) => node === this).on = false;
        return stop.call(this);
    };
"""
"""Merkt sich jeden Klang, den die Seite abspielt: Hören kann ihn hier niemand."""


def lengths(page: Page) -> list[float]:
    """Wie lang die Klänge sind, die gerade laufen."""
    return page.evaluate(
        "heard.filter(({on}) => on).map(({node}) => Math.round(node.buffer.duration * 10) / 10)"
    )


def started(page: Page) -> int:
    return page.evaluate("heard.length")


@pytest.fixture
def sounds(page: Page, app: App) -> Locator:
    """Die Mediathek bei den Klängen, geöffnet am Plattenspieler."""
    page.add_init_script(HEARD)
    page.goto(app.demo_at(62))
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    ready(page)
    click_in_the_room(page, page.get_by_role("button", name="8 Klänge anhören"))
    media = page.locator("#media")
    expect(media.locator(".sound")).to_have_count(8)
    return media


def test_sounds_stand_in_groups_and_nothing_plays_by_itself(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    heads = sounds.locator(".roll h3 span:first-child")
    expect(heads).to_have_text(["Musik", "Schleifen", "Oberfläche", "rover", "Einzelne"])
    expect(sounds.locator(".variants .choice")).to_have_text(["1", "2", "3"])
    expect(sounds.locator(".player")).to_contain_text("Ein Klick oder die Leertaste")
    expect(sounds.locator(".all .side")).to_be_hidden()
    page.wait_for_timeout(300)
    assert started(page) == 0
    assert errors == []


def test_one_sound_after_the_other_until_the_library_closes(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    player = sounds.locator(".player")
    row(sounds, "music_hafen").click()
    expect(player.locator("strong")).to_have_text("music_hafen")
    expect(player.locator(".time")).to_have_text(re.compile(r"^\d,\d / 6,0 s$"))
    expect(sounds.locator(".sound.sounding strong")).to_have_text("music_hafen")
    expect(sounds.locator("dl:visible")).to_contain_text("music_hafen.wav")
    expect(sounds.locator("dl:visible")).to_contain_text("6 Sekunden")
    assert lengths(page) == [6]

    # Mit den Pfeiltasten zum nächsten, und der vorige ist still.
    page.keyboard.press("ArrowDown")
    expect(row(sounds, "loop_wind")).to_be_focused()
    wait_until(page, lambda: lengths(page), [2])
    page.keyboard.press("ArrowUp")
    wait_until(page, lambda: lengths(page), [6])
    # Die Leertaste hält an und macht an derselben Stelle weiter.
    page.keyboard.press("Space")
    expect(player.get_by_role("button", name="Abspielen (Leertaste)")).to_be_visible()
    assert lengths(page) == []
    page.keyboard.press("Space")
    wait_until(page, lambda: lengths(page), [6])
    assert page.evaluate("heard.at(-1).at") > 0
    # Springen: ein Klick in die Mitte der Wellenform.
    player.locator(".wave").click()
    assert page.evaluate("heard.at(-1).at") == pytest.approx(3, abs=0.1)
    assert lengths(page) == [6]

    page.keyboard.press("m")
    expect(sounds).to_be_hidden()
    assert lengths(page) == []
    before = started(page)
    page.keyboard.press("m")
    expect(sounds.locator(".sound")).to_have_count(8)
    assert started(page) == before
    assert errors == []


@pytest.mark.parametrize("way", ["Esc", "Kreuz", "andere Art", "anderes Büro"])
def test_every_way_out_ends_the_sound(
    page: Page, sounds: Locator, errors: list[str], way: str
) -> None:
    sounds.get_by_role("button", name="Wiederholen").click()
    row(sounds, "music_hafen").click()
    wait_until(page, lambda: lengths(page), [6])
    if way == "Esc":
        page.keyboard.press("Escape")
        expect(sounds).to_be_hidden()
    elif way == "Kreuz":
        sounds.get_by_role("button", name="Mediathek schließen").click()
        expect(sounds).to_be_hidden()
    elif way == "andere Art":
        sounds.get_by_text("Bilder", exact=True).click()
        expect(sounds.locator(".player")).to_be_hidden()
    else:
        offices = page.get_by_role("navigation", name="Büros")
        offices.get_by_role("button", name=re.compile("^Vereinsseite")).click()
        expect(page.locator("#office h2")).to_have_text("Vereinsseite")
    wait_until(page, lambda: lengths(page), [])
    assert errors == []


def test_escape_ends_the_sound_also_from_the_card_beside_it(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    sounds.get_by_role("button", name="Wiederholen").click()
    row(sounds, "music_hafen").click()
    wait_until(page, lambda: lengths(page), [6])
    page.keyboard.press("1")
    expect(page.locator("#card")).to_be_visible()
    page.locator("#card textarea").first.click()
    page.keyboard.press("Escape")
    # Die Karte geht zu, die Mediathek bleibt offen, und es ist trotzdem still.
    expect(page.locator("#card")).to_be_hidden()
    expect(sounds).to_be_visible()
    assert lengths(page) == []
    assert errors == []


def test_a_loop_goes_on_until_the_user_ends_it(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    row(sounds, "loop_wind").click()
    wait_until(page, lambda: lengths(page), [2])
    # Ohne Wunsch endet auch eine Schleife.
    expect(sounds.locator(".sound.sounding")).to_have_count(0)
    repeat = sounds.get_by_role("button", name="Wiederholen")
    repeat.click()
    expect(repeat).to_have_attribute("aria-pressed", "true")
    row(sounds, "loop_wind").click()
    before = started(page)
    page.wait_for_timeout(2600)
    # Dieselbe Quelle läuft weiter, darum gibt es keine Lücke.
    assert (lengths(page), started(page)) == ([2], before)
    page.keyboard.press("Escape")
    assert lengths(page) == []
    assert errors == []


def test_two_sounds_are_compared_at_the_same_point(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    player = sounds.locator(".player")
    sounds.get_by_role("button", name="Wiederholen").click()
    row(sounds, "loop_wind").click()
    player.get_by_role("button", name="Vergleichen", exact=True).click()
    expect(player).to_contain_text("„loop_wind“ ist gemerkt.")
    row(sounds, "music_hafen").click()
    wait_until(page, lambda: lengths(page), [6])
    page.wait_for_timeout(400)
    player.get_by_role("button", name="Umschalten zu loop_wind").click()
    wait_until(page, lambda: lengths(page), [2])
    assert page.evaluate("heard.at(-1).at") >= 0.3
    expect(player.locator("strong")).to_have_text("loop_wind")
    player.get_by_role("button", name="Umschalten zu music_hafen").click()
    wait_until(page, lambda: lengths(page), [6])
    player.get_by_role("button", name="Nicht mehr vergleichen").click()
    expect(player.get_by_role("button", name="Vergleichen", exact=True)).to_be_visible()
    assert errors == []


def test_a_search_without_a_match_keeps_the_sound_and_the_comparison(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    player = sounds.locator(".player")
    repeat = player.get_by_role("button", name="Wiederholen")
    repeat.click()
    row(sounds, "loop_wind").click()
    player.get_by_role("button", name="Vergleichen", exact=True).click()
    wait_until(page, lambda: lengths(page), [2])
    search = sounds.get_by_role("searchbox")
    search.fill("hafne")
    expect(sounds).to_contain_text("Dazu passt nichts")
    assert lengths(page) == [2]
    expect(repeat).to_have_attribute("aria-pressed", "true")
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    # Auch ohne Zeile in der Liste lässt er sich anhalten.
    player.get_by_role("button", name=re.compile("^Anhalten")).click()
    assert lengths(page) == []
    search.fill("hafen")
    row(sounds, "music_hafen").click()
    expect(player.get_by_role("button", name="Umschalten zu loop_wind")).to_be_visible()
    assert errors == []


def test_keys_do_what_the_place_of_the_focus_promises(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    player = sounds.locator(".player")
    sounds.get_by_role("button", name="Wiederholen").click()
    # Gleich nach der Wahl der Art, und nach der Lautstärke: Die Leertaste spielt ab und hält an.
    sounds.get_by_text("Klänge", exact=True).click()
    page.keyboard.press("Space")
    wait_until(page, lambda: lengths(page), [6])
    volume = player.get_by_role("slider", name="Lautstärke")
    volume.focus()
    page.keyboard.press("ArrowRight")
    expect(volume).to_have_value("75")
    page.keyboard.press("Space")
    wait_until(page, lambda: lengths(page), [])
    # In den Angaben rollen auf und ab.
    sounds.locator("dl:visible").focus()
    page.keyboard.press("ArrowDown")
    expect(player.locator("strong")).to_have_text("music_hafen")
    # Im Suchfeld ist die Leertaste ein Zeichen.
    search = sounds.get_by_role("searchbox")
    search.focus()
    page.keyboard.press("Space")
    expect(search).to_have_value(" ")
    page.wait_for_timeout(200)
    assert lengths(page) == []
    assert errors == []


def test_a_row_plays_the_file_the_browser_knows_and_nothing_too_long(
    page: Page, app: App, errors: list[str]
) -> None:
    """Neben dem Klang liegt eine AIFF und steht vorn; ein anderer dauert eine halbe Stunde."""

    def listed(route: Route) -> None:
        answer = route.fetch()
        if answer.status != 200:
            return route.fulfill(response=answer)
        library = answer.json()
        for entry in (each for group in library["gruppen"] for each in group["eintraege"]):
            [first, *_] = entry["dateien"]
            if entry["name"] == "rover_hupe":
                entry["dateien"].insert(0, {**first, "id": "x" * 8, "name": "rover_hupe.aiff"})
            if entry["name"] == "rover_motor":
                first["groesse"] = 9_000_000
        return route.fulfill(response=answer, json=library)

    def described(route: Route) -> None:
        answer = route.fetch()
        details = answer.json()
        for file in details["dateien"]:
            if file["pfad"].endswith("rover_motor.wav"):
                file["dauer"] = 1800
        route.fulfill(response=answer, json=details)

    page.route(re.compile(r"/mediathek(\?.*)?$"), listed)
    page.route(re.compile(r"/mediathek/eintraege/[^/]+$"), described)
    page.add_init_script(HEARD)
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    media = page.locator("#media")
    row(media, "rover_hupe").click()
    wait_until(page, lambda: started(page), 1)
    expect(media.locator("dl:visible")).to_contain_text("rover_hupe.wav")
    row(media, "rover_motor").click()
    expect(media.locator(".player")).to_contain_text("Dieser Klang ist zu groß")
    expect(row(media, "rover_motor")).to_contain_text("hier nicht abspielbar")
    assert started(page) == 1
    assert errors == []


def test_variants_volume_and_a_format_the_browser_does_not_know(
    page: Page, sounds: Locator, errors: list[str]
) -> None:
    player = sounds.locator(".player")
    sounds.get_by_role("button", name="schleuse, Variante 2").click()
    expect(player.locator("strong")).to_have_text("schleuse, Variante 2")
    page.keyboard.press("ArrowRight")
    expect(player.locator("strong")).to_have_text("schleuse, Variante 3")

    row(sounds, "funk_ansage").click()
    expect(player).to_contain_text("Das Format „aiff“ spielt dein Browser nicht ab.")
    expect(player.get_by_role("button", name=re.compile("^Abspielen"))).to_be_disabled()
    expect(sounds.locator("dl:visible")).to_contain_text("funk_ansage.aiff")
    assert lengths(page) == []

    volume = player.get_by_role("slider", name="Lautstärke")
    with page.expect_response("**/api/einstellungen/lautstaerke"):
        volume.fill("25")
    page.reload()
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    expect(volume).to_have_value("25")
    assert errors == []


def test_the_volume_is_a_setting_and_the_record_turns_while_a_sound_plays(
    page: Page, app: App, errors: list[str]
) -> None:
    page.goto(app.demo_at(62))
    ready(page)
    page.get_by_role("button", name="8 Klänge anhören").press("Enter")
    media = page.locator("#media")
    volume = media.get_by_role("slider", name="Lautstärke")
    expect(volume).to_have_value("70")
    # Was in den Einstellungen steht, gilt gleich auch im Abspieler.
    assert post(page, "einstellungen/lautstaerke", {"wert": 40})[0] == 200
    expect(volume).to_have_value("40")
    media.get_by_role("button", name="Wiederholen").click()
    row(media, "music_hafen").click()
    expect(media.locator(".record")).to_have_class(re.compile("turning"))
    # Der Schalter hält die Platte gleich an, der Klang läuft weiter.
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    expect(media.locator(".record")).not_to_have_class(re.compile("turning"))
    expect(media.locator(".sound.sounding")).to_have_count(1)
    page.locator("#motion").get_by_text("An", exact=True).click()
    expect(media.locator(".record")).to_have_class(re.compile("turning"))
    assert errors == []


def test_a_sound_among_all_media_plays_in_the_list_of_sounds(
    page: Page, app: App, errors: list[str]
) -> None:
    page.add_init_script(HEARD)
    media = shown(page, app)
    tile(media, "rover_motor").click()
    expect(media.locator(".player strong")).to_have_text("rover_motor")
    expect(row(media, "rover_motor")).to_be_focused()
    wait_until(page, lambda: started(page), 1)
    # Beim Blättern durch die Bilder kommt kein Klang dazwischen.
    media.get_by_text("Alles", exact=True).last.click()
    tile(media, "kuppel").click()
    expect(media.locator(".position")).to_have_text(re.compile("von 15$"))
    assert errors == []


def test_the_overview_has_no_facts_about_a_sound(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    facts = media.locator(".all .side")
    # Die Klänge waren noch nie zu sehen.
    expect(facts).to_be_hidden()
    kinds = media.locator(".tools")
    kinds.get_by_text("Klänge", exact=True).click()
    row(media, "music_hafen").click()
    expect(facts).to_contain_text("Pfad")
    kinds.get_by_text("Alles", exact=True).click()
    expect(media.locator(".thing")).to_have_count(23)
    expect(facts).to_be_hidden()
    assert errors == []
