"""`ansehen/<Kennung>.json` unter `%LOCALAPPDATA%\\Officorama`: je Projekt eine Datei mit dem, was
der Nutzer an seiner Mediathek gesehen und beurteilt hat. Im Projekt selbst steht davon nichts."""

import logging
import os
from base64 import b64encode
from collections.abc import Callable
from hashlib import sha256
from pathlib import Path, PureWindowsPath

from pydantic import AwareDatetime, Base64Bytes, BaseModel, Field, ValidationError

from officorama.mediathek.domain.media import Kind
from officorama.mediathek.domain.verdicts import (
    Memo,
    News,
    Note,
    Novelty,
    Opinion,
    Posted,
    Spot,
    Verdict,
)
from officorama.mediathek.ports.appraisals import AppraisalMemory

logger = logging.getLogger(__name__)


class _Spot(BaseModel):
    file: str = Field(alias="datei")
    x: int
    y: int
    picture: Base64Bytes = Field(alias="bild", default=b"")
    stamp: str = Field(alias="stempel", default="")


class _Posted(BaseModel):
    mailbox: str = Field(alias="briefkasten")
    letter: str = Field(alias="kennung")


class _Verdict(BaseModel):
    opinion: Opinion = Field(alias="art")
    at: AwareDatetime = Field(alias="zeit")
    words: str = Field(alias="text", default="")
    spot: _Spot | None = Field(alias="stelle", default=None)
    sent: AwareDatetime | None = Field(alias="abgeschickt", default=None)
    posted: _Posted | None = Field(alias="nachricht", default=None)


class _Novelty(BaseModel):
    news: News = Field(alias="was")
    kind: Kind = Field(alias="art")
    since: AwareDatetime = Field(alias="seit")


class _More(BaseModel):
    novelty: _Novelty | None = Field(alias="neu", default=None)
    verdict: _Verdict | None = Field(alias="urteil", default=None)
    earlier: tuple[_Verdict, ...] = Field(alias="frueher", default=())
    gone: AwareDatetime | None = Field(alias="weg_seit", default=None)


class _Saved(BaseModel):
    stamps: dict[str, str] = Field(alias="stempel")
    """Je Kennung. Von den meisten Einträgen gibt es nicht mehr zu sagen."""
    more: dict[str, _More] = Field(alias="dazu", default_factory=dict[str, _More])
    hidden: tuple[str, ...] = Field(alias="ausgeblendet", default=())
    added: tuple[str, ...] = Field(alias="dazugenommen", default=())


class AppraisalFiles(AppraisalMemory):
    def __init__(self, folder: Path, replace: Callable[[Path, Path], None] = os.replace) -> None:
        self._folder = folder
        self._replace = replace

    def load(self, place: str) -> Memo | None:
        path = self._path(place)
        try:
            saved = _Saved.model_validate_json(path.read_bytes())
        except FileNotFoundError:
            return None
        except ValidationError:
            # Aufheben, denn darin standen Worte des Nutzers. Die Mediathek beginnt von vorn.
            aside = path.with_suffix(".defekt.json")
            self._replace(path, aside)
            logger.warning("%s war nicht verständlich und liegt jetzt in %s", path.name, aside)
            return None
        return Memo(
            {key: _note(stamp, saved.more.get(key)) for key, stamp in saved.stamps.items()},
            saved.hidden,
            saved.added,
        )

    def save(self, place: str, memo: Memo) -> None:
        """Ganz oder gar nicht: Bricht es mittendrin ab, steht noch das Alte da."""
        path = self._path(place)
        saved = _Saved(
            stempel={key: note.stamp for key, note in memo.notes.items()},
            dazu={key: _more(note) for key, note in memo.notes.items() if note != Note(note.stamp)},
            ausgeblendet=memo.hidden,
            dazugenommen=memo.added,
        )
        path.parent.mkdir(parents=True, exist_ok=True)
        draft = path.with_suffix(".neu")
        draft.write_bytes(saved.model_dump_json(by_alias=True, exclude_defaults=True).encode())
        self._replace(draft, path)

    def _path(self, place: str) -> Path:
        """Derselbe Ordner ergibt dieselbe Datei, `e:` und `E:` ebenso."""
        same = str(PureWindowsPath(place)).casefold()
        return self._folder / f"{sha256(same.encode()).hexdigest()[:12]}.json"


def _note(stamp: str, more: _More | None) -> Note:
    if more is None:
        return Note(stamp)
    novelty = more.novelty
    return Note(
        stamp,
        novelty and Novelty(novelty.news, novelty.kind, novelty.since),
        more.verdict and _verdict(more.verdict),
        tuple(_verdict(each) for each in more.earlier),
        more.gone,
    )


def _verdict(saved: _Verdict) -> Verdict:
    spot = saved.spot
    return Verdict(
        saved.opinion,
        saved.at,
        saved.words,
        spot and Spot(spot.file, spot.x, spot.y, spot.picture, spot.stamp),
        saved.sent,
        saved.posted and Posted(saved.posted.mailbox, saved.posted.letter),
    )


def _more(note: Note) -> _More:
    novelty = note.novelty
    return _More(
        neu=novelty and _Novelty(was=novelty.news, art=novelty.kind, seit=novelty.since),
        urteil=note.verdict and _as_saved(note.verdict),
        frueher=tuple(_as_saved(each) for each in note.earlier),
        weg_seit=note.gone,
    )


def _as_saved(verdict: Verdict) -> _Verdict:
    spot = verdict.spot
    return _Verdict(
        art=verdict.opinion,
        zeit=verdict.at,
        text=verdict.words,
        stelle=spot
        and _Spot(
            datei=spot.file,
            x=spot.x,
            y=spot.y,
            bild=b64encode(spot.picture),
            stempel=spot.stamp,
        ),
        abgeschickt=verdict.sent,
        nachricht=verdict.posted
        and _Posted(briefkasten=verdict.posted.mailbox, kennung=verdict.posted.letter),
    )
