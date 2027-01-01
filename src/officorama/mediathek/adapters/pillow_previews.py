"""Vorschaubilder mit Pillow, zwischengespeichert im eigenen Ordner (docs/adr/0039)."""

import contextlib
import os
from collections.abc import Callable, Generator
from hashlib import sha256
from io import BytesIO
from itertools import groupby
from pathlib import Path
from typing import BinaryIO

from PIL import ExifTags, Image, ImageChops, ImageOps

from officorama.mediathek.domain.media import File
from officorama.mediathek.domain.refusals import GoneError, NoPreviewError
from officorama.mediathek.domain.sprites import Piece, Still
from officorama.mediathek.ports.pictures import Previews

EDGE = 320
"""So lang ist die längere Seite."""
MOST_PIXELS = 100_000_000
"""Ausgepackt sind das 400 MB. Das größte Bild am 28.12.2026 hatte 39 Millionen."""
LARGEST_CACHE = 200_000_000
FORMATS = ("PNG", "JPEG", "WEBP", "GIF", "BMP")
"""Pillow kennt noch viele andere, und manche starten dafür fremde Programme."""
PHOTOS = ("JPEG", "WEBP")
TEAM = (201, 58, 47)
"""Die Teamfarbe einer Kachel, dieselbe wie die erste in `static/sprites.mjs`."""
GLOW_COVERS = 2
"""So schnell deckt Licht ohne eigene Transparenz, wie in `static/sheets.mjs`."""
QUALITY = 80
LOOK = 2
"""Zählt hoch, wenn aus denselben Dateien ein anderes Bild wird: Sonst bliebe das alte liegen."""
SUFFIX = ".webp"
_ROWS = 64
"""So viele Zeilen des verkleinerten Bildes entstehen auf einmal."""


class PillowPreviews(Previews):
    def __init__(self, folder: Path | None) -> None:
        """Ohne Ordner merkt es sich nichts."""
        self._folder = folder
        self._used: int | None = None
        """Bytes im Zwischenspeicher; `None`, solange noch niemand nachgesehen hat."""

    def kept(self, place: str, file: File) -> bytes | None:
        if self._folder is None:
            return None
        path = self._folder / _name(place, file)
        try:
            data = path.read_bytes()
        except OSError:
            return None
        with contextlib.suppress(OSError):
            os.utime(path)  # Wer lange nicht gebraucht wurde, geht zuerst.
        return data

    def make(self, place: str, file: File, data: BinaryIO) -> bytes:
        with _refusing(), Image.open(data, formats=FORMATS) as image:
            _check(image.size)
            small = _smaller(image)
        return self._written(place, file, small)

    def compose(
        self, place: str, file: File, still: Still, open_file: Callable[[File], BinaryIO]
    ) -> bytes:
        with _refusing():
            _check(still.size)
            whole = Image.new("RGBA", still.size)
            # Ein Bogen wird nur einmal ausgepackt, auch wenn ein Bild aus vielen Stücken besteht.
            for file_of, pieces in groupby(still.pieces, key=lambda piece: piece.file):
                with (
                    open_file(file_of) as data,
                    Image.open(data, formats=FORMATS) as image,
                ):
                    _check(image.size)
                    solid = _solid(image)
                    for piece in pieces:
                        _lay(whole, image, piece, solid)
            whole.thumbnail((EDGE, EDGE))
        return self._written(place, file, whole)

    def _written(self, place: str, file: File, small: Image.Image) -> bytes:
        target = BytesIO()
        small.save(target, "WEBP", quality=QUALITY)
        made = target.getvalue()
        if self._folder is not None:
            with contextlib.suppress(
                OSError
            ):  # Platte voll: Dann entsteht es beim nächsten Mal neu.
                self._keep(self._folder, _name(place, file), made)
        return made

    def _keep(self, folder: Path, name: str, made: bytes) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        draft = folder / f"{name}.neu"
        draft.write_bytes(made)
        os.replace(draft, folder / name)
        if self._used is not None:
            self._used += len(made)
        if self._used is None or self._used > LARGEST_CACHE:
            self._used = _tidied(folder)


@contextlib.contextmanager
def _refusing() -> Generator[None]:
    try:
        yield
    except NoPreviewError, GoneError:
        raise
    except Exception:  # Was in beschädigten Dateien steht, sagt Pillow auf viele Arten.
        raise NoPreviewError from None


def _check(size: tuple[int, int]) -> None:
    if size[0] * size[1] > MOST_PIXELS:
        raise NoPreviewError


def _solid(image: Image.Image) -> bool:
    """Ohne Transparenz. In `team` und `glow` heißt Schwarz dann „hier ist nichts“."""
    if not image.has_transparency_data:
        return True
    return "A" in image.getbands() and image.getchannel("A").getextrema() == (255, 255)


def _lay(whole: Image.Image, image: Image.Image, piece: Piece, solid: bool) -> None:
    cut = image.crop(piece.box)
    if piece.layer == "team" and solid:
        # Grau sagt, wie viel Teamfarbe es ist. Licht und Schatten stehen schon im Bild darunter.
        below = whole.crop((*piece.at, piece.at[0] + cut.width, piece.at[1] + cut.height))
        whole.paste(Image.composite(_in_team_colour(below), below, cut.convert("L")), piece.at)
        return
    cut = cut.convert("RGBA")
    if piece.layer == "team":
        # Diese Ebene ist hell, wo Teamfarbe hingehört, und dunkler, wo sie im Schatten liegt.
        cut = _in_team_colour(cut)
    elif piece.layer == "glow" and solid:
        red, green, blue, _ = cut.split()
        cut.putalpha(ImageChops.add(ImageChops.add(red, green), blue, scale=1 / GLOW_COVERS))
    whole.alpha_composite(cut, *_places(piece))


def _in_team_colour(picture: Image.Image) -> Image.Image:
    return ImageChops.multiply(picture, Image.new("RGBA", picture.size, (*TEAM, 255)))


def _places(piece: Piece) -> tuple[tuple[int, int], tuple[int, int]]:
    """Wohin im ganzen Bild und ab wo im Ausschnitt: Links und oben darf er hinausragen."""
    x, y = piece.at
    return (max(0, x), max(0, y)), (max(0, -x), max(0, -y))


def _name(place: str, file: File) -> str:
    """Ändert sich das Bild, heißt auch die Vorschau anders."""
    about = f"{place}\0{file.path}\0{file.size}\0{file.changed_ns}\0{EDGE}\0{LOOK}"
    return sha256(about.encode("utf-8", "surrogatepass")).hexdigest()[:32] + SUFFIX


def _tidied(folder: Path) -> int:
    """Wirft die am längsten nicht gebrauchten weg, bis ein Zehntel frei ist, und sagt, wie viel
    noch da ist."""
    rows: list[tuple[int, int, Path]] = []
    for path in folder.glob(f"*{SUFFIX}"):
        with contextlib.suppress(OSError):
            about = path.stat()
            rows.append((about.st_mtime_ns, about.st_size, path))
    used = sum(size for _, size, _ in rows)
    if used <= LARGEST_CACHE:
        return used
    for _, size, path in sorted(rows):
        if used <= LARGEST_CACHE * 0.9:
            break
        with contextlib.suppress(OSError):
            path.unlink()
            used -= size
    return used


def _smaller(image: Image.Image) -> Image.Image:
    """In Streifen: Am Stück legte Pillow ein großes Bild dabei ein zweites Mal in den Speicher."""
    turn = orientation(image)
    image.draft("RGB", (EDGE * 2, EDGE * 2))  # Nur JPEG kann gleich kleiner auspacken.
    factor = max(1, max(image.size) // (EDGE * 2))
    width, height = image.size
    small = Image.new("RGBA", (-(-width // factor), -(-height // factor)))
    step = factor * _ROWS
    for top in range(0, height, step):
        strip = image.crop((0, top, width, min(top + step, height))).convert("RGBA")
        small.paste(strip.reduce(factor), (0, top // factor))
    small.thumbnail((EDGE, EDGE))
    small.getexif()[ExifTags.Base.Orientation] = turn
    return ImageOps.exif_transpose(small)


def orientation(image: Image.Image) -> int:
    """Wie das Bild gedreht gehört, 1 bis 8. Handys drehen nicht das Bild, sie schreiben es dazu.

    Nur bei Fotos: Ein PNG packte Pillow dafür ganz aus, und bei den größten dauert das."""
    if image.format not in PHOTOS:
        return 1
    try:
        turn = image.getexif().get(ExifTags.Base.Orientation, 1)
    except Exception:  # Mit beschädigten Angaben ist das Bild selbst noch zu sehen.
        return 1
    return turn if turn in range(1, 9) else 1
