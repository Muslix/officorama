"""Was hier niemand versteht, übersteht jede Änderung, auch mitten in einer Wahl (Spec 3.15)."""

import copy
from dataclasses import replace
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.adapters.office_entries import offices_from, rewritten
from officorama.buero.domain import squads, templates
from officorama.buero.domain.offices import with_model
from officorama.buero.domain.readings import Office, WallColour
from officorama.buero.domain.squads import Squad, SquadMember
from officorama.buero.domain.templates import Template
from officorama.mediathek.domain.order import MOST_ADDED
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.slim import Extra, Kind

BASE = {"ordner": "D:\\Hafen", "name": "Hafen", "wandfarbe": "ton"}
HAIKU = ModelChoice("haiku", "low")
SONNET = {"modell": "sonnet", "aufwand": "medium"}
ULTRA = {"modell": "opus", "aufwand": "ultra"}
"""Diesen Aufwand kennt erst ein neueres Officorama."""


def one(row: dict[str, Any]) -> Office:
    [office] = offices_from([row])
    return office


def saved(row: dict[str, Any], office: Office) -> dict[str, Any]:
    """Was danach in der Datei steht, ohne das, was jedes Büro hat."""
    before = copy.deepcopy(row)
    [now] = rewritten([row], (office,))
    assert row == before
    return {key: value for key, value in now.items() if key not in BASE}


def test_a_choice_for_the_office_leaves_the_roles_alone() -> None:
    roles = {"Grafik": ULTRA, "Spiel": SONNET | {"seit": 3}, "Ton": SONNET}
    row = BASE | {"modelle": {"alle": SONNET | {"grund": "schnell"}, "rollen": roles}}
    [office] = with_model(offices_from([row]), one(row).id, None, HAIKU)
    everyone = {"modell": "haiku", "aufwand": "low", "grund": "schnell"}
    # Eine Wahl für alle gilt auch für die mit einer eigenen: So will es die Ansicht dafür.
    assert saved(row, office) == {"modelle": {"alle": everyone, "rollen": {"Grafik": ULTRA}}}
    [office] = with_model(offices_from([row]), one(row).id, "Spiel", HAIKU)
    now = saved(row, office)["modelle"]["rollen"]
    assert now == roles | {"Spiel": {"modell": "haiku", "aufwand": "low", "seit": 3}}


def test_what_a_role_keeps_leaves_the_others_alone() -> None:
    kept = {"skills": ["Nacht", 5], "farben": ["rot"]}
    roles = {"Spiel": {"farben": ["blau"]}, "Ton": {"skills": ["Klang"], "farben": ["grün"]}}
    row = BASE | {"schlank": {"an": True, "bleibt": kept, "rollen": roles, "ab": 3}}
    office = one(row)
    more = office.slim.kept | {Extra(Kind.SKILL, "Tag")}
    slim = replace(office.slim, kept=more, roles={"Ton": frozenset({Extra(Kind.SKILL, "Tag")})})
    assert saved(row, replace(office, slim=slim)) == {
        "schlank": {
            "an": True,
            "bleibt": {"skills": ["Nacht", "Tag", 5], "farben": ["rot"]},
            "rollen": {
                "Spiel": {"farben": ["blau"]},
                "Ton": {"skills": ["Tag"], "farben": ["grün"]},
            },
            "ab": 3,
        }
    }


STRANGE = {"name": "Morgen", "rolle": "Test", "mit": ULTRA, "auftrag": "Prüf."}
NIGHT = {"name": "Nacht", "rolle": "Test", "mit": SONNET, "auftrag": "Prüf.", "farbe": "rot"}


def test_a_new_template_leaves_the_others_alone() -> None:
    row = BASE | {"vorlagen": [STRANGE, NIGHT, "unklar"]}
    office = one(row)
    new = Template("Neu", "Ton", HAIKU, "Mach Ton.")
    added = replace(office, templates=templates.kept(office.templates, new))
    plain = {"name": "Neu", "rolle": "Ton", "mit": {"modell": "haiku", "aufwand": "low"}}
    plain["auftrag"] = "Mach Ton."
    assert saved(row, added)["vorlagen"] == [STRANGE, NIGHT, "unklar", plain]
    renamed = replace(office.templates[0], name="Spät")
    now = replace(office, templates=templates.kept(office.templates, renamed, "Nacht"))
    assert saved(row, now)["vorlagen"] == [STRANGE, NIGHT | {"name": "Spät"}, "unklar"]
    assert saved(row, replace(office, templates=()))["vorlagen"] == [STRANGE, "unklar"]
    alone = BASE | {"vorlagen": [NIGHT]}
    assert saved(alone, replace(one(alone), templates=())) == {}


def test_a_changed_team_keeps_what_is_unknown_about_its_members() -> None:
    lead = {"rolle": "Leitung", "mit": ULTRA, "ab": 8}
    tester = {"rolle": "Test", "auftrag": "Prüf."}
    night = {"name": "Nacht", "mitglieder": [lead, tester], "farbe": "rot"}
    day = {"name": "Tag", "mitglieder": [tester]}
    row = BASE | {"teams": [night, {"name": "Unklar"}, day]}
    office = one(row)
    [found, _] = office.squads
    longer = replace(found, members=(*found.members, SquadMember("Ton", resume=True)))
    now = replace(office, squads=squads.kept(office.squads, longer, "Nacht"))
    more = [lead, tester, {"rolle": "Ton", "fortsetzen": True}]
    assert saved(row, now)["teams"] == [night | {"mitglieder": more}, {"name": "Unklar"}, day]
    # Was niemand versteht, bleibt hinter dem Team, hinter dem es stand.
    first = replace(office, squads=squads.preferred(office.squads, "Tag"))
    assert saved(row, first)["teams"] == [day, night, {"name": "Unklar"}]


def test_a_second_one_of_the_same_name_never_takes_its_place() -> None:
    twice = NIGHT | {"auftrag": "Etwas anderes."}
    row = BASE | {"vorlagen": [NIGHT, twice]}
    office = one(row)
    new = Template("Neu", "Ton", HAIKU, "Mach Ton.")
    added = replace(office, templates=templates.kept(office.templates, new))
    assert [each["name"] for each in saved(row, added)["vorlagen"]] == ["Nacht", "Neu", "Nacht"]
    assert saved(row, replace(office, templates=())) == {}


def test_the_library_keeps_the_way_a_folder_is_written() -> None:
    media = {
        "ausgeblendet": ["assets\\alt", 5],
        "namen": {"assets\\units\\": "Einheiten", "assets/ui": "", "docs": "Papier"},
        "dazu": ["D:\\Filme"],
    }
    row = BASE | {"mediathek": media}
    office = one(row)
    order = office.media.hide("output").rename("assets/units", "Truppen").rename("docs", "")
    assert saved(row, replace(office, media=order))["mediathek"] == {
        "ausgeblendet": ["assets\\alt", "output", 5],
        "namen": {"assets\\units\\": "Truppen", "assets/ui": ""},
        "dazu": ["D:\\Filme"],
    }


def test_what_is_in_order_can_be_taken_back() -> None:
    """Auch der letzte Fund, sonst bliebe er für immer ausgeblendet."""
    row = BASE | {"mediathek": {"in_ordnung": ["unbenutzt:logo.svg"], "spaeter": 1}}
    office = one(row)
    again = replace(office, media=office.media.unsettle("unbenutzt:logo.svg"))
    assert saved(row, again)["mediathek"] == {"spaeter": 1}


def test_a_colour_only_a_newer_office_knows_stays() -> None:
    row = BASE | {"wandfarbe": "tapete"}
    office = one(row)
    assert rewritten([row], (replace(office, name="Kai"),)) == [row | {"name": "Kai"}]
    [now] = rewritten([row], (replace(office, wall=WallColour.SLATE),))
    assert now["wandfarbe"] == "schiefer"


MERGED_BY_HAND = {"pruefbefehl": "make", "haelt": "von_hand", "haelt_bei": 4}
RESTING = {"ruht_seit": "2026-12-28T20:00:00+01:00", "prueft_nicht": ["Test"]}


@pytest.mark.parametrize(
    ("key", "raw", "wanted"),
    [
        # Mit null Minuten gilt nichts davon. Wird es verständlich, hielte die Schlange wieder.
        ("zusammenfuehren", MERGED_BY_HAND | {"minuten": 0}, {"pruefbefehl": "make"}),
        # Zu einem Grund, den hier niemand kennt, gehört seine Karte, nicht zum neuen.
        (
            "zusammenfuehren",
            {"pruefbefehl": "make", "haelt": "neu", "haelt_bei": 4},
            {"pruefbefehl": "make", "haelt": "von_hand"},
        ),
        ("zustellen", RESTING | {"an": True, "zugleich": 0}, {"an": True}),
    ],
)
def test_what_did_not_count_before_does_not_come_back(
    key: str, raw: dict[str, Any], wanted: dict[str, Any]
) -> None:
    row, office = BASE | {key: raw | {"spaeter": 1}}, one(BASE | {key: wanted})
    now = saved(row, office)
    assert one(BASE | now) == office
    assert now[key]["spaeter"] == 1


def many(row: dict[str, Any], count: int) -> list[dict[str, Any]]:
    return [row | {"name": f"Nr. {each}"} for each in range(count)]


def test_beyond_the_limit_nobody_moves_up_and_the_unknown_stays() -> None:
    """Eins mehr, als hier zählt: Löscht der Nutzer eines, rückte es sonst nach."""
    rows = many(NIGHT, templates.MOST_TEMPLATES + 1)
    row = BASE | {"vorlagen": [STRANGE, *rows, "unklar"]}
    office = one(row)
    fewer = replace(office, templates=templates.without(office.templates, "Nr. 3"))
    now = saved(row, fewer)
    assert one(BASE | now) == fewer
    left = [each for each in rows[:-1] if each["name"] != "Nr. 3"]
    assert now["vorlagen"] == [STRANGE, *left, "unklar"]

    lead = {"rolle": "Leitung", "mit": ULTRA, "ab": 8}
    rows = many({"mitglieder": [lead], "farbe": "rot"}, squads.MOST_SQUADS + 1)
    row = BASE | {"teams": [*rows, {"name": "Unklar"}]}
    office = one(row)
    fewer = replace(office, squads=tuple(each for each in office.squads if each.name != "Nr. 3"))
    now = saved(row, fewer)
    assert one(BASE | now) == fewer
    left = [each for each in rows[:-1] if each["name"] != "Nr. 3"]
    assert now["teams"] == [*left, {"name": "Unklar"}]


def test_beyond_the_limit_no_folder_moves_up_either() -> None:
    folders = [f"D:\\Filme\\{each}" for each in range(MOST_ADDED + 1)]
    media = {"dazu": [*folders, 5], "namen": {"docs\\": "Papier", "ui": 3}, "spaeter": 1}
    row = BASE | {"mediathek": media}
    office = one(row)
    order = replace(office.media, added=office.media.added[1:])
    now = saved(row, replace(office, media=order))
    assert one(BASE | now).media == order
    assert now["mediathek"] == media | {"dazu": [*folders[1:-1], 5]}


def joined(row: dict[str, Any], more: dict[str, Any]) -> dict[str, Any]:
    return row | more


def choice(model: str, effort: str, more: dict[str, Any]) -> dict[str, Any]:
    return {"modell": model, "aufwand": effort} | more


ROLE = st.sampled_from(["Spiel", "Ton", "Grafik", "Test"])
NAME = st.sampled_from(["Nacht", "Tag", "nacht", "Kai", ""])
ODD: st.SearchStrategy[Any] = st.sampled_from([5, "unklar", None, {}, {"spaeter": 1}, []])
MORE: st.SearchStrategy[dict[str, Any]] = st.sampled_from([{}, {"spaeter": 1}])
CHOICE = st.builds(
    choice,
    st.sampled_from(["opus", "sonnet", "mond"]),
    st.sampled_from(["low", "ultra", "xhigh"]),
    MORE,
)
NAMES = st.lists(st.sampled_from(["a", "b", "b\\c", "b/c", 5]), max_size=4)


def mapping(each: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    return st.dictionaries(ROLE, each | ODD, max_size=3) | ODD


def rows(**fields: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    known = st.fixed_dictionaries(fields)
    return st.lists(st.builds(joined, known, MORE) | ODD, max_size=4) | ODD


def record(**fields: st.SearchStrategy[Any]) -> st.SearchStrategy[Any]:
    known = st.fixed_dictionaries({}, optional=fields)
    return st.builds(joined, known, MORE) | ODD


EXTRAS = record(skills=NAMES, server=NAMES, plugins=NAMES)
TASK = st.sampled_from(["Prüf.", "Bau."])
MEMBER: st.SearchStrategy[dict[str, Any]] = st.sampled_from(
    [{"rolle": "Leitung", "mit": ULTRA, "ab": 8}, {"rolle": "Ton"}]
)
OFFICE = st.fixed_dictionaries(
    {},
    optional={
        "gemeinsame_dateien": NAMES | ODD,
        "modelle": record(alle=CHOICE, rollen=mapping(CHOICE)),
        "ausstattung": mapping(st.sampled_from(["ton", "texte", "segel"])),
        "rollen": record(
            eigene=rows(rolle=ROLE, aufgabe=TASK),
            dazu=rows(rolle=ROLE, ordner=st.sampled_from(["ton", "-"])),
            geaendert=rows(rolle=ROLE, neu=ROLE, aufgabe=TASK),
            ausgeblendet=NAMES,
        ),
        "teams": rows(name=NAME, mitglieder=rows(rolle=ROLE, mit=CHOICE, auftrag=TASK)),
        "vorlagen": rows(name=NAME, rolle=ROLE, mit=CHOICE, auftrag=TASK),
        "schlank": record(an=st.booleans(), bleibt=EXTRAS, rollen=mapping(EXTRAS)),
        "nach_der_karte": record(
            art=st.sampled_from(["aus", "fragen", "immer"]), unter=st.sampled_from([0, 5, -1])
        ),
        "mediathek": record(
            ausgeblendet=NAMES,
            namen=st.dictionaries(st.sampled_from(["a", "b\\c", "b/c"]), NAME | ODD),
            dazu=NAMES,
            in_ordnung=NAMES,
        ),
        "zustellen": record(
            an=st.booleans(),
            zugleich=st.sampled_from([0, 2]),
            woche=st.sampled_from([80, 101]),
            prueft_nicht=NAMES,
            ruht_seit=st.sampled_from(["2026-12-28T20:00:00+01:00", "bald"]),
        ),
        "zusammenfuehren": record(
            pruefbefehl=st.sampled_from(["make", "x" * 501]),
            minuten=st.sampled_from([0, 5, 121]),
            von_selbst=st.booleans(),
            haelt=st.sampled_from(["von_hand", "hauptbranch_rot", "feierabend", "neu"]),
            haelt_bei=st.sampled_from([4, "vier"]),
        ),
        "hauptbranch": record(
            hinweise=st.booleans(), aufholen_ab=st.sampled_from([0, 30, 50, 1001])
        ),
        "fernsteuern": st.just({"ab": 8}),
    },
)


@given(OFFICE, OFFICE)
def test_what_was_chosen_comes_back(raw: dict[str, Any], other: dict[str, Any]) -> None:
    """Gleich, was vorher dastand und was der Nutzer daraus macht."""
    row, wanted = BASE | raw, one(BASE | other)
    [now] = cast("list[Any]", rewritten([row], (wanted,)))
    assert offices_from([now]) == (wanted,)
    assert rewritten([now], (wanted,)) == [now]
    assert now.get("fernsteuern") == raw.get("fernsteuern")
    for key in (
        "modelle",
        "rollen",
        "schlank",
        "nach_der_karte",
        "mediathek",
        "zustellen",
        "zusammenfuehren",
        "hauptbranch",
    ):
        if isinstance(raw.get(key), dict) and "spaeter" in raw[key]:
            assert now[key]["spaeter"] == 1


@given(OFFICE)
def test_changing_nothing_changes_nothing(raw: dict[str, Any]) -> None:
    row = BASE | raw
    assert rewritten([row], offices_from([row])) == [row]


def test_the_first_choice_stands_plainly() -> None:
    office = replace(one(BASE), squads=(Squad("Tag", (SquadMember("Ton"),)),))
    assert saved(BASE, office) == {"teams": [{"name": "Tag", "mitglieder": [{"rolle": "Ton"}]}]}


def night(name: str, more: dict[str, Any]) -> dict[str, Any]:
    return NIGHT | {"name": name} | more


def team(name: str, member: dict[str, Any]) -> dict[str, Any]:
    return {"name": name, "mitglieder": [member]}


def library(added: list[Any]) -> dict[str, Any]:
    return {"dazu": added, "spaeter": 1}


NUMBERED = st.builds("Nr. {}".format, st.integers(0, 15))
MANY: st.SearchStrategy[dict[str, Any]] = st.fixed_dictionaries(
    {
        "vorlagen": st.lists(
            st.builds(night, NUMBERED, MORE) | st.sampled_from([STRANGE, "unklar"]),
            min_size=10,
            max_size=18,
        ),
        "teams": st.lists(
            st.builds(team, NUMBERED, MEMBER) | st.sampled_from([{"name": "Unklar"}, 5]),
            min_size=10,
            max_size=18,
        ),
        "mediathek": st.builds(
            library,
            st.lists(NUMBERED | st.just(5), min_size=10, max_size=MOST_ADDED + 6),
        ),
    }
)


@given(MANY, MANY)
def test_beyond_every_limit_what_was_chosen_comes_back(
    raw: dict[str, Any], other: dict[str, Any]
) -> None:
    row, wanted = BASE | raw, one(BASE | other)
    [now] = cast("list[Any]", rewritten([row], (wanted,)))
    assert offices_from([now]) == (wanted,)
    for unknown in (STRANGE, "unklar"):
        assert now["vorlagen"].count(unknown) == raw["vorlagen"].count(unknown)
    for unknown in ({"name": "Unklar"}, 5):
        assert now["teams"].count(unknown) == raw["teams"].count(unknown)
    assert now["mediathek"]["dazu"].count(5) == raw["mediathek"]["dazu"].count(5)
    assert now["mediathek"]["spaeter"] == 1
