"""Die Arbeitsregeln aus den Dateien des Teams kommen aufs Board (Spec 3.13), und danach braucht sie
niemand mehr."""

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from playwright.sync_api import Locator, Page, expect

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Board
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import Actor
from officorama.shared.language import Language, speaking
from officorama.shared.office import office_id
from tests.acceptance.conftest import App
from tests.acceptance.test_offices import SIZES, accessible, path_field, ready
from tests.acceptance.test_panels import PROTRUDING

PROCEDURE = """# Ablauf

Diese Datei liest jede Sitzung zuerst.

| Rolle | Aufgabe |
| --- | --- |
| Leitung | verteilt die Aufgaben |
| Netze | flickt Netze |

## Arbeiten

- Vor jedem Commit einmal den Hafen starten.
- Höchstens drei Sitzungen arbeiten zugleich.

## Nur für Netze

- Kein Netz ohne Boje.
"""
START, BUOY = "Vor jedem Commit einmal den Hafen starten.", "Kein Netz ohne Boje."
CHANGED = "Vor jedem Commit den Hafen starten und ein Schiff anlegen."
FILE = "docs/team/ABLAUF.md"


@pytest.fixture
def view(page: Page) -> Locator:
    return page.locator("#bringing")


def opened(page: Page, name: str = "Team", rules: str = "Arbeitsregeln") -> Locator:
    page.get_by_role("button", name=name, exact=True).click()
    page.locator("#crew").get_by_role("button", name=rules, exact=True).click()
    return page.locator("#crew .guidelines")


def row(view: Locator, words: str) -> Locator:
    return view.locator(".offered").filter(has_text=words)


def entry_of(folder: Path, home: Path, role: str) -> str:
    """Womit eine Sitzung dieser Rolle anfängt."""
    board = Board(BoardFile(home / "Officorama"), lambda: datetime.now(UTC))
    say = speaking(Language.GERMAN)
    actor = Actor(f"p-{role}", role, role)
    return ToolDesk(board, office_id(str(folder)), actor, say, lambda: datetime.now(UTC)).begin()


def test_a_project_leaves_its_file_behind(
    page: Page, app: App, view: Locator, tmp_path: Path, errors: list[str]
) -> None:
    app.watchful = True
    home = app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Mein Hafen"
    procedure = folder / FILE
    procedure.parent.mkdir(parents=True)
    procedure.write_bytes(PROCEDURE.encode())
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()

    part = opened(page)
    old = part.locator(".old-files")
    expect(old).to_contain_text(f"Noch gilt auch {FILE}")
    old.get_by_role("button", name="Aufs Board holen").click()
    expect(view).to_be_focused()
    expect(view.locator(".total")).to_have_text("2 von 6 Absätzen werden Arbeitsregeln.")
    # Was das Büro regelt, ist nicht angehakt, sagt warum und steht rechts noch einmal.
    at_once = row(view, "Höchstens drei Sitzungen")
    expect(at_once.get_by_role("checkbox")).not_to_be_checked()
    expect(at_once).to_contain_text("Das regelt das Büro")
    staying = view.get_by_role("list", name="Bleibt in der Datei").get_by_role("listitem")
    expect(staying).to_have_count(4)
    expect(row(view, BUOY)).to_contain_text("Für Netze")

    # Abbrechen ändert nichts.
    page.keyboard.press("Escape")
    expect(view).to_be_hidden()
    assert START not in entry_of(folder, home, "Leitung")

    opened(page).locator(".old-files button").click()
    first = row(view, START)
    first.get_by_role("button", name=re.compile("ändern$")).click()
    first.get_by_role("textbox").fill(CHANGED)
    view.get_by_role("button", name="2 Regeln übernehmen").click()
    expect(part.locator(".said")).to_contain_text("Übernommen: 2 neue Regeln.")
    expect(part.locator(".valid > li")).to_have_count(2)
    expect(old).to_be_hidden(timeout=10_000)
    assert procedure.read_bytes() == PROCEDURE.encode()

    # „Für dich“ bietet der Leitung an, sie wegzuräumen. Hier tut es der Test.
    page.keyboard.press("Escape")
    page.locator("#for-you").click()
    expect(page.locator("#for-you-items")).to_contain_text(FILE)
    procedure.unlink()
    expect(page.locator("#for-you-items")).not_to_contain_text(FILE, timeout=10_000)

    app.stop()
    app.start()
    page.reload()
    part = opened(page)
    expect(part.locator(".valid > li")).to_have_count(2)
    expect(page.locator("body")).not_to_contain_text("ABLAUF.md")
    # Es bleibt ein Team: Niemand bietet an, es einzurichten.
    expect(page.get_by_role("button", name="Team einrichten …")).to_be_hidden()
    lead, nets = (entry_of(folder, home, role) for role in ("Leitung", "Netze"))
    assert (CHANGED in lead, BUOY in lead) == (True, False)
    assert (CHANGED in nets, BUOY in nets) == (True, True)
    assert "ABLAUF.md" not in lead + nets
    assert [each for each in errors if "ERR_" not in each] == []


def test_what_is_new_in_the_file_is_offered_alone(
    page: Page, app: App, view: Locator, tmp_path: Path
) -> None:
    app.watchful = True
    app.at_home(tmp_path / "Nutzer")
    folder = tmp_path / "Mein Hafen"
    procedure = folder / FILE
    procedure.parent.mkdir(parents=True)
    procedure.write_bytes(PROCEDURE.encode())
    page.goto(app.start())
    path_field(page).fill(str(folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    part = opened(page)
    press = part.locator(".old-files button")
    press.click()
    box = row(view, BUOY).get_by_role("checkbox")
    box.uncheck()
    # Die Datei ändert sich, während er wählt: Es gilt nur, was er sah, und seine Wahl bleibt.
    procedure.write_bytes(f"{PROCEDURE}- Netze trocknen an Land.\n".encode())
    go = view.locator(".main-button")
    expect(row(view, "trocknen")).to_be_visible(timeout=10_000)
    expect(box).not_to_be_checked()
    expect(view.get_by_role("status")).to_contain_text("inzwischen etwas anderes")
    dry = row(view, "trocknen")
    change = dry.get_by_role("button", name=re.compile("ändern$"))
    change.click()
    dry.get_by_role("textbox").fill("Netze trocknen nie an Bord.")
    go.click()
    expect(part.locator(".valid > li")).to_have_count(2)
    expect(part.locator(".old-files")).to_be_hidden(timeout=10_000)

    procedure.write_bytes(f"{PROCEDURE}- Netze trocknen an Land.\n- Bojen sind rot.\n".encode())
    expect(part.locator(".old-files")).to_contain_text(
        "steht 1 Absatz, den du noch nicht gesehen hast", timeout=10_000
    )
    press.click()
    expect(row(view, BUOY)).to_contain_text("beim letzten Mal schon gesehen")
    expect(row(view, START)).to_contain_text("Steht schon am Board")
    # Was er damals tippte, steht nicht mehr im Feld: Die Zeile zeigt, was in der Datei steht.
    expect(dry.get_by_role("textbox")).to_have_count(0)
    change.click()
    expect(dry.get_by_role("textbox")).to_have_value("Netze trocknen an Land.")
    go.click()
    expect(part.locator(".valid > li")).to_have_count(3)


@SIZES
@pytest.mark.parametrize("theme", ["light", "dark"])
def test_everything_fits_and_everybody_can_use_it(
    page: Page, app: App, view: Locator, width: int, height: int, theme: str
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    page.emulate_media(color_scheme="light" if theme == "light" else "dark")
    page.goto(app.demo_at(62))
    opened(page).locator(".old-files button").click()
    line = view.locator(".offered").nth(5)
    line.get_by_role("button").click()
    line.get_by_role("textbox").fill("Hafenkranführer" * 40)
    ready(page)
    assert "\n".join(page.evaluate(PROTRUDING)) == ""
    accessible(page)
