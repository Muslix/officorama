"""Bilder, Filme und Klänge direkt an Karte und Frage (Spec 3.9)."""

import re
from collections.abc import Iterator
from io import BytesIO
from typing import Any

import pytest
from PIL import Image
from playwright.sync_api import Locator, Page, Route, expect

from tests.acceptance.conftest import App
from tests.acceptance.test_kanban import GULLS, card, meanwhile, news, opened, title
from tests.acceptance.test_offices import SIZES, accessible
from tests.acceptance.test_page import wait_until
from tests.acceptance.test_panels import PROTRUDING

FILM = "möwen-probe 2.webp"
"""Mit Bindestrich und Leerzeichen: Ein Bindestrich im Pfad hielt einmal die ganze Tafel an."""


@pytest.fixture(autouse=True)
def patience(page: Page, app: App) -> Iterator[None]:
    """`app` steht hier, damit die Seite nichts mehr abfängt, bevor die App endet: Ein Abfangen, das
    selbst noch fragt, ließe sonst den nächsten Test scheitern."""
    page.set_default_timeout(8000)
    yield
    page.goto("about:blank")
    page.unroute_all(behavior="ignoreErrors")


def tile(place: Page | Locator, name: str) -> Locator:
    return place.locator(".exhibit:visible").filter(has_text=name)


def running(film: Locator) -> bool:
    """Ob sich das Bildnummernfeld weiterbewegt."""
    before = film.locator(".frame").inner_text()
    film.page.wait_for_timeout(400)
    return film.locator(".frame").inner_text() != before


def test_a_question_shows_its_film_over_the_answers_and_plays_it_there(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    question = page.locator("#tasks .lane li.question").filter(has_text=GULLS)
    expect(question).to_contain_text(FILM)
    expect(question).not_to_contain_text("D:\\")
    film = tile(question, FILM)
    expect(film.locator(".thumb")).to_have_class(re.compile(r"\bready\b"))
    picture, answers = film.bounding_box(), question.locator(".options").bounding_box()
    assert picture
    assert answers
    assert picture["y"] + picture["height"] <= answers["y"]
    film.locator(".exhibit-press").click()
    expect(film.locator("canvas")).to_be_visible()
    wait_until(page, lambda: running(film), True)
    film.get_by_role("button", name="Anhalten").click()
    assert not running(film)
    question.locator(".option").first.click()
    expect(question).to_have_count(0)
    assert errors == []


def test_a_film_with_a_hyphen_leaves_every_card_on_the_board(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    question = page.locator("#tasks .lane li.question").filter(has_text=GULLS)
    expect(question).to_contain_text(f"links die alten: {FILM}")
    board = page.request.get(f"{app.url}/api/bueros/mondhafen/board").json()
    for each in board["karten"]:
        expect(title(page, each["nummer"])).to_have_text(each["titel"])
    assert errors == []


def test_for_you_and_the_person_open_the_question_with_its_film(page: Page, app: App) -> None:
    page.goto(app.demo_at(62))
    page.locator("#for-you").click()
    entry = page.locator("#for-you-items .entry").filter(has_text=GULLS)
    expect(entry).not_to_contain_text("D:\\")
    peek = entry.locator(".peek")
    expect(peek).to_have_attribute("aria-label", f"Frage am Board öffnen, mit {FILM}")
    peek.click()
    question = page.locator("#tasks .lane li.question").filter(has_text=GULLS)
    expect(tile(question, FILM).locator("canvas")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#tasks")).to_be_hidden()
    page.locator("[data-person=mondhafen-grafik]").get_by_role("button").click()
    asking = page.locator("#card .wondering")
    expect(asking).to_contain_text(GULLS)
    asking.locator(".peek").click()
    expect(tile(question, FILM).locator("canvas")).to_be_visible()


def test_the_tile_says_that_the_file_changed_or_is_gone(page: Page, app: App) -> None:
    def older(route: Route) -> None:
        board = route.fetch().json()
        for question in board["fragen"]:
            for each in question["medien"]:
                each["neuer"] = True
        route.fulfill(json=board)

    page.route("**/api/bueros/mondhafen/board", older)
    opened(page, app)
    film = tile(page.locator("#tasks .lane li.question").filter(has_text=GULLS), FILM)
    expect(film.locator(".remark")).to_have_text("Seitdem geändert")
    # Zwischen dem Lesen des Boards und dem Klick gelöscht.
    page.route("**/genannt/*/stand", lambda route: route.fulfill(status=404, json={}))
    film.locator(".exhibit-press").click()
    expect(film.locator(".remark")).to_have_text("Gibt es nicht mehr")
    expect(film.locator(".exhibit-press")).to_be_disabled()


def test_from_the_card_to_the_library_and_back_with_the_keyboard(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    title(page, 13).focus()
    page.keyboard.press("Enter")
    detail = page.locator("#tasks .detail")
    expect(detail.locator(".exhibit")).to_have_count(3)
    expect(detail).not_to_contain_text("entwuerfe/")
    way = tile(detail, "hafen_bei_nacht.png").get_by_role(
        "button", name="In der Mediathek öffnen", exact=False
    )
    way.focus()
    page.keyboard.press("Enter")
    media = page.locator("#media")
    expect(media.locator(".single h3")).to_have_text("hafen_bei_nacht")
    mentioned = media.locator(".mentions:visible")
    expect(mentioned).to_contain_text("Karte 13")
    page.keyboard.press("Escape")
    expect(media).to_be_hidden()
    expect(way).to_be_focused()
    page.keyboard.press("Enter")
    mentioned.get_by_role("button", name="Karte 13", exact=False).click()
    expect(detail).to_be_visible()
    assert errors == []


def test_with_all_offices_the_tile_leads_into_the_library_of_its_own(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    tab = page.get_by_role("navigation", name="Büros").get_by_role("button", name="Vereinsseite")
    tab.click()
    page.keyboard.press("a")
    field = page.locator("#tasks").get_by_label("Titel der neuen Karte")
    # Die erste Karte legt hier ein Board an.
    field.fill("Fotos vom Sommerfest")
    field.press("Enter")
    expect(card(page, 1, "vereinsseite")).to_be_visible()
    page.locator("#tasks").get_by_label("Alle Büros").check()
    title(page, 13).click()
    detail = page.locator("#tasks .detail")
    way = tile(detail, "hafen_bei_nacht.png").get_by_role("button", name="In der Mediathek öffnen")
    way.click()
    media = page.locator("#media")
    expect(media.locator(".where")).to_have_text("Mondhafen")
    expect(media.locator(".single h3")).to_have_text("hafen_bei_nacht")
    page.keyboard.press("Escape")
    expect(way).to_be_focused()
    expect(detail).to_contain_text("Karte 13 · In Arbeit · Mondhafen")
    expect(page.locator("#tasks .where").first).to_have_text("Vereinsseite")
    expect(tab).to_have_attribute("aria-current", "page")
    assert errors == []


def with_a_picture(page: Page) -> None:
    """In der Vorführung nennt keine Idee ein Bild. Hier nennt Idee 22 dieselben wie Karte 13."""

    def lent(route: Route) -> None:
        idea: dict[str, Any] = route.fetch().json()
        crane = page.request.get(route.request.url.replace("/22", "/13")).json()
        route.fulfill(json=idea | {key: crane[key] for key in ("beschreibung", "medien")})

    page.route("**/api/bueros/mondhafen/karten/22", lent)


def test_from_an_idea_to_the_library_and_back_the_round_goes_on(
    page: Page, app: App, errors: list[str]
) -> None:
    with_a_picture(page)
    page.goto(app.demo_at(62))
    page.get_by_role("button", name="3 neue Ideen durchgehen").click()
    ideas = page.locator("#ideas")
    expect(ideas).to_contain_text("Noch 3")
    page.keyboard.press("s")
    way = tile(ideas, "hafen_bei_nacht.png").get_by_role("button", name="In der Mediathek öffnen")
    way.click()
    media = page.locator("#media")
    expect(media.locator(".single h3")).to_have_text("hafen_bei_nacht")
    expect(media.get_by_role("button", name="Zurück zur Idee (Esc)")).to_be_visible()
    page.keyboard.press("Escape")
    expect(way).to_be_focused()
    expect(ideas).to_contain_text("Noch 2")
    page.keyboard.press("z")
    expect(ideas).to_contain_text("Noch 3")
    assert errors == []


NIGHT = "entwuerfe/hafen_bei_nacht.png"


def test_what_a_card_came_back_with_stands_in_the_card(
    page: Page, app: App, errors: list[str]
) -> None:
    opened(page, app)
    why = {"spalte": "als_naechstes", "grund": f"Schatten falsch, siehe {NIGHT}"}
    meanwhile(page, app, "karten/8/verschieben", why)
    title(page, 8).click()
    detail = page.locator("#tasks .detail")
    back = detail.locator("section").filter(
        has=page.get_by_role("heading", name="Wieder offen", exact=True)
    )
    expect(back).to_contain_text("Schatten falsch, siehe hafen_bei_nacht.png")
    expect(detail).not_to_contain_text("entwuerfe/")
    picture = tile(back, "hafen_bei_nacht.png")
    picture.locator(".exhibit-press").click()
    expect(picture.locator(".screen img")).to_be_visible()
    # Ist sie wieder fertig, erzählt das nur noch der Verlauf, und auch dort ist es zu sehen.
    for step in ("in_arbeit", "pruefen", "fertig"):
        meanwhile(page, app, "karten/8/verschieben", {"spalte": step})
    expect(back).to_be_hidden()
    expect(tile(detail, "hafen_bei_nacht.png")).to_have_count(0)
    detail.get_by_text("Verlauf", exact=True).click()
    told = detail.locator(".history li").filter(has_text="Schatten falsch")
    tile(told, "hafen_bei_nacht.png").locator(".exhibit-press").click()
    expect(told.locator(".screen img")).to_be_visible()
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
    assert errors == []


def test_files_handed_back_without_a_word_are_not_lost(page: Page, app: App) -> None:
    """So sieht die Karte aus, wenn eine Sitzung `abgeben` mit `zurueck` und `dateien` aufruft."""
    history: list[dict[str, Any]] = []

    def back(route: Route) -> None:
        lent = page.request.get(route.request.url.replace("/18", "/13")).json()["medien"]
        entry: dict[str, Any] = {
            "zeit": "2026-12-28T10:00:00+01:00",
            "wer": {"id": "spiel", "name": "Spiel", "rolle": "Spiel"},
            "text": "",
            "vorher": {},
            "dateien": [],
        }
        history[:] = [
            entry | {"was": "zurueckgegeben", "medien": lent[:1]},
            entry | {"was": "genommen", "medien": []},
            entry | {"was": "zurueckgegeben", "medien": lent[1:]},
        ]
        found = route.fetch().json()
        route.fulfill(json=found | {"verlauf": found["verlauf"] + history})

    page.route("**/api/bueros/mondhafen/karten/18", back)
    opened(page, app)
    title(page, 18).click()
    detail = page.locator("#tasks .detail")
    latest = detail.locator("section").filter(
        has=page.get_by_role("heading", name="Zurückgegeben", exact=True)
    )
    expect(latest.locator(".exhibit")).to_have_count(2)
    expect(detail.locator(".exhibit")).to_have_count(2)
    detail.get_by_text("Verlauf", exact=True).click()
    expect(detail.locator(".history .exhibit")).to_have_count(1)
    expect(tile(detail.locator(".history"), history[0]["medien"][0]["name"])).to_be_visible()


def test_a_picture_in_conflict_stands_under_why_it_was_not_merged(page: Page, app: App) -> None:
    def bounced(route: Route) -> None:
        lent = page.request.get(route.request.url.replace("/18", "/13")).json()["medien"]
        picture = next(each for each in lent if each["name"] == "hafen_bei_nacht.png")
        entry: dict[str, Any] = {
            "zeit": "2026-12-28T10:00:00+01:00",
            "wer": {"id": "buero", "name": "Büro", "rolle": None},
            "vorher": {},
            "dateien": [],
            "medien": [picture],
        }
        found = route.fetch().json()
        reasons: list[dict[str, Any]] = [
            entry | {"was": "wieder_offen", "text": f"Zu dunkel: {NIGHT}"},
            entry | {"was": "gut", "text": "", "medien": []},
            entry | {"was": "nicht_zusammengefuehrt", "text": f"Konflikt in {NIGHT}"},
        ]
        route.fulfill(json=found | {"verlauf": found["verlauf"] + reasons})

    page.route("**/api/bueros/mondhafen/karten/18", bounced)
    opened(page, app)
    title(page, 18).click()
    detail = page.locator("#tasks .detail")
    why = detail.locator(".returned")
    expect(why).to_contain_text("Konflikt in hafen_bei_nacht.png")
    expect(tile(why, "hafen_bei_nacht.png")).to_be_visible()
    # Warum sie früher wieder offen war, ist überholt und steht nur noch im Verlauf.
    expect(detail.locator(".exhibit:visible")).to_have_count(1)
    detail.get_by_text("Verlauf", exact=True).click()
    told = detail.locator(".history li").filter(has_text="Zu dunkel")
    expect(tile(told, "hafen_bei_nacht.png")).to_be_visible()
    expect(detail.locator(".exhibit:visible")).to_have_count(2)


def test_what_the_board_says_anew_stands_at_the_tile(page: Page, app: App) -> None:
    now: dict[str, object] = {"neuer": True}

    def told(route: Route) -> None:
        board = route.fetch().json()
        for question in board["fragen"]:
            for each in question["medien"]:
                each.update(now)
        route.fulfill(json=board)

    page.route("**/api/bueros/mondhafen/board", told)
    opened(page, app)
    film = tile(page.locator("#tasks .lane li.question").filter(has_text=GULLS), FILM)
    expect(film.locator(".remark")).to_have_text("Seitdem geändert")
    now["neuer"] = False
    meanwhile(page, app, "karten/18/kommentare", {"text": "Eins"})
    expect(film.locator(".remark")).to_have_text("")
    film.locator(".exhibit-press").click()
    expect(film.locator("canvas")).to_be_visible()
    # Von einer gelöschten Datei weiß der Server keine Zeit mehr.
    now.update(fehlt=True, geaendert="1970-01-01T00:00:00+00:00")
    meanwhile(page, app, "karten/18/kommentare", {"text": "Zwei"})
    expect(film.locator(".remark")).to_have_text("Gibt es nicht mehr")
    expect(film.locator(".exhibit-press")).to_be_disabled()
    expect(film.locator(".screen")).to_be_hidden()


def test_a_comment_on_an_idea_shows_its_picture(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(62))
    meanwhile(page, app, "karten/22/kommentare", {"text": f"So etwa: {NIGHT}"})
    page.get_by_role("button", name="3 neue Ideen durchgehen").click()
    ideas = page.locator("#ideas")
    page.keyboard.press("s")
    remark = ideas.locator(".remarks li").filter(has_text="So etwa: hafen_bei_nacht.png")
    expect(remark).not_to_contain_text("entwuerfe/")
    picture = tile(remark, "hafen_bei_nacht.png")
    picture.locator(".exhibit-press").click()
    expect(picture.locator(".screen img")).to_be_visible()
    assert page.evaluate(PROTRUDING) == []
    page.keyboard.press("s")
    expect(ideas.locator(".exhibit")).to_have_count(0)
    assert errors == []


def test_after_a_restart_the_card_makes_its_files_known_again(page: Page, app: App) -> None:
    opened(page, app)
    title(page, 13).click()
    picture = tile(page.locator("#tasks .detail"), "hafen_bei_nacht.png")
    expect(picture.get_by_role("button", name="In der Mediathek öffnen")).to_be_visible()
    known = [False]

    def reads(route: Route) -> None:
        known[0] = True
        route.continue_()

    def answers(route: Route) -> None:
        if known[0]:
            route.continue_()
        else:
            route.fulfill(status=404, json={})

    page.route("**/karten/13", reads)
    page.route("**/genannt/*/stand", answers)
    picture.locator(".exhibit-press").click()
    expect(picture.locator(".screen img")).to_be_visible()
    expect(picture.locator(".remark")).to_have_text("")


def test_a_lost_file_stays_lost_and_is_not_asked_for_again_and_again(page: Page, app: App) -> None:
    asked: list[str] = []

    def lost(route: Route) -> None:
        asked.append(route.request.url)
        route.fulfill(status=404, json={})

    drawn: list[str] = []

    def again(route: Route) -> None:
        """Derselbe Stand noch einmal. Danach reißt der Strom ab, und die Seite fragt wieder."""
        drawn.append(route.request.url)
        stand = page.request.get(f"{app.url}/api/stand").text()
        route.fulfill(content_type="text/event-stream", body=f"event: stand\ndata: {stand}\n\n")

    page.route("**/genannt/*/stand", lost)
    page.route("**/api/strom", again)
    opened(page, app)
    title(page, 13).click()
    picture = tile(page.locator("#tasks .detail"), "hafen_bei_nacht.png")
    picture.locator(".exhibit-press").click()
    expect(picture.locator(".remark")).to_have_text("Gibt es nicht mehr")
    before, stands = len(asked), len(drawn)
    wait_until(page, lambda: len(drawn) >= stands + 2, True)
    assert len(asked) == before
    expect(picture.locator(".remark")).to_have_text("Gibt es nicht mehr")


def test_an_answered_question_without_a_card_says_its_answer(page: Page, app: App) -> None:
    opened(page, app)
    question = page.locator("#tasks .lane li.question").filter(has_text=GULLS)
    film = tile(question, FILM)
    film.get_by_role("button", name="Ordner in die Mediathek nehmen").click()
    film.get_by_role("button", name="In der Mediathek öffnen").click()
    way = page.locator("#media .mentions:visible").get_by_role("button", name="Frage 23")
    expect(way).to_be_visible()
    with page.expect_response("**/api/bueros/mondhafen/board"):
        meanwhile(page, app, "fragen/23/antwort", {"antwort": "Nein, behalten", "fassung": 1})
    way.click()
    expect(news(page.locator("#tasks"))).to_have_text(
        "Frage 23 ist schon beantwortet: Nein, behalten"
    )


def test_a_picture_that_moves_after_all_plays_like_a_film(page: Page, app: App) -> None:
    """In der Mediathek gilt ein bewegtes PNG als Film. Auch an der Karte lässt es sich anhalten."""
    data = BytesIO()
    frames = [Image.new("RGB", (40, 20), colour) for colour in ("navy", "teal", "olive")]
    frames[0].save(data, "PNG", save_all=True, append_images=frames[1:], duration=200)
    opened(page, app)
    title(page, 13).click()
    picture = tile(page.locator("#tasks .detail"), "hafen_bei_nacht.png")
    page.route(
        re.compile(r"/genannt/[^/]+\?v="),
        lambda route: route.fulfill(content_type="image/png", body=data.getvalue()),
    )
    picture.locator(".exhibit-press").click()
    expect(picture.locator("canvas")).to_be_visible()
    picture.get_by_role("button", name="Anhalten").click()
    expect(picture.get_by_role("button", name="Abspielen", exact=True)).to_be_visible()


def test_a_sound_plays_in_the_card_and_stops_with_it(page: Page, app: App) -> None:
    opened(page, app)
    title(page, 13).click()
    sound = tile(page.locator("#tasks .detail"), "loop_wind.wav")
    sound.locator(".exhibit-press").click()
    expect(sound.get_by_role("button", name="Anhalten")).to_be_visible()
    expect(sound.get_by_role("slider", name="Stelle im Klang")).to_be_visible()
    page.keyboard.press("Escape")
    title(page, 13).click()
    expect(sound.locator(".screen")).to_be_hidden()


def test_a_folder_git_ignores_joins_the_library_with_one_click(page: Page, app: App) -> None:
    opened(page, app)
    film = tile(page.locator("#tasks .lane li.question").filter(has_text=GULLS), FILM)
    film.get_by_role("button", name="Ordner in die Mediathek nehmen", exact=False).click()
    way = film.get_by_role("button", name="In der Mediathek öffnen", exact=False)
    way.click()
    media = page.locator("#media")
    expect(media.locator(".single h3")).to_have_text("möwen-probe 2")
    expect(media.locator(".mentions:visible")).to_contain_text("Frage 23")
    page.keyboard.press("Escape")
    expect(way).to_be_focused()


def test_a_folder_taken_out_again_can_join_again(page: Page, app: App) -> None:
    opened(page, app)
    film = tile(page.locator("#tasks .lane li.question").filter(has_text=GULLS), FILM)
    join = film.get_by_role("button", name="Ordner in die Mediathek nehmen")
    join.click()
    way = film.get_by_role("button", name="In der Mediathek öffnen")
    expect(way).to_be_visible()
    page.keyboard.press("m")
    media = page.locator("#media")
    media.get_by_role("list", name="Gruppen").get_by_role("button", name="_proben").click()
    media.get_by_text("Ordnen", exact=True).click()
    media.get_by_role("button", name="Aus der Liste nehmen").click()
    expect(media.get_by_role("list", name="Gruppen")).not_to_contain_text("_proben")
    page.keyboard.press("a")
    expect(way).to_have_count(0)
    join.click()
    expect(way).to_be_visible()


@SIZES
def test_tiles_fit_into_every_window(page: Page, app: App, width: int, height: int) -> None:
    page.set_viewport_size({"width": width, "height": height})
    opened(page, app)
    question = page.locator("#tasks .lane li.question").filter(has_text=GULLS)
    question.scroll_into_view_if_needed()
    tile(question, FILM).locator(".exhibit-press").click()
    expect(question.locator("canvas")).to_be_visible()
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
    card(page, 13).locator(".card-title").click()
    picture = tile(page.locator("#tasks .detail"), "hafen_bei_nacht.png")
    picture.locator(".exhibit-press").click()
    expect(picture.locator(".screen img")).to_be_visible()
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
