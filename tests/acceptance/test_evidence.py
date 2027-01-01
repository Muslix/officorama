"""Abgeben mit Nachweis (Spec 3.9, ADR 0090)."""

import io
import json
from datetime import UTC, datetime
from pathlib import Path

from playwright.sync_api import Locator, Page, expect

from officorama.board.adapters.board_file import BoardFile
from officorama.board.adapters.folder_file import FolderFiles
from officorama.board.adapters.mcp_call import main
from officorama.board.application.board import Board
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.evidence import Around
from officorama.board.domain.rules import Draft
from officorama.shared.office import office_id
from tests.acceptance.conftest import App
from tests.acceptance.test_exhibits import tile
from tests.acceptance.test_kanban import opened, title
from tests.acceptance.test_offices import SIZES, accessible, path_field
from tests.acceptance.test_panels import PROTRUDING
from tests.unit.repo import Repo
from tests.unit.session import known

BUILDER = Actor("p-spiel", "Weiter am Spiel", "Spiel")


def evidence(page: Page) -> Locator:
    return page.locator("#tasks .detail .evidence")


@SIZES
def test_who_checks_sees_how_it_was_done(
    page: Page, app: App, errors: list[str], width: int, height: int
) -> None:
    page.set_viewport_size({"width": width, "height": height})
    opened(page, app)
    title(page, 20).click()
    shown = evidence(page)
    expect(shown.get_by_role("heading", name="Nachweis")).to_be_visible()
    expect(shown).to_contain_text("Einen ganzen Tag im Spiel laufen lassen")
    expect(shown).to_contain_text("Branch leuchtturm · Commits: 2, geänderte Dateien: 6")
    expect(shown).to_contain_text("Laternen gehen abends von selbst an")
    picture = tile(shown, "hafen_bei_nacht.png")
    picture.locator(".exhibit-press").click()
    expect(picture.locator(".screen img")).to_be_visible()
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
    assert errors == []


def test_what_went_without_is_said_with_its_reason(page: Page, app: App, errors: list[str]) -> None:
    page.goto(app.demo_at(145))
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    title(page, 16).click()
    expect(evidence(page)).to_contain_text("Abgegeben ohne Commit.")
    expect(evidence(page)).to_contain_text("Nur getestet, am Code hat sich nichts geändert.")
    assert page.evaluate(PROTRUDING) == []
    accessible(page)
    assert errors == []


def test_without_a_push_it_stays_and_after_it_the_card_has_its_evidence(
    page: Page, app: App, tmp_path: Path
) -> None:
    """Sitzungen gibt es hier nicht. Der Test ruft das Werkzeug auf, das Claude Code für sie
    startet, in einem Projekt mit Gegenstelle; was das Büro dazu weiß, legt er selbst hin. Ohne
    `errors`: Nach früheren Gesprächen fragt die Seite hier umsonst, es gibt sie nur unter
    Windows."""
    own = app.at_home(tmp_path / "Nutzer") / "Officorama"
    harbour = Repo(tmp_path / "Mein Hafen")
    harbour.commit("kai.gd", "1", 0)
    harbour.git("init", "--quiet", "--bare", str(tmp_path / "gegenstelle.git"))
    harbour.git("remote", "add", "origin", str(tmp_path / "gegenstelle.git"))
    harbour.git("push", "--quiet", "origin", "main")
    page.goto(app.start())
    path_field(page).fill(str(harbour.folder))
    page.get_by_role("button", name="Eröffnen", exact=True).click()
    expect(page.locator("#office h2")).to_have_text("Mein Hafen")

    office = office_id(str(harbour.folder))
    worktree = tmp_path / "kran"
    harbour.git("worktree", "add", "--quiet", "-b", "karte-1-kran", str(worktree))
    crane = object.__new__(Repo)
    crane.folder = worktree
    known(own, (BUILDER,))
    FolderFiles(own).note(BUILDER.id, str(worktree))

    def now() -> datetime:
        return datetime.now(UTC)

    def hands_in(*commands: str, **given: object) -> tuple[str, bool]:
        """Die Antwort, und ob es eine Absage ist."""
        FolderFiles(own).note_around(BUILDER.id, Around(commands), now())
        call = {"name": "abgeben", "arguments": {"nummer": 1, **given}}
        message = {"id": 1, "method": "tools/call", "params": call}
        out = io.BytesIO()
        main([str(own), office, BUILDER.id], io.BytesIO(json.dumps(message).encode()), out)
        result = json.loads(out.getvalue())["result"]
        return result["content"][0]["text"], result.get("isError", False)

    board = Board(BoardFile(own), now)
    texts = Texts("Der Kran dreht sich")
    board.create(office, Draft(texts, Column.NEXT, meant_for=Meant("Spiel")), USER)
    board.take(office, 1, BUILDER)

    said, refused = hands_in(geprueft="Zehnmal gedreht")
    assert (refused, "Es gibt keinen Commit" in said) == (True, True)
    (worktree / "kran.gd").write_text("1", encoding="utf-8")
    said, refused = hands_in("Läuft über Nacht")
    assert refused
    for words in ("Nicht committet: kran.gd.", "Läuft über Nacht", "wie du geprüft hast"):
        assert words in said
    crane.git("add", "--all")
    minute = (now() - datetime.fromisoformat("2026-12-28T09:00:00+00:00")).total_seconds() / 60
    crane.git("commit", "--quiet", "-m", "Der Kran dreht sich langsamer", minute=minute)
    said, refused = hands_in(geprueft="Zehnmal gedreht")
    assert refused
    assert "ist noch nicht abgegeben. Der letzte Commit ist nicht gepusht. Hol" in said
    page.get_by_role("button", name="Aufgaben", exact=True).click()
    card = page.locator(f'#tasks .lane li[data-key="{office}:1"]')
    card.locator(".card-title").click()
    expect(page.locator("#tasks .detail h3").first).to_have_text("Der Kran dreht sich")
    expect(evidence(page)).to_be_hidden()

    crane.git("push", "--quiet", "origin", "karte-1-kran")
    said, refused = hands_in(geprueft="Zehnmal gedreht")
    assert (refused, board.card(office, 1).card.column) == (False, Column.CHECKING), said
    shown = evidence(page)
    expect(shown).to_contain_text("Zehnmal gedreht")
    expect(shown).to_contain_text("Branch karte-1-kran · Commits: 1, geänderte Dateien: 1")
    expect(shown).to_contain_text("Der Kran dreht sich langsamer")
    expect(shown.locator(".without")).to_be_hidden()
    # Auch ohne Bild dazwischen klebt beides nicht aneinander.
    words, size = shown.locator(".prose").bounding_box(), shown.locator(".size").bounding_box()
    assert words
    assert size
    assert size["y"] - (words["y"] + words["height"]) >= 6
    assert page.evaluate(PROTRUDING) == []
