"""Wen das Büro kennt. Eine Person ist mehr als eine Sitzung: Nach `/clear` bleibt sie dieselbe."""

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime

from officorama.buero.domain.places import Guest
from officorama.buero.domain.readings import Desk, Fresh, Relief
from officorama.buero.domain.roles import role_by_name, role_by_words
from officorama.shared.roles import is_lead
from officorama.sitzungen.domain.session import Session, name_without

type Process = tuple[int, int]
"""Nummer und Startzeit: Erst beide zusammen meinen immer denselben Prozess."""
NO_PROCESS = (0, 0)


@dataclass(frozen=True, slots=True)
class Acquaintance:
    """Was über einen Neustart hinweg gemerkt wird."""

    id: str
    sessions: tuple[str, ...]
    """Kennungen aller ihrer Protokolle, die jetzige zuletzt. Jede gehört genau einer Person."""
    process: Process
    name: str
    office: str
    seen: date
    chosen_role: str | None = None
    """Vom Nutzer gesetzt, geht allem anderen vor."""
    found_role: str | None = None
    """Aus dem Namen oder den ersten Sätzen."""
    desk: Desk | None = None
    seated_as: str | None = None
    relief: Relief | None = None
    fresh: Fresh | None = None
    expected: datetime | None = None
    """Wann das Büro sie zuletzt gestartet hat."""
    begins_in: str = ""
    """In welchem Ordner. Solange sie sich nicht meldet, weiß es sonst niemand."""

    @property
    def role(self) -> str | None:
        if self._is_relieved:
            return None  # Ihr Name nennt sie noch, aber die Rolle hat jetzt jemand anderes.
        return self.chosen_role or self.found_role

    @property
    def own_role(self) -> str | None:
        """Auch eine abgegebene: Ihr Platz wartet auf die frische Sitzung."""
        return self.role or (self.relief.role if self.relief else None)

    @property
    def _is_relieved(self) -> bool:
        return self.relief is not None and self.relief.relieved is not None

    @property
    def guest(self) -> Guest:
        return Guest(self.id, self.role, self.desk, self.seated_as)

    def at_desk(self, desk: Desk | None) -> Acquaintance:
        return replace(self, desk=desk, seated_as=self.role if desk else None)

    def met(
        self,
        session: Session,
        office: str,
        words: Iterable[str],
        today: date,
        names: Mapping[str, str],
    ) -> Acquaintance:
        """Trägt ein, was ihre Sitzung jetzt über sie sagt. `names`: die Rollen dieses Büros, auch
        unter früheren Namen, und wie sie heute heißen."""
        same_talk = self.sessions[-1:] == (session.id,)
        had_name = self.name != name_without(session.id)
        renamed = same_talk and had_name and session.name != self.name and not session.unnamed
        role = role_by_name(session.name, names) or role_by_words(words, names)
        moved = office != self.office
        # Nach `/clear` läuft derselbe Prozess weiter. Ein neuer heißt: Jemand setzte sie fort.
        resumed = process_of(session) != self.process
        # Das Büro hat eben ihren Kontext geleert. Bat der Nutzer um die Übergabe an eine andere
        # Sitzung, ist das damit erledigt: Frisch ist sie jetzt selbst.
        last = self.sessions[-1:] == (self.fresh.session,) if self.fresh else False
        emptied = last and not same_talk and not resumed and not self._is_relieved
        # Der Nutzer holte das alte Gespräch zurück. Dann war es doch nicht zu Ende.
        back = resumed and self.fresh is not None and session.id == self.fresh.session
        return replace(
            self,
            sessions=(*(known for known in self.sessions if known != session.id), session.id),
            process=process_of(session),
            name=session.name,
            office=office,
            seen=today,
            # Nach `/clear` steht nirgends mehr, wer sie ist: Dann gilt, was wir wissen.
            found_role=names.get(role, role) if role else None if renamed else self.found_role,
            desk=None if moved else self.desk,
            seated_as=None if moved else self.seated_as,
            relief=None if resumed or moved or emptied else self.relief,
            fresh=None if moved or back else self.fresh,
        )


def held(known: Iterable[Acquaintance]) -> Mapping[str, Mapping[str, date]]:
    """Je Büro und Rolle der letzte Tag, an dem sie jemand hatte."""
    days: dict[str, dict[str, date]] = {}
    for person in known:
        if person.role:
            roles = days.setdefault(person.office, {})
            roles[person.role] = max(roles.get(person.role, person.seen), person.seen)
    return days


def renamed(person: Acquaintance, names: Mapping[str, str]) -> Acquaintance:
    """Ihre Rolle heißt im Büro jetzt vielleicht anders als in ihrer Sitzung."""

    def now(role: str | None) -> str | None:
        return role and names.get(role, role)

    seated_as = now(person.seated_as)
    return replace(
        person,
        # Den Tisch behält sie. Nur wer jetzt die Leitung ist, setzt sich an deren Platz.
        seated_as=person.seated_as if is_lead(seated_as) else seated_as,
        chosen_role=now(person.chosen_role),
        found_role=now(person.found_role),
        relief=person.relief and person.relief.called(names),
    )


def process_of(session: Session) -> Process:
    return session.pid, session.started or 0


def recognise(
    running: Iterable[Session],
    known: Sequence[Acquaintance],
    stranger: Callable[[Session], Acquaintance],
) -> list[tuple[Acquaintance, Session]]:
    """Zu jeder Sitzung ihre Person, jede Person höchstens einmal.

    Zuerst zählt der Prozess: Wechselt darin die Kennung zu einer, die niemand kennt, war es
    `/clear`. Danach zählt die Kennung: So kommt jemand in einem neuen Prozess zurück.
    """
    sessions = _one_each(running)
    owners = {identifier: person for person in known for identifier in person.sessions}
    processes = {person.process: person for person in known}
    met: dict[str, tuple[Acquaintance, Session]] = {}
    left: list[Session] = []

    def meet(session: Session, person: Acquaintance | None) -> bool:
        if person is None or person.id in met:
            return False
        met[person.id] = (person, session)
        return True

    for session in sessions:
        owner = owners.get(session.id)
        same_process = processes.get(process_of(session))
        if not (owner in (None, same_process) and meet(session, same_process)):
            left.append(session)
    for session in left:
        if not meet(session, owners.get(session.id)):
            meet(session, stranger(session))
    return list(met.values())


def _one_each(running: Iterable[Session]) -> list[Session]:
    """Dieselbe Sitzung kann in zwei Terminals offen sein. Es zählt, wo zuletzt etwas geschah."""
    sessions: dict[str, Session] = {}
    for session in running:
        other = sessions.get(session.id)
        if other is None or session.updated_ms > other.updated_ms:
            sessions[session.id] = session
    return list(sessions.values())


def let_go(person: Acquaintance, sessions: Sequence[Session]) -> Acquaintance:
    """Ein Gespräch oder ein Prozess, mit dem jetzt jemand anderes arbeitet, gehört ihr nicht."""
    taken = {session.id for session in sessions}
    processes = {process_of(session) for session in sessions}
    return replace(
        person,
        sessions=tuple(each for each in person.sessions if each not in taken),
        process=NO_PROCESS if person.process in processes else person.process,
    )
