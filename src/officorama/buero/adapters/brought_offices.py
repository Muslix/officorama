"""Büros aus einer eingelesenen Datei (docs/spec.md, 3.15).

Es gilt nur, was die Datei nennt, je Rolle, festem Team, Vorlage und Ordner der Mediathek für sich.
Alles andere bleibt, wie es hier ist, und was nicht passt, kommt mit seinem Grund zurück.
"""

from collections.abc import Callable
from dataclasses import replace
from functools import partial
from typing import cast

from officorama.buero.adapters.extras_json import extras_from
from officorama.buero.adapters.media_json import media_from
from officorama.buero.adapters.office_entries import (
    KNOWN,
    Row,
    UnclearOfficesError,
    as_dict,
    as_list,
    choice_from,
    outfits_from,
    roles_from,
    squad_from,
    template_from,
)
from officorama.buero.domain import squads, templates
from officorama.buero.domain.known_settings import (
    AFTER_CARD,
    CARRIES_ON,
    CATCH_UP_AFTER,
    CHECK,
    CHECK_MINUTES,
    CHECKS_ALONG,
    DISPATCH,
    DISPATCH_AT_ONCE,
    DISPATCH_WEEK,
    EFFORT,
    MAIN_HINTS,
    MEDIA,
    MEDIA_NEWS,
    MEETING_DECIDES,
    MEETING_TASKS,
    MEETINGS,
    MERGE_ALONE,
    MODEL,
    NAME,
    NUDGES,
    PULL_REQUESTS,
    PULL_REQUESTS_TELL,
    SHARED,
    SLIM,
    SMALL_CONTEXT,
    SPOKEN,
    SQUADS,
    TEMPLATES,
    WALL,
    with_everyone,
    with_tokens,
)
from officorama.buero.domain.offices import name_of
from officorama.buero.domain.readings import Office
from officorama.buero.domain.recasting import with_checking
from officorama.buero.domain.settings import (
    Brought,
    LeftOut,
    OfficeSetting,
    Switch,
    UnfitValueError,
)
from officorama.mediathek.domain.order import MOST_ADDED, Order
from officorama.shared.language import Sentence, sentence
from officorama.shared.roles import is_examiner
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.slim import Extra, Kind

_UNFIT = sentence("setting.unfit")
_NO_OPTION = sentence("setting.no_option")
_OUTFIT = sentence("setting.outfit")


def brought_from(raw: object) -> tuple[Brought, ...]:
    """Wirft `UnclearOfficesError`, wenn das keine Liste von Büros ist."""
    if not isinstance(raw, list):
        raise UnclearOfficesError
    return tuple(_brought(row) for row in cast("list[object]", raw))


def _brought(raw: object) -> Brought:
    row = as_dict(raw)
    folder = row.get("ordner")
    if not isinstance(folder, str) or not folder:
        raise UnclearOfficesError
    name = NAME.setting.fits(row.get("name")) or name_of(folder)
    return Brought(folder, str(name), partial(_onto, row))


def _onto(row: Row, office: Office, fresh: bool) -> tuple[Office, tuple[LeftOut, ...]]:
    arrival = _Arrival(office)
    files = row.get("gemeinsame_dateien")
    plain = (
        (NAME, row.get("name")),
        (WALL, row.get("wandfarbe")),
        (MEDIA_NEWS, row.get("neue_medien")),
        (CARRIES_ON, row.get("macht_weiter")),
        (NUDGES, row.get("stupst_an")),
        (MEETINGS, row.get("meeting")),
        (MEETING_DECIDES, row.get("meeting_entscheidet")),
        (SPOKEN, row.get("sprache")),
        (SHARED, [files] if isinstance(files, str) else files),  # Von Hand geht beides.
    )
    for setting, value in plain:
        if value is not None:
            arrival.choose(setting, value)
    _models(arrival, arrival.section(row, "modelle", MODEL.setting.name))
    _outfits(arrival, arrival.section(row, "ausstattung", _OUTFIT))
    _slim(arrival, arrival.section(row, "schlank", SLIM.setting.name))
    _after_card(arrival, arrival.section(row, "nach_der_karte", AFTER_CARD.setting.name))
    _media(arrival, arrival.section(row, "mediathek", MEDIA.setting.name))
    _dispatch(arrival, arrival.section(row, "zustellen", DISPATCH.setting.name))
    _connection(arrival, arrival.section(row, "verbindung", PULL_REQUESTS.setting.name))
    _merging(arrival, arrival.section(row, "zusammenfuehren", CHECK.setting.name))
    _catching(arrival, arrival.section(row, "hauptbranch", MAIN_HINTS.setting.name))
    if row.get("meeting_ab") is not None:
        arrival.take(MEETING_TASKS.setting.name, partial(_due_after, row["meeting_ab"]))
    if fresh:  # Sonst legte das Übergaben an und benennte Karten um: Das kann nur „Team“.
        arrival.office = replace(arrival.office, roles=roles_from(row.get("rollen")))
    for raw in arrival.rows(row, "teams", SQUADS):
        _squad(arrival, raw)
    for raw in arrival.rows(row, "vorlagen", TEMPLATES):
        _template(arrival, raw)
    for key in sorted(row.keys() - KNOWN):
        arrival.leave(key, sentence("setting.not_here"))
    return arrival.office, tuple(arrival.left)


class _Arrival:
    def __init__(self, office: Office) -> None:
        self.office = office
        self.left: list[LeftOut] = []
        self._called = office.name

    def leave(self, what: str | Sentence, why: Sentence) -> None:
        self.left.append(
            LeftOut(sentence("setting.in_office", office=self._called, what=what), why)
        )

    def take(self, what: Sentence, change: Callable[[Office], Office]) -> None:
        """Ganz oder gar nicht, und ein Wert, der nicht passt, hält die anderen nicht auf."""
        try:
            self.office = change(self.office)
        except (UnfitValueError, squads.SquadRefusedError, templates.TemplateRefusedError) as error:
            self.leave(what, cast("Sentence", error.why))

    def choose(self, setting: OfficeSetting, raw: object) -> None:
        self.take(
            setting.setting.name,
            lambda office: setting.write(office, setting.setting.kind.check(raw)),
        )

    def section(self, row: Row, key: str, name: Sentence) -> Row:
        if row.get(key) is not None and not isinstance(row[key], dict):
            self.leave(name, _UNFIT)
        return as_dict(row.get(key))

    def rows(self, row: Row, key: str, setting: OfficeSetting) -> list[object]:
        if row.get(key) is not None and not isinstance(row[key], list):
            self.leave(setting.setting.name, _UNFIT)
        return as_list(row.get(key))


def _entry(what: Sentence, name: object) -> Sentence:
    return sentence("setting.entry", what=what, name=str(name or "–"))


def _models(arrival: _Arrival, chosen: Row) -> None:
    everyone = arrival.section(chosen, "alle", MODEL.setting.name)

    def for_everyone(office: Office) -> Office:
        now = office.models.everyone
        model = MODEL.setting.kind.check(everyone.get("modell", now.model))
        effort = EFFORT.setting.kind.check(everyone.get("aufwand", now.effort))
        return with_everyone(office, ModelChoice(str(model), str(effort)))

    def for_role(role: str, raw: object, office: Office) -> Office:
        choice = choice_from(raw)
        if choice is None:
            raise UnfitValueError(_NO_OPTION)
        return replace(office, models=office.models.chosen(role, choice))

    if everyone:
        arrival.take(MODEL.setting.name, for_everyone)
    for role, raw in arrival.section(chosen, "rollen", MODEL.setting.name).items():
        arrival.take(_entry(MODEL.setting.name, role), partial(for_role, role, raw))


def _outfits(arrival: _Arrival, chosen: Row) -> None:
    def for_role(role: str, raw: object, office: Office) -> Office:
        outfit = outfits_from({role: raw})
        if not outfit:
            raise UnfitValueError(_NO_OPTION)
        return replace(office, outfits={**office.outfits, **outfit})

    for role, raw in chosen.items():
        arrival.take(_entry(_OUTFIT, role), partial(for_role, role, raw))


def _slim(arrival: _Arrival, chosen: Row) -> None:
    def turned(office: Office) -> Office:
        on = Switch().check(chosen["an"]) is True
        return replace(office, slim=replace(office.slim, on=on))

    def stays_on(office: Office) -> Office:
        return replace(office, slim=replace(office.slim, kept=_extras(chosen["bleibt"])))

    def for_role(role: str, raw: object, office: Office) -> Office:
        others = office.slim.without(role)
        extras = _extras(raw)
        roles = {**others.roles, role: extras} if extras else others.roles
        return replace(office, slim=replace(others, roles=roles))

    name = SLIM.setting.name
    if chosen.get("an") is not None:
        arrival.take(name, turned)
    if chosen.get("bleibt") is not None:
        arrival.take(name, stays_on)
    for role, raw in arrival.section(chosen, "rollen", name).items():
        arrival.take(_entry(name, role), partial(for_role, role, raw))


def _extras(raw: object) -> frozenset[Extra]:
    """Halb verstanden wäre es eine andere Wahl, und hier ginge verloren, was an bleiben soll."""
    kinds = {kind.value for kind in Kind}
    lists = as_dict(raw)
    names = [name for each in lists.values() for name in as_list(each)]
    understood = lists.keys() <= kinds and all(isinstance(each, list) for each in lists.values())
    if lists != raw or not understood or not all(isinstance(name, str) for name in names):
        raise UnfitValueError(_UNFIT)
    return extras_from(lists)


def _after_card(arrival: _Arrival, chosen: Row) -> None:
    if chosen.get("art") is not None:
        arrival.choose(AFTER_CARD, chosen["art"])
    if chosen.get("unter") is not None:
        tokens = chosen["unter"]
        arrival.take(SMALL_CONTEXT.setting.name, lambda office: with_tokens(office, tokens))


def _dispatch(arrival: _Arrival, chosen: Row) -> None:
    """Ob gerade Feierabend ist, bleibt auf dem PC, auf dem er begann."""
    settings = {"an": DISPATCH, "zugleich": DISPATCH_AT_ONCE, "woche": DISPATCH_WEEK}
    for key, setting in settings.items():
        if chosen.get(key) is not None:
            arrival.choose(setting, chosen[key])
    for role in as_list(chosen.get("prueft_nicht")):
        arrival.take(CHECKS_ALONG.setting.name, partial(_spared, role))


def _spared(role: object, office: Office) -> Office:
    if not isinstance(role, str) or is_examiner(role):
        raise UnfitValueError(_UNFIT)
    return with_checking(office, role, on=False)


def _connection(arrival: _Arrival, chosen: Row) -> None:
    """Einen Server bestätigt der Nutzer nur selbst, nie eine Datei."""
    if chosen.get("melden") is not None:
        arrival.choose(PULL_REQUESTS_TELL, chosen["melden"])
    if chosen.get("server") is not None:
        arrival.leave(PULL_REQUESTS.setting.name, sentence("setting.pull_requests_confirm"))


def _merging(arrival: _Arrival, chosen: Row) -> None:
    """Ein Prüfbefehl läuft als Programm auf diesem PC. Den trägt der Nutzer nur selbst ein."""
    if chosen.get("minuten") is not None:
        arrival.choose(CHECK_MINUTES, chosen["minuten"])
    check = chosen.get("pruefbefehl")
    if check and check != arrival.office.merging.check:
        arrival.leave(CHECK.setting.name, sentence("setting.check_yourself"))
    if chosen.get("von_selbst") is not None:
        arrival.choose(MERGE_ALONE, chosen["von_selbst"])


def _catching(arrival: _Arrival, chosen: Row) -> None:
    for key, setting in {"hinweise": MAIN_HINTS, "aufholen_ab": CATCH_UP_AFTER}.items():
        if chosen.get(key) is not None:
            arrival.choose(setting, chosen[key])


def _due_after(raw: object, office: Office) -> Office:
    """Die Datei nennt die Zahl auch, wo niemand sie wählte. Gilt sie hier ohnehin, wird darum keine
    Wahl daraus: Sonst käme die aus einer alten `ABLAUF.md` nicht mehr an (`rolebook.py`)."""
    after = MEETING_TASKS.setting.kind.check(raw)
    return office if after == office.due else MEETING_TASKS.write(office, after)


def _media(arrival: _Arrival, chosen: Row) -> None:
    def arranged(change: Callable[[Order], Order], office: Office) -> Office:
        media = change(office.media)
        if len(media.added) > MOST_ADDED:
            raise UnfitValueError(sentence("setting.too_many_folders", most=MOST_ADDED))
        return replace(office, media=media)

    def adding(folder: str, order: Order) -> Order:
        return order if _among(order.added, folder) else order.add(folder)

    def hiding(folder: str, order: Order) -> Order:
        return order if _among(order.hidden, folder) else order.hide(folder)

    def renaming(folder: str, name: str, order: Order) -> Order:
        return order.rename(folder, name)

    wanted = media_from(chosen)
    changes: list[tuple[str, Callable[[Order], Order]]] = [
        *((folder, partial(adding, folder)) for folder in wanted.added),
        *((folder, partial(renaming, folder, name)) for folder, name in wanted.names.items()),
        # Zuletzt: Dazunehmen blendet wieder ein.
        *((folder, partial(hiding, folder)) for folder in wanted.hidden),
    ]
    for folder, change in changes:
        arrival.take(_entry(MEDIA.setting.name, folder), partial(arranged, change))
    media = arrival.office.media
    settled = tuple(dict.fromkeys((*media.settled, *wanted.settled)))
    arrival.office = replace(arrival.office, media=replace(media, settled=settled))


def _among(folders: tuple[str, ...], folder: str) -> bool:
    return any(each.casefold() == folder.casefold() for each in folders)


def _squad(arrival: _Arrival, raw: object) -> None:
    def change(office: Office) -> Office:
        squad = squad_from(raw)
        if squad is None:
            raise UnfitValueError(_UNFIT)
        new = squads.checked(squad)
        same = (each.name for each in office.squads if each.name.casefold() == new.name.casefold())
        return replace(office, squads=squads.kept(office.squads, new, next(same, None)))

    row = as_dict(raw)
    what = _entry(SQUADS.setting.name, row.get("name"))
    arrival.take(what, change)
    choices = [as_dict(member).get("mit") for member in as_list(row.get("mitglieder"))]
    if any(choice is not None and choice_from(choice) is None for choice in choices):
        arrival.leave(what, _NO_OPTION)  # Es kommt mit, aber ohne diese Wahl.


def _template(arrival: _Arrival, raw: object) -> None:
    def change(office: Office) -> Office:
        template = template_from(raw)
        if template is None:
            raise UnfitValueError(_UNFIT)
        name = template.name.casefold()
        same = (each.name for each in office.templates if each.name.casefold() == name)
        return replace(
            office, templates=templates.kept(office.templates, template, next(same, None))
        )

    arrival.take(_entry(TEMPLATES.setting.name, as_dict(raw).get("name")), change)
