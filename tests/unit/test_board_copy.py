"""Die lesbare Kopie: was darin steht, und welche Datei im Projekt sie nie anfasst."""

import errno
import os
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters import board_paper
from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.adapters.board_paper import PLACE, BoardPaper
from officorama.board.application.copying import Copying, Project
from officorama.board.domain.actors import USER, Meant
from officorama.board.domain.card import Column, Priority, Texts
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.observations import ObservationDraft, Way
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.shared.language import Language
from tests.unit.boards import ART, GAME, Desk, broken
from tests.unit.language import german


class Harbour:
    """Ein Projekt mit einem Board, dessen Kopie darin liegen soll."""

    def __init__(self, folder: Path) -> None:
        self.home = folder / "Officorama"
        self.folder = folder / "Hafen"
        self.folder.mkdir()
        self.desk = Desk(self.home)
        self.copying = Copying(BoardFile(self.home), BoardPaper())
        self.project = Project("hafen", "Hafen", str(self.folder))
        self.file = self.folder / PLACE

    def refresh(self) -> str:
        """Was nicht ging, oder nichts."""
        problems = self.copying.refresh([self.project])
        return german(problems["hafen"]) if problems else ""

    def text(self) -> str:
        return self.file.read_text(encoding="utf-8")


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


def test_everything_somebody_needs_to_know_is_in_it(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    texts = Texts(
        "Kran <hält> die *Kiste*",
        "# Keine Überschrift\n\nZweiter Absatz",
        "50 Kisten",
        ("kran_[1].gd", "kai.gd"),
    )
    draft = Draft(texts, Column.NEXT, Priority.URGENT, Meant("Spiel"))
    crane = desk.board.create("hafen", draft, USER)
    desk.board.comment("hafen", crane, "Sieht gut aus\n## aus", USER)
    desk.in_column(Column.RUNNING)
    done = desk.in_column(Column.DONE)
    desk.board.reopen("hafen", done, ART, "Kiste fällt")
    desk.board.move("hafen", done, Column.NEXT, USER)
    question = desk.board.ask(
        "hafen", QuestionDraft("Offen?", ("Ja", "Nein"), "Nein", "Es stürmt.", crane), GAME
    )
    answered = desk.ask()
    desk.answer(answered, "Ja,\naber *leise*")
    desk.add("Schlicht", Column.IDEAS, None)
    desk.add("Wartet", needs=(question,), priority=Priority.LOW, meant_for=None)
    hidden, secret = desk.add("Weg damit"), desk.ask()
    desk.board.hide_card("hafen", hidden, USER)
    desk.board.hide_question("hafen", secret, USER)
    know = desk.board.knowledge
    pitfall = InsightDraft(
        Kind.PITFALL, "Greifer <leer>", "Erst\n\n# später", "kran.gd", ("Spiel",)
    )
    old = know.note("hafen", pitfall, GAME)
    know.note("hafen", replace(pitfall, title="Greifer ist da", replaces=old), GAME)
    know.outdate("hafen", know.note("hafen", InsightDraft(Kind.TECHNIQUE, "Alt"), GAME), USER)
    windy = desk.ask()
    desk.board.answer("hafen", windy, "Ja", 1, USER, reason="Weil es\ngeht.")
    expected = Path(__file__).parents[1] / "golden" / "board.md"
    found = desk.board.as_markdown("hafen", "Hafen_2", german)
    assert found == expected.read_text(encoding="utf-8")


def test_a_handover_is_in_the_copy(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    number = desk.in_column(Column.RUNNING)
    desk.board.hand_over("hafen", number, "Es fehlt das Laden.", GAME)
    found = desk.board.as_markdown("hafen", "Hafen", german)
    assert "Übergabe von **Weiter am Spiel**, " in found
    assert ":\n\n> Es fehlt das Laden." in found


def test_what_was_noticed_and_is_still_open_is_in_the_copy(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.add()
    broken = ObservationDraft(Way.NOW, "Kran <klemmt>\nseit heute", "Fehler\nin kran.gd", ("Ton",))
    pitfall = ObservationDraft(Way.PITFALL, "Türen klemmen", "zweimal")
    workflow = ObservationDraft(Way.WORKFLOW, "Erst main holen")
    observing = desk.board.observing
    observing.notice("hafen", [broken, pitfall], GAME)
    observing.notice("hafen", [broken, pitfall], ART)
    observing.notice("hafen", [workflow, replace(workflow, text="Morgens eine Liste")], USER)
    observing.close("hafen", 4, "Steht schon da", USER)
    found = desk.board.as_markdown("hafen", "Hafen", german)
    assert (
        found.partition("## Aufgefallen und noch offen\n")[2]
        == """
### Weiter am Spiel, 2026-12-28

- Für Ton
- Fiel auch auf: Grafik
- Beleg: Fehler in kran.gd

> Kran <klemmt>
> seit heute

### der Nutzer, 2026-12-28

> Erst main holen

## Wissen

### 2 · Türen klemmen

- Stolperfalle, Weiter am Spiel, 2026-12-28
- Vorschlag, noch nicht bestätigt
- Fiel auch auf: Grafik
- Beleg: zweimal
"""
    )


def test_an_empty_board(tmp_path: Path) -> None:
    found = Desk(tmp_path).board.as_markdown("hafen", "Hafen", german)
    assert found.startswith("# Board von Hafen\n\n## Ideen\n\nKeine Karten.\n\n## Als Nächstes\n")


def test_the_copy_follows_the_board(harbour: Harbour) -> None:
    harbour.desk.add("Kran")
    assert harbour.refresh() == ""
    assert "wird erzeugt, nicht bearbeiten" in harbour.text().splitlines()[0]
    assert "Kran" in harbour.text()
    before = harbour.file.stat().st_mtime_ns
    assert harbour.refresh() == ""
    assert harbour.file.stat().st_mtime_ns == before
    harbour.desk.add("Kai")
    assert harbour.refresh() == ""
    assert "Kai" in harbour.text()
    assert [path.name for path in harbour.file.parent.iterdir()] == ["BOARD.md"]


def test_a_copy_from_before_the_renaming_is_still_ours(harbour: Harbour) -> None:
    """Und sie behält ihre erste Zeile, sonst hielte die vorige Fassung sie für fremd (ADR 0085)."""
    harbour.desk.add("Kran")
    assert harbour.refresh() == ""
    assert harbour.text().startswith("<!-- officorama ")
    old = harbour.text().replace("<!-- officorama ", "<!-- teambuero ", 1)
    harbour.file.write_text(old, encoding="utf-8", newline="\n")
    assert harbour.refresh() == ""
    assert harbour.text() == old
    harbour.desk.add("Kai")
    assert harbour.refresh() == ""
    assert "Kai" in harbour.text()
    assert harbour.text().startswith("<!-- teambuero ")


def test_the_copy_speaks_the_language_of_the_office(harbour: Harbour) -> None:
    harbour.desk.add("Kran")
    harbour.copying.write(harbour.project)
    harbour.project = replace(harbour.project, language=Language.ENGLISH)
    assert harbour.refresh() == ""
    assert "generated, do not edit" in harbour.text()
    assert "# Board of Hafen" in harbour.text()


def test_a_deleted_copy_comes_back(harbour: Harbour) -> None:
    harbour.copying.write(harbour.project)
    harbour.file.unlink()
    assert harbour.refresh() == ""
    assert harbour.file.is_file()


def test_a_lost_board_does_not_empty_the_copy(harbour: Harbour) -> None:
    """Gerade dann ist sie das Letzte, was man noch lesen kann."""
    harbour.desk.add("Kran")
    assert harbour.refresh() == ""
    before = harbour.file.read_bytes()
    for file in harbour.home.glob(f"{NAME}*"):
        file.unlink()
    assert "hängt gerade nichts" in harbour.refresh()
    with broken("bleibt, wie sie ist"):
        harbour.copying.write(harbour.project)
    # Auch nicht, wenn ein anderes Büro schon neu anfängt.
    Desk(harbour.home, "verein").add("Startseite")
    assert "hängt gerade nichts" in harbour.refresh()
    # Oft kommt zuerst eine Übergabe. Auch sie ist noch kein neuer Stand.
    harbour.desk.board.hand_over("hafen", None, "Der Greifer hält.", GAME)
    assert "hängt gerade nichts" in harbour.refresh()
    assert harbour.file.read_bytes() == before
    harbour.desk.add("Kai")
    assert harbour.refresh() == ""
    assert "Kai" in harbour.text()


def test_a_first_request_is_already_a_new_state(harbour: Harbour) -> None:
    harbour.desk.add("Kran")
    assert harbour.refresh() == ""
    for file in harbour.home.glob(f"{NAME}*"):
        file.unlink()
    assert "hängt gerade nichts" in harbour.refresh()
    harbour.desk.board.commissions.write("hafen", "Laternen am Kai", USER)
    assert harbour.refresh() == ""
    assert "Laternen am Kai" in harbour.text()


def test_a_new_board_begins_with_an_empty_copy(harbour: Harbour) -> None:
    harbour.copying.write(harbour.project)
    assert harbour.refresh() == ""
    assert "Keine Karten." in harbour.text()


def test_git_may_change_the_line_endings(harbour: Harbour) -> None:
    harbour.copying.write(harbour.project)
    harbour.file.write_bytes(harbour.file.read_bytes().replace(b"\n", b"\r\n"))
    crlf = harbour.file.read_bytes()
    assert harbour.refresh() == ""
    assert harbour.file.read_bytes() == crlf  # Sonst wäre sie für Git ständig geändert.
    harbour.desk.add("Kran")
    assert harbour.refresh() == ""
    assert "Kran" in harbour.text()


def _by_hand(file: Path) -> None:
    file.write_text(file.read_text(encoding="utf-8") + "Noch etwas\n", encoding="utf-8")


def _somebody_elses(file: Path) -> None:
    file.write_text("# Unser Board\n", encoding="utf-8")


def _not_even_text(file: Path) -> None:
    file.write_bytes(b"\xff\xfe\x00")


def _link(file: Path) -> None:
    target = file.with_name("woanders.md")
    file.rename(target)
    _points(file, target)


def _link_to_nothing(file: Path) -> None:
    file.unlink()
    _points(file, file.with_name("gibt-es-nicht.md"))


def _points(file: Path, target: Path) -> None:
    try:
        file.symlink_to(target)
    except OSError:  # Unter Windows darf das nicht jeder.
        pytest.skip("Verknüpfungen sind hier nicht erlaubt")


@pytest.mark.parametrize(
    "touch", [_by_hand, _somebody_elses, _not_even_text, _link, _link_to_nothing]
)
def test_a_foreign_file_is_never_overwritten(
    harbour: Harbour, touch: Callable[[Path], None]
) -> None:
    harbour.copying.write(harbour.project)
    touch(harbour.file)

    def everything() -> dict[str, object]:
        return {
            path.name: os.readlink(path) if path.is_symlink() else path.read_bytes()
            for path in harbour.file.parent.iterdir()
        }

    before = everything()
    harbour.desk.add("Kran")
    assert "stammt nicht vom Büro" in harbour.refresh()
    with broken("bleibt, wie sie ist"):
        harbour.copying.write(harbour.project)
    assert everything() == before


def test_a_file_that_appears_in_the_same_moment_is_not_ours(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    harbour.file.parent.mkdir(parents=True)
    harbour.file.write_text("eben angelegt", encoding="utf-8")

    def not_yet(_: Path) -> bool:
        return False

    monkeypatch.setattr(board_paper.os.path, "lexists", not_yet)
    assert "stammt nicht vom Büro" in harbour.refresh()
    assert harbour.text() == "eben angelegt"


def test_a_project_that_is_gone_is_not_created(harbour: Harbour) -> None:
    harbour.folder.rmdir()
    assert "lässt sich nicht schreiben" in harbour.refresh()
    assert not harbour.folder.exists()


@pytest.mark.parametrize("known", [False, True])
def test_a_full_disk_leaves_nothing_half_written(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch, known: bool
) -> None:
    if known:
        harbour.copying.write(harbour.project)
        harbour.desk.add("Kran")
    before = harbour.file.read_bytes() if known else None

    class Full:
        def __init__(self, file: Any) -> None:
            self._file = file

        def __enter__(self) -> Full:
            return self

        def __exit__(self, *_: object) -> None:
            self.close()

        def close(self) -> None:
            self._file.close()

        def write(self, data: bytes) -> int:
            raise OSError(errno.ENOSPC, "No space left on device")

    opening = Path.open

    def writing_nowhere(path: Path, mode: str = "r", *rest: Any, **more: Any) -> Any:
        file = opening(path, mode, *rest, **more)
        return Full(file) if "x" in mode else file

    with monkeypatch.context() as patched:
        patched.setattr(Path, "open", writing_nowhere)
        assert "No space left" in harbour.refresh()
    assert (harbour.file.read_bytes() if harbour.file.exists() else None) == before
    assert len(list(harbour.file.parent.iterdir())) == known
    assert harbour.refresh() == ""


def test_an_unreadable_board_is_not_the_fault_of_a_project(harbour: Harbour) -> None:
    harbour.desk.add("Kran")
    assert harbour.copying.refresh([]) == {}
    (harbour.home / NAME).write_bytes(b"Unsinn " * 900)
    with broken("beschädigt"):
        harbour.refresh()
    assert harbour.copying.refresh([]) == {}
