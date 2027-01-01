"""Ob Claude Code auf diesem PC bereit ist: für den ersten Start (docs/spec.md, Abschnitt 12)."""

from dataclasses import dataclass
from enum import StrEnum


class SignIn(StrEnum):
    THERE = "da"
    MISSING = "fehlt"
    UNCLEAR = "unklar"
    """Die Dateien, in denen es stünde, sind nicht zu lesen."""


@dataclass(frozen=True, slots=True)
class Readiness:
    installed: bool
    sign_in: SignIn
    """Zählt erst, wenn es installiert ist."""
