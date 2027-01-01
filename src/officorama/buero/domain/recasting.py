"""Rollen dazunehmen, ändern, ausblenden und zurückholen (docs/spec.md, Abschnitt 10).

Alles hier liefert ein geändertes Büro oder sagt mit `CrewRefusedError`, warum es nicht geht.
"""

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import replace

from officorama.board.domain.roster import BoardRole, Roster, called, renames
from officorama.buero.domain.crew import Change, OfficeRoles
from officorama.buero.domain.offers import Crew, Offer, crew_of, own_name
from officorama.buero.domain.outfits import USUAL, Outfit, copied, without
from officorama.buero.domain.readings import Office, Offices
from officorama.buero.domain.squads import with_names
from officorama.buero.domain.templates import with_role_names
from officorama.shared.language import Sentence, sentence
from officorama.shared.roles import is_examiner, is_lead
from officorama.steuerung.domain.models import ModelChoice
from officorama.team.domain.founding import MOST_ROLES, crew_from, roles_from, task_from
from officorama.team.domain.team import Job, Team


class CrewRefusedError(Exception):
    """Damit geht es nicht. `why` steht so in der Oberfläche."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


def as_roster(roles: OfficeRoles) -> Roster:
    """So steht es in der Datenbank: je Rolle auch, wie sie früher hieß."""
    crew = [Offer(job.role, job.does) for job in roles.own]
    now = {row.role.casefold() for row in crew}
    earlier: dict[str, list[str]] = {row.role: [] for row in crew}
    called = Crew(tuple(crew), roles, True, roles.language).called
    for name in dict.fromkeys(change.role for change in roles.changed):
        if name.casefold() not in now and (role := called(name)) in earlier:
            earlier[role].append(name)
    return tuple(BoardRole(row.role, row.does, tuple(earlier[row.role])) for row in crew)


def rosters_of(offices: Offices) -> Mapping[str, Roster]:
    """Je Büro die Kopie seiner Rollen in den Einstellungen, sobald es welche übernommen hat."""
    return {each.id: as_roster(each.roles) for each in offices if each.roles.adopted}


def names_in(offices: Offices, office: str) -> Mapping[str, Sequence[str]]:
    """Je Rolle aus der Datenbank, wie sie früher hieß; leer, solange das Büro keine übernommen
    hat."""
    return {each.name: each.earlier for each in rosters_of(offices).get(office, ())}


def with_roster(office: Office, roster: Roster) -> Office:
    """Das Büro mit den Rollen aus der Datenbank. Was der Nutzer auf diesem PC für eine gewählt hat,
    gilt weiter, auch wenn sie inzwischen anders heißt."""

    def now(name: str) -> str:
        return called(roster, name)

    names, does = {each.name for each in roster}, {each.name: each.does for each in roster}
    earlier = renames(roster)
    for old, name in earlier.items():
        office = _moved(office, old, name)
    hidden = dict.fromkeys(name for name in map(now, office.roles.hidden) if name in names)
    return replace(
        office,
        squads=with_names(office.squads, now),
        templates=with_role_names(office.templates, now),
        roles=OfficeRoles(
            own=tuple(Job(each.name, each.does) for each in roster),
            changed=tuple(Change(old, name, does[name]) for old, name in earlier.items()),
            hidden=tuple(hidden),
            adopted=True,
            language=office.roles.language,
        ),
    )


def taken_over(office: Office, team: Team | None, taken: Collection[str] = ()) -> Office:
    """Mit der Liste, die es bisher zeigt, als seiner eigenen. `taken`: Diese hat gerade jemand."""
    if office.roles.adopted:
        return office
    crew = crew_of(office, team).including(taken)
    return with_roster(office, as_roster(replace(crew.roles, own=_jobs(crew))))


def with_role(office: Office, wanted: Job) -> Office:
    """Für ein Büro nach `taken_over`. Wirft auch `RolesRefusedError`, wenn eine Rolle so nicht
    heißen kann."""
    job, crew = _checked(wanted), crew_of(office, None)
    _refuse_double(crew, job.role)
    _refuse_too_many(crew)
    office = _forgotten(office, job.role)  # Vielleicht hieß früher eine andere so.
    roles = _without_name(office.roles, job.role)
    return replace(office, roles=replace(roles, own=(*roles.own, job)))


def with_equipment(
    office: Office, role: str, model: ModelChoice | None, outfit: Outfit | None
) -> Office:
    """Was eine eben dazugenommene Rolle gleich mitbekommt. Ohne Modell gilt die Wahl für alle; auf
    dem Tisch einer Rolle, die das Büro kennt, steht, was sie selbst mitbringt."""
    models = office.models.chosen(role, model) if model else office.models
    own = {role: outfit} if outfit and role not in USUAL else {}
    return replace(office, models=models, outfits={**office.outfits, **own})


def with_change(office: Office, role: str, wanted: Job) -> Office:
    """Für ein Büro nach `taken_over`. Wirft auch `RolesRefusedError`."""
    crew = crew_of(office, None)
    row = _row(crew, role)
    job = _rewritten(row, wanted)
    if is_lead(row.role) and job.role != row.role:
        raise CrewRefusedError(sentence("crew.lead_keeps_name", role=row.role))
    _refuse_double(crew, job.role, but=row)
    own = tuple(job if each.role == row.role else each for each in office.roles.own)
    if job.role == row.role:
        return replace(office, roles=replace(office.roles, own=own))
    roles = _without_name(office.roles, job.role)
    changed = (*roles.changed, Change(row.role, job.role, job.does))
    new = as_roster(replace(roles, own=own, changed=changed))
    office = _passed_on(office, row.role, job.role)
    return with_roster(replace(office, roles=roles), new)


def with_rows(office: Office, rows: Iterable[Job]) -> Office:
    """Mit dem, was eine andere Tabelle in `ABLAUF.md` Neues sagt: Rollen kommen dazu und Aufgaben
    ändern sich, weg fällt keine."""
    own = {each.role.casefold(): each for each in office.roles.own}
    own |= {each.role.casefold(): each for each in rows}
    office = replace(office, roles=replace(office.roles, own=tuple(own.values())))
    if sum(not row.hidden for row in crew_of(office, None).rows) > MOST_ROLES:
        raise CrewRefusedError(sentence("crew.too_many", most=MOST_ROLES))
    return office


def without_role(office: Office, team: Team | None, role: str, *, taken: bool) -> Office:
    """`taken`: Jemand hat sie gerade oder startet eben mit ihr."""
    crew = crew_of(office, team).including([role] if taken else ())
    row = _row(crew, role)
    if row.hidden:
        return office
    if taken:
        raise CrewRefusedError(sentence("crew.taken", role=row.role))
    if all(each.hidden for each in crew.rows if each != row):
        raise CrewRefusedError(sentence("crew.last"))
    hidden = tuple(each.role for each in crew.rows if each.hidden or each == row)
    return replace(office, roles=replace(office.roles, hidden=hidden))


def with_role_back(office: Office, team: Team | None, role: str) -> Office:
    crew = crew_of(office, team)
    row = _row(crew, role)
    if not row.hidden:
        return office
    _refuse_too_many(crew)
    hidden = tuple(each.role for each in crew.rows if each.hidden and each != row)
    return replace(office, roles=replace(office.roles, hidden=hidden))


def with_founded(office: Office, chosen: Iterable[Job]) -> Office:
    """„Team einrichten“: Ab jetzt hat das Büro genau diese Rollen. Hieß eine früher anders, hat sie
    weiter, wer noch so heißt."""
    own = tuple(Job(own_name(job.role) or job.role, job.does) for job in crew_from(chosen))
    roles = replace(office.roles, own=own, added=(), hidden=())
    return with_roster(replace(office, roles=roles), as_roster(roles))


def with_checking(office: Office, role: str, *, on: bool) -> Office:
    """Ob diese Rolle mitprüft, wenn der Tester nicht kann."""
    if is_examiner(role):
        raise CrewRefusedError(sentence("crew.examiner_never"))
    return replace(office, dispatch=office.dispatch.sparing(role, spared=not on))


def _moved(office: Office, old: str, name: str) -> Office:
    """Was für `old` gewählt war, gilt für `name`, wenn dafür noch nichts gewählt ist."""
    if _has_choice(office, old) and not _has_choice(office, name):
        office = _passed_on(office, old, name)
    return _forgotten(office, old)


def _has_choice(office: Office, role: str) -> bool:
    chosen = (office.models.roles, office.slim.roles, office.outfits)
    return any(role in each for each in chosen) or office.dispatch.spares(role)


def _forgotten(office: Office, role: str) -> Office:
    """Was der Nutzer für diese Rolle gewählt hat, gilt nicht mehr."""
    models, slim = office.models.without(role), office.slim.without(role)
    dispatch = office.dispatch.sparing(role, spared=False)
    outfits = without(office.outfits, role)
    return replace(office, models=models, slim=slim, dispatch=dispatch, outfits=outfits)


def _passed_on(office: Office, role: str, name: str) -> Office:
    """`name` bekommt, was der Nutzer für `role` gewählt hat."""
    models, slim = office.models.copied(role, name), office.slim.copied(role, name)
    dispatch = office.dispatch.sparing(name, spared=office.dispatch.spares(role))
    outfits = copied(office.outfits, role, name)
    return replace(office, models=models, slim=slim, dispatch=dispatch, outfits=outfits)


def _checked(wanted: Job) -> Job:
    role = proper_name(wanted.role)
    return Job(role, task_from(role, wanted.does))


def _rewritten(row: Offer, wanted: Job) -> Job:
    """Ein Satz, der schon so dasteht, darf auch fehlen oder zu lang sein."""
    if wanted.does.strip() == row.does:
        return Job(proper_name(wanted.role), row.does)
    return _checked(wanted)


def proper_name(wanted: str) -> str:
    """So heißt eine Rolle, die der Nutzer so nennt. Wirft `RolesRefusedError`."""
    [role] = roles_from([wanted])
    return own_name(role) or role  # „die Leitung“ ist die Leitung.


def _row(crew: Crew, role: str) -> Offer:
    found = next((row for row in crew.rows if row.role == role), None)
    if found is None:
        raise CrewRefusedError(sentence("crew.unknown", role=role))
    return found


def _refuse_double(crew: Crew, name: str, but: Offer | None = None) -> None:
    for row in crew.rows:
        if row == but:
            continue
        if _same(row.role, name):
            raise CrewRefusedError(
                sentence("crew.hidden", role=row.role)
                if row.hidden
                else sentence("crew.exists", role=row.role)
            )


def _refuse_too_many(crew: Crew) -> None:
    if sum(not row.hidden for row in crew.rows) >= MOST_ROLES:
        raise CrewRefusedError(sentence("crew.too_many", most=MOST_ROLES))


def _without_name(roles: OfficeRoles, name: str) -> OfficeRoles:
    """Was früher einmal so hieß, zählt nicht mehr: Ab jetzt ist damit eine andere Rolle gemeint."""
    hidden = tuple(each for each in roles.hidden if not _same(each, name))
    changed = tuple(each for each in roles.changed if not _same(each.role, name))
    return replace(roles, hidden=hidden, changed=changed)


def _jobs(crew: Crew) -> tuple[Job, ...]:
    return tuple(Job(row.role, row.does) for row in crew.rows)


def _same(one: str, other: str) -> bool:
    return one.casefold() == other.casefold()
