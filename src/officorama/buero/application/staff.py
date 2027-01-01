"""Die Personen im Büro: aus laufenden Sitzungen und ihren Protokollen, Runde für Runde."""

import contextlib
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from threading import Lock

from officorama.buero.domain.acquaintance import (
    NO_PROCESS,
    Acquaintance,
    held,
    let_go,
    process_of,
    recognise,
    renamed,
)
from officorama.buero.domain.doing import doing
from officorama.buero.domain.events import USER, Arrival, Departure, Event, Message
from officorama.buero.domain.offers import Crew
from officorama.buero.domain.offices import office_of
from officorama.buero.domain.places import Guest, SeatPlan, arranged, brought, carried
from officorama.buero.domain.readings import (
    Activity,
    Condition,
    Desk,
    Fresh,
    Offices,
    People,
    Person,
    Places,
    Relief,
    unless_read,
)
from officorama.buero.domain.roles import known_role
from officorama.buero.domain.seating import seat
from officorama.buero.domain.signals import signals
from officorama.buero.domain.spending import Former
from officorama.buero.ports.freshness import FreshNotes
from officorama.buero.ports.memory import Memory, PlaceMemory
from officorama.buero.ports.reliefs import Reliefs
from officorama.buero.ports.roles import Roles, UnknownPersonError
from officorama.shared.language import Sentence, sentence
from officorama.sitzungen.application.following import News, Round
from officorama.sitzungen.domain.events import MessageSent, UserWrote
from officorama.sitzungen.domain.journal import Context, Heard, UsedModel, Work
from officorama.sitzungen.domain.session import Session, Status, name_without
from officorama.steuerung.domain.background import Terminal, Terminals, Trouble
from officorama.steuerung.domain.inquiry import Inquiry
from officorama.steuerung.domain.post import Letter, Mailbox, lies_too_long, untouched

REMEMBERED = timedelta(days=30)
"""So lange nach dem letzten Tag im Büro wissen wir noch, wer jemand war."""

_CALLS: Mapping[Trouble, Sentence] = {
    Trouble.SILENT: sentence("terminal.silent"),
    Trouble.FAILED: sentence("terminal.failed"),
    Trouble.MISSING: sentence("terminal.missing"),
}


@dataclass(frozen=True, slots=True)
class Look:
    """Was eine Runde durch das Büro ergeben hat."""

    people: People
    events: tuple[Event, ...]
    hint: Sentence | None


class Staff(Roles, Reliefs, FreshNotes):
    """`look` ruft immer derselbe Thread, alles andere darf aus jedem kommen."""

    def __init__(
        self,
        memory: Memory,
        place_memory: PlaceMemory,
        now: Callable[[], datetime],
        new_id: Callable[[], str],
    ) -> None:
        self._memory = memory
        self._place_memory = place_memory
        self._now = now
        self._new_id = new_id
        self._lock = Lock()
        self._known: dict[str, Acquaintance] | None = None
        """In der Reihenfolge, in der sie zum ersten Mal kamen; `None`, solange nicht gelesen."""
        self._saved: tuple[Acquaintance, ...] = ()
        self._people: People = ()
        self._kept: dict[str, Mapping[str, Desk]] | None = None
        """Je Büro alle Plätze, die je eine Rolle bekam; `None`, solange nicht gelesen."""
        self._saved_places: Places = {}
        self._places: Places = {}
        self._held: Mapping[str, Mapping[str, date]] = {}
        self._watched: frozenset[str] = frozenset()
        """Büros, in die wir schon in der vorigen Runde gesehen haben."""
        self._rendered: frozenset[str] = frozenset()

    def people(self) -> People:
        """Für die anderen Quellen: wer zuletzt zu sehen war."""
        return self._people

    def last_held(self) -> Mapping[str, Mapping[str, date]]:
        """Je Büro und Rolle der letzte Tag, an dem sie jemand hatte, soweit das noch jemand weiß.
        Wartet auf niemanden."""
        return self._held

    def watched(self) -> frozenset[str]:
        """Büros, in denen wir schon nachgesehen haben, wer da ist. Vorher nennt `known` höchstens,
        was von früher gemerkt ist."""
        return self._watched

    def known(self) -> dict[str, Former]:
        """Wem jede Sitzung gehört, von der wir wissen, auch wenn niemand mehr da ist."""
        with self._lock:
            return {
                session: Former(person.id, person.name, person.role)
                for person in (self._known or {}).values()
                for session in person.sessions
            }

    def look(
        self,
        offices: Offices,
        running: Sequence[Session],
        round_: Round,
        mailboxes: Mapping[int, Mailbox] | None = None,
        crews: Mapping[str, Crew] | None = None,
        terminals: Terminals | None = None,
    ) -> Look:
        """`mailboxes` nennt je Prozess den Briefkasten, wenn seine Sitzung einen hat, `terminals`
        ihr Fenster im Hintergrund. Wer nur dort zu finden ist, sitzt auch da und hebt die Hand.

        `crews` nennt je Büro seine Rollen: An ihren Namen, auch früheren, erkennt es, wer jemand
        ist, und für sie stehen dort die Tische.
        """
        post, crews, backstage = mailboxes or {}, crews or {}, terminals or Terminals()
        with self._lock:
            now = self._now()
            known = self._remembered()
            here = self._meet(known, offices, running, round_, now, crews)
            calling = _calling(known, here, offices, backstage)
            there = here.keys() | calling.keys()
            before = {person.id: person for person in self._people}
            away = _away(_met(before.values(), known), there, offices, now)
            self._seat(known, there, away, offices, crews)
            present = [
                _caller(known[key], calling[key], before.get(key), now)
                if key in calling
                else replace(
                    _shown(
                        known[key], here[key], round_, post.get(here[key].pid), before.get(key), now
                    ),
                    terminal=backstage.present.get(here[key].pid),
                )
                for key in known
                if key in there
            ]
            absent = [_absentee(person, known[person.id]) for person in away]
            gone = {person.id for person in away if before[person.id].condition != Condition.AWAY}
            # Wer eben ging, steht noch im Stand: Sonst kennt die Seite ihn beim Ereignis nicht.
            self._people = (*present, *(p for p in absent if p.desk or p.id in gone))
            events = self._events(before, present, gone, offices, round_.news, now)
            self._people = tuple(person.after(events) for person in self._people)
            self._watched = frozenset(office.id for office in offices)
            self._rendered |= {p.office for p in present if p.activity is Activity.RENDERING}
            self._forget(known, now)
            self._held = held(known.values())
            return Look(self._people, events, self._save(known))

    def places(self) -> Places:
        """Je Büro der Platz jeder Rolle, die es dort gibt."""
        return self._places

    def rendered(self) -> frozenset[str]:
        """Büros, in denen jemand gerendert hat, seit das Programm läuft."""
        return self._rendered

    def places_for(self, office: str, roles: Iterable[str]) -> Mapping[str, Desk]:
        """Was gälte, wenn das Büro diese Rollen hätte."""
        with self._lock:
            kept = self._remembered_places().get(office, {})
            return self._plan(office, roles, kept, self._guests(office)).here

    def arrange(self, crews: Mapping[str, Crew]) -> None:
        """Sobald die Rollen eines Teams bekannt sind, auch wenn noch niemand da ist."""
        with self._lock, contextlib.suppress(OSError):  # `look` meldet es.
            away = {person.id for person in self._people if person.condition is Condition.AWAY}
            for office, crew in crews.items():
                guests = self._guests(office, crew.names)
                self._settle(office, crew, guests, [each for each in guests if each.id not in away])
            self._save_places()

    def _guests(self, office: str, names: Mapping[str, str] | None = None) -> tuple[Guest, ...]:
        """Wer heute hier ist oder war. Vor der ersten Runde, wer es am letzten Tag des Büros war:
        Wer seitdem weiterläuft, ist darunter."""
        known = [renamed(person, names or {}) for person in self._acquainted(office)]
        if office in self._watched:
            shown = {person.id for person in self._people}
            return tuple(person.guest for person in known if person.id in shown)
        last = max((person.seen for person in known), default=None)
        return tuple(person.guest for person in known if person.seen == last)

    def expect(
        self, session: str, office: str, name: str, role: str | None, folder: str = ""
    ) -> str:
        """Gleich startet jemand mit dieser Sitzung. Liefert, wer das ist, und merkt es sich, bevor
        er da ist. Wirft `OSError`, wenn das nicht geht."""
        with self._lock:
            known, now = self._remembered(), self._now()
            owner = next((p for p in known.values() if session in p.sessions), None)
            new = owner or Acquaintance(
                self._new_id(), (session,), NO_PROCESS, name, office, now.date(), found_role=role
            )
            self._change(replace(new, expected=now, begins_in=folder))
            return new.id

    def expect_no_more(self, person: str) -> None:
        """Der Start ging schief."""
        with self._lock:
            self._change(replace(self._remembered()[person], expected=None))

    def expected(self, office: str, role: str) -> datetime | None:
        """Wann das Büro dort zuletzt jemanden mit dieser Rolle startete."""
        with self._lock:
            return max(
                (
                    person.expected
                    for person in self._remembered().values()
                    if person.expected and (person.office, person.role) == (office, role)
                ),
                default=None,
            )

    def unseen(self) -> tuple[Acquaintance, ...]:
        """Wen das Büro startete und nie mit einer Sitzung sah."""
        with self._lock:
            known = self._remembered().values()
            return tuple(each for each in known if each.expected and each.process == NO_PROCESS)

    def give_role(self, person: str, role: str | None) -> None:
        """Gilt ab der nächsten Runde. Eine Übergabe ist damit zu Ende.

        Wer abgelöst ist, hat von selbst keine Rolle: Die aus dem Namen hat jetzt jemand anderes.
        """
        with self._lock:
            known, chosen = self._one(person), known_role(role) if role else None
            keeps = chosen is None and known.relief and known.relief.relieved
            relief = known.relief if keeps else None
            self._change(replace(known, chosen_role=chosen, relief=relief))

    def relief(self, person: str) -> Relief | None:
        with self._lock:
            return self._one(person).relief

    def note_relief(self, person: str, relief: Relief | None) -> None:
        """Im Stand steht es ab der nächsten Runde."""
        with self._lock:
            self._change(replace(self._one(person), relief=relief))

    def fresh(self, person: str) -> Fresh | None:
        with self._lock:
            return self._one(person).fresh

    def note_fresh(self, person: str, fresh: Fresh | None) -> None:
        """Im Stand steht es ab der nächsten Runde."""
        with self._lock:
            self._change(replace(self._one(person), fresh=fresh))

    def _one(self, person: str) -> Acquaintance:
        if all(person != shown.id for shown in self._people):
            raise UnknownPersonError
        return self._remembered()[person]

    def _change(self, person: Acquaintance) -> None:
        """Erst speichern: Was sich nicht merken lässt, gilt auch nicht."""
        changed = self._remembered() | {person.id: person}
        self._memory.save(tuple(changed.values()))
        self._known, self._saved = changed, tuple(changed.values())

    def _remembered(self) -> dict[str, Acquaintance]:
        if self._known is None:
            self._saved = self._memory.load()
            self._known = {person.id: person for person in self._saved}
        return self._known

    def _meet(
        self,
        known: dict[str, Acquaintance],
        offices: Offices,
        running: Sequence[Session],
        round_: Round,
        now: datetime,
        crews: Mapping[str, Crew],
    ) -> dict[str, Session]:
        """Trägt ein, wer da ist, und liefert zu jeder Person ihre Sitzung."""
        homes = {
            each.id: office.id for each in running if (office := office_of(each.folder, offices))
        }
        inside = [session for session in running if session.id in homes]

        def stranger(session: Session) -> Acquaintance:
            return Acquaintance(
                self._new_id(), (), process_of(session), session.name, "", now.date()
            )

        names = {office: crew.names for office, crew in crews.items()}
        here: dict[str, Session] = {}
        for person, session in recognise(inside, tuple(known.values()), stranger):
            words = round_.opening.get(session.id, ())
            home = homes[session.id]
            crew = crews.get(home)
            called = crew.names_for(person.found_role) if crew else dict[str, str]()
            known[person.id] = person.met(session, home, words, now.date(), called)
            here[person.id] = session
        for key, person in known.items():
            others = [session for owner, session in here.items() if owner != key]
            known[key] = renamed(let_go(person, others), names.get(person.office, {}))
        return here

    def _seat(
        self,
        known: dict[str, Acquaintance],
        here: Collection[str],
        away: Sequence[Person],
        offices: Offices,
        crews: Mapping[str, Crew],
    ) -> None:
        absent = [known[person.id] for person in sorted(away, key=lambda person: person.since)]
        present = [person for person in known.values() if person.id in here]
        self._places = {key: self._places.get(key, {}) for key in (each.id for each in offices)}
        for office in self._places:
            inside, gone = (
                [person.guest for person in group if person.office == office]
                for group in (present, absent)
            )
            guests = (*inside, *gone)
            crew = crews.get(office)
            plan = self._settle(office, crew, guests, inside) if crew else None
            if plan is None:
                # Dann gibt es die Rollen, die jemand mitbringt. Gemerkt wird davon nichts: Das Team
                # ist vielleicht nur noch nicht gelesen, oder `ABLAUF.md` fehlt für einen Moment.
                everybody = [each for each in (*present, *absent) if each.office == office]
                kept = self._remembered_places().get(office, {})
                offered = [row.role for row in crew.rows] if crew else ()
                roles = brought((each.own_role for each in everybody), kept, offered)
                plan = self._plan(office, roles, kept, guests, held=True)
                self._places = {**self._places, office: plan.here}
            desks = seat(inside, gone, plan)
            for key, person in known.items():
                if person.office != office:
                    continue
                if key in here:
                    known[key] = person.at_desk(desks.get(key))
                elif person.desk in desks.values() and key not in desks:
                    # Auch wer schon länger fort ist, soll bei der Rückkehr niemanden vertreiben.
                    known[key] = person.at_desk(None)
                # Sonst bleibt der Tisch, wie er war. Zu einer neuen Rolle gehört erst bei der
                # Rückkehr ein neuer.

    def _settle(
        self, office: str, crew: Crew, guests: Sequence[Guest], here: Sequence[Guest]
    ) -> SeatPlan | None:
        """`None`, solange das Büro seine Rollen nicht kennt. `here` sind die, die nicht schon
        gegangen sind: Nur für sie steht noch der Tisch einer ausgeblendeten Rolle."""
        roles = crew.seated({guest.role for guest in here if guest.role})
        if not roles:
            return None
        before = self._remembered_places().get(office, {})
        kept = carried(before, crew.names, self._places.get(office, {}))
        plan = self._plan(office, roles, kept, guests)
        self._remembered_places()[office] = plan.kept
        self._places = {**self._places, office: plan.here}
        return plan

    def _acquainted(self, office: str) -> list[Acquaintance]:
        return [person for person in self._remembered().values() if person.office == office]

    def _plan(
        self,
        office: str,
        roles: Iterable[str],
        kept: Mapping[str, Desk],
        guests: Sequence[Guest],
        *,
        held: bool = False,
    ) -> SeatPlan:
        """`guests` sind, wer heute hier ist oder war."""
        before = [person.guest for person in self._acquainted(office)]
        return arranged(
            roles, kept, (*guests, *before), {g.desk for g in guests if g.desk}, held=held
        )

    def _remembered_places(self) -> dict[str, Mapping[str, Desk]]:
        if self._kept is None:
            self._saved_places = self._place_memory.load()
            self._kept = dict(self._saved_places)
        return self._kept

    def _events(
        self,
        before: Mapping[str, Person],
        present: Sequence[Person],
        gone: set[str],
        offices: Offices,
        news: Iterable[News],
        now: datetime,
    ) -> tuple[Event, ...]:
        # In ein Büro, in das wir eben erst sehen, kommt niemand: Sie waren alle schon da.
        watched = self._watched & {office.id for office in offices}
        messages = (*_messages(self._people, news, now), *_delivered(before, present, now))
        events: list[Event] = []
        for person in present:
            was = before.get(person.id)
            there = was.office if was and was.condition is not Condition.AWAY else None
            if there and there != person.office and there in watched:
                events.append(Departure(there, now, person.id))
            if there != person.office and person.office in watched:
                # Wer schon etwas geschrieben hat, muss davor gekommen sein.
                first = (item.at for item in messages if person.id in (item.sender, item.recipient))
                events.append(Arrival(person.office, min([now, *first]), person.id))
        events += [Departure(before[key].office, now, key) for key in sorted(gone)]
        return (*events, *messages)

    def _forget(self, known: dict[str, Acquaintance], now: datetime) -> None:
        shown = {person.id for person in self._people}
        for key, person in tuple(known.items()):
            if key not in shown and now.date() - person.seen > REMEMBERED:
                del known[key]

    def _save(self, known: Mapping[str, Acquaintance]) -> Sentence | None:
        people = tuple(known.values())
        try:
            if people != self._saved:
                self._memory.save(people)
                self._saved = people
            self._save_places()
        except OSError as error:
            return sentence("source.roles_not_saved", error=type(error).__name__)
        return None

    def _save_places(self) -> None:
        places = self._remembered_places()
        if places != self._saved_places:
            self._place_memory.save(places)
            self._saved_places = dict(places)


def _calling(
    known: Mapping[str, Acquaintance],
    here: Mapping[str, Session],
    offices: Offices,
    terminals: Terminals,
) -> dict[str, Terminal]:
    """Zu jeder Person das Terminal, in das der Nutzer sehen soll."""
    open_ = {office.id for office in offices}
    owners = {session: person for person in known.values() for session in person.sessions}
    return {
        owner.id: terminal
        for session, terminal in terminals.calling.items()
        if (owner := owners.get(session)) and owner.id not in here and owner.office in open_
    }


def _caller(
    known: Acquaintance, terminal: Terminal, before: Person | None, now: datetime
) -> Person:
    """Sie sitzt schon da, denn der Nutzer hat sie gestartet, aber eine Sitzung ist sie nicht."""
    return Person(
        id=known.id,
        office=known.office,
        name=known.name or name_without(known.sessions[-1]),
        role=known.role,
        desk=known.desk,
        condition=Condition.WAITING_FOR_USER,
        activity=Activity.NOTHING,
        sentence=_CALLS[terminal.trouble or Trouble.SILENT],
        since=min(terminal.since, now).astimezone(now.tzinfo),
        title=before.title if before else "",
        sessions=known.sessions,
        folder=known.begins_in or (before.folder if before else ""),
        messages=before.messages if before else (),
        terminal=terminal,
    )


def _met(before: Iterable[Person], known: Mapping[str, Acquaintance]) -> list[Person]:
    """Ohne alle, die nie eine Sitzung waren: Wer nicht da war, kann auch nicht gehen."""
    return [
        person
        for person in before
        if not (person.terminal and person.terminal.trouble)
        or known[person.id].process != NO_PROCESS
    ]


def _shown(
    known: Acquaintance,
    session: Session,
    round_: Round,
    mailbox: Mailbox | None,
    before: Person | None,
    now: datetime,
) -> Person:
    work = round_.work.get(session.id, Work())
    does = doing(session, work, mailbox)
    lying = ()
    if mailbox and does.condition is Condition.FREE and does.pause is None:
        lying = untouched(mailbox, work.last_turn.at if work.last_turn else None)
    person = Person(
        id=known.id,
        office=known.office,
        name=known.name,
        role=known.role,
        desk=known.desk,
        condition=does.condition,
        activity=does.activity,
        sentence=does.sentence,
        since=now,
        title=work.title,
        compactions=work.compactions,
        context=_in_zone(work.context, now),
        model=_of_this_process(work.model, session),
        needs_approval=does.needs_approval,
        inquiry=_asked_here(does.inquiry, now),
        sessions=known.sessions,
        folder=session.folder,
        messages=before.messages if before else (),
        steerable=mailbox is not None,
        mailbox=mailbox.id if mailbox else None,
        pause=does.pause,
        letters=_letters(mailbox, now) if mailbox else (),
        untouched=tuple(letter.id for letter in lying),
        stuck=tuple(letter.id for letter in lying if lies_too_long(letter, now)),
        relief=known.relief,
        fresh=known.fresh,
        cleared=mailbox.cleared if mailbox else None,
        left=mailbox.left if mailbox else None,
        signals=signals(
            session, work, round_.heard.get(session.id, Heard(now, None)), mailbox, now
        ),
        answered=_answered(session, work, does.condition, before, now),
        tidied=work.tidied.astimezone(now.tzinfo) if work.tidied else None,
        # Mit ihrem Prozess enden auch seine Befehle. Fortgesetzt beginnt sie ohne sie.
        commands=tuple(
            each.what
            for each in work.commands
            if session.began is None or each.since >= session.began
        ),
    )
    told = min(does.since or now, now)
    if before is None:
        since = told
    elif _impression(before) == _impression(person):
        since = before.since
        if person.condition is Condition.FREE and work.last_turn:
            # Zwischen zwei Runden kann ein ganzer Zug liegen.
            since = max(since, min(work.last_turn.at, now))
    elif person.condition is Condition.FREE:
        # Das Zugende wäre zu früh: Ein Befehl im Hintergrund kann länger gelaufen sein. Danach
        # richtet sich die Ampel, darum lieber eine Runde zu spät.
        since = now
    else:
        since = max(told, before.since)
    return replace(person, since=since.astimezone(now.tzinfo))


def _answered(
    session: Session, work: Work, condition: Condition, before: Person | None, now: datetime
) -> datetime | None:
    """Erst wenn ihr Zug zu Ende ist: Vorher kommt vielleicht noch etwas. Ob danach ein Helfer oder
    ein Befehl im Hintergrund weiterläuft, ist egal."""
    # Nicht jedes Zugende steht im Protokoll. Fragt sie etwas, hinkt die Liste nur hinterher.
    idle = session.status is Status.IDLE and condition is not Condition.WAITING_FOR_USER
    if work.said and (idle or work.last_turn):
        answered = min(work.said.astimezone(now.tzinfo), now)
        # Kam seine Nachricht eben erst an, steht sie noch nicht im Protokoll.
        return unless_read(answered, before.messages if before else ())
    return before.answered if before else None


def _asked_here(inquiry: Inquiry | None, now: datetime) -> Inquiry | None:
    return inquiry and replace(inquiry, at=inquiry.at.astimezone(now.tzinfo))


def _in_zone(context: Context | None, now: datetime) -> Context | None:
    """Protokolle stehen in UTC, die Seite zeigt die Uhr des Nutzers."""
    if context is None or context.warm_until is None:
        return context
    return replace(context, warm_until=context.warm_until.astimezone(now.tzinfo))


def _of_this_process(model: UsedModel | None, session: Session) -> UsedModel | None:
    """Fortgesetzt läuft sie vielleicht mit einem anderen. Das zeigt erst ihre nächste Antwort."""
    return model if model and (session.began is None or model.at >= session.began) else None


def _absentee(person: Person, known: Acquaintance) -> Person:
    """Auch wer weg ist, kann eine andere Rolle bekommen oder den Tisch verlieren."""
    return replace(
        person,
        role=known.role,
        desk=known.desk,
        sessions=known.sessions,
        relief=known.relief,
        fresh=known.fresh,
    )


def _impression(person: Person) -> tuple[Condition, Activity, str | Sentence]:
    return person.condition, person.activity, person.sentence


def _away(
    before: Iterable[Person], here: Collection[str], offices: Offices, now: datetime
) -> list[Person]:
    """Wer heute hier war und gegangen ist. Morgen ist der Platz wieder leer."""
    open_ = {office.id for office in offices}
    left = [person for person in before if person.id not in here and person.office in open_]
    return [
        person
        if person.condition is Condition.AWAY
        else replace(
            person,
            condition=Condition.AWAY,
            activity=Activity.NOTHING,
            sentence="",
            since=now,
            needs_approval=False,
            inquiry=None,
            steerable=False,
            mailbox=None,
            terminal=None,
            pause=None,
            letters=(),
            untouched=(),
            stuck=(),
            signals=None,
        )
        for person in left
        if person.condition is not Condition.AWAY or person.since.date() == now.date()
    ]


def _messages(shown: People, news: Iterable[News], now: datetime) -> Iterable[Message]:
    people = {session: person for person in shown for session in person.sessions}
    for item in news:
        person, event = people[item.session], item.event
        at = min(event.at.astimezone(now.tzinfo), now)
        if isinstance(event, UserWrote):
            yield Message(person.office, at, USER, person.id, event.text)
        elif isinstance(event, MessageSent) and event.text:
            to = people.get(event.recipient or "") or _absent(event.to, shown, person)
            if to:
                yield Message(person.office, at, person.id, to.id, event.text)


def _letters(mailbox: Mailbox, now: datetime) -> tuple[Letter, ...]:
    """Der Briefkasten rechnet in UTC, die Seite zeigt die Zeit, wie sie hier steht."""
    zone = now.tzinfo
    return tuple(
        replace(
            letter,
            written=letter.written.astimezone(zone),
            delivered=letter.delivered and letter.delivered.astimezone(zone),
        )
        for letter in mailbox.letters
    )


def _delivered(
    before: Mapping[str, Person], present: Iterable[Person], now: datetime
) -> Iterable[Message]:
    """Was der Nutzer aus dem Büro schrieb, hört jemand erst, wenn es ankommt.

    Den Inhalt eines Briefkastens, den wir eben erst sehen, kennt sein Besitzer schon.
    """
    for person in present:
        was = before.get(person.id)
        if was is None or was.mailbox is None or was.mailbox != person.mailbox:
            continue
        old = {letter.id for letter in was.letters if letter.delivered}
        for letter in person.letters:
            # Ein Hinweis kommt nicht vom Nutzer.
            if letter.delivered and letter.id not in old and not letter.quiet:
                at, text = min(letter.delivered, now), letter.text
                yield Message(
                    person.office, at, USER, person.id, text, letter.enclosures, letter.id
                )


def _absent(name: str, shown: People, sender: Person) -> Person | None:
    """Wer weg ist, bekommt einen Zettel auf den Tisch, wenn nur eine Person so heißt."""
    wanted = name.strip().casefold()
    named = [each for each in shown if each != sender and each.name.strip().casefold() == wanted]
    return named[0] if len(named) == 1 and named[0].condition is Condition.AWAY else None
