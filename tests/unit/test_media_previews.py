"""Vorschaubilder, Maße und Dauer, auch aus kaputten Dateien."""

import os
from io import BytesIO
from pathlib import Path

import pytest
from PIL import ExifTags, Image, ImageFile

from officorama.mediathek.adapters import pillow_previews
from officorama.mediathek.adapters.measures import measure
from officorama.mediathek.adapters.pillow_previews import EDGE, PillowPreviews
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.media import File, Kind
from officorama.mediathek.domain.refusals import NoPreviewError
from tests.unit.media import picture, sound

FILE = File("a.png", 10, 1)


def drawn(data: bytes, previews: PillowPreviews | None = None) -> Image.Image:
    made = (previews or PillowPreviews(None)).make("hafen", FILE, BytesIO(data))
    image = Image.open(BytesIO(made))
    assert image.format == "WEBP"
    return image


@pytest.mark.parametrize(
    ("size", "small"),
    [
        ((8, 6), (8, 6)),
        ((1000, 500), (320, 160)),
        ((484, 11584), (13, 320)),
        ((3001, 1999), (320, 213)),
    ],
)
def test_a_preview_is_small_and_keeps_its_shape(
    size: tuple[int, int], small: tuple[int, int]
) -> None:
    image = drawn(picture(*size))
    assert max(image.size) <= EDGE
    assert abs(image.width - small[0]) <= 1
    assert abs(image.height - small[1]) <= 1
    colour = image.convert("RGBA").getpixel((image.width // 2, image.height - 1))
    assert isinstance(colour, tuple)
    assert (colour[0] > 240, colour[1] < 20, colour[3]) == (True, True, 255)


def test_what_is_transparent_stays_transparent() -> None:
    data = BytesIO()
    Image.new("RGBA", (900, 900)).save(data, "PNG")
    assert drawn(data.getvalue()).convert("RGBA").getchannel("A").getextrema() == (0, 0)


@pytest.mark.parametrize(
    ("kind", "mode"), [("JPEG", "RGB"), ("GIF", "P"), ("BMP", "RGB"), ("PNG", "L")]
)
def test_every_format_the_browser_knows(kind: str, mode: str) -> None:
    assert drawn(picture(1300, 700, kind, mode)).width == EDGE


@pytest.mark.parametrize(
    "data", [b"", b"kein Bild", picture(300, 300)[:200], b"%!PS-Adobe-3.0 EPSF-3.0\n", b"<svg/>"]
)
def test_a_broken_picture_has_no_preview(data: bytes) -> None:
    with pytest.raises(NoPreviewError):
        PillowPreviews(None).make("hafen", FILE, BytesIO(data))


def test_a_picture_that_would_fill_the_memory(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pillow_previews, "MOST_PIXELS", 99)
    with pytest.raises(NoPreviewError):
        drawn(picture(10, 10))


def test_previews_are_kept_until_the_picture_changes(tmp_path: Path) -> None:
    previews = PillowPreviews(tmp_path / "vorschau")
    assert previews.kept("hafen", FILE) is None
    made = previews.make("hafen", FILE, BytesIO(picture()))
    assert previews.kept("hafen", FILE) == made
    assert previews.kept("werft", FILE) is None
    assert previews.kept("hafen", File("a.png", 10, 2)) is None
    assert PillowPreviews(None).kept("hafen", FILE) is None


def test_the_cache_has_an_end(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    previews = PillowPreviews(tmp_path)
    size = len(previews.make("hafen", FILE, BytesIO(picture())))
    monkeypatch.setattr(pillow_previews, "LARGEST_CACHE", size * 3)
    files = [File(f"{number}.png", 10, 1) for number in range(4)]
    (tmp_path / "fremd.txt").write_text("bleibt", encoding="utf-8")
    for age, each in enumerate((FILE, *files)):
        previews.make("hafen", each, BytesIO(picture()))
        for path in tmp_path.glob("*.webp"):
            if path.stat().st_mtime > 1_000_000:  # Das eben entstandene; die anderen sind älter.
                os.utime(path, (age, age))
    left = [each for each in (FILE, *files) if previews.kept("hafen", each)]
    assert left == files[-len(left) :]
    assert 2 <= len(left) <= 3
    assert (tmp_path / "fremd.txt").exists()


def test_a_preview_someone_holds_open_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def held(_: Path) -> None:
        raise PermissionError

    monkeypatch.setattr(pillow_previews, "LARGEST_CACHE", 1)
    monkeypatch.setattr(Path, "unlink", held)
    previews = PillowPreviews(tmp_path)
    assert previews.make("hafen", FILE, BytesIO(picture())) == previews.kept("hafen", FILE)


def test_a_full_disk_costs_only_the_cache(tmp_path: Path) -> None:
    (tmp_path / "belegt").touch()
    previews = PillowPreviews(tmp_path / "belegt")  # Hier lässt sich kein Ordner anlegen.
    assert previews.make("hafen", FILE, BytesIO(picture()))
    assert previews.kept("hafen", FILE) is None


def test_size_and_length() -> None:
    assert measure(BytesIO(picture(20, 10)), Kind.IMAGE) == Measure(20, 10)
    assert measure(BytesIO(sound(0.5)), Kind.SOUND) == Measure(seconds=0.5)
    for kind in Kind:
        assert measure(BytesIO(b"kaputt"), kind) == Measure()


@pytest.mark.parametrize(("turn", "corner"), [(1, 0), (3, 3), (6, 1), (8, 2), (99, 0)])
def test_a_photo_lies_as_the_browser_shows_it(turn: int, corner: int) -> None:
    """Handys drehen nicht das Bild, sie schreiben dazu, wie es gehört. Oben links ist es rot."""
    photo = Image.new("RGB", (900, 600), "white")
    photo.paste("red", (0, 0, 300, 200))
    exif = Image.Exif()
    exif[ExifTags.Base.Orientation] = turn
    data = BytesIO()
    photo.save(data, "JPEG", exif=exif)
    lies = turn in (6, 8)
    assert measure(data, Kind.IMAGE) == (Measure(600, 900) if lies else Measure(900, 600))
    small = drawn(data.getvalue()).convert("RGB")
    assert (small.width < small.height) is lies
    right, bottom = small.width - 20, small.height - 20
    places = ((20, 20), (right, 20), (20, bottom), (right, bottom))
    greens = [small.getchannel("G").getpixel(place) for place in places]
    assert [green for green in greens if isinstance(green, int) and green < 60] == [greens[corner]]


@pytest.mark.parametrize("kind", ["JPEG", "WEBP"])
def test_a_photo_with_broken_exif_still_shows(kind: str) -> None:
    data = BytesIO()
    Image.new("RGB", (900, 600), "red").save(data, kind, exif=b"Exif\0\0kaputt")
    assert drawn(data.getvalue()).size == (EDGE, 213)
    assert measure(data, Kind.IMAGE) == Measure(900, 600)


def test_the_size_of_a_picture_costs_no_unpacking(monkeypatch: pytest.MonkeyPatch) -> None:
    unpacked: list[str | None] = []

    def load(image: ImageFile.ImageFile) -> None:
        unpacked.append(image.format)

    monkeypatch.setattr(ImageFile.ImageFile, "load", load)
    for kind in ("PNG", "JPEG", "WEBP", "GIF", "BMP"):
        data = BytesIO(picture(20, 10, kind, "RGB"))
        assert measure(data, Kind.IMAGE) == Measure(20, 10)
    assert unpacked == []
