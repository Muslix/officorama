"""Neues in der Mediathek und was der Nutzer davon hält: ansehen, beurteilen, gesammelt abschicken
(docs/spec.md, 3.11)."""

import asyncio
from collections.abc import Callable, Mapping, Sequence
from contextlib import suppress
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from threading import Lock

from officorama.buero.application.commands import Commands
from officorama.buero.application.showing import Showing
from officorama.buero.domain.readings import Office, Offices, People, Person
from officorama.buero.domain.responsible import in_charge_for, lead_of
from officorama.buero.domain.verdict_letters import Judgement, Parcel, letter, parcels
from officorama.buero.ports.roles import UnknownPersonError
from officorama.mediathek.application.appraising import Appraisals
from officorama.mediathek.application.browsing import Browsing
from officorama.mediathek.domain.library import Library
from officorama.mediathek.domain.media import Kind, kind_of
from officorama.mediathek.domain.refusals import UnknownMediumError, UnreadableError
from officorama.mediathek.domain.verdicts import (
    Memo,
    NotOpenError,
    Posted,
    UnfitVerdictError,
    Verdict,
    Waiting,
    file_stamp,
    open_ones,
)
from officorama.shared.language import speaking
from officorama.steuerung.domain.post import Fate, NotSteerableError, fate_of

GONE_AFTER = timedelta(minutes=1)
"""So lange muss eine Nachricht fehlen oder ihr Briefkasten, bis das etwas heißt: Er kann gerade nur
nicht zu lesen sein, oder der Nutzer zieht sie eben zurück."""


@dataclass(frozen=True, slots=True)
class Dispatched:
    """Kennungen von Einträgen."""

    sent: tuple[str, ...]
    left: tuple[str, ...]
    """Diese Urteile bleiben offen: Wer es gemacht hat, ist nicht zu erreichen."""


class Judging:
    def __init__(
        self,
        browsing: Browsing,
        appraisals: Appraisals,
        showing: Showing,
        commands: Commands,
        offices: Callable[[], Offices],
        people: Callable[[], People],
        now: Callable[[], datetime],
    ) -> None:
        self._browsing = browsing
        self._appraisals = appraisals
        self._showing = showing
        self._commands = commands
        self._offices = offices
        self._people = people
        self._now = now
        self._sending = Lock()
        self._missed: dict[Posted, datetime] = {}
        """Seit wann eine Nachricht mit Urteilen nicht mehr zu sehen ist."""

    async def library(self, office: str, *, known: bool) -> tuple[Library, Memo]:
        """Der Nutzer sieht hinein. `known` wie in `Showing.library`."""
        place = self._showing.place(office)
        read = self._browsing.follow if known else self._browsing.open
        library, memo = await asyncio.to_thread(
            self._appraisals.look,
            place.folder,
            lambda: read(place.folder, place.media),
            place.media,
            opened=True,
        )
        return library, memo or Memo()

    async def earlier(self, office: str, entry: str) -> tuple[Verdict, ...]:
        """Urteile über frühere Fassungen."""
        place = self._showing.place(office)
        try:
            memo = await asyncio.to_thread(self._appraisals.memo, place.folder)
        except OSError:
            return ()
        return memo.notes[entry].earlier if entry in memo.notes else ()

    async def seen(self, office: str, stamps: Mapping[str, str]) -> None:
        place = self._showing.place(office)
        await asyncio.to_thread(self._appraisals.seen, place.folder, stamps)

    async def judge(
        self, office: str, entry: str, stamp: str, wanted: Callable[[datetime], Verdict | None]
    ) -> None:
        """`wanted` bekommt die Zeit; `None` nimmt das Urteil zurück. Wirft `StaleError`,
        `UnfitVerdictError` und `OSError`."""
        place = self._showing.place(office)
        await asyncio.to_thread(self._judge, place, entry, stamp, wanted(self._now()))

    async def send(self, office: str, marks: Mapping[str, str]) -> Dispatched:
        """Genau die Urteile, die der Nutzer vor sich hat: je Eintrag ihre Marke. Wirft
        `NotOpenError`, wenn eines davon so nicht mehr gilt, `NotSteerableError`, wenn die Leitung
        nichts bekommen kann, `UnknownPersonError`, wenn sie eben ging, und `OSError`. Dann ging
        nichts hinaus."""
        place = self._showing.place(office)
        return await asyncio.to_thread(self._send, place, marks)

    async def text(self, office: str, marks: Mapping[str, str]) -> tuple[str, str | None]:
        """Dieselbe Nachricht zum Einfügen von Hand, und für wen sie ist, wenn das eindeutig ist."""
        place = self._showing.place(office)
        return await asyncio.to_thread(self._text, place, marks)

    async def tick_off(self, office: str, marks: Mapping[str, str]) -> None:
        """Der Nutzer hat genau diese selbst überbracht. Wirft `NotOpenError` wie `send`."""
        place = self._showing.place(office)
        await asyncio.to_thread(self._tick_off, place, marks)

    def news(self) -> Mapping[str, Waiting]:
        """Je Büro, das der Nutzer nicht abgeschaltet hat. Liest nichts."""
        found = {
            office.id: self._appraisals.waiting(office.folder)
            for office in self._offices()
            if office.media_news and office.found
        }
        return {office: waiting for office, waiting in found.items() if waiting}

    def refresh(self) -> None:
        """Sieht nach, was neu ist, aber nur, wo der Nutzer schon einmal hineinsah und es wissen
        will. Aus einem eigenen Thread."""
        for office in self._offices():
            if not (office.media_news and office.found):
                continue
            try:
                if self._appraisals.known(office.folder):
                    self._look(office)
            except UnreadableError, OSError:
                continue

    def follow(self) -> None:
        """Sieht nach, ob ankam, was hinausging. Kam es nie an, ist das Urteil wieder offen. Immer
        aus demselben Thread oder nacheinander."""
        self._recall()
        awaited = self._appraisals.awaited()
        self._missed = {each: at for each, at in self._missed.items() if each in awaited}
        post = self._commands.post() if awaited else None
        if post is None:
            return
        fates = {each: fate_of(post, each.mailbox, each.letter) for each in awaited}
        now = self._now()
        for each, fate in fates.items():
            if fate in (Fate.UNSEEN, Fate.LOST):
                self._missed.setdefault(each, now)
            else:
                self._missed.pop(each, None)
        long = {each for each, at in self._missed.items() if now - at >= GONE_AFTER}
        arrived = {each for each in long if fates[each] is Fate.UNSEEN}
        arrived |= {each for each, fate in fates.items() if fate is Fate.ARRIVED}
        self._appraisals.delivered(arrived)
        self._appraisals.returned(long - arrived)

    def withdrawn(self, mailbox: str, letter: str) -> None:
        """Diese Nachricht hat der Nutzer zurückgezogen: Ihre Urteile sind wieder offen."""
        # Geht sie gerade erst hinaus, muss das Urteil zuerst wissen, mit welcher Nachricht.
        with self._sending:
            self._recall()
            self._appraisals.returned({Posted(mailbox, letter)})

    def _recall(self) -> None:
        """Nach einem Neustart kann noch etwas unterwegs sein, auch wo der Nutzer nicht hinsieht."""
        for office in self._offices():
            with suppress(UnreadableError, OSError):
                self._appraisals.known(office.folder)

    def _look(self, place: Office) -> Library:
        library, _ = self._appraisals.look(
            place.folder,
            lambda: self._browsing.follow(place.folder, place.media),
            place.media,
            opened=False,
        )
        return library

    def _judge(self, place: Office, entry: str, stamp: str, wanted: Verdict | None) -> None:
        if wanted and wanted.spot:
            known = self._browsing.known(place.folder, place.media).entries.get(entry)
            if known is None:
                raise UnknownMediumError
            pictures = {
                each.file.id: file_stamp(each.file)
                for each in known.members
                if kind_of(each.file.path) is Kind.IMAGE
            }
            if wanted.spot.file not in pictures:
                raise UnfitVerdictError
            spot = replace(wanted.spot, stamp=pictures[wanted.spot.file])
            wanted = replace(wanted, spot=spot)
        self._appraisals.judge(place.folder, entry, stamp, wanted)

    def _send(self, place: Office, marks: Mapping[str, str]) -> Dispatched:
        # Der zweite von zwei schnellen Klicks wartet hier und findet nichts Offenes mehr.
        with self._sending:
            judgements = self._judgements(place, marks)
            lead = lead_of(place.id, self._people())
            sent: list[str] = []
            broken: OSError | None = None
            for person, theirs in self._addressed(place, lead, judgements):
                for parcel in parcels(theirs, speaking(place.language), to_lead=lead is not None):
                    try:
                        posted = self._deliver(person, parcel)
                    except (NotSteerableError, UnknownPersonError, OSError) as error:
                        if lead and not sent:
                            raise
                        if isinstance(error, OSError):
                            broken = error
                        continue
                    self._appraisals.sent(place.folder, _verdicts(parcel.judgements), posted)
                    sent += [each.entry for each in parcel.judgements]
        if broken and not sent:
            raise broken
        left = [each.entry for each in judgements if each.entry not in sent]
        return Dispatched(tuple(sent), tuple(left))

    def _deliver(self, person: Person, parcel: Parcel) -> Posted:
        if person.mailbox is None:
            raise NotSteerableError
        enclosures = [self._commands.enclose(name, data) for name, data in parcel.pictures]
        letter = self._commands.write(person.id, parcel.text, enclosures)
        return Posted(person.mailbox, letter)

    def _text(self, place: Office, marks: Mapping[str, str]) -> tuple[str, str | None]:
        judgements = self._judgements(place, marks)
        lead = lead_of(place.id, self._people())
        people = {person.id for person, _ in self._addressed(place, lead, judgements)}
        words = letter(
            judgements, speaking(place.language), to_lead=lead is not None, attached=False
        )
        return words, people.pop() if len(people) == 1 else None

    def _tick_off(self, place: Office, marks: Mapping[str, str]) -> None:
        with self._sending:
            memo = self._appraisals.memo(place.folder)
            self._appraisals.sent(place.folder, open_ones(memo, marks))

    def _judgements(self, place: Office, marks: Mapping[str, str]) -> list[Judgement]:
        """Sieht vorher nach, ob sich inzwischen etwas geändert hat."""
        library = self._look(place)
        if not library.entries.keys() >= marks.keys():
            raise NotOpenError
        verdicts = open_ones(self._appraisals.memo(place.folder), marks)
        found: list[Judgement] = []
        for key, verdict in verdicts.items():
            entry = library.entries[key]
            made, uncommitted = self._browsing.made(place.folder, entry)
            spot = verdict.spot and library.files.get(verdict.spot.file)
            first = entry.members[0].file
            found.append(
                Judgement(
                    key,
                    entry.name,
                    first.path,
                    len(entry.members),
                    made,
                    uncommitted,
                    verdict,
                    spot.name if spot else first.name,
                )
            )
        return found

    def _addressed(
        self, place: Office, lead: Person | None, judgements: Sequence[Judgement]
    ) -> list[tuple[Person, list[Judgement]]]:
        """An wen was geht: alles an die Leitung, ohne sie an die, die es gemacht haben."""
        if lead:
            return [(lead, list(judgements))]
        theirs: dict[str, tuple[Person, list[Judgement]]] = {}
        for each in judgements:
            maker = self._showing.maker(place.id, each.made)[0] if each.made else None
            person = maker and in_charge_for(maker, self._people())
            if person:
                theirs.setdefault(person.id, (person, []))[1].append(each)
        return list(theirs.values())


def _verdicts(judgements: Sequence[Judgement]) -> dict[str, Verdict]:
    return {each.entry: each.verdict for each in judgements}
