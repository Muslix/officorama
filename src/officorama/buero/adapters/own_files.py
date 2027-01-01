"""Die eigenen Dateien des Büros unter `%LOCALAPPDATA%\\Officorama`.

- `einstellungen.json`: was der Nutzer einstellt. Er darf sie auch von Hand schreiben, und andere
  Teile des Programms legen dort eigene Angaben ab; was hier nicht gemeint ist, bleibt stehen.
- `personen.json`: wen das Büro kennt. Die schreibt nur das Programm.
- `plaetze.json`: welcher Rolle welcher Platz gehört, ebenso.
- `warnungen.json`: welche Warnungen der Nutzer verstanden hat und wovon wir schon wissen, ebenso.
- `wachrunde.json`: wen das Büro von selbst anstupste und was der Nutzer in Ordnung findet, ebenso.
- `tagesabschluss.json`: was am Ende jedes Tages geschafft war und wo es weitergeht, ebenso.
"""

import contextlib
import json
import logging
import os
import time
from collections.abc import Callable, Generator, Mapping
from datetime import timedelta
from pathlib import Path
from threading import RLock
from typing import cast

from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter, ValidationError

from officorama.buero.adapters.office_entries import (
    UnclearOfficesError,
    offices_from,
    rewritten,
)
from officorama.buero.domain.acquaintance import Acquaintance
from officorama.buero.domain.day_end import DayEnd, DayEnds
from officorama.buero.domain.known_settings import BACKUPS, LANGUAGE, RETENTION, TERMINALS
from officorama.buero.domain.patrol import Nudge, Patrol
from officorama.buero.domain.readings import Desk, Offices, Places
from officorama.buero.domain.settings import Plain, Setting
from officorama.buero.ports.alerts import AlertMemory, Crowd, Pair, Remembered
from officorama.buero.ports.day_ends import DayEndMemory
from officorama.buero.ports.memory import Memory, PlaceMemory
from officorama.buero.ports.patrol import PatrolMemory
from officorama.buero.ports.settings import SettingsMemory
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Language, Sentence, sentence

logger = logging.getLogger(__name__)

SETTINGS = "einstellungen.json"
PEOPLE = "personen.json"
PLACES = "plaetze.json"
ALERTS = "warnungen.json"
DAY_ENDS = "tagesabschluss.json"
PATROL = "wachrunde.json"
ATTEMPTS = 10
LAYOUT = 1
"""Fassung von `einstellungen.json`, dort unter `fassung`. Ohne Angabe ist es die erste. Steht eine
höhere da, überschreibt dieses Officorama die Datei nicht. Neue Einstellungen ändern sie nicht."""


_PLACES = TypeAdapter[Places](dict[str, dict[str, Desk]])
_PEOPLE = TypeAdapter(tuple[Acquaintance, ...])
_DAY_ENDS = TypeAdapter[DayEnds](dict[str, tuple[DayEnd, ...]])


class _Crowd(BaseModel):
    since: AwareDatetime = Field(alias="seit")
    until: AwareDatetime = Field(alias="bis")


class _Pair(BaseModel):
    office: str = Field(alias="buero")
    files: list[str] = Field(alias="dateien")
    since: AwareDatetime = Field(alias="seit")


class _Alerts(BaseModel):
    understood: dict[str, AwareDatetime] = Field(alias="verstanden")
    crowd: _Crowd | None = Field(alias="gedraenge")
    pairs: dict[str, _Pair] = Field(alias="ueberschneidungen", default_factory=dict[str, _Pair])


class _Nudge(BaseModel):
    office: str = Field(alias="buero")
    person: str
    at: AwareDatetime = Field(alias="zeit")
    letter: str = Field(alias="nachricht", default="")
    cards: tuple[int, ...] = Field(alias="karten", default=())
    over: bool = Field(alias="vorbei", default=False)


class _Patrol(BaseModel):
    nudges: dict[str, _Nudge] = Field(alias="angestupst", default_factory=dict[str, _Nudge])
    fine: dict[str, AwareDatetime] = Field(
        alias="in_ordnung", default_factory=dict[str, AwareDatetime]
    )
    asked: dict[str, AwareDatetime] = Field(
        alias="nachgefragt", default_factory=dict[str, AwareDatetime]
    )


class Settings(SettingsMemory):
    """Aus jedem Thread. Gelesen wird unter derselben Sperre wie geschrieben: Windows ersetzt keine
    Datei, die gerade jemand offen hat."""

    def __init__(self, folder: Path) -> None:
        self._path = folder / SETTINGS
        self._lock = RLock()
        self._saves = 0

    @property
    def place(self) -> str | None:
        return str(self._path)

    @property
    def adopts(self) -> bool:
        return True

    @property
    def saves(self) -> int:
        return self._saves

    def offices(self) -> Offices:
        """Die angehängten Ordner, jeder einmal. Ohne Datei gibt es noch keinen."""
        with _clear_offices():
            return offices_from(self._read().get("bueros", []))

    def never_opened(self) -> bool:
        """Hat der Nutzer je ein Büro eröffnet, steht die Liste da, auch leer. Wirft
        `SourceError`."""
        return "bueros" not in self._read()

    def change_offices(self, change: Callable[[Offices], Offices]) -> None:
        """Lesen, ändern und schreiben in einem: So geht keine von zwei Änderungen verloren."""
        with self._changing() as settings, _clear_offices():
            raw = settings.get("bueros", [])
            settings["bueros"] = rewritten(raw, change(offices_from(raw)))

    def chosen(self, setting: Setting) -> Plain | None:
        with contextlib.suppress(SourceError):
            return setting.fits(self._read().get(setting.key))
        return None

    def keep(
        self,
        values: Mapping[Setting, Plain | None],
        change: Callable[[Offices], Offices] | None = None,
    ) -> None:
        with self._changing() as settings, _clear_offices():
            for setting, value in values.items():
                settings.pop(setting.key, None)
                # Nur was abweicht: Die Voreinstellung soll sich noch ändern dürfen.
                if value is not None and value != setting.default:
                    settings[setting.key] = value
            if change and "bueros" in settings:
                raw = settings["bueros"]
                settings["bueros"] = rewritten(raw, change(offices_from(raw)))

    def locked(self) -> str | Sentence | None:
        try:
            self._for_writing()
        except SourceError as error:
            return error.hint
        return None

    def language(self) -> Language | None:
        """`None`, solange der Nutzer keine gewählt hat oder sich vertippt hat."""
        chosen = self.chosen(LANGUAGE)
        return None if chosen is None else Language(str(chosen))

    def keep_language(self, language: Language) -> None:
        self.keep({LANGUAGE: language.value})

    def in_background(self) -> bool:
        """Ob neue Terminals versteckt starten. So ist es, solange der Nutzer nichts anderes
        wählt."""
        return self.chosen(TERMINALS) in (None, TERMINALS.default)

    def keep_in_background(self, wanted: bool) -> None:
        self.keep({TERMINALS: "im_hintergrund" if wanted else "mit_fenster"})

    def backup_folder(self) -> str | None:
        """Wo Sicherungen liegen sollen; `None`, solange der Nutzer nichts gewählt hat."""
        folder = self._read().get(BACKUPS.key)
        return folder if isinstance(folder, str) and folder else None

    def keep_backup_folder(self, folder: str | None) -> None:
        self.keep({BACKUPS: folder})

    def retention(self) -> timedelta | None:
        """Wie lange eine Sicherung bleibt. `None`, wenn das gerade niemand weiß: Dann geht keine,
        denn der Nutzer könnte mehr gewollt haben."""
        try:
            raw = self._read().get(RETENTION.key, RETENTION.default)
        except SourceError:
            return None
        days = RETENTION.fits(raw)
        return timedelta(days=days) if isinstance(days, int) else None

    @contextlib.contextmanager
    def _changing(self) -> Generator[dict[str, object]]:
        """Was darin geändert wird, steht danach in der Datei, bei einem Fehler nichts davon."""
        with self._lock:
            settings = self._for_writing()
            yield settings
            _write(self._path, json.dumps(settings, ensure_ascii=False, indent=2).encode())
            self._saves += 1

    def _for_writing(self) -> dict[str, object]:
        """Eine Datei, die wir nicht verstehen, überschreiben wir nicht, auch keine neuere."""
        settings = self._read()
        layout = settings.get("fassung", LAYOUT)
        if not isinstance(layout, int) or layout > LAYOUT:
            raise SourceError(sentence("source.newer", file=SETTINGS))
        return settings

    def _read(self) -> dict[str, object]:
        try:
            with self._lock:
                # Der Editor von Windows schreibt gern ein BOM davor.
                raw: object = json.loads(self._path.read_text(encoding="utf-8-sig"))
        except FileNotFoundError:
            return {}
        except ValueError:
            raise SourceError(sentence("source.not_understood", file=SETTINGS)) from None
        except OSError:
            raise SourceError(sentence("source.not_readable", file=SETTINGS)) from None
        if not isinstance(raw, dict):
            raise SourceError(sentence("source.not_understood", file=SETTINGS))
        return cast("dict[str, object]", raw)


@contextlib.contextmanager
def _clear_offices() -> Generator[None]:
    try:
        yield
    except UnclearOfficesError:
        raise SourceError(sentence("source.offices_not_understood", file=SETTINGS)) from None


class PeopleFile(Memory):
    def __init__(self, folder: Path) -> None:
        self._path = folder / PEOPLE

    def load(self) -> tuple[Acquaintance, ...]:
        try:
            return _PEOPLE.validate_json(self._path.read_bytes())
        except FileNotFoundError:
            return ()
        except ValidationError:
            # Ohne sie läuft das Büro weiter. Aufheben, denn darin standen Rollen des Nutzers.
            _put_aside(self._path)
            return ()

    def save(self, people: tuple[Acquaintance, ...]) -> None:
        _write(self._path, _PEOPLE.dump_json(people, indent=2))


class PlacesFile(PlaceMemory):
    def __init__(self, folder: Path) -> None:
        self._path = folder / PLACES

    def load(self) -> Places:
        try:
            return _PLACES.validate_json(self._path.read_bytes())
        except FileNotFoundError:
            return {}
        except ValidationError:
            # Wer schon da war, bringt seinen Platz mit (`arranged`).
            logger.warning("%s war nicht verständlich und beginnt von vorn", PLACES)
            return {}

    def save(self, places: Places) -> None:
        _write(self._path, _PLACES.dump_json(places, indent=2))


class AlertsFile(AlertMemory):
    def __init__(self, folder: Path) -> None:
        self._path = folder / ALERTS

    def load(self) -> Remembered:
        try:
            saved = _Alerts.model_validate_json(self._path.read_bytes())
        except FileNotFoundError:
            return Remembered({})
        except ValidationError:
            # Schlimmstenfalls kommt eine Warnung noch einmal.
            logger.warning("%s war nicht verständlich und beginnt von vorn", ALERTS)
            return Remembered({})
        crowd = saved.crowd
        return Remembered(
            saved.understood,
            crowd and Crowd(crowd.since, crowd.until),
            {
                key: Pair(pair.office, frozenset(pair.files), pair.since)
                for key, pair in saved.pairs.items()
            },
        )

    def save(self, remembered: Remembered) -> None:
        crowd = remembered.crowd
        saved = _Alerts(
            verstanden=dict(remembered.understood),
            gedraenge=crowd and _Crowd(seit=crowd.since, bis=crowd.until),
            ueberschneidungen={
                key: _Pair(buero=pair.office, dateien=sorted(pair.files), seit=pair.since)
                for key, pair in remembered.pairs.items()
            },
        )
        _write(self._path, saved.model_dump_json(by_alias=True, indent=2).encode())


class PatrolFile(PatrolMemory):
    def __init__(self, folder: Path) -> None:
        self._path = folder / PATROL

    def load(self) -> Patrol:
        try:
            saved = _Patrol.model_validate_json(self._path.read_bytes())
        except FileNotFoundError:
            return Patrol()
        except ValidationError:
            # Schlimmstenfalls bekommt jemand zu einem Vorfall eine zweite Nachricht.
            _put_aside(self._path)
            return Patrol()
        nudges = {
            key: Nudge(each.office, each.person, each.at, each.letter, each.cards, each.over)
            for key, each in saved.nudges.items()
        }
        return Patrol(nudges, saved.fine, saved.asked)

    def save(self, patrol: Patrol) -> None:
        saved = _Patrol(
            angestupst={
                key: _Nudge(
                    buero=each.office,
                    person=each.person,
                    zeit=each.at,
                    nachricht=each.letter,
                    karten=each.cards,
                    vorbei=each.over,
                )
                for key, each in patrol.nudges.items()
            },
            in_ordnung=dict(patrol.fine),
            nachgefragt=dict(patrol.asked),
        )
        _write(self._path, saved.model_dump_json(by_alias=True, indent=2).encode())


class DayEndsFile(DayEndMemory):
    def __init__(self, folder: Path) -> None:
        self._path = folder / DAY_ENDS

    def load(self) -> DayEnds:
        try:
            return _DAY_ENDS.validate_json(self._path.read_bytes())
        except FileNotFoundError:
            return {}
        except ValidationError:
            # Aufheben: Nachlesen lässt es sich von Hand.
            _put_aside(self._path)
            return {}

    def save(self, ends: DayEnds) -> None:
        _write(self._path, _DAY_ENDS.dump_json(ends, indent=1))


def _put_aside(path: Path) -> None:
    aside = path.with_suffix(".defekt.json")
    os.replace(path, aside)
    logger.warning("%s war nicht verständlich und liegt jetzt in %s", path.name, aside)


def _write(path: Path, data: bytes) -> None:
    """Ganz oder gar nicht: Bricht es mittendrin ab, steht noch das Alte da."""
    path.parent.mkdir(parents=True, exist_ok=True)
    draft = path.with_suffix(".neu")
    draft.write_bytes(data)
    for _ in range(ATTEMPTS):
        # Unter Windows geht es nicht, solange eine Sitzung nachliest, wer sie am Board ist.
        with contextlib.suppress(PermissionError):
            os.replace(draft, path)
            return
        time.sleep(0.02)
    os.replace(draft, path)
