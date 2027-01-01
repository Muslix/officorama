"""Neue Versionen: ansehen, aufschieben, aktualisieren, zurückgehen. Echte App und Vorführung."""

from typing import Any

import pytest
from playwright.sync_api import Error, Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, ready
from tests.acceptance.test_panels import PROTRUDING
from tests.acceptance.test_settings import opened

NOW, NEWER, OLDER = "v0.13.0", "v0.15.0", "v0.12.4"


@pytest.fixture
def strip(page: Page, app: App) -> Locator:
    """Die Zeile über dem Raum, in einer Vorführung, für die es eine neue Version gibt."""
    page.goto(app.start("--vorfuehrung", "--zeit", "62", "--neue-fassung"))
    strip = page.locator("#update")
    expect(strip.get_by_role("heading", name=f"Neue Version {NEWER}")).to_be_visible()
    return strip


def test_update_and_back(page: Page, strip: Locator, errors: list[str]) -> None:
    expect(strip).to_contain_text("und 4 weitere Neuerungen")
    expect(strip.get_by_role("listitem")).to_have_count(0)
    strip.get_by_role("button", name="Was ist neu?").click()
    expect(strip.get_by_role("listitem")).to_have_count(5)
    strip.get_by_role("button", name="Jetzt aktualisieren").click()
    expect(strip).to_contain_text(f"Lädt {NEWER} …")
    expect(strip.get_by_role("button", name="Jetzt aktualisieren")).to_be_hidden()
    expect(strip).to_contain_text(f"{NEWER} läuft.", timeout=15_000)
    strip.get_by_role("button", name="Verstanden").click()
    expect(strip).to_be_hidden()

    opened(page, "Über")
    about = page.locator("#settings .versions")
    expect(about).to_contain_text("Das ist die neueste.")
    about.get_by_role("button", name=f"Zurück zu {NOW}").click()
    # Erst steht da, was verloren ginge, dann erst der Knopf, der es tut.
    expect(about.get_by_role("listitem")).to_contain_text(["23 Änderungen am Board"])
    about.get_by_role("button", name="Doch nicht").click()
    expect(about.get_by_role("button", name=f"Zurück zu {NOW}")).to_be_focused()
    about.get_by_role("button", name=f"Zurück zu {NOW}").click()
    about.get_by_role("button", name=f"Ja, zurück zu {NOW}").click()
    expect(strip).to_contain_text(f"{NOW} läuft wieder.", timeout=15_000)
    expect(strip.get_by_role("heading", name="Vorige Version")).to_be_visible()
    # Die Version, die er eben verließ, drängt sich nicht wieder auf.
    strip.get_by_role("button", name="Verstanden").click()
    expect(strip).to_be_hidden()
    expect(about.get_by_text(f"Neue Version {NEWER}")).to_be_visible()
    assert errors == []


def test_after_an_update_every_open_window_reloads_and_its_buttons_work(
    page: Page, app: App
) -> None:
    """Der Neustart ist echt. Welche Version antwortet, sagt der Test, denn die Vorführung beginnt
    immer mit derselben."""
    now: dict[str, Any] = {"lauf": "alt"}

    def answer(route: Route) -> None:
        try:
            found = route.fetch()
        except Error:
            return route.abort()  # Das Büro ist gerade zu.
        return route.fulfill(json=found.json() | now)

    page.context.route("**/api/fassung", answer)
    demo = ("--vorfuehrung", "--zeit", "52", "--neue-fassung")
    page.goto(app.start(*demo))
    other = page.context.new_page()
    other.goto(app.url)
    for each in (page, other):
        expect(each.locator("#update")).to_contain_text(f"Neue Version {NEWER}")
        expect(each.locator("#connection")).to_have_text("Verbunden")

    page.locator("#update").get_by_role("button", name="Jetzt aktualisieren").click()
    expect(page.locator("#update")).to_contain_text(f"Lädt {NEWER} …")
    # Das andere Fenster weiß davon nichts, es fragt in Ruhe nur alle zehn Minuten.
    expect(other.locator("#update")).to_contain_text(f"Neue Version {NEWER}")
    app.stop()
    done = {"gelungen": True, "text": f"{NEWER} läuft."}
    now |= {"lauf": "neu", "laeuft": NEWER, "neu": None, "ergebnis": done}
    app.start(*demo)

    for each in (page, other):
        expect(each.locator("#update")).to_contain_text(f"{NEWER} läuft.", timeout=15_000)
        expect(each.get_by_role("button", name="Jetzt aktualisieren")).to_have_count(0)
    other.get_by_role("button", name="Für dich 6").click()
    question = other.get_by_role("group", name="Soll der Leuchtturm rot oder weiß werden?")
    question.get_by_role("button", name="Weiß").click()
    expect(other.get_by_role("button", name="Für dich 5")).to_be_visible()


def test_later_means_later(page: Page, strip: Locator, errors: list[str]) -> None:
    strip.get_by_role("button", name="Später").click()
    expect(strip).to_be_hidden()
    page.reload()
    opened(page, "Über")
    about = page.locator("#settings .versions")
    expect(about.get_by_role("button", name="Jetzt aktualisieren")).to_be_visible()
    expect(about).to_contain_text(OLDER)
    expect(strip).to_be_hidden()
    assert errors == []


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_line_and_settings_are_tidy_and_accessible(
    page: Page, app: App, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="dark" if theme == "dark" else "light")
    page.goto(app.start("--vorfuehrung", "--zeit", "62", "--neue-fassung"))
    strip = page.locator("#update")
    room = page.locator("#office")
    expect(strip).to_be_visible()
    ready(page)
    line, below = strip.bounding_box(), room.bounding_box()
    assert line
    assert below
    assert line["height"] <= 52
    assert line["y"] + line["height"] <= below["y"]
    strip.get_by_role("button", name="Was ist neu?").click()
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    strip.get_by_role("button", name="Weniger zeigen").click()
    opened(page, "Über")
    page.get_by_role("button", name=f"Zurück zu {OLDER}").click()
    expect(page.get_by_role("button", name=f"Ja, zurück zu {OLDER}")).to_be_visible()
    accessible(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""


def test_in_a_real_office_the_version_stands_there_and_nothing_is_asked(
    page: Page, app: App, tmp_path_factory: pytest.TempPathFactory, errors: list[str]
) -> None:
    """Außerhalb von Windows sieht es nie von selbst nach."""
    app.at_home(tmp_path_factory.mktemp("nutzer"))
    page.goto(app.start())
    seen = page.request.get(f"{app.url}/api/fassung").json()
    assert (seen["neu"], seen["nachgesehen"], seen["sieht_nach"]) == (None, None, False)
    opened(page, "Über")
    about = page.locator("#settings .versions")
    expect(about.get_by_role("button", name="Jetzt nachsehen")).to_be_visible()
    expect(page.locator("#update")).to_be_hidden()
    assert errors == []
