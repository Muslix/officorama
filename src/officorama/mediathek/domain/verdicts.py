"""Was der Nutzer an seiner Mediathek schon gesehen hat und was er davon hält.

Je Eintrag merkt sich das Büro einen Stempel aus Größe und Zeit seiner Dateien. Ein anderer Stempel
heißt: Der Eintrag hat sich geändert, und ein Urteil darüber gilt nicht mehr.
"""

from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
from enum import StrEnum
from functools import cached_property
from hashlib import sha256

from officorama.mediathek.domain.bundles import Entry
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import File, Kind, is_below
from officorama.mediathek.domain.order import Order

LONGEST_WORDS = 2000
LARGEST_SPOT = 300_000
"""So viele Bytes hat der Ausschnitt um eine Stelle höchstens."""
MOST_EARLIER = 10
REMEMBERED = timedelta(days=30)
"""So lange merkt sich das Büro einen Eintrag, der weg ist: Vielleicht kommt er wieder."""


class StaleError(Exception):
    """Die Datei ist inzwischen eine andere als die, die der Nutzer beurteilt hat."""


class NotOpenError(Exception):
    """Zu einem dieser Einträge gibt es kein Urteil, das noch hinausgehen könnte."""


class UnfitVerdictError(Exception):
    """„Bitte ändern“ ohne ein Wort und ohne Stelle, oder die Stelle liegt auf keinem Bild."""


class News(StrEnum):
    NEW = "neu"
    CHANGED = "geaendert"


@dataclass(frozen=True, slots=True)
class Novelty:
    news: News
    kind: Kind
    since: datetime
    """Seit wann das Büro es weiß."""


class Opinion(StrEnum):
    LIKED = "gefaellt"
    CHANGE = "aendern"


@dataclass(frozen=True, slots=True)
class Spot:
    """Eine Stelle auf einem Bild, von links oben in seinen eigenen Bildpunkten."""

    file: str
    """Kennung der Datei."""
    x: int
    y: int
    picture: bytes = b""
    """Ein kleines PNG davon, nur bis das Urteil ankam."""
    stamp: str = ""
    """Woran die Datei auch unter einem anderen Namen zu erkennen ist, siehe `file_stamp`."""


@dataclass(frozen=True, slots=True)
class Posted:
    """Die Nachricht, mit der ein Urteil hinausging."""

    mailbox: str
    letter: str


@dataclass(frozen=True, slots=True)
class Verdict:
    opinion: Opinion
    at: datetime
    words: str = ""
    spot: Spot | None = None
    sent: datetime | None = None
    """`None`, solange es nur hier steht."""
    posted: Posted | None = None
    """Solange die Nachricht noch wartet: Kommt sie nie an, ist das Urteil wieder offen."""

    @property
    def mark(self) -> str:
        """Unterscheidet es von jedem anderen Urteil über denselben Eintrag. Ohne die Kennung der
        Datei: Wer sie umbenennt, urteilt nicht neu."""
        spot = self.spot and (self.spot.x, self.spot.y)
        told = (self.opinion.value, self.at.timestamp(), self.words, spot)
        return sha256(repr(told).encode("utf-8", "surrogatepass")).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class Note:
    stamp: str
    novelty: Novelty | None = None
    """`None`: Der Nutzer hat ihn so gesehen, wie er ist."""
    verdict: Verdict | None = None
    earlier: tuple[Verdict, ...] = ()
    """Urteile über frühere Fassungen und zurückgenommene, das neueste zuerst."""
    gone: datetime | None = None

    @property
    def open(self) -> bool:
        """Ein Urteil, das noch niemand bekommen hat."""
        return self.gone is None and self.verdict is not None and self.verdict.sent is None


@dataclass(frozen=True)
class Memo:
    """Alles, was sich das Büro zu einer Mediathek merkt."""

    notes: Mapping[str, Note] = field(default_factory=dict[str, Note])
    """Je Kennung eines Eintrags."""
    hidden: tuple[str, ...] = ()
    added: tuple[str, ...] = ()
    """Dazugenommene Ordner, die beim letzten Blick da waren."""

    @cached_property
    def waiting(self) -> tuple[Novelty, ...]:
        """Alles Neue, das der Nutzer noch nicht gesehen hat."""
        notes = self.notes.values()
        return tuple(note.novelty for note in notes if note.novelty and not note.gone)

    @cached_property
    def awaited(self) -> frozenset[Posted]:
        """Nachrichten mit Urteilen, von denen noch niemand weiß, ob sie ankamen."""
        verdicts = (each for note in self.notes.values() for each in (note.verdict, *note.earlier))
        return frozenset(each.posted for each in verdicts if each and each.posted)

    @cached_property
    def mark(self) -> str:
        """Ändert sich genau dann, wenn die Seite etwas anderes zeigen müsste."""
        telling = [
            (
                key,
                note.novelty,
                note.verdict and _arrived(note.verdict),
                tuple(map(_arrived, note.earlier)),
            )
            for key, note in sorted(self.notes.items())
            if note.novelty or note.verdict or note.earlier
        ]
        return sha256(repr(telling).encode("utf-8", "surrogatepass")).hexdigest()[:8]


@dataclass(frozen=True, slots=True)
class Waiting:
    """Was in einem Büro neu ist, für die eine Zeile unter „Für dich“."""

    pictures: int
    sounds: int
    films: int
    since: datetime


def waiting(memo: Memo) -> Waiting | None:
    if not memo.waiting:
        return None
    count = Counter(each.kind for each in memo.waiting)
    return Waiting(
        count[Kind.IMAGE] + count[Kind.SPRITE],
        count[Kind.SOUND],
        count[Kind.FILM],
        min(each.since for each in memo.waiting),
    )


def stamp_of(entry: Entry) -> str:
    """Ohne die Namen: Wer eine Datei nur umbenennt, hat sie nicht geändert."""
    content = sorted((file.size, file.changed_ns) for file in entry.files)
    return sha256(repr(content).encode()).hexdigest()[:16]


def file_stamp(file: File) -> str:
    return f"{file.size}-{file.changed_ns}"


def first_look(library: Library, order: Order) -> Memo:
    """Beim ersten Öffnen ist nichts neu."""
    notes = {key: Note(stamp_of(entry)) for key, entry in library.entries.items()}
    return Memo(notes, order.hidden, _there(library, order))


def caught_up(memo: Memo, library: Library, order: Order, now: datetime) -> Memo:
    """Was sich seit dem letzten Blick getan hat. Dieselbe Liste ändert beim zweiten Mal nichts."""
    entries = library.entries
    stamps = {key: stamp_of(entry) for key, entry in entries.items()}
    missing = {key: note for key, note in memo.notes.items() if key not in entries}
    moved = _moved(missing, {key: each for key, each in stamps.items() if key not in memo.notes})
    shown = [each for each in memo.hidden if each not in order.hidden]
    there = _there(library, order)
    joined = [each for each in there if each not in memo.added]
    notes: dict[str, Note] = {}
    for key, entry in entries.items():
        known = memo.notes.get(key) or missing.get(moved.get(key, ""))
        if known:
            notes[key] = _placed(_followed(known, stamps[key], entry.kind, now), entry, now)
        elif library.homes[key].folder in shown or _below(entry.folder, joined):
            # Neu ist hier nur, dass der Nutzer den Ordner sehen will.
            notes[key] = Note(stamps[key])
        else:
            notes[key] = Note(stamps[key], Novelty(News.NEW, entry.kind, now))
    for key in missing.keys() - set(moved.values()):
        # Liest das Büro nicht alles, ist nicht gesagt, dass etwas weg ist.
        left = missing[key].gone or (now if library.complete else None)
        if left is None or now - left < REMEMBERED:
            notes[key] = replace(missing[key], gone=left)
    return Memo(notes, order.hidden, there)


def seen(memo: Memo, stamps: Mapping[str, str]) -> Memo:
    """Der Nutzer hat diese Einträge gesehen, und zwar so, wie ihr Stempel sagt."""
    return replace(
        memo,
        notes={
            key: replace(note, novelty=None) if stamps.get(key) == note.stamp else note
            for key, note in memo.notes.items()
        },
    )


def judged(memo: Memo, key: str, stamp: str, wanted: Verdict | None) -> Memo:
    """`None` nimmt das Urteil zurück. Wirft `StaleError`, wenn der Nutzer etwas anderes vor sich
    hatte, und `UnfitVerdictError`."""
    note = memo.notes.get(key)
    if note is None or note.gone or note.stamp != stamp:
        raise StaleError
    if wanted and wanted.opinion is Opinion.CHANGE and not (wanted.words or wanted.spot):
        raise UnfitVerdictError
    before = note.verdict
    if before and wanted and _same(before, wanted):
        return seen(memo, {key: stamp})
    if (
        before
        and wanted
        and wanted.spot
        and not wanted.spot.picture
        and _place(before) == _place(wanted)
    ):
        wanted = replace(wanted, spot=before.spot)  # Er änderte nur die Worte.
    # Was schon hinausging, bleibt im Verlauf stehen. Was niemand sah, wird einfach ersetzt.
    earlier = _with(note.earlier, before) if before and before.sent else note.earlier
    return _with_notes(memo, {key: replace(note, novelty=None, verdict=wanted, earlier=earlier)})


def open_ones(memo: Memo, marks: Mapping[str, str]) -> dict[str, Verdict]:
    """Die Urteile, die hinausgehen sollen, je Eintrag mit der Marke, die der Nutzer vor sich hat.
    Wirft `NotOpenError`, wenn eines davon nicht mehr offen ist oder inzwischen ein anderes gilt."""
    found = {key: memo.notes[key] for key in marks if key in memo.notes}
    verdicts = {
        key: note.verdict
        for key, note in found.items()
        if note.open and note.verdict and note.verdict.mark == marks[key]
    }
    if not marks or len(verdicts) < len(marks):
        raise NotOpenError
    return verdicts


def sent(
    memo: Memo, verdicts: Mapping[str, Verdict], now: datetime, posted: Posted | None = None
) -> Memo:
    """Merkt sich, dass genau diese Urteile hinausgingen, auch wenn inzwischen ein anderes gilt.
    Ohne `posted` hat der Nutzer sie selbst überbracht."""
    done: dict[str, Note] = {}
    for key, verdict in verdicts.items():
        note = memo.notes[key]
        gone_out = replace(verdict, sent=now, posted=posted)
        if posted is None:
            gone_out = _arrived(gone_out)
        if note.verdict == verdict:
            done[key] = replace(note, verdict=gone_out)
        else:
            others = tuple(each for each in note.earlier if each != verdict)
            done[key] = replace(note, earlier=_with(others, gone_out))
    return _with_notes(memo, done)


def delivered(memo: Memo, letters: Collection[Posted]) -> Memo:
    """Diese Nachrichten kamen an."""
    return _settled(memo, letters, _arrived)


def returned(memo: Memo, letters: Collection[Posted]) -> Memo:
    """Diese Nachrichten bekam niemand: Ihre Urteile sind wieder offen."""
    return _settled(memo, letters, lambda verdict: replace(verdict, sent=None, posted=None))


def _settled(memo: Memo, letters: Collection[Posted], settle: Callable[[Verdict], Verdict]) -> Memo:
    def known(verdict: Verdict) -> Verdict:
        return settle(verdict) if verdict.posted in letters else verdict

    if memo.awaited.isdisjoint(letters):
        return memo
    return replace(
        memo,
        notes={
            key: replace(
                note,
                verdict=note.verdict and known(note.verdict),
                earlier=tuple(map(known, note.earlier)),
            )
            for key, note in memo.notes.items()
        },
    )


def _arrived(verdict: Verdict) -> Verdict:
    return replace(_without_picture(verdict), posted=None)


def _without_picture(verdict: Verdict) -> Verdict:
    return replace(verdict, spot=verdict.spot and replace(verdict.spot, picture=b""))


def _with_notes(memo: Memo, notes: Mapping[str, Note]) -> Memo:
    return replace(memo, notes={**memo.notes, **notes})


def _followed(note: Note, stamp: str, kind: Kind, now: datetime) -> Note:
    # Ob sich ein Bild bewegt, kann das Büro auch erst später wissen.
    novelty = note.novelty and replace(note.novelty, kind=kind)
    if note.stamp == stamp:
        return replace(note, novelty=novelty, gone=None)
    # Was er noch gar nicht kennt, bleibt für ihn neu, auch wenn es sich weiter ändert.
    novelty = novelty or Novelty(News.CHANGED, kind, now)
    earlier = _with(note.earlier, note.verdict) if note.verdict else note.earlier
    return Note(stamp, novelty, None, earlier)


def _placed(note: Note, entry: Entry, now: datetime) -> Note:
    """Heißt die Datei anders, auf der die Stelle liegt, zieht die Stelle mit. Weiß niemand, welche
    es jetzt ist, muss der Nutzer noch einmal hinsehen."""
    if not note.verdict or not note.verdict.spot:
        return note
    spot = note.verdict.spot
    homes = [each.file.id for each in entry.members if file_stamp(each.file) == spot.stamp]
    if spot.file in homes:
        return note
    if len(homes) == 1:
        return replace(note, verdict=replace(note.verdict, spot=replace(spot, file=homes[0])))
    novelty = Novelty(News.CHANGED, entry.kind, now)
    return Note(note.stamp, novelty, None, _with(note.earlier, note.verdict))


def _with(earlier: tuple[Verdict, ...], verdict: Verdict) -> tuple[Verdict, ...]:
    """Der Ausschnitt zeigt eine Fassung, die es nicht mehr gibt. Den Platz braucht er nicht."""
    return (_without_picture(verdict), *earlier)[:MOST_EARLIER]


def _moved(missing: Mapping[str, Note], unknown: Mapping[str, str]) -> dict[str, str]:
    """Je neuer Kennung die alte, wenn nur der Name ein anderer ist. Kämen mehrere in Frage, weiß es
    niemand, und dann ist es neu."""
    before = Counter(note.stamp for note in missing.values())
    after = Counter(unknown.values())
    homes = {note.stamp: key for key, note in missing.items() if before[note.stamp] == 1}
    return {
        key: homes[stamp] for key, stamp in unknown.items() if stamp in homes and after[stamp] == 1
    }


def _there(library: Library, order: Order) -> tuple[str, ...]:
    missing = {group.folder for group in library.missing}
    return tuple(each for each in order.added if each not in missing)


def _below(folder: str, homes: Iterable[str]) -> bool:
    return any(is_below(folder, home) for home in homes)


def _same(one: Verdict, other: Verdict) -> bool:
    def told(verdict: Verdict) -> object:
        return verdict.opinion, verdict.words, _place(verdict)

    return told(one) == told(other)


def _place(verdict: Verdict) -> object:
    spot = verdict.spot
    return spot and (spot.file, spot.x, spot.y)
