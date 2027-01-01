"""Das Startskript sagt, ob in seinem Fenster etwas markiert ist, und hebt es auf Bitte auf
(docs/adr/0037)."""

from collections.abc import Callable
from pathlib import Path

import pytest

from officorama.steuerung.adapters import marking
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.domain.post import Marking, NotSteerableError


class Window:
    """Ein Konsolenfenster mit seinem Briefkasten."""

    def __init__(self, root: Path) -> None:
        self.folders = MailboxFolders(root)
        self.folders.create("k-1", "geheim", {})
        self.folder = root / "k-1"
        self.marked = False
        self.dragged = False
        """Der Nutzer hält die Maustaste noch."""
        self.cleared = 0

    def unmark(self) -> bool:
        if self.dragged:
            return False
        self.marked, self.cleared = False, self.cleared + 1
        return True

    def look(self) -> Marking | None:
        """Eine Sekunde später: was das Büro davon weiß."""
        tools: dict[str, Callable[..., object]] = {
            "marked": lambda: self.marked,
            "unmark": self.unmark,
        }
        marking.look(str(self.folder), tools)
        [box] = self.folders.all()
        return box.marking


@pytest.fixture
def window(tmp_path: Path) -> Window:
    return Window(tmp_path)


def test_a_marking_is_reported_once_and_goes_by_itself(window: Window) -> None:
    assert window.look() is None
    window.marked = True
    found = window.look()
    assert found
    assert window.look() == found
    window.marked = False
    assert window.look() is None
    window.marked = True
    later = window.look()
    assert later
    assert later.id != found.id


def test_the_office_lifts_exactly_the_marking_it_saw(window: Window) -> None:
    window.marked = True
    found = window.look()
    assert found
    window.folders.unmark("k-1", found.id)
    window.look()
    assert (window.marked, window.cleared, window.look()) == (False, 1, None)


def test_a_later_marking_belongs_to_the_user(window: Window) -> None:
    window.marked = True
    window.folders.unmark("k-1", "von-vorhin")
    window.look()
    window.look()
    assert (window.marked, window.cleared) == (True, 0)
    # Ist nichts mehr markiert, verfällt auch die Bitte.
    window.marked = False
    window.look()
    assert not (window.folder / marking.UNMARK).exists()


def test_as_long_as_the_user_drags_the_request_waits(window: Window) -> None:
    window.marked = window.dragged = True
    found = window.look()
    assert found
    window.folders.unmark("k-1", found.id)
    assert window.look() == found
    window.dragged = False
    window.look()
    assert (window.marked, window.cleared) == (False, 1)


def test_a_locked_file_does_not_end_the_start_script(window: Window) -> None:
    window.marked = True
    (window.folder / marking.MARKED).mkdir()
    assert window.look() is None


def test_without_a_mailbox_nothing_is_lifted(window: Window) -> None:
    with pytest.raises(NotSteerableError):
        window.folders.unmark("k-9", "1")
