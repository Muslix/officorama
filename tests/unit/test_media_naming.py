"""Bilder, Klänge und Filme, die ein Text nennt: im Text gefunden, auf der Platte geprüft."""

import os
from collections.abc import Callable
from pathlib import Path

import pytest

from officorama.mediathek.application import naming
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.application.naming import Naming
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.naming import MOST_LOOKS, MOST_NAMED, Ground, named_in
from officorama.mediathek.domain.order import Order
from officorama.mediathek.domain.refusals import (
    FolderRefusedError,
    GoneError,
    NoPreviewError,
    UnknownMediumError,
    UnreadableError,
)
from tests.unit.media import picture, project, put, there

HARBOUR = Ground(r"E:\Werft\Neuer Hafen", ("entwurf/alt", "F:/Filme"))
CRANE = "art/kräne/kran hoch.webp"


def among(*paths: str) -> Callable[[str], str | None]:
    """Findet, was unter `HARBOUR` einer dieser Pfade ist."""
    known = {path.casefold() for path in paths}

    def find(written: str) -> str | None:
        path = HARBOUR.path_of(written)
        return path if path and path.casefold() in known else None

    return find


@pytest.mark.parametrize(
    ("text", "written"),
    [
        (r"Ansehen: E:\Werft\Neuer Hafen\art\kräne\kran hoch.webp", None),
        ("E:/Werft/Neuer Hafen/art/kräne/kran hoch.webp", None),
        (r"e:\werft\neuer hafen\ART\kräne\kran hoch.WEBP", None),
        ("Der Film liegt unter art/kräne/kran hoch.webp", "art/kräne/kran hoch.webp"),
        (r"art\kräne\kran hoch.webp", r"art\kräne\kran hoch.webp"),
        ("./art/kräne/kran hoch.webp", "./art/kräne/kran hoch.webp"),
        ("art/alt/../kräne/kran hoch.webp", "art/alt/../kräne/kran hoch.webp"),
    ],
)
def test_a_path_is_found_whole_or_from_the_project(text: str, written: str | None) -> None:
    wanted = written or text.removeprefix("Ansehen: ")
    found = named_in(text, among(CRANE))
    assert (list(found), next(iter(found.values())).casefold()) == ([wanted], CRANE.casefold())


@pytest.mark.parametrize("behind", [".", ",", "!", "?", ")", "“", "`", ":", ";", '"', "**", "…"])
def test_what_follows_a_path_is_not_part_of_it(behind: str) -> None:
    assert list(named_in(f"Siehe „{CRANE}{behind}", among(CRANE))) == [CRANE]


@pytest.mark.parametrize("before", ["(", "„", "`", '"', "**", "Film:", "Film: ", "- ", "=", "\n"])
def test_what_stands_before_a_path_is_not_part_of_it(before: str) -> None:
    assert list(named_in(f"{before}{CRANE}", among(CRANE))) == [CRANE]


def test_several_files_in_one_sentence_are_found_in_their_order() -> None:
    text = rf"Erst {CRANE}, dann E:\Werft\Neuer Hafen\b.png und F:/Filme/c.mp4 oder {CRANE}."
    found = named_in(text, among("b.png", CRANE, "F:/Filme/c.mp4"))
    assert list(found.values()) == [CRANE, "b.png", "F:/Filme/c.mp4"]


def test_the_longest_name_that_exists_wins() -> None:
    assert list(named_in("neu kran.png", among("kran.png", "neu kran.png"))) == ["neu kran.png"]
    assert list(named_in("neu kran.png", among("kran.png"))) == ["kran.png"]


@pytest.mark.parametrize(
    "text",
    [
        "art/plan.txt und art/code.py",  # keine Medien
        "bild.png.bak bild.pngs bild.png/x",
        "nirgends.png",
        "",
    ],
)
def test_other_words_stay_words(text: str) -> None:
    found = named_in(text, among("art/plan.txt", "art/code.py", "bild.png", "bild.png.bak"))
    assert found == {}


@pytest.mark.parametrize(
    "written",
    [
        r"\\server\freigabe\a.png",
        "//server/freigabe/a.png",
        "https://example.org/a.png",
        "../a.png",
        "art/../../a.png",
        r"E:\Werft\Neuer Hafen\..\Geheim\a.png",
        r"E:\Werft\Neuer Hafen 2\a.png",
        "E:a.png",
        "E:/../../a.png",
        "art/.. /.. /a.png",
        "art./a.png",
        "bild.png:geheim.png",
        "a\x01b.png",
        "plan.txt",
        "",
    ],
)
def test_the_words_alone_tell_that_a_path_leads_elsewhere(written: str) -> None:
    assert HARBOUR.path_of(written) is None


def test_added_folders_count_too_but_what_is_in_the_project_belongs_to_it() -> None:
    assert HARBOUR.path_of(r"f:\filme\neu\a.mp4") == "F:/Filme/neu/a.mp4"
    assert HARBOUR.path_of(r"E:\Werft\Neuer Hafen\entwurf\alt\a.png") == "entwurf/alt/a.png"
    assert Ground("/hafen").path_of("/hafen/a.png") == "a.png"


def test_a_very_long_text_ends_the_search() -> None:
    asked = list[str]()

    def never(written: str) -> None:
        asked.append(written)

    assert named_in(" ".join(f"wort{number} b{number}.png" for number in range(9_000)), never) == {}
    assert len(asked) == MOST_LOOKS
    assert named_in("x" * 200_000 + ".png", never) == {}
    many = " ".join(f"b{number}.png" for number in range(100))
    files = among(*(f"b{number}.png" for number in range(100)))
    assert len(named_in(many, files)) == MOST_NAMED


class Harbour:
    """Ein echter Ordner mit einem Browsing davor."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder / "hafen"
        self.folder.mkdir()
        self.previews = Shelf()
        self.browsing = Browsing(
            lambda place: project(Path(place), with_git=False),
            self.previews,
            lambda data, kind: Measure(),
        )
        self.naming = Naming(self.browsing)
        self.order = Order()

    @property
    def place(self) -> str:
        return str(self.folder)

    def seen(self, *texts: str, given: tuple[str, ...] = ()) -> list[tuple[str, bool]]:
        look = self.naming.look(self.place, self.order)
        return [(each.file.path, each.gone) for each in look.exhibits(texts, given)]


class Shelf:
    def __init__(self) -> None:
        self.made = dict[File, bytes]()

    def kept(self, place: str, file: File) -> bytes | None:
        return self.made.get(file)

    def make(self, place: str, file: File, data: object) -> bytes:
        return self.made.setdefault(file, b"klein")

    def compose(
        self, place: str, file: File, still: object, open_file: Callable[[File], object]
    ) -> bytes:
        raise NotImplementedError


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


def test_one_file_is_shown_once_however_it_is_written(harbour: Harbour) -> None:
    put(harbour.folder, "art/kran.png", "b.png")
    whole = f"{harbour.place}/art/kran.png"
    look = harbour.naming.look(harbour.place, harbour.order)
    crane, other = look.exhibits([f"{whole} oder art/kran.png", "b.png art/kran.png"])
    assert crane.written == (whole, "art/kran.png")
    assert (other.file.path, other.gone) == ("b.png", False)


def test_only_what_someone_named_can_be_opened(harbour: Harbour) -> None:
    put(harbour.folder, "a.png", "b.png")
    harbour.seen("a.png")
    file, kind, opened = harbour.naming.file(harbour.place, harbour.order, File("a.png", 0, 0).id)
    with opened.data as data:
        assert (file.path, kind, data.read()) == ("a.png", "image/png", b"x")
    with pytest.raises(UnknownMediumError):
        harbour.naming.file(harbour.place, harbour.order, File("b.png", 0, 0).id)


@pytest.mark.skipif(os.name == "nt", reason="Verknüpfungen brauchen dort besondere Rechte")
def test_a_link_that_leads_out_is_never_shown(harbour: Harbour, tmp_path: Path) -> None:
    put(tmp_path, "geheim/a.png", "geheim/b.txt")
    put(harbour.folder, "echt.png", "c.txt")
    (harbour.folder / "link.png").symlink_to(tmp_path / "geheim" / "a.png")
    (harbour.folder / "ordner").symlink_to(tmp_path / "geheim")
    (harbour.folder / "text.png").symlink_to(harbour.folder / "c.txt")
    (harbour.folder / "kreis.png").symlink_to(harbour.folder / "kreis.png")
    (harbour.folder / "innen.png").symlink_to(harbour.folder / "echt.png")
    assert harbour.seen("link.png ordner/a.png text.png kreis.png innen.png") == [
        ("innen.png", False)
    ]


@pytest.mark.skipif(os.name == "nt", reason="Verknüpfungen brauchen dort besondere Rechte")
def test_a_file_that_became_a_link_is_not_opened(harbour: Harbour, tmp_path: Path) -> None:
    put(tmp_path, "geheim.png")
    put(harbour.folder, "a.png")
    harbour.seen("a.png")
    (harbour.folder / "a.png").unlink()
    (harbour.folder / "a.png").symlink_to(tmp_path / "geheim.png")
    with pytest.raises(GoneError):
        harbour.naming.file(harbour.place, harbour.order, File("a.png", 0, 0).id)


def test_a_folder_that_only_looks_like_a_file_is_none(harbour: Harbour) -> None:
    (harbour.folder / "ordner.png").mkdir()
    assert harbour.seen("ordner.png", "a\0b.png") == []


def test_what_vanished_is_said_to_be_gone(harbour: Harbour) -> None:
    put(harbour.folder, "a.png")
    assert harbour.seen("a.png und nie.png") == [("a.png", False)]
    (harbour.folder / "a.png").unlink()
    assert harbour.seen("a.png und nie.png") == [("a.png", True)]
    with pytest.raises(GoneError):
        harbour.naming.file(harbour.place, harbour.order, File("a.png", 0, 0).id)


def test_what_a_session_gave_never_disappears_silently(harbour: Harbour) -> None:
    put(harbour.folder, "a.png")
    given = ("a.png", "weg.png", r"\\server\x\b.png")
    assert harbour.seen("a.png", given=given) == [
        ("a.png", False),
        ("weg.png", True),
        ("//server/x/b.png", True),
    ]


def test_a_folder_that_is_not_there_is_asked_for_only_once(tmp_path: Path) -> None:
    asked = list[str]()

    def noted(folders: list[str]) -> frozenset[str]:
        asked.extend(folders)
        return there(folders)

    media = project(tmp_path)
    media._there = noted  # type: ignore[assignment]  # pyright: ignore[reportAttributeAccessIssue, reportPrivateUsage]
    away = f"{tmp_path.as_posix()}-fort"
    find = media.finder(Order(added=(away,)))
    for name in ("a.png", "b.png"):
        found = find(f"{away}/{name}")
        assert found is not None
        assert found.file is None
    assert asked == [str(Path(away))]


def test_the_office_remembers_only_so_many(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(naming, "MOST_KEPT", 2)
    put(harbour.folder, "a.png", "b.png", "c.png")
    harbour.seen("a.png b.png")
    harbour.seen("a.png")
    harbour.seen("c.png")
    for name, known in (("a.png", True), ("b.png", False), ("c.png", True)):
        identifier = File(name, 0, 0).id
        if known:
            harbour.naming.file(harbour.place, harbour.order, identifier)[2].data.close()
        else:
            with pytest.raises(UnknownMediumError):
                harbour.naming.file(harbour.place, harbour.order, identifier)


def test_a_preview_is_made_once(harbour: Harbour) -> None:
    put(harbour.folder, "a.png", data=picture())
    put(harbour.folder, "b.svg", "c.mp4")
    harbour.seen("a.png b.svg c.mp4")
    asked = harbour.place, harbour.order, File("a.png", 0, 0).id
    assert harbour.naming.kept_preview(*asked) is None
    assert harbour.naming.preview(*asked) == b"klein"
    assert harbour.naming.kept_preview(*asked) == b"klein"
    for name in ("b.svg", "c.mp4"):
        with pytest.raises(NoPreviewError):
            harbour.naming.preview(harbour.place, harbour.order, File(name, 0, 0).id)


def test_it_leads_to_the_entry_or_offers_the_folder(harbour: Harbour) -> None:
    put(harbour.folder, "art/kran.png", "oben.png", ".still/a.png", ".claude/worktrees/x/a.png")
    harbour.seen("art/kran.png oben.png .still/a.png .claude/worktrees/x/a.png")

    def standing(path: str) -> tuple[bool, bool]:
        identifier = File(path, 0, 0).id
        found = harbour.naming.standing(harbour.place, harbour.order, identifier)
        return found.entry is not None, found.can_join

    assert standing("art/kran.png") == (True, False)
    assert standing(".still/a.png") == (False, True)
    assert standing(".claude/worktrees/x/a.png") == (False, False)
    asked = File(".still/a.png", 0, 0).id
    folder = harbour.naming.folder(harbour.place, harbour.order, asked)
    assert folder == ".still"
    harbour.order = harbour.order.add(folder)
    assert standing(".still/a.png") == (True, False)
    with pytest.raises(FolderRefusedError):
        harbour.naming.folder(harbour.place, harbour.order, File("oben.png", 0, 0).id)


def test_without_an_answer_from_git_the_file_is_still_there(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    put(harbour.folder, "art/kran.png")
    harbour.seen("art/kran.png")

    def silent(*_: object) -> None:
        raise UnreadableError("Git schweigt")

    monkeypatch.setattr(harbour.browsing, "follow", silent)
    found = harbour.naming.standing(harbour.place, harbour.order, File("art/kran.png", 0, 0).id)
    assert (found.entry, found.can_join) == (None, False)


def test_a_path_no_disk_knows_is_only_text(tmp_path: Path) -> None:
    find = project(tmp_path).finder(Order())
    assert find("a\0b.png") is None
    # Ein halbes Emoji lässt sich nicht einmal nachsehen.
    half = find("kran \ud83d.png")
    assert half is not None
    assert half.file is None
