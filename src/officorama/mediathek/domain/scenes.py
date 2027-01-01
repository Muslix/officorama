"""Wie die Arbeits- und Bauszenen der Gebäude ablaufen (docs/spec.md, 3.11, und docs/adr/0054).

`clips` sind Szenen im Leerlauf, `stages` Abschnitte der Arbeit. Beide nennen nur Nummern von
Bildern; wo ein Bild im Bogen liegt, sagt `sprites.py`.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import TypeIs, cast

from officorama.mediathek.domain.json_values import count_in, table

LONGEST_HOLD = 3600.0


@dataclass(frozen=True, slots=True)
class Part:
    """Bilder, die nacheinander laufen."""

    start: int
    frames: int
    state: int | None = None
    """Spalte im Bogen `state`. Ohne ist die Ebene aus."""
    weight: float = 1.0
    repeat: bool = True
    """`False`: nicht zweimal hintereinander."""
    hold: tuple[float, float] = (0.0, 0.0)
    """Von so vielen bis zu so vielen Sekunden Pause danach."""
    sounds: tuple[tuple[int, str], ...] = ()
    """Bild, gezählt ab Anfang dieses Teils, und Name des Klangs."""


@dataclass(frozen=True, slots=True)
class Stage:
    at: float
    """Ab diesem Fortschritt, 0 bis 1."""
    intro: Part | None = None
    """Läuft einmal beim Weitergehen."""
    loops: tuple[Part, ...] = ()
    """Die Schleife und danach die anderen zur Auswahl (`alt`)."""
    scenes: tuple[Part, ...] = ()
    """Statt der Schleife."""
    gags: tuple[Part, ...] = ()
    """Seltene Einlagen in der Schleife."""

    @property
    def parts(self) -> tuple[Part, ...]:
        return (*((self.intro,) if self.intro else ()), *self.loops, *self.scenes, *self.gags)


@dataclass(frozen=True, slots=True)
class Scenes:
    clips: tuple[Part, ...] = ()
    stages: tuple[Stage, ...] = ()
    """Der erste ist der Leerlauf."""

    @property
    def parts(self) -> tuple[Part, ...]:
        return (*self.clips, *(part for stage in self.stages for part in stage.parts))


class UnclearScenesError(Exception):
    """Ein Aufbau, den das Büro nicht kennt."""


def scenes_of(raw: Mapping[str, object], count: int) -> Scenes | None:
    """`None`, wenn es keine sind. `count` ist die Zahl der Bilder. Wirft `UnclearScenesError`."""
    clips = tuple(_part(each, count) for each in _many(raw.get("clips")))
    stages = _many(raw.get("stages"))
    if not clips and not stages:
        return None
    found = Scenes(clips, tuple(_stage(each, at, stages, count) for at, each in enumerate(stages)))
    # Ein leerer Abschnitt neben bekannten ist in Ordnung. Sind es alle, gibt es nichts abzuspielen.
    if not found.parts:
        raise UnclearScenesError
    return found


def _stage(raw: object, number: int, stages: Sequence[object], count: int) -> Stage:
    if not isinstance(raw, dict):
        raise UnclearScenesError
    about = table(cast("object", raw))
    loop = about.get("loop")
    others = _many(about.get("alt"))
    holders = (about, *(table(each) for each in (loop, *others)))
    # Der Leerlauf ist keine Arbeit: Ohne `at` teilen sich die anderen den Fortschritt.
    at = max(0, number - 1) / max(1, len(stages) - 1)
    if about.get("at") is not None:
        at = _number(about["at"])
        if at is None or at > 1:
            raise UnclearScenesError
    return Stage(
        at if number else 0.0,
        _part(about["intro"], count) if about.get("intro") else None,
        tuple(_part(each, count) for each in ((loop,) if loop else ()) + tuple(others)),
        tuple(_part(each, count) for each in _many(about.get("scenes"))),
        tuple(_part(each, count) for holder in holders for each in _many(holder.get("gags"))),
    )


def _part(raw: object, count: int) -> Part:
    """Welches Bild wann dran ist, muss stimmen. Beim Rest gilt sonst, was ohne Angabe gilt."""
    about = table(raw)
    start, frames = about.get("from"), count_in(about.get("frames", 1))
    if not _is_index(start) or not frames or start + frames > count:
        raise UnclearScenesError
    state = about.get("state")
    if state is not None and not _is_index(state):
        raise UnclearScenesError
    weight = _number(about.get("weight", 1))
    return Part(
        start,
        frames,
        state,
        1.0 if weight is None else weight,
        about.get("repeat") is not False,
        _hold(about.get("hold")),
        _sounds(about.get("sound")),
    )


def _hold(raw: object) -> tuple[float, float]:
    ends = cast("list[object]", raw) if isinstance(raw, list) else [raw]
    seconds = [each for each in map(_number, ends) if each is not None]
    if not seconds or len(seconds) != len(ends):
        return 0.0, 0.0
    return min(LONGEST_HOLD, *seconds), min(LONGEST_HOLD, max(seconds))


def _sounds(raw: object) -> tuple[tuple[int, str], ...]:
    found: list[tuple[int, str]] = []
    for each in cast("list[object]", raw) if isinstance(raw, list) else []:
        match each:
            case [int(frame), str(name)] if _is_index(frame) and name.strip():
                found.append((frame, name.strip()))
            case _:
                pass
    return tuple(found)


def _many(raw: object) -> Sequence[object]:
    """Eine Liste, oder etwas Einzelnes ohne Liste darum."""
    if not raw:
        return ()
    if isinstance(raw, dict):
        return (cast("object", raw),)
    if not isinstance(raw, list):
        raise UnclearScenesError
    return cast("list[object]", raw)


def _is_index(raw: object) -> TypeIs[int]:
    return isinstance(raw, int) and not isinstance(raw, bool) and raw >= 0


def _number(raw: object) -> float | None:
    """Eine Zahl ab 0."""
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        return None
    # Eine ganze Zahl kann in JSON zu groß für eine Kommazahl sein.
    return float(raw) if 0 <= raw <= 1e9 else None
