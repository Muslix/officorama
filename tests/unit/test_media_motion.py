"""Mediathek: Was sich bewegt, ist ein Film, egal in welchem Format."""

import os
from collections.abc import Sequence
from io import BytesIO
from pathlib import Path
from typing import BinaryIO

import pytest
from PIL import Image

from officorama.mediathek.adapters import motion
from officorama.mediathek.adapters.measures import measure
from officorama.mediathek.adapters.motion import moves
from officorama.mediathek.adapters.pillow_previews import PillowPreviews
from officorama.mediathek.adapters.project_media import ProjectMedia
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.domain.glance import glanced
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import Kind
from officorama.mediathek.domain.order import Order
from tests.unit.media import film, picture, project, put, there

KINDS = ("WEBP", "GIF", "PNG")


def chunk(name: bytes, data: bytes = b"") -> bytes:
    """Ein Abschnitt eines WebP."""
    return name + len(data).to_bytes(4, "little") + data + bytes(len(data) % 2)


def webp(*chunks: bytes) -> bytes:
    data = b"WEBP" + b"".join(chunks)
    return b"RIFF" + len(data).to_bytes(4, "little") + data


@pytest.mark.parametrize("kind", KINDS)
def test_two_pictures_move_and_one_does_not(kind: str) -> None:
    assert moves(BytesIO(film(kind=kind)))
    assert not moves(BytesIO(picture(kind=kind)))
    assert not moves(BytesIO(film(1, kind)))


def test_a_webp_made_to_move_with_a_single_picture_stands_still() -> None:
    head = chunk(b"VP8X", bytes([2, *[0] * 9])) + chunk(b"ANIM", bytes(6))
    one = chunk(b"ANMF", bytes(17))
    assert not moves(BytesIO(webp(head, one)))
    assert moves(BytesIO(webp(head, one, one)))


def test_a_png_says_how_many_pictures_it_has() -> None:
    whole = film(kind="PNG")
    at = whole.index(b"acTL") + 4
    assert whole[at : at + 4] == (3).to_bytes(4, "big")
    assert not moves(BytesIO(whole[:at] + (1).to_bytes(4, "big") + whole[at + 4 :]))


def test_a_gif_without_loop_and_duration_moves_too() -> None:
    data = BytesIO()
    frames = [Image.new("RGB", (8, 6), colour) for colour in ("red", "blue")]
    frames[0].save(data, "GIF", save_all=True, append_images=frames[1:])
    assert b"NETSCAPE" not in data.getvalue()
    assert moves(BytesIO(data.getvalue()))


@pytest.mark.parametrize("kind", KINDS)
def test_damaged_and_cut_files_break_nothing(kind: str) -> None:
    whole = film(kind=kind)
    told = [moves(BytesIO(whole[:length])) for length in range(len(whole) + 1)]
    # Erst steht es still, und sobald genug da ist, bewegt es sich.
    assert told == sorted(told)
    assert (told[0], told[-1]) == (False, True)
    for at in range(len(whole)):
        moves(BytesIO(whole[:at] + b"\xff" + whole[at + 1 :]))


def test_something_else_stands_still() -> None:
    assert not moves(BytesIO(b"kein Bild, nur Text"))


@pytest.mark.parametrize("start", [webp(), b"\x89PNG\r\n\x1a\n"])
def test_nobody_follows_chunks_forever(start: bytes) -> None:
    data = BytesIO(start + bytes(100_000))
    assert not moves(data)
    assert data.tell() < 100 * motion.MOST_CHUNKS


def test_only_the_beginning_of_a_large_file_is_read() -> None:
    """Ein WebP nennt je Bild seine Länge, also geht es gleich zum nächsten."""

    class Counting(BytesIO):
        count = 0

        def read(self, size: int | None = -1, /) -> bytes:
            found = super().read(size)
            self.count += len(found)
            return found

    large = chunk(b"ANMF", bytes(3_000_000))
    data = Counting(webp(chunk(b"VP8X", bytes(10)), large, large))
    assert moves(data)
    assert data.count < 100


@pytest.mark.parametrize(
    ("whole", "expected"), [(film(kind="GIF"), True), (picture(kind="GIF"), False)]
)
def test_a_gif_with_a_huge_first_picture_is_judged_by_its_beginning(
    monkeypatch: pytest.MonkeyPatch, whole: bytes, expected: bool
) -> None:
    monkeypatch.setattr(motion, "FARTHEST", whole.index(b"\x2c\x00\x00\x00\x00") + 11)
    assert moves(BytesIO(whole)) is expected


def browsing(media: ProjectMedia) -> Browsing:
    return Browsing(lambda _: media, PillowPreviews(None), measure)


def kinds(found: Library) -> dict[str, Kind]:
    return {entry.name: entry.kind for entry in found.entries.values()}


def test_what_moves_counts_as_a_film(tmp_path: Path) -> None:
    put(tmp_path, "filme/kranhaus.webp", data=film(kind="WEBP"))
    put(tmp_path, "filme/werft.webp", data=picture(kind="WEBP"))
    put(tmp_path, "filme/kran_1.gif", data=picture(kind="GIF"))
    put(tmp_path, "filme/kran_2.gif", data=film(kind="GIF"))
    put(tmp_path, "filme/foto.jpg", data=picture(kind="JPEG", mode="RGB"))
    found = browsing(project(tmp_path, with_git=False)).open("", Order())
    assert kinds(found) == {
        "foto": Kind.IMAGE,
        "kranhaus": Kind.FILM,
        "kran": Kind.FILM,
        "werft": Kind.IMAGE,
    }
    glance = glanced(found)
    assert (glance.pictures, glance.films) == (2, 2)
    assert {entry.name for entry in glance.newest} == {"foto", "werft"}


def test_the_sheets_of_a_sprite_stay_a_sprite_and_nobody_looks_into_them(tmp_path: Path) -> None:
    opened: list[str] = []

    def opening(path: Path) -> BinaryIO:
        opened.append(path.name)
        return path.open("rb")

    put(tmp_path, "rover/rover.json", data=b'{"sheets": {}}')
    put(tmp_path, "rover/body.webp", data=film(kind="WEBP"))
    media = ProjectMedia(tmp_path, opening, there, with_git=False)
    assert kinds(browsing(media).open("", Order())) == {"rover": Kind.SPRITE}
    assert opened == ["rover.json"]


def test_nobody_looks_twice_until_the_file_changes(tmp_path: Path) -> None:
    opened: list[str] = []

    def opening(path: Path) -> BinaryIO:
        opened.append(path.name)
        return path.open("rb")

    put(tmp_path, "a.webp", "b.png", data=picture(kind="WEBP"))
    library = browsing(ProjectMedia(tmp_path, opening, there, with_git=False))
    before = library.open("", Order())
    assert kinds(library.open("", Order())) == {"a": Kind.IMAGE, "b": Kind.IMAGE}
    assert sorted(opened) == ["a.webp", "b.png"]

    put(tmp_path, "a.webp", data=film(kind="WEBP"))
    os.utime(tmp_path / "a.webp", (1, 1))
    after = library.follow("", Order())
    assert kinds(after) == {"a": Kind.FILM, "b": Kind.IMAGE}
    assert sorted(opened) == ["a.webp", "a.webp", "b.png"]
    assert before.entries.keys() == after.entries.keys()
    assert before.mark != after.mark


def test_a_file_that_cannot_be_read_right_now_is_asked_again(tmp_path: Path) -> None:
    answers: Sequence[bool] = [False, True]
    asked = iter(answers)

    def opening(path: Path) -> BinaryIO:
        if not next(asked):
            raise PermissionError
        return path.open("rb")

    put(tmp_path, "a.gif", data=film(kind="GIF"))
    library = browsing(ProjectMedia(tmp_path, opening, there, with_git=False))
    assert kinds(library.open("", Order())) == {"a": Kind.IMAGE}
    assert kinds(library.open("", Order())) == {"a": Kind.FILM}
