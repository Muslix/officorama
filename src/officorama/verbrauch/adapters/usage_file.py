"""Der Stand des Limits aus `%LOCALAPPDATA%\\ClaudeDeck\\usage.json`.

Die Datei schreibt die Statuszeile des Nutzers, wenn eine Sitzung antwortet. Wir lesen sie nur.
"""

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, BinaryIO

from pydantic import BaseModel, Field, ValidationError

from officorama.shared.language import sentence
from officorama.verbrauch.domain.limit import GaugeError, NoGaugeError, Window
from officorama.verbrauch.ports.gauge import Gauge, Gauged, Level

NAME = "usage.json"
_LARGEST = 64 * 1024

_LATEST = datetime(2200, 1, 1, tzinfo=UTC).timestamp()
type _Seconds = Annotated[float, Field(ge=0, le=_LATEST)]
type _Milliseconds = Annotated[float, Field(ge=0, le=_LATEST * 1000)]


class _Window(BaseModel):
    used_percentage: Annotated[float, Field(ge=0, le=1000)]
    resets_at: _Seconds


class _Usage(BaseModel):
    ts: _Milliseconds
    seven_day: _Window | None = None
    five_hour: _Window | None = None


class UsageFile(Gauge):
    def __init__(self, folder: Path, open_file: Callable[[Path], BinaryIO]) -> None:
        self._path = folder / NAME
        self._open = open_file

    def read(self) -> Gauged:
        try:
            with self._open(self._path) as file:
                usage = _Usage.model_validate_json(file.read(_LARGEST))
        except FileNotFoundError:
            raise NoGaugeError(sentence("limit.missing", file=NAME)) from None
        except OSError:
            raise GaugeError(sentence("limit.unreadable", file=NAME)) from None
        except ValidationError:
            raise GaugeError(sentence("limit.not_understood", file=NAME)) from None
        windows = {Window.WEEK: usage.seven_day, Window.FIVE_HOURS: usage.five_hour}
        return Gauged(
            {
                window: Level(each.used_percentage, _moment(each.resets_at))
                for window, each in windows.items()
                if each
            },
            _moment(usage.ts / 1000),
        )


def _moment(seconds: float) -> datetime:
    return datetime.fromtimestamp(seconds, UTC).astimezone()
