"""Wer putzt, zieht mit Wischmopp und Eimer durch den Raum (docs/spec.md, Abschnitt 2)."""

import re
import time
from typing import Any

import pytest
from playwright.sync_api import Locator, Page, expect

from tests.acceptance.conftest import App, drawn, pretend

CLEANER = "vereinsseite-putzkraft"


@pytest.fixture
def tag(page: Page) -> Locator:
    return page.locator(f'[data-person="{CLEANER}"] .tag')


def middle(tag: Locator) -> tuple[float, float]:
    """Die Mitte des Schilds und seine Unterkante."""
    box = tag.bounding_box()
    assert box
    return box["x"] + box["width"] / 2, box["y"] + box["height"]


def club(page: Page) -> None:
    page.locator("#tabs").get_by_role("button", name="Vereinsseite").click()
    expect(page.locator("#office h2")).to_have_text("Vereinsseite")
    drawn(page)


def test_a_click_on_her_opens_her_card_even_when_she_walks(
    page: Page, app: App, tag: Locator, errors: list[str]
) -> None:
    page.goto(app.demo_at(82))
    club(page)
    expect(tag).to_have_attribute("title", re.compile("Wischt den Boden"))
    begin, until = middle(tag), time.monotonic() + 40
    card = page.locator("#card")
    # An der ersten Stelle hängt das Schild neben ihr, unterwegs mitten über ihrem Kopf. Dort zieht
    # sie quer durch den Raum, und das Schild folgt ihr mit einem kleinen Abstand.
    while card.is_hidden():
        assert time.monotonic() < until, "unterwegs trifft sie kein Klick"
        x, y = middle(tag)
        if abs(x - begin[0]) > 110 and abs(middle(tag)[0] - x) > 0.5:
            page.mouse.click(x, y + 40)
    expect(card).to_contain_text("Alte Bilder wegräumen")
    assert errors == []


def test_without_motion_she_stands_at_her_desk(page: Page, app: App, tag: Locator) -> None:
    page.goto(app.demo_at(82))
    club(page)
    page.locator("#motion").get_by_text("Aus", exact=True).click()
    drawn(page)
    before = middle(tag)
    page.wait_for_timeout(1000)
    assert middle(tag) == before


@pytest.mark.parametrize(
    ("condition", "words"),
    [
        ("frei", "Hat gerade nichts zu putzen"),
        ("hold", "Steht mit abgestelltem Eimer still"),
        ("wartet_auf_dich", "Hat den Mopp an den Tisch gelehnt und hebt die Hand"),
    ],
)
def test_what_she_does_is_said_in_words(
    page: Page, app: App, tag: Locator, condition: str, words: str
) -> None:
    def change(state: dict[str, Any]) -> None:
        for person in state["bueros"][1]["personen"]:
            if person["id"] == CLEANER:
                person["zustand"] = condition

    app.demo_at(82)
    pretend(page, app, change)
    club(page)
    expect(tag).to_have_attribute("title", re.compile(words))
