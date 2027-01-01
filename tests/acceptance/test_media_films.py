"""Filme, bewegte Bilder und der Vergleich mit einer anderen Fassung (Spec 3.11)."""

import re
from collections.abc import Callable
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, Response, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_media import group, shown, tile
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_page import wait_until
from tests.acceptance.test_panels import PROTRUDING


@pytest.fixture(autouse=True)
def patience(page: Page) -> None:
    page.set_default_timeout(8000)


def opened(media: Locator, name: str) -> Locator:
    tile(media, name).click()
    expect(media.locator(".single h3")).to_have_text(name)
    expect(media.locator(".lying:not(.other)")).to_have_class(re.compile(r"\bready\b"))
    return media


def films(page: Page) -> list[dict[str, Any]]:
    """Die jetzige Fassung zuerst, dann die andere."""
    return page.evaluate(
        """[...document.querySelectorAll("#media .lying:not(.other) video, #media .other video")]
            .sort((one) => one.closest(".other") ? 1 : -1)
            .map((film) => ({at: film.currentTime, runs: !film.paused, quiet: film.muted,
                loop: film.loop, speed: film.playbackRate}))"""
    )


def until(page: Page, look: Callable[[], bool]) -> None:
    wait_until(page, look, True)


def button(media: Locator, name: str) -> Locator:
    return media.get_by_role("button", name=name, exact=True)


def compared(media: Locator) -> Locator:
    """Schaltet den Vergleich ein und wartet, bis die andere Fassung zu sehen ist."""
    button(media, "Vergleichen").click()
    other = media.locator(".other")
    expect(other).to_have_class(re.compile(r"\bready\b"))
    return other


def test_a_film_plays_stops_jumps_and_repeats(page: Page, app: App, errors: list[str]) -> None:
    answers: list[Response] = []
    page.on("response", answers.append)
    media = opened(shown(page, app), "rover_faehrt")
    expect(media.locator("dl:visible")).to_contain_text("320 × 180 Pixel")
    expect(media.locator("dl:visible")).to_contain_text("2 Sekunden")
    assert films(page) == [{"at": 0, "runs": False, "quiet": False, "loop": False, "speed": 1}]
    media.locator(".playing:visible").get_by_text("¼", exact=True).click()
    button(media, "Abspielen").click()
    until(page, lambda: films(page)[0]["at"] > 0.1)
    page.keyboard.press("Space")
    expect(button(media, "Abspielen")).to_be_visible()
    [film] = films(page)
    assert (film["runs"], film["speed"]) == (False, 0.25)
    line = media.get_by_role("slider", name="Stelle im Film")
    line.fill("1.5")
    expect(media.locator(".frame:visible")).to_have_text("0:01,5 von 0:02,0")
    button(media, "Schleife").click()
    media.locator(".switch:visible").get_by_text("2", exact=True).click()
    button(media, "Abspielen").click()
    until(page, lambda: films(page)[0]["at"] < 1)
    assert films(page)[0]["runs"]
    button(media, "Ton").click()
    assert films(page)[0]["quiet"]
    # Der Browser holt den Film in Stücken.
    parts = [each.status for each in answers if each.headers.get("content-type") == "video/webm"]
    assert set(parts) == {206}
    button(media, "Zurück zur Übersicht").click()
    assert page.evaluate("document.querySelectorAll('#media video[src]').length") == 0
    assert errors == []


def test_a_film_moves_on_picture_by_picture(page: Page, app: App, errors: list[str]) -> None:
    media = opened(shown(page, app), "rover_faehrt")
    page.locator("#media .lying:not(.other)").focus()
    seen = [0.0]
    # Er hat zwölf Bilder je Sekunde.
    for number, key in ((1, "."), (2, "."), (1, ","), (0, ","), (23, ",")):
        page.keyboard.press(key)
        middle = (number + 0.5) / 12
        until(page, lambda middle=middle: abs(films(page)[0]["at"] - middle) < 0.02)
        seen.append(films(page)[0]["at"])
    assert len(set(seen)) == 5
    media.get_by_role("button", name="Ein Bild weiter").locator("visible=true").click()
    until(page, lambda: films(page)[0]["at"] < 0.1)
    assert errors == []


def test_quick_steps_count_from_where_the_user_was(page: Page, app: App, errors: list[str]) -> None:
    """Beim ersten Schritt misst die Seite, wie lang ein Bild ist. Das darf niemand merken."""
    media = shown(page, app)
    line = media.get_by_role("slider", name="Stelle im Film")

    def afresh() -> None:
        """Neu geöffnet, weiß die Seite nicht mehr, wie lang ein Bild ist."""
        if media.locator(".single").is_visible():
            button(media, "Zurück zur Übersicht").click()
        opened(media, "rover_faehrt")

    def stands_at(number: int) -> None:
        middle = (number + 0.5) / 12
        until(page, lambda: abs(films(page)[0]["at"] - middle) < 0.02)
        page.wait_for_timeout(400)  # Und dort bleibt er.
        assert abs(films(page)[0]["at"] - middle) < 0.02

    afresh()
    line.fill("1")
    line.evaluate("(node) => { window.seen = []; setInterval(() => seen.push(+node.value), 5); }")
    page.keyboard.press(".")
    page.keyboard.press(".")
    stands_at(14)
    # Solange sie misst, bleibt der Regler, wo der Nutzer ihn hingestellt hat.
    assert page.evaluate("Math.min(...seen)") == 1
    for _ in range(3):
        page.keyboard.press(".")
    stands_at(17)

    # Gehalten, öfter als der Film Bilder hat.
    afresh()
    for _ in range(26):
        page.keyboard.press(",")
    stands_at(22)

    # Springt der Nutzer inzwischen woandershin, gilt das.
    afresh()
    page.keyboard.press(".")
    line.fill("0.5")
    page.wait_for_timeout(1200)
    assert films(page)[0]["at"] == 0.5
    page.keyboard.press(".")
    stands_at(7)

    # Spielt er ab, geht es dort los, wo er war.
    afresh()
    line.fill("1")
    media.locator(".playing:visible").get_by_text("¼", exact=True).click()
    page.keyboard.press(".")
    page.keyboard.press("Space")
    page.wait_for_timeout(1200)
    [film] = films(page)
    assert film["runs"]
    assert 1.1 < film["at"] < 1.5
    page.keyboard.press("Space")
    assert errors == []


def test_a_film_never_starts_by_itself_but_a_moving_picture_does(
    page: Page, app: App, errors: list[str]
) -> None:
    media = shown(page, app)
    page.locator("#motion").get_by_text("An", exact=True).click()
    opened(media, "rover_faehrt")
    expect(button(media, "Abspielen")).to_be_visible()
    assert not films(page)[0]["runs"]
    button(media, "Zurück zur Übersicht").click()
    opened(media, "funkfeuer")
    expect(button(media, "Anhalten")).to_be_visible()
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    expect(button(media, "Abspielen")).to_be_visible()
    assert errors == []


def test_a_moving_picture_stops_and_steps(page: Page, app: App, errors: list[str]) -> None:
    media = opened(shown(page, app), "funkfeuer")
    frame = media.locator(".frame:visible")
    expect(frame).to_have_text("Bild 1 von 8")
    look = "document.querySelector('#media .lying:not(.other) canvas').toDataURL()"
    first = page.evaluate(look)
    page.keyboard.press(",")
    expect(frame).to_have_text("Bild 8 von 8")
    media.get_by_role("slider", name="Stelle im Film").fill("3")
    expect(frame).to_have_text("Bild 4 von 8")
    # Auch wer schneller drückt, als sich ein Bild auspacken lässt, kommt so viele Bilder weiter.
    page.evaluate(
        """() => {
            const field = document.querySelector("#media .lying:not(.other)");
            const press = () => new KeyboardEvent("keydown", {key: ".", bubbles: true});
            for (let count = 0; count < 3; count += 1) field.dispatchEvent(press());
        }"""
    )
    expect(frame).to_have_text("Bild 7 von 8")
    media.get_by_role("slider", name="Stelle im Film").fill("3")
    expect(frame).to_have_text("Bild 4 von 8")
    assert page.evaluate(look) != first
    # Ohne Schleife bleibt es am Ende stehen.
    button(media, "Schleife").click()
    button(media, "Abspielen").click()
    expect(button(media, "Abspielen")).to_be_visible()
    expect(frame).to_have_text("Bild 8 von 8")
    expect(button(media, "Ton")).to_be_hidden()
    # Davon gibt es keine andere Fassung.
    expect(button(media, "Vergleichen")).to_be_hidden()
    assert errors == []


def test_moving_pictures_are_among_the_films(page: Page, app: App, errors: list[str]) -> None:
    media = shown(page, app)
    group(media, "probefilme").click()
    media.get_by_text("Filme", exact=True).click()
    expect(media.locator(".thing strong")).to_have_text(["kran_hebt", "kuppel_dreht"])
    # Anders als ein richtiger Film haben sie ein Vorschaubild.
    expect(media.locator(".thumb.ready.moves")).to_have_count(2)
    opened(media, "kran_hebt")
    expect(media.locator(".frame:visible")).to_have_text("Bild 1 von 16")
    expect(media.get_by_role("group", name="Hintergrund")).to_be_visible()
    button(media, "Abspielen").click()
    expect(button(media, "Anhalten")).to_be_visible()
    button(media, "Zurück zur Übersicht").click()
    media.get_by_text("Bilder", exact=True).click()
    expect(media.locator(".thing")).to_have_count(0)
    assert errors == []


def test_a_tile_shows_at_once_that_its_picture_moves_now(
    page: Page, app: App, errors: list[str]
) -> None:
    """Neu gerendert ist nur eine hintere Variante: Das Vorschaubild bleibt dasselbe."""
    media = shown(page, app)
    crates = tile(media, "kiste").locator(".thumb")
    expect(crates).to_have_class(re.compile(r"\bready\b"))
    found = page.request.get(f"{app.url}/api/bueros/mondhafen/mediathek").json()
    [crate] = [
        entry
        for shelf in found["gruppen"]
        for entry in shelf["eintraege"]
        if entry["name"] == "kiste"
    ]
    page.route(re.compile(r"/mediathek(\?.*)?$"), lambda route: route.fulfill(json=found))
    # Die offene Mediathek fragt alle fünf Sekunden nach.
    crate["art"] = "film"
    expect(crates).to_have_class(re.compile(r"\bmoves\b"), timeout=15_000)
    crate["art"] = "bild"
    expect(crates).not_to_have_class(re.compile(r"\bmoves\b"), timeout=15_000)
    assert errors == []


def ways(media: Locator) -> Locator:
    return media.locator(".nothing-here li")


def offers(media: Locator, contents: str, lift: str) -> None:
    """Es gibt genau einen Ausweg: was dann zu sehen ist und wie sein Knopf heißt."""
    expect(ways(media).locator("span")).to_have_text([contents])
    expect(ways(media).get_by_role("button")).to_have_text([lift])


def test_an_empty_filter_says_what_there_is_without_it(
    page: Page, app: App, errors: list[str]
) -> None:
    media = shown(page, app)
    group(media, "gebaeude").click()
    films = media.get_by_role("radio", name="Filme")
    films.check(force=True)
    expect(media.locator(".nothing-here")).to_contain_text("Dazu passt nichts.")
    offers(media, "3 Bilder in dieser Gruppe", "Alle Arten zeigen")
    # Mit der Tastatur: `Tab` führt hin, und danach geht es bei den Kacheln weiter.
    lift = button(media, "Alle Arten zeigen")
    films.focus()
    for _ in range(6):
        if lift.evaluate("(node) => node === document.activeElement"):
            break
        page.keyboard.press("Tab")
    expect(lift).to_be_focused()
    page.keyboard.press("Enter")
    expect(media.locator(".thing")).to_have_count(3)
    expect(tile(media, "kuppel")).to_be_focused()
    expect(ways(media)).to_have_count(0)
    expect(media.get_by_role("radio", name="Alles")).to_be_checked()

    search = media.get_by_role("searchbox")
    search.fill("kran")
    offers(media, "3 Bilder in dieser Gruppe", "Suche leeren")
    films.check(force=True)
    # Allein hilft keiner von beiden.
    offers(media, "3 Bilder in dieser Gruppe", "Alle Filter aufheben")
    button(media, "Alle Filter aufheben").click()
    expect(search).to_have_value("")
    expect(media.locator(".thing")).to_have_count(3)

    media.get_by_role("button", name=re.compile(r"^Neu \(")).click()
    offers(media, "3 Bilder in dieser Gruppe", "Auch Gesehenes zeigen")
    group(media, "Alles").click()
    search.fill("gibt es nicht")
    media.get_by_role("button", name=re.compile(r"^Neu \(")).click()
    offers(media, "11 Bilder, 8 Klänge, 4 Filme in allen Gruppen", "Suche leeren")
    assert errors == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_accessible_and_nothing_protrudes_with_an_empty_filter(
    page: Page, app: App, errors: list[str], theme: str, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    media = shown(page, app)
    group(media, "gebaeude").click()
    media.get_by_text("Filme", exact=True).click()
    expect(ways(media)).to_have_count(1)
    ready(page)
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    assert errors == []


def test_a_film_the_browser_does_not_know_says_so(page: Page, app: App) -> None:
    media = shown(page, app)

    def broken(route: Route) -> None:
        route.fulfill(body="kein Film", content_type="video/webm")

    page.route(re.compile(r"/mediathek/dateien/[^/]+\?"), broken)
    tile(media, "rover_faehrt").click()
    expect(media.locator(".lying:not(.other) .lacks")).to_contain_text("lässt sich hier nicht")
    expect(button(media, "Abspielen")).to_be_hidden()
    expect(button(media, "Einpassen")).to_be_hidden()


def test_a_picture_beside_the_one_before(page: Page, app: App, errors: list[str]) -> None:
    media = opened(shown(page, app), "hafen_bei_nacht")
    hint = media.get_by_text("Im Branch „grafik/hafen-am-morgen“ gibt es eine neuere Fassung.")
    expect(hint).to_be_visible()
    other = compared(media)
    expect(hint).to_be_hidden()
    now = media.locator(".lying:not(.other)")
    expect(other.locator(".which")).to_have_text("Vorher")
    expect(now.locator(".which")).to_have_text("Jetzt")

    def places() -> list[list[float]]:
        """Wo beide Bilder auf ihrer Fläche liegen und wie groß sie sind."""
        return page.evaluate(
            """[".lying:not(.other)", ".other"].map((name) => {
                const field = document.querySelector(`#media ${name}`);
                const [one, two] = [field, field.querySelector("img")]
                    .map((node) => node.getBoundingClientRect());
                return [two.x - one.x, two.y - one.y, two.width, two.height].map(Math.round);
            })"""
        )

    def beside() -> bool:
        boxes = other.bounding_box(), now.bounding_box()
        assert boxes[0]
        assert boxes[1]
        return boxes[0]["x"] + boxes[0]["width"] <= boxes[1]["x"]

    assert beside()
    one, two = places()
    assert one == two
    # Was der Nutzer an einer Fassung tut, geschieht an beiden.
    other.hover()
    page.mouse.wheel(0, -400)
    until(page, lambda: places()[0][2] > one[2])
    one, two = places()
    assert one == two
    choice = media.get_by_label("Womit verglichen wird")
    choice.select_option(index=1)
    expect(other.locator(".which")).to_have_text("Im Branch")
    # Links steht immer das Ältere.
    until(page, lambda: not beside())
    page.keyboard.press("Escape")
    expect(other).to_be_hidden()
    expect(now).to_be_visible()
    button(media, "Ansehen").click()
    expect(other.locator(".which")).to_have_text("Im Branch")
    assert errors == []


def test_the_slider_covers_one_with_the_other(page: Page, app: App, errors: list[str]) -> None:
    media = opened(shown(page, app), "hafen_bei_nacht")
    other = compared(media)
    media.get_by_text("Schieber", exact=True).click()
    slider = media.get_by_role("slider", name="Schieber zwischen den Fassungen")
    expect(slider).to_have_value("50")
    fields = media.locator(".fields").bounding_box()
    assert fields
    grip = media.locator(".divider span")
    grip.hover()
    page.mouse.down()
    page.mouse.move(fields["x"] + fields["width"] * 0.2, fields["y"] + 50)
    page.mouse.up()
    expect(slider).to_have_value("20")
    assert other.evaluate("(node) => node.style.clipPath") == "inset(0px 80% 0px 0px)"
    slider.focus()
    page.keyboard.press("ArrowRight")
    expect(slider).to_have_value("21")
    media.get_by_label("Womit verglichen wird").select_option(index=1)
    expect(other.locator(".which")).to_have_text("Im Branch")
    assert other.evaluate("(node) => node.style.clipPath") == "inset(0px 0px 0px 21%)"
    slider.focus()
    page.keyboard.press("Escape")
    expect(other).to_be_hidden()
    expect(media.locator(".divider")).to_be_hidden()
    expect(media.locator(".single h3")).to_be_visible()
    assert errors == []


OUTLINES = """() => {
    const shapes = ["#media .lying:not(.other) canvas", "#media .other canvas"].map((name) => {
        const canvas = document.querySelector(name);
        const {data} = canvas.getContext("2d").getImageData(0, 0, canvas.width, canvas.height);
        return {width: canvas.width, data};
    });
    const [now, before] = shapes;
    const count = (differs) => {
        let found = 0;
        for (let at = 0; at < now.data.length; at += 4) found += differs(at);
        return found;
    };
    return {
        same: now.width === before.width && now.data.length === before.data.length,
        shape: count((at) => now.data[at + 3] !== before.data[at + 3]),
        color: count((at) => now.data[at] !== before.data[at]),
        look: now.data.reduce((sum, each) => (sum * 31 + each) | 0, 7),
    };
}"""
"""Vergleicht die beiden gemalten Fassungen Punkt für Punkt."""


def test_a_sprite_shows_the_same_direction_and_frame_in_both(
    page: Page, app: App, errors: list[str]
) -> None:
    media = opened(shown(page, app), "rover")
    compared(media)
    seen: set[int] = set()

    def alike() -> None:
        # Früher hatte er andere Räder, sonst war alles gleich: Der Umriss stimmt nur überein,
        # wenn beide dieselbe Richtung und dasselbe Bild zeigen.
        found = page.evaluate(OUTLINES)
        assert found["same"]
        assert found["shape"] == 0
        assert found["color"] > 0
        seen.add(found["look"])

    alike()
    media.get_by_role("slider", name="Richtung").fill("3")
    alike()
    page.locator("#media .lying:not(.other)").focus()
    page.keyboard.press(".")
    alike()
    assert len(seen) == 3
    # Eine einzelne Datei daraus vergleicht sich für sich.
    media.get_by_role("list", name="Dateien dieses Eintrags").get_by_role(
        "button", name="body, color", exact=True
    ).click()
    expect(media.locator(".other")).to_be_hidden()
    compared(media)
    expect(media.locator(".other img")).to_be_visible()
    assert errors == []


def test_two_films_show_the_same_moment(page: Page, app: App, errors: list[str]) -> None:
    media = opened(shown(page, app), "rover_faehrt")
    media.get_by_role("slider", name="Stelle im Film").fill("1")
    compared(media)
    until(page, lambda: abs(films(page)[1]["at"] - 1) < 0.01)
    assert films(page)[1]["quiet"]
    media.locator(".playing:visible").get_by_text("¼", exact=True).click()
    button(media, "Abspielen").click()
    until(page, lambda: films(page)[1]["at"] > 1.1)
    assert [film["runs"] for film in films(page)] == [True, True]
    assert abs(films(page)[0]["at"] - films(page)[1]["at"]) < 0.2
    button(media, "Anhalten").click()
    until(page, lambda: not any(film["runs"] for film in films(page)))
    until(page, lambda: abs(films(page)[0]["at"] - films(page)[1]["at"]) < 0.01)
    assert errors == []


def test_a_version_that_is_gone_says_so(page: Page, app: App) -> None:
    media = opened(shown(page, app), "hafen_bei_nacht")
    page.route("**/mediathek/fassungen/**", lambda route: route.fulfill(status=404, body=""))
    button(media, "Vergleichen").click()
    expect(media.locator(".other .lacks")).to_have_text("Diese Fassung lässt sich nicht zeigen.")


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_accessible_and_nothing_protrudes_while_comparing(
    page: Page, app: App, errors: list[str], theme: str, width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    media = shown(page, app)
    for name in ("hafen_bei_nacht", "rover", "rover_faehrt"):
        group(media, "Alles").click()
        opened(media, name)
        compared(media)
        for way in ("Nebeneinander", "Schieber"):
            media.get_by_text(way, exact=True).click()
            ready(page)
            accessible(page)
            assert "\n".join(page.evaluate(PROTRUDING)) == ""
        field = media.locator(".fields").bounding_box()
        assert field
        assert field["height"] >= 150, name
        button(media, "Zurück zur Übersicht").click()
    assert errors == []
