"""Mit welchen Rollen ein Büro jemanden startet, und was sie machen (docs/spec.md, Abschnitt 8)."""

from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date

from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.readings import Office, Offices, Teams
from officorama.buero.domain.roles import KNOWN_ROLES, as_filed, built_in, guests_in
from officorama.shared.language import Language
from officorama.shared.roles import as_here
from officorama.team.domain.founding import MOST_ROLES, Kind, accepted, suggested
from officorama.team.domain.team import Job, Team


@dataclass(frozen=True, slots=True)
class Offer:
    role: str
    does: str = ""
    """Was sie macht, in einem Satz; leer, wenn es niemand gesagt hat."""
    hidden: bool = False
    held: date | None = None
    """Der letzte Tag, an dem sie jemand hatte; `None`, wenn das niemand mehr weiß."""


@dataclass(frozen=True, slots=True)
class Crew:
    """Alle Rollen eines Büros, wie sie jetzt gelten."""

    rows: tuple[Offer, ...]
    """Auch die ausgeblendeten. Nie leer."""
    roles: OfficeRoles
    known: bool
    """Ob das Projekt oder der Nutzer sie nennt. Sonst sind es nur die, die „Team einrichten“
    hier vorschlägt."""
    language: Language
    """In ihr schreibt das Büro jetzt; die vorgeschlagenen heißen wie beim Eröffnen."""

    def offers(self, taken: Collection[str] = ()) -> tuple[Offer, ...]:
        """Die zur Auswahl, nie leer. `taken`: Diese hat gerade jemand, sie bleiben sichtbar."""
        rows = self.including(taken).rows
        shown = [row for row in rows if not row.hidden or row.role in taken]
        return tuple(shown or rows)[:MOST_ROLES]

    def including(self, roles: Collection[str]) -> Crew:
        """Auch mit denen aus `roles`, die das Büro kennt und nur für dieses Projekt nicht
        vorschlägt. Wer schon so arbeitet, soll weitermachen können. Hat das Büro eigene Rollen,
        stehen sie fest, und keine kommt dazu."""
        rows = list(self.rows)
        for role in KNOWN_ROLES if roles and not self.known else ():
            if role in roles and as_here(role, [row.role for row in rows]) is None:
                rows.append(Offer(role, hidden=role in self.roles.hidden))
        return replace(self, rows=tuple(rows))

    def seated(self, taken: Collection[str] = ()) -> tuple[str, ...]:
        """Für diese Rollen stehen Tische. Leer, solange niemand weiß, welche es hier gibt."""
        return tuple(offer.role for offer in self.offers(taken)) if self.known else ()

    def called(self, name: str) -> str:
        """Wie eine Rolle heute heißt, auch wenn jemand sie noch unter einem alten Namen hat."""
        return _called(name, (row.role for row in self.rows), self.roles.changed)

    @property
    def names(self) -> Mapping[str, str]:
        """Alle Namen, an denen das Büro eine Rolle erkennt, und wie sie heute heißt."""
        now = [row.role for row in self.rows]
        known = (*now, *(change.role for change in self.roles.changed))
        here = {name: role for name in known if (role := self.called(name)) in now}
        # Hat das Team schon eine mit dieser Aufgabe, gilt deren Name.
        return here | {name: name for name in self._everywhere() if as_here(name, here) is None}

    def _everywhere(self) -> tuple[str, ...]:
        """Diese kennt das Büro, auch wenn sein Team sie nicht nennt. Die deutschen erkennt jedes
        ohnehin (`roles.py`), und in einem deutschen wäre „Review“ nur ein Name."""
        if self.language is self.roles.language is Language.GERMAN:
            return ()
        # Die Vorlagen starten sie in der Sprache von heute, und wer schon da ist, heißt wie bisher.
        spoken = dict.fromkeys((self.language, self.roles.language))
        guests = (guest for language in spoken for guest in guests_in(language))
        return (*built_in(self.roles.language), *guests)

    def names_for(self, role: str | None) -> Mapping[str, str]:
        """`names` für jemanden, der bisher diese Rolle hat.

        Nennt das Team sie gerade nicht, etwa weil sein Ordner fehlt, heißt sie für ihn weiter so.
        Sonst machte eine Sitzung, die noch „Spiel“ heißt, aus „Bau“ wieder die eingebaute Rolle.
        """
        if role is None:
            return self.names
        here = {row.role for row in self.rows} if self.known else set[str]()
        changes = self.roles.changed
        earlier = (each.role for each in changes if each.role not in here)
        return {
            **self.names,
            **{name: role for name in earlier if _called(name, [role], changes) == role},
        }


def crew_of(office: Office, team: Team | None) -> Crew:
    """Die Rollen, die das Büro übernommen hat. Sonst die, die es jetzt übernehmen würde, und gibt
    es auch die nicht, die, die „Team einrichten“ vorschlägt."""
    usual = _proposed(office)
    roles = with_table(office.roles, team)
    known = bool(roles.own)
    rows = [Offer(job.role, job.does) for job in roles.own or usual]
    names = [row.role for row in rows]
    hidden = {_called(name, names, roles.changed) for name in roles.hidden}
    everyone = tuple(replace(row, hidden=row.role in hidden) for row in rows)
    return Crew(everyone, roles, known, office.language)


def with_table(roles: OfficeRoles, team: Team | None) -> OfficeRoles:
    """Mit der Tabelle aus `ABLAUF.md` und allem, was der Nutzer daran schon ändern wollte, solange
    das Büro sie noch nicht übernommen hat. Steht nichts Brauchbares darin, zählt sie nicht.

    Der Name einer Rolle steht im Befehl, der die Sitzung startet, und die Datei schreiben auch
    Sitzungen (ADR 0021). Darum zählt nur, was es auch bei „Team einrichten“ geben dürfte.
    """
    table = () if roles.adopted else table_of(team)
    if not table:
        return replace(roles, own=_unique(roles.own))
    rows = {job.role.casefold(): job for job in table}
    names = {job.role for job in rows.values()}
    for change in roles.changed:
        job = rows.get(change.role.casefold())
        if job and job.role == change.role and _is_open(change, job, names):
            rows = _renamed(rows, job, Job(change.name, change.does))
    for added in roles.added:
        rows.setdefault(added.role.casefold(), Job(added.role, added.does))
    return replace(roles, own=tuple(rows.values()), added=())


def table_of(team: Team | None) -> tuple[Job, ...]:
    """Aus der Tabelle in `ABLAUF.md`, was hier gelten kann, jede Rolle einmal."""
    return _unique(team.jobs) if team else ()


def is_read(office: Office, team: Team | None) -> bool:
    """Ob das Büro schon weiß, was in den Dateien von früher steht. Kurz nach dem Eröffnen noch
    nicht: Dann ginge die Tabelle der Rollen verloren."""
    return office.roles.adopted or (team is not None and not team.unclear)


def _proposed(office: Office) -> tuple[Job, ...]:
    """Was sie machen, sagt die Seite: Sie hat die Sätze in beiden Sprachen."""
    unclear = suggested(office.roles.language)[Kind.UNCLEAR]
    return tuple(Job(role, "") for role in office.proposed or unclear)


def _unique(jobs: Iterable[Job]) -> tuple[Job, ...]:
    rows: dict[str, Job] = {}
    for job in jobs:
        if role := own_name(job.role):
            rows.setdefault(role.casefold(), Job(role, job.does))
    return tuple(rows.values())


def _renamed(rows: Mapping[str, Job], job: Job, new: Job) -> dict[str, Job]:
    """An derselben Stelle. Heißt schon eine andere so, bleibt alles, wie es ist."""
    key, wanted = job.role.casefold(), new.role.casefold()
    if wanted != key and wanted in rows:
        return dict(rows)
    return {(wanted if at == key else at): new if at == key else row for at, row in rows.items()}


def own_name(role: str) -> str | None:
    """So heißt eine Rolle aus einer Tabelle im Büro; `None`, wenn sie nicht gilt."""
    return as_filed(role) or accepted(role)


def _is_open(change: Change, row: Job, names: Collection[str]) -> bool:
    if change.name == change.role:
        return row.does == change.before
    return change.name not in names


def _called(name: str, current: Iterable[str], changes: Iterable[Change]) -> str:
    now = {role.casefold(): role for role in current}
    later = {change.role.casefold(): change.name.casefold() for change in changes}
    key = name.casefold()
    while key not in now and key in later:
        key = later.pop(key)  # Jede nur einmal: Von Hand geschrieben kann es im Kreis gehen.
    return now.get(key, name)


def crews_of(offices: Offices, teams: Teams) -> Mapping[str, Crew]:
    return {office.id: crew_of(office, teams.get(office.id)) for office in offices}


def duty(offices: Offices, teams: Teams, office: str, role: str) -> str:
    """Was diese Rolle in diesem Büro macht; leer, wenn es nirgends steht."""
    rows = (
        row
        for each in offices
        if each.id == office
        for row in crew_of(each, teams.get(office)).rows
    )
    return next((row.does for row in rows if row.role == role), "")
