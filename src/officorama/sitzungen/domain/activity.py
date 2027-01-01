"""Was eine Sitzung gerade tut. Dieselben Werte wie im Stand (docs/spec.md, Abschnitt 5)."""

from enum import StrEnum


class Activity(StrEnum):
    READING = "liest"
    WRITING = "schreibt"
    TESTING = "testet"
    RENDERING = "rendert"
    THINKING = "denkt"
    COMPACTING = "fasst_zusammen"
    NOTHING = "nichts"
