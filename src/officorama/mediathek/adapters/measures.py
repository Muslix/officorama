"""Maße und Dauer aus dem Anfang einer Datei."""

from typing import BinaryIO

from PIL import Image
from tinytag import TinyTag

from officorama.mediathek.adapters.pillow_previews import FORMATS, orientation
from officorama.mediathek.domain.details import Measure
from officorama.mediathek.domain.media import Kind


def measure(data: BinaryIO, kind: Kind) -> Measure:
    """Leer bei SVG, denn das hat keine Pixel, bei WebM, das kennt nur der Browser, und bei allem,
    was sich nicht lesen lässt."""
    try:
        if kind is Kind.IMAGE:
            with Image.open(data, formats=FORMATS) as image:
                width, height = image.size
                # Ab 5 liegt es auf der Seite.
                return Measure(height, width) if orientation(image) >= 5 else Measure(width, height)
        return Measure(seconds=TinyTag.get(file_obj=data, tags=False).duration)
    except Exception:  # Beschädigte Dateien scheitern auf viele Arten, und keine davon ist wichtig.
        return Measure()
