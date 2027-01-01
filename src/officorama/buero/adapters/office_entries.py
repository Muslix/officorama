"""Die Büros in `einstellungen.json` und in der Datei zum Mitnehmen.

Der Nutzer darf sie von Hand schreiben, und ein neueres Officorama darf mehr hineinschreiben, als
dieses kennt: Was hier niemand versteht, bleibt beim Speichern stehen (`kept_json.py`).
"""

import contextlib
from collections.abc import Callable, Iterable, Mapping
from dataclasses import replace
from typing import Annotated, cast

from pydantic import AwareDatetime, BaseModel, Field, TypeAdapter, ValidationError

from officorama.board.domain.named_files import SHARED_FILES
from officorama.buero.adapters.evening_json import evening_as_json, evening_from
from officorama.buero.adapters.extras_json import EXTRAS, extras_as_json, extras_from
from officorama.buero.adapters.kept_json import (
    Leaf,
    Map,
    Names,
    Record,
    Rows,
    Shape,
    merged,
    renewed,
)
from officorama.buero.adapters.media_json import MEDIA, media_as_json, media_from
from officorama.buero.domain.catching import AFTER, MOST_AFTER, OfficeCatching
from officorama.buero.domain.connection import OfficeConnection
from officorama.buero.domain.crew import Added, Change, OfficeRoles
from officorama.buero.domain.dispatch import AT_ONCE, MOST_AT_ONCE, WEEK, OfficeDispatch
from officorama.buero.domain.freshness import LEAST, MOST, SMALL, Mode, OfficeFreshness
from officorama.buero.domain.known_settings import BY_LEAD, BY_USER
from officorama.buero.domain.merging import (
    LASTING,
    LONGEST_CHECK,
    MINUTES,
    MOST_MINUTES,
    OfficeMerging,
)
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offices import free_wall, name_of
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Office, Offices, WallColour
from officorama.buero.domain.rhythm import MEETING_AFTER, MOST_BETWEEN, Rhythm
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.domain.squads import Squad, SquadMember, Squads, readable
from officorama.buero.domain.templates import Template, Templates, legible
from officorama.shared.language import Language
from officorama.shared.office import office_id
from officorama.steuerung.domain.models import (
    PRESET,
    ModelChoice,
    UnknownEffortError,
    UnknownModelError,
)
from officorama.team.domain.founding import accepted
from officorama.team.domain.team import Job


class UnclearOfficesError(Exception):
    """Diese Liste ist nicht zu verstehen."""


class _Entry(BaseModel):
    folder: str = Field(alias="ordner", min_length=1)
    name: str = ""
    wall: str = Field(alias="wandfarbe", default="")
    shared: object = Field(alias="gemeinsame_dateien", default=None)
    models: object = Field(alias="modelle", default=None)
    outfits: object = Field(alias="ausstattung", default=None)
    roles: object = Field(alias="rollen", default=None)
    squads: object = Field(alias="teams", default=None)
    templates: object = Field(alias="vorlagen", default=None)
    slim: object = Field(alias="schlank", default=None)
    freshness: object = Field(alias="nach_der_karte", default=None)
    media: object = Field(alias="mediathek", default=None)
    dispatch: object = Field(alias="zustellen", default=None)
    evening: object = Field(alias="feierabend", default=None)
    copy_wanted: object = Field(alias="kopie_ins_projekt", default=None)
    connection: object = Field(alias="verbindung", default=None)
    media_news: object = Field(alias="neue_medien", default=None)
    carries_on: object = Field(alias="macht_weiter", default=None)
    nudges: object = Field(alias="stupst_an", default=None)
    meetings: object = Field(alias="meeting", default=None)
    meeting_after: object = Field(alias="meeting_ab", default=None)
    decides: object = Field(alias="meeting_entscheidet", default=None)
    merging: object = Field(alias="zusammenfuehren", default=None)
    catching: object = Field(alias="hauptbranch", default=None)
    language: object = Field(alias="sprache", default=None)


class _Choice(BaseModel):
    model: str = Field(alias="modell")
    effort: str = Field(alias="aufwand")


class _Dispatch(BaseModel):
    on: object = Field(alias="an", default=False)
    at_once: int = Field(alias="zugleich", default=AT_ONCE, ge=1, le=MOST_AT_ONCE)
    week: int = Field(alias="woche", default=WEEK, ge=1, le=100)
    spared: object = Field(alias="prueft_nicht", default=None)
    resting: AwareDatetime | None = Field(alias="ruht_seit", default=None)


class _Merging(BaseModel):
    check: str = Field(alias="pruefbefehl", default="", max_length=LONGEST_CHECK)
    minutes: int = Field(alias="minuten", default=MINUTES, ge=1, le=MOST_MINUTES)
    alone: object = Field(alias="von_selbst", default=False)
    stop: object = Field(alias="haelt", default=None)
    stopped_at: object = Field(alias="haelt_bei", default=None)


class _Catching(BaseModel):
    hints: object = Field(alias="hinweise", default=True)
    after: int = Field(alias="aufholen_ab", default=AFTER, ge=1, le=MOST_AFTER)


class _Role(BaseModel):
    role: str = Field(alias="rolle")
    does: str = Field(alias="aufgabe", default="")


class _Change(_Role):
    name: str = Field(alias="neu")
    before: str = Field(alias="bisher", default="")


class _Member(BaseModel):
    role: str = Field(alias="rolle")
    model: object = Field(alias="mit", default=None)
    resume: object = Field(alias="fortsetzen", default=False)
    task: str = Field(alias="auftrag", default="")


class _Squad(BaseModel):
    name: str
    members: list[_Member] = Field(alias="mitglieder")


class _Template(BaseModel):
    name: str
    role: str = Field(alias="rolle")
    model: object = Field(alias="mit")
    task: str = Field(alias="auftrag")


_ENTRIES = TypeAdapter(list[_Entry])
_SHARED = TypeAdapter(tuple[str, ...])
_TASKS = TypeAdapter(Annotated[int, Field(ge=1, le=MOST_BETWEEN)])
_SMALL = TypeAdapter(Annotated[int, Field(ge=LEAST, le=MOST)])


type Row = dict[str, object]
"""Ein Büro, wie es in der Datei steht."""


def offices_from(raw: object) -> Offices:
    """Jeder Ordner einmal. Wirft `UnclearOfficesError`."""
    try:
        entries = _ENTRIES.validate_python(raw)
    except ValidationError:
        raise UnclearOfficesError from None
    unique: dict[str, _Entry] = {}
    for entry in entries:
        unique.setdefault(office_id(entry.folder), entry)
    known = {wall.value: wall for wall in WallColour}
    walls = [known[entry.wall] for entry in unique.values() if entry.wall in known]
    offices: list[Office] = []
    for identifier, entry in unique.items():
        # Wer die Liste von Hand schreibt, muss keine Farbe nennen und darf sich vertippen.
        wall = known.get(entry.wall) or free_wall(walls)
        walls.append(wall)
        name = entry.name or name_of(entry.folder)
        offices.append(
            Office(
                identifier,
                name,
                entry.folder,
                wall=wall,
                shared_files=_shared_files(entry.shared),
                models=_models(entry.models),
                outfits=outfits_from(entry.outfits),
                roles=roles_from(entry.roles),
                squads=_squads(entry.squads),
                templates=_templates(entry.templates),
                slim=_slim(entry.slim),
                freshness=_freshness(entry.freshness),
                copy=entry.copy_wanted is True,
                media=media_from(entry.media),
                media_news=entry.media_news is not False,
                carries_on=entry.carries_on is not False,
                nudges=entry.nudges is True,
                merging=_merging(entry.merging),
                catching=_catching(entry.catching),
                dispatch=_dispatch(entry.dispatch),
                evening=evening_from(entry.evening),
                connection=_connection(entry.connection),
                meetings=_rhythm(entry.meetings),
                meeting_after=_tasks(entry.meeting_after),
                lead_decides=entry.decides == BY_LEAD,
                language=_language(entry.language),
            )
        )
    return tuple(offices)


def offices_as_json(offices: Iterable[Office]) -> list[Row]:
    """Zum Mitnehmen, darum auch, wo die Voreinstellung gilt: Fehlte das, gälte woanders weiter, was
    dort gewählt ist."""
    return [
        _base(office)
        | _preset()
        | _chosen(office)
        | {"modelle": _models_as_json(office.models, everyone=True)}
        # Mit welchem Server ein Büro spricht, bestätigt der Nutzer auf jedem PC selbst.
        | {"verbindung": {"melden": office.connection.tells}}
        for office in map(_at_work, offices)
    ]


def _at_work(office: Office) -> Office:
    """Ob gerade Feierabend ist oder das Zusammenführen anhält, gilt nur auf diesem PC."""
    return replace(
        office,
        evening=None,
        dispatch=replace(office.dispatch, resting=None),
        merging=office.merging.going_on(),
    )


def _preset() -> Row:
    return {
        "gemeinsame_dateien": list(SHARED_FILES),
        "schlank": {"an": False},
        "nach_der_karte": {"art": Mode.ASK.value, "unter": SMALL},
        "zustellen": _delivery(OfficeDispatch()),
        "neue_medien": True,
        "macht_weiter": True,
        "stupst_an": False,
        "meeting": Rhythm.EVENING.value,
        "meeting_ab": MEETING_AFTER,
        "meeting_entscheidet": BY_USER,
        "zusammenfuehren": _merging_row(OfficeMerging()),
        "hauptbranch": _catching_row(OfficeCatching()),
        "sprache": Language.GERMAN.value,
    }


def rewritten(raw: object, offices: Offices) -> list[Row]:
    """`offices` als Liste für die Datei, in der bisher `raw` stand. Umgeschrieben wird je Büro nur,
    was sich geändert hat. Wirft `UnclearOfficesError`."""
    before = {office.id: office for office in offices_from(raw)}
    rows: dict[str, Row] = {}
    for row in cast("list[Row]", raw):
        rows.setdefault(office_id(str(row["ordner"])), row)
    return [
        _changed(rows[office.id], before[office.id], office)
        if office.id in before
        else _base(office) | _chosen(office)
        for office in offices
    ]


def _changed(row: Row, before: Office, office: Office) -> Row:
    old, wanted = _chosen(before), _chosen(office)
    kept = cast("Row", merged(OFFICE_SHAPE, row, old, wanted))
    base = _base(office)
    # Ein alter Wert, der bisher nicht galt, weil daneben etwas Unverständliches stand oder es zu
    # viele waren, kann jetzt gelten. Gespeichert ist erst, was das Büro genauso wieder liest.
    [again] = map(_chosen, offices_from([kept | base]))
    for key, shape in OFFICE_SHAPE.fields.items():
        if again.get(key) != wanted.get(key):
            kept[key] = renewed(shape, row.get(key), old.get(key), wanted.get(key))
    if row.get("wandfarbe") and office.wall is before.wall:
        del base["wandfarbe"]  # Vielleicht eine Farbe, die erst ein neueres Officorama kennt.
    return kept | base


def _base(office: Office) -> Row:
    return {"ordner": office.folder, "name": office.name, "wandfarbe": office.wall.value}


def _chosen(office: Office) -> Row:
    """Nur was der Nutzer gewählt hat."""
    shared = office.shared_files
    return (
        ({} if shared is None else {"gemeinsame_dateien": list(shared)})
        | ({"kopie_ins_projekt": True} if office.copy else {})
        | _under(
            "modelle", _models_as_json(office.models, everyone=office.models.everyone != PRESET)
        )
        | _outfits_as_json(office.outfits)
        | _roles_as_json(office.roles)
        | _under("teams", _squads_as_json(office.squads))
        | _under("vorlagen", _templates_as_json(office.templates))
        | _slim_as_json(office.slim)
        | _freshness_as_json(office.freshness)
        | media_as_json(office.media)
        | ({} if office.media_news else {"neue_medien": False})
        | ({} if office.carries_on else {"macht_weiter": False})
        | ({"stupst_an": True} if office.nudges else {})
        | _dispatch_as_json(office.dispatch)
        | _merging_as_json(office.merging)
        | _catching_as_json(office.catching)
        | evening_as_json(office.evening)
        | _under("verbindung", _connection_as_json(office.connection))
        | ({} if office.meetings is Rhythm.EVENING else {"meeting": office.meetings.value})
        | ({} if office.meeting_after is None else {"meeting_ab": office.meeting_after})
        | ({"meeting_entscheidet": BY_LEAD} if office.lead_decides else {})
        | _language_as_json(office.language)
    )


def _under(key: str, chosen: list[object] | Row) -> Row:
    return {key: chosen} if chosen else {}


def as_dict(raw: object) -> dict[str, object]:
    return cast("dict[str, object]", raw) if isinstance(raw, dict) else {}


def as_list(raw: object) -> list[object]:
    return cast("list[object]", raw) if isinstance(raw, list) else []


def _language(raw: object) -> Language:
    """Deutsch, wo nichts steht: So waren alle Büros, bevor es die Wahl gab."""
    return next((each for each in Language if each.value == raw), Language.GERMAN)


def _language_as_json(language: Language) -> Row:
    return {} if language is Language.GERMAN else {"sprache": language.value}


def _merging(raw: object) -> OfficeMerging:
    try:
        found = _Merging.model_validate(raw)
    except ValidationError:
        return OfficeMerging()
    check = found.check.strip()
    stop = next((each for each in LASTING if each.value == found.stop), None)
    card = found.stopped_at if stop and isinstance(found.stopped_at, int) else None
    # Von Hand geschrieben kann er fehlen. Dann beginnt nichts von selbst.
    alone = found.alone is True and bool(check)
    return OfficeMerging(check, found.minutes, alone, stop, card)


def _merging_as_json(merging: OfficeMerging) -> Row:
    return {} if merging == OfficeMerging() else {"zusammenfuehren": _merging_row(merging)}


def _merging_row(merging: OfficeMerging) -> Row:
    row: Row = {
        "pruefbefehl": merging.check,
        "minuten": merging.minutes,
        "von_selbst": merging.alone,
    }
    if merging.stop:
        row |= {"haelt": merging.stop.value, "haelt_bei": merging.stopped_at}
    return row


def _catching(raw: object) -> OfficeCatching:
    try:
        found = _Catching.model_validate(raw)
    except ValidationError:
        return OfficeCatching()
    return OfficeCatching(found.hints is not False, found.after)


def _catching_as_json(catching: OfficeCatching) -> Row:
    return {} if catching == OfficeCatching() else {"hauptbranch": _catching_row(catching)}


def _catching_row(catching: OfficeCatching) -> Row:
    return {"hinweise": catching.hints, "aufholen_ab": catching.after}


def _shared_files(raw: object) -> tuple[str, ...] | None:
    """`None` heißt, was ab Werk gilt, auch wenn hier etwas nicht zu verstehen ist."""
    try:
        return _SHARED.validate_python([raw] if isinstance(raw, str) else raw)
    except ValidationError:
        return None


def _models(raw: object) -> OfficeModels:
    """Was hier nicht zu verstehen ist, gilt als nicht gewählt. Ein Büro, das deshalb fehlte, wäre
    schlimmer."""
    chosen = as_dict(raw)
    roles = {role: choice_from(each) for role, each in as_dict(chosen.get("rollen")).items()}
    return OfficeModels(
        choice_from(chosen.get("alle")) or PRESET,
        {role: choice for role, choice in roles.items() if choice},
    )


def outfits_from(raw: object) -> dict[str, Outfit]:
    """Was hier nicht zu verstehen ist, lässt den Tisch neutral."""
    known: dict[object, Outfit] = {outfit.value: outfit for outfit in Outfit}
    return {
        role: known[each]
        for role, each in as_dict(raw).items()
        if isinstance(each, str) and each in known
    }


def _outfits_as_json(outfits: Mapping[str, Outfit]) -> dict[str, object]:
    chosen = {role: outfit.value for role, outfit in outfits.items()}
    return {"ausstattung": chosen} if chosen else {}


def choice_from(raw: object) -> ModelChoice | None:
    try:
        choice = _Choice.model_validate(raw)
        return ModelChoice(choice.model, choice.effort)
    except ValidationError, UnknownModelError, UnknownEffortError:
        return None


def _choice_as_json(choice: ModelChoice) -> Row:
    return {"modell": choice.model, "aufwand": choice.effort}


def _models_as_json(models: OfficeModels, *, everyone: bool) -> Row:
    """In die eigene Datei kommt die Voreinstellung nicht: Sie soll sich noch ändern dürfen."""
    roles: Row = {role: _choice_as_json(own) for role, own in models.roles.items()}
    chosen: Row = {"alle": _choice_as_json(models.everyone)} if everyone else {}
    return chosen | _under("rollen", roles)


def _slim(raw: object) -> OfficeSlim:
    """Was hier nicht zu verstehen ist, schaltet nichts ab."""
    chosen = as_dict(raw)
    roles = {role: extras_from(each) for role, each in as_dict(chosen.get("rollen")).items()}
    return OfficeSlim(
        chosen.get("an") is True,
        extras_from(chosen.get("bleibt")),
        {role: extras for role, extras in roles.items() if extras},
    )


def _slim_as_json(slim: OfficeSlim) -> dict[str, object]:
    if not slim.chosen:
        return {}
    roles = {role: extras_as_json(extras) for role, extras in slim.roles.items()}
    kept = {"an": slim.on, "bleibt": extras_as_json(slim.kept)}
    return {"schlank": kept | ({"rollen": roles} if roles else {})}


def _freshness(raw: object) -> OfficeFreshness:
    """Art und Grenze gelten jede für sich. Doch ohne eine Grenze, die zu verstehen ist, fängt
    nichts von selbst an."""
    chosen = as_dict(raw)
    mode = next((each for each in Mode if each.value == chosen.get("art")), Mode.ASK)
    try:
        return OfficeFreshness(mode, _SMALL.validate_python(chosen.get("unter", SMALL)))
    except ValidationError:
        return OfficeFreshness(Mode.ASK if mode is Mode.ALONE else mode)


def _freshness_as_json(chosen: OfficeFreshness) -> dict[str, object]:
    if chosen == OfficeFreshness():
        return {}
    return {"nach_der_karte": {"art": chosen.mode.value, "unter": chosen.small}}


def _dispatch(raw: object) -> OfficeDispatch:
    """Was hier nicht zu verstehen ist, stellt nichts von selbst zu."""
    try:
        chosen = _Dispatch.model_validate(raw or {})
    except ValidationError:
        return OfficeDispatch()
    spared = frozenset(role for role in as_list(chosen.spared) if isinstance(role, str))
    return OfficeDispatch(chosen.on is True, chosen.at_once, chosen.week, chosen.resting, spared)


def _dispatch_as_json(chosen: OfficeDispatch) -> Row:
    if chosen == OfficeDispatch():
        return {}
    resting = {"ruht_seit": chosen.resting.isoformat()} if chosen.resting else {}
    spared: Row = {"prueft_nicht": sorted(chosen.spared)} if chosen.spared else {}
    return {"zustellen": _delivery(chosen) | resting | spared}


def _delivery(chosen: OfficeDispatch) -> Row:
    return {"an": chosen.on, "zugleich": chosen.at_once, "woche": chosen.week}


def _rhythm(raw: object) -> Rhythm:
    return next((each for each in Rhythm if each.value == raw), Rhythm.EVENING)


def _tasks(raw: object) -> int | None:
    try:
        return _TASKS.validate_python(raw)
    except ValidationError:
        return None


def _connection(raw: object) -> OfficeConnection:
    """Was hier nicht zu verstehen ist, verbindet mit niemandem."""
    chosen = as_dict(raw)
    server = chosen.get("server")
    return OfficeConnection(
        server if isinstance(server, str) and server else None, chosen.get("melden") is not False
    )


def _connection_as_json(chosen: OfficeConnection) -> Row:
    server: Row = {"server": chosen.server} if chosen.server else {}
    return server | ({} if chosen.tells else {"melden": False})


def roles_from(raw: object) -> OfficeRoles:
    """Jede Zeile für sich: Was nicht zu verstehen ist oder so nicht heißen darf, zählt nicht."""
    lists = as_dict(raw)
    return OfficeRoles(
        own=_own(lists.get("eigene")),
        added=_added(lists.get("dazu")),
        changed=_changes(lists.get("geaendert")),
        hidden=tuple(name for name in as_list(lists.get("ausgeblendet")) if isinstance(name, str)),
        adopted=lists.get("in_der_datenbank") is True,
        language=_language(lists.get("sprache")),
    )


def _own(raw: object) -> tuple[Job, ...]:
    return tuple(Job(row.role, row.does) for row in _rows(_Role, raw))


def _added(raw: object) -> tuple[Added, ...]:
    return tuple(Added(row.role, row.does) for row in _rows(_Role, raw))


def _changes(raw: object) -> tuple[Change, ...]:
    return tuple(
        Change(row.role, row.name, row.does, row.before)
        for row in _rows(_Change, raw)
        if accepted(row.name)
    )


def _rows[T: _Role](kind: type[T], raw: object) -> list[T]:
    rows: list[T] = []
    for each in as_list(raw):
        with contextlib.suppress(ValidationError):
            row = kind.model_validate(each)
            if accepted(row.role):
                rows.append(row)
    return rows


def _roles_as_json(roles: OfficeRoles) -> Row:
    lists: dict[str, list[object]] = {
        "eigene": _own_as_json(roles.own),
        "dazu": _added_as_json(roles.added),
        "geaendert": _changes_as_json(roles.changed),
        "ausgeblendet": list(roles.hidden),
    }
    kept = {key: rows for key, rows in lists.items() if rows}
    adopted: Row = {"in_der_datenbank": True} if roles.adopted else {}
    return _under("rollen", kept | adopted | _language_as_json(roles.language))


def _own_as_json(jobs: Iterable[Job]) -> list[object]:
    return [{"rolle": job.role, "aufgabe": job.does} for job in jobs]


def _added_as_json(added: Iterable[Added]) -> list[object]:
    return [{"rolle": row.role, "aufgabe": row.does} for row in added]


def _changes_as_json(changes: Iterable[Change]) -> list[object]:
    return [
        {"rolle": row.role, "neu": row.name, "aufgabe": row.does, "bisher": row.before}
        for row in changes
    ]


def squad_from(raw: object) -> Squad | None:
    """Mit einem Mitglied weniger wäre es ein anderes Team, und niemand hätte es so gewollt."""
    try:
        squad = _Squad.model_validate(raw)
    except ValidationError:
        return None
    members = (
        SquadMember(row.role, choice_from(row.model), row.resume is True, row.task)
        for row in squad.members
    )
    return Squad(squad.name, tuple(members))


def _squads(raw: object) -> Squads:
    return readable(squad for each in as_list(raw) if (squad := squad_from(each)))


def _squads_as_json(squads: Squads) -> list[object]:
    return [
        {"name": squad.name, "mitglieder": [_member_as_json(member) for member in squad.members]}
        for squad in squads
    ]


def _member_as_json(member: SquadMember) -> Row:
    return {
        "rolle": member.role,
        **({"mit": _choice_as_json(member.model)} if member.model else {}),
        **({"fortsetzen": True} if member.resume else {}),
        **({"auftrag": member.task} if member.task else {}),
    }


def template_from(raw: object) -> Template | None:
    try:
        row = _Template.model_validate(raw)
    except ValidationError:
        return None
    model = choice_from(row.model)
    return Template(row.name, row.role, model, row.task) if model else None


def _templates(raw: object) -> Templates:
    return legible(template for each in as_list(raw) if (template := template_from(each)))


def _templates_as_json(templates: Templates) -> list[object]:
    return [
        {
            "name": each.name,
            "rolle": each.role,
            "mit": _choice_as_json(each.model),
            "auftrag": each.task,
        }
        for each in templates
    ]


def _alone[T](
    read: Callable[[object], tuple[T, ...]], written: Callable[[tuple[T, ...]], list[object]]
) -> Callable[[object], object]:
    """Ein einzelner Eintrag, wie das Büro ihn selbst schriebe."""
    return lambda raw: next(iter(written(read([raw]))), None)


def _member(raw: object) -> object:
    """Die Mitglieder eines Teams, das zu verstehen ist, sind es auch."""
    squad = _squads([{"name": "-", "mitglieder": [raw]}])
    return _member_as_json(squad[0].members[0]) if squad else None


_ROW = {"rolle": Leaf(), "aufgabe": Leaf()}
_CHOICE = Record({"modell": Leaf(), "aufwand": Leaf()})
_MEMBER = Record({"rolle": Leaf(), "mit": _CHOICE, "fortsetzen": Leaf(), "auftrag": Leaf()})
_ROLES: dict[str, Shape] = {
    "eigene": Rows(Record(_ROW), "rolle", _alone(_own, _own_as_json)),
    "dazu": Rows(Record({**_ROW, "ordner": Leaf()}), "rolle", _alone(_added, _added_as_json)),
    "geaendert": Rows(
        Record({**_ROW, "neu": Leaf(), "bisher": Leaf()}),
        "rolle",
        _alone(_changes, _changes_as_json),
    ),
    "ausgeblendet": Names(),
    "in_der_datenbank": Leaf(),
    "sprache": Leaf(),
}
OFFICE_SHAPE = Record(
    {
        "gemeinsame_dateien": Leaf(),
        "kopie_ins_projekt": Leaf(),
        "sprache": Leaf(),
        "modelle": Record({"alle": _CHOICE, "rollen": Map(_CHOICE)}),
        "ausstattung": Map(Leaf()),
        "rollen": Record(_ROLES),
        "teams": Rows(
            Record({"name": Leaf(), "mitglieder": Rows(_MEMBER, "rolle", _member)}),
            "name",
            _alone(_squads, _squads_as_json),
        ),
        "vorlagen": Rows(
            Record({"name": Leaf(), "rolle": Leaf(), "mit": _CHOICE, "auftrag": Leaf()}),
            "name",
            _alone(_templates, _templates_as_json),
        ),
        "schlank": Record({"an": Leaf(), "bleibt": EXTRAS, "rollen": Map(EXTRAS)}),
        "nach_der_karte": Record({"art": Leaf(), "unter": Leaf()}),
        "mediathek": MEDIA,
        "neue_medien": Leaf(),
        "macht_weiter": Leaf(),
        "stupst_an": Leaf(),
        "zusammenfuehren": Record(
            {
                "pruefbefehl": Leaf(),
                "minuten": Leaf(),
                "von_selbst": Leaf(),
                "haelt": Leaf(),
                "haelt_bei": Leaf(),
            }
        ),
        "hauptbranch": Record({"hinweise": Leaf(), "aufholen_ab": Leaf()}),
        "zustellen": Record(
            {
                "an": Leaf(),
                "zugleich": Leaf(),
                "woche": Leaf(),
                "ruht_seit": Leaf(),
                "prueft_nicht": Names(),
            }
        ),
        "feierabend": Leaf(),
        "verbindung": Record({"server": Leaf(), "melden": Leaf()}),
        "meeting": Leaf(),
        "meeting_ab": Leaf(),
        "meeting_entscheidet": Leaf(),
    }
)
"""Was dieses Officorama an einem Büro kennt."""
KNOWN = frozenset(("ordner", "name", "wandfarbe", *OFFICE_SHAPE.fields))
