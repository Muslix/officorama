"""Eine eingelesene Datei ändert an einem Büro nur, was sie nennt (Spec 3.15)."""

from collections.abc import Iterator
from dataclasses import replace
from typing import Any

import pytest

from officorama.buero.adapters.brought_offices import brought_from
from officorama.buero.adapters.kept_json import Record, Shape
from officorama.buero.adapters.office_entries import (
    KNOWN,
    OFFICE_SHAPE,
    UnclearOfficesError,
    offices_as_json,
)
from officorama.buero.domain.catching import OfficeCatching
from officorama.buero.domain.connection import OfficeConnection
from officorama.buero.domain.crew import OfficeRoles
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.merging import OfficeMerging, Stop
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Office, Offices, WallColour
from officorama.buero.domain.rhythm import Rhythm
from officorama.buero.domain.settings import taken_over
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.domain.squads import Squad, SquadMember
from officorama.buero.domain.templates import Template
from officorama.mediathek.domain.order import MOST_ADDED, Order
from officorama.shared.office import office_id
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.steuerung.domain.slim import Extra, Kind
from officorama.team.domain.team import Job
from tests.unit.language import said
from tests.unit.offices import NOON

FOLDER = "D:\\Hafen"
HAIKU = ModelChoice("haiku", "low")
SONNET = ModelChoice("sonnet", "medium")
NIGHT = Template("Nacht", "Test", SONNET, "Prüf die Nacht.")
WATCH = Squad("Wache", (SquadMember("Leitung"), SquadMember("Test", HAIKU, task="Prüf.")))


def skill(name: str) -> frozenset[Extra]:
    return frozenset({Extra(Kind.SKILL, name)})


HERE = Office(
    office_id(FOLDER),
    "Hafen",
    FOLDER,
    wall=WallColour.CLAY,
    shared_files=("CHANGELOG.md",),
    models=OfficeModels(SONNET, {"Spiel": HAIKU}),
    outfits={"Musik": Outfit.SOUND},
    roles=OfficeRoles(own=(Job("Ton", ""),)),
    squads=(WATCH,),
    templates=(NIGHT,),
    slim=OfficeSlim(True, skill("Nacht"), {"Spiel": skill("Karte")}),
    freshness=OfficeFreshness(Mode.ALONE, 120_000),
    copy=True,
    media=Order(("output",), {"docs": "Papier"}, ("D:/Filme",), ("doppelt:a.png|b.png",)),
    dispatch=OfficeDispatch(True, 2, 80, spared=frozenset({"Ton"})),
)
"""Alles, was sich an einem Büro wählen lässt, ist hier gewählt."""


def read_in(
    office: Office, row: dict[str, Any] | None = None, *, fresh: bool = False, **more: Any
) -> tuple[Office, dict[str, str]]:
    offices: Offices = (office, replace(HERE, id="turm", folder="D:\\Turm"))
    brought = brought_from([{"ordner": FOLDER} | (row or {}) | more, {"ordner": "D:\\Weg"}])
    new = {office_id(FOLDER)} if fresh else set[str]()
    offices_now, left = taken_over(offices, brought, new)
    assert offices_now[1:] == offices[1:]
    # Noch einmal eingelesen ändert sich nichts mehr.
    assert taken_over(offices_now, brought, new)[0] == offices_now
    return offices_now[0], {said(each.what): said(each.why) for each in left}


@pytest.mark.parametrize("fresh", [True, False])
def test_what_the_file_does_not_name_stays(fresh: bool) -> None:
    now, left = read_in(HERE, fresh=fresh)
    assert now == (replace(HERE, roles=OfficeRoles()) if fresh else HERE)
    assert left == {}
    empty: dict[str, Any] = {"modelle": {}, "schlank": {}, "nach_der_karte": {}, "mediathek": {}}
    empty["zustellen"] = {}
    assert read_in(HERE, **empty, teams=[], vorlagen=[], ausstattung={}) == (HERE, {})
    assert read_in(HERE, dict.fromkeys(empty), teams=None, name=None) == (HERE, {})


def test_each_choice_only_changes_itself() -> None:
    def alone(**row: Any) -> Office:
        now, left = read_in(HERE, **row)
        assert left == {}
        return now

    assert alone(name="Kai", wandfarbe="schiefer") == replace(
        HERE, name="Kai", wall=WallColour.SLATE
    )
    assert alone(gemeinsame_dateien="README.md").shared_files == ("README.md",)
    assert alone(modelle={"alle": {"aufwand": "low"}}).models == OfficeModels(
        ModelChoice("sonnet", "low"), {"Spiel": HAIKU}
    )
    ton = {"modell": "opus", "aufwand": "low"}
    assert alone(modelle={"rollen": {"Ton": ton}}).models == OfficeModels(
        SONNET, {"Spiel": HAIKU, "Ton": ModelChoice("opus", "low")}
    )
    assert alone(ausstattung={"Text": "texte"}).outfits == {
        "Musik": Outfit.SOUND,
        "Text": Outfit.TEXTS,
    }
    assert alone(schlank={"an": False}).slim == replace(HERE.slim, on=False)
    assert alone(schlank={"bleibt": {"skills": ["Tag"]}}).slim == replace(
        HERE.slim, kept=skill("Tag")
    )
    roles = {"Ton": {"skills": ["Klang"]}, "Spiel": {}}
    assert alone(schlank={"rollen": roles}).slim.roles == {"Ton": skill("Klang")}
    assert alone(nach_der_karte={"art": "aus"}).freshness == OfficeFreshness(Mode.OFF, 120_000)
    assert alone(nach_der_karte={"unter": 40_500}).freshness.small == 40_500
    assert alone(zustellen={"an": False}).dispatch == replace(HERE.dispatch, on=False)
    assert alone(zustellen={"zugleich": 5, "ruht_seit": "2026-12-28T18:00:00Z"}).dispatch == (
        replace(HERE.dispatch, at_once=5)
    )
    spared = alone(zustellen={"prueft_nicht": ["Grafik"]}).dispatch.spared
    assert spared == {"Ton", "Grafik"}
    assert alone(verbindung={"melden": False}).connection == OfficeConnection(tells=False)
    # Rollen und Kopie ändert eine Datei hier nie.
    assert alone(rollen={"eigene": []}, kopie_ins_projekt=False) == HERE


def test_teams_and_templates_come_along_by_name() -> None:
    haiku = {"modell": "haiku", "aufwand": "low"}
    late: dict[str, Any] = {"name": "nacht", "rolle": "Ton", "auftrag": "Horch.", "mit": haiku}
    squads = [
        {"name": "WACHE", "mitglieder": [{"rolle": "Ton"}]},
        {"name": "Tag", "mitglieder": [{"rolle": "Spiel", "fortsetzen": True}]},
    ]
    now, left = read_in(HERE, vorlagen=[late, late | {"name": "Tag"}], teams=squads)
    assert left == {}
    assert now.templates == (
        Template("nacht", "Ton", HAIKU, "Horch."),
        Template("Tag", "Ton", HAIKU, "Horch."),
    )
    assert now.squads == (
        Squad("WACHE", (SquadMember("Ton"),)),
        Squad("Tag", (SquadMember("Spiel", resume=True),)),
    )
    [other] = [replace(HERE, squads=(Squad("Tag", (SquadMember("Ton"),)),), templates=())]
    assert read_in(other, teams=squads[:1])[0].squads == (*other.squads, now.squads[0])


def test_the_library_is_put_together() -> None:
    media = {
        "ausgeblendet": ["OUTPUT", "alt"],
        "namen": {"assets\\units": "Einheiten", "docs": "Zettel"},
        "dazu": ["d:/filme", "E:/Klang"],
        "in_ordnung": ["unbenutzt:logo.svg", "doppelt:a.png|b.png"],
    }
    now, left = read_in(HERE, mediathek=media)
    assert now.media.settled == ("doppelt:a.png|b.png", "unbenutzt:logo.svg")
    assert (now.media.hidden, now.media.added) == (("output", "alt"), ("D:/Filme", "E:/Klang"))
    assert (now.media.names, left) == ({"docs": "Zettel", "assets/units": "Einheiten"}, {})
    full = replace(HERE, media=Order(added=tuple(f"E:/{each}" for each in range(MOST_ADDED))))
    now, left = read_in(full, mediathek={"dazu": ["E:/1", "E:/neu"], "ausgeblendet": ["alt"]})
    assert (now.media.added, now.media.hidden) == (full.media.added, ("alt",))
    assert left == {
        "Hafen: Mediathek „E:/neu“": "Mehr als 20 eigene Ordner passen nicht in die Mediathek."
    }


def test_what_does_not_fit_is_named_and_stops_nothing_else() -> None:
    ultra = {"modell": "opus", "aufwand": "ultra"}
    now, left = read_in(
        HERE,
        name="H" * 81,
        wandfarbe="tapete",
        gemeinsame_dateien=["a.md"] * 3 + ["x" * 201],
        modelle={"alle": {"modell": "haiku", "aufwand": "ultra"}, "rollen": {"Ton": ultra}},
        ausstattung={"Regatten": "segel", "Bau": "texte"},
        schlank={"an": "ja", "bleibt": 5, "rollen": {"Ton": 5}},
        nach_der_karte={"art": "immer", "unter": 1_000_001},
        mediathek=5,
        teams=[
            {"name": "Nacht", "mitglieder": [{"rolle": "Ton", "mit": ultra}]},
            {"name": "Leer", "mitglieder": []},
            {"name": "Unklar"},
        ],
        vorlagen=[{"name": "Alt"}, 5, {"name": "", "rolle": "Ton", "mit": ultra, "auftrag": "x"}],
        zustellen={"an": "ja", "zugleich": 21, "woche": 0, "prueft_nicht": [5, "Prüfer"]},
        fernsteuern={"ab": 8},
    )
    assert now == replace(
        HERE,
        outfits={"Musik": Outfit.SOUND, "Bau": Outfit.TEXTS},
        squads=(WATCH, Squad("Nacht", (SquadMember("Ton"),))),
    )
    unfit, option = "Dieser Wert passt hier nicht.", "Diese Möglichkeit gibt es nicht."
    assert left == {
        "Hafen: Name": "Höchstens 80 Zeichen in einer Zeile.",
        "Hafen: Wandfarbe": option,
        "Hafen: Gemeinsame Dateien": "Höchstens 200 Zeichen in einer Zeile.",
        "Hafen: Modell": option,
        "Hafen: Modell „Ton“": option,
        "Hafen: Auf dem Tisch „Regatten“": option,
        "Hafen: Schlanke Sessions": unfit,
        "Hafen: Schlanke Sessions „Ton“": unfit,
        "Hafen: Nach jeder Karte": option,
        "Hafen: Ohne Neustart weitermachen unter": "Es geht jede ganze Zahl von 0 bis 1.000.000.",
        "Hafen: Mediathek": unfit,
        "Hafen: Feste Teams „Nacht“": option,
        "Hafen: Feste Teams „Leer“": left["Hafen: Feste Teams „Leer“"],
        "Hafen: Feste Teams „Unklar“": unfit,
        "Hafen: Vorlagen für den ersten Auftrag „Alt“": unfit,
        "Hafen: Vorlagen für den ersten Auftrag „–“": unfit,
        "Hafen: Nächste Aufgabe von selbst": unfit,
        "Hafen: Zustellen, solange höchstens so viele arbeiten": (
            "Es geht jede ganze Zahl von 1 bis 20."
        ),
        "Hafen: Zustellen bis Wochenlimit": "Es geht jede ganze Zahl von 1 bis 100.",
        "Hafen: Mitprüfen, wenn der Tester nicht kann": unfit,
        "Hafen: fernsteuern": "Diese Einstellung kennt dieses Officorama nicht.",
    }
    assert read_in(HERE, teams=5, vorlagen={}, modelle=[])[1].keys() == {
        "Hafen: Feste Teams",
        "Hafen: Vorlagen für den ersten Auftrag",
        "Hafen: Modell",
    }


def test_another_pc_gets_exactly_what_was_chosen() -> None:
    plain = Office(office_id(FOLDER), "Hafen", FOLDER, wall=WallColour.CLAY)
    for wanted in (HERE, plain):
        [row] = offices_as_json([wanted])
        now, left = read_in(plain, row, fresh=True)
        assert (replace(now, copy=wanted.copy), left) == (wanted, {})
    # Ob gerade Feierabend ist, bleibt hier.
    resting = replace(HERE.dispatch, resting=NOON)
    [home] = offices_as_json([replace(HERE, evening=Evening(NOON, True, {}), dispatch=resting)])
    assert home == offices_as_json([HERE])[0]
    # Auch dass etwas voreingestellt ist, kommt mit.
    [row] = offices_as_json([plain])
    now, _ = read_in(HERE, row)
    assert (now.models.everyone, now.slim.on) == (PRESET, False)
    assert (now.freshness, now.shared_files) == (OfficeFreshness(), None)
    # Was je Rolle gewählt ist, bleibt, solange die Datei die Rolle nicht nennt.
    assert now.dispatch == OfficeDispatch(spared=HERE.dispatch.spared)


def test_when_a_meeting_is_due_comes_along() -> None:
    here = replace(HERE, meetings=Rhythm.TASKS, meeting_after=8)
    [row] = offices_as_json([here])
    assert read_in(HERE, row) == (here, {})
    for wrong in (0, 1001, True, "viele"):
        now, left = read_in(here, meeting="nie", meeting_ab=wrong)
        assert now == here
        assert left == {
            "Hafen: Meeting": "Diese Möglichkeit gibt es nicht.",
            "Hafen: Meeting nach so vielen Aufgaben": "Es geht jede ganze Zahl von 1 bis 1.000.",
        }


def test_the_preset_number_of_tasks_is_no_choice_but_replaces_one() -> None:
    [row] = offices_as_json([HERE])
    assert row["meeting_ab"] == 5
    # Sonst übernähme das Büro die Zahl aus einer alten `ABLAUF.md` nicht mehr.
    assert read_in(HERE, row)[0].meeting_after is None
    assert read_in(replace(HERE, meeting_after=8), row)[0].due == 5
    # Was hier gewählt ist, bleibt gewählt.
    assert read_in(replace(HERE, meeting_after=5), row)[0].meeting_after == 5


ON_PURPOSE: dict[str, str] = {
    "ordner": "jede Zeile nennt ihn",
    "rollen": "bekommt nur ein neues Büro",
    "kopie_ins_projekt": "nur auf Knopfdruck",
    "feierabend": "gilt nur auf dem PC, auf dem er begann",
    "zustellen.ruht_seit": "gehört zum Feierabend",
    "zusammenfuehren.haelt": "gilt nur auf dem PC, auf dem es hält",
    "zusammenfuehren.haelt_bei": "gilt nur auf dem PC, auf dem es hält",
}
"""Was eine Datei mit Absicht nicht ändert (Spec 3.15), je mit dem Grund."""

OTHERWISE: dict[str, object] = {
    "name": "Kai",
    "wandfarbe": "schiefer",
    "gemeinsame_dateien": ["README.md"],
    "sprache": "en",
    "modelle.alle.modell": "haiku",
    "modelle.alle.aufwand": "low",
    "modelle.rollen": {"Ton": {"modell": "haiku", "aufwand": "low"}},
    "ausstattung": {"Ton": "ton"},
    "teams": [{"name": "Tag", "mitglieder": [{"rolle": "Ton"}]}],
    "vorlagen": [
        {
            "name": "Tag",
            "rolle": "Ton",
            "mit": {"modell": "haiku", "aufwand": "low"},
            "auftrag": "Horch.",
        }
    ],
    "schlank.an": True,
    "schlank.bleibt.skills": ["Tag"],
    "schlank.bleibt.plugins": ["Tag"],
    "schlank.bleibt.server": ["Tag"],
    "schlank.bleibt.werkzeuge": ["Tag"],
    "schlank.rollen": {"Ton": {"skills": ["Klang"]}},
    "nach_der_karte.art": "aus",
    "nach_der_karte.unter": 40_500,
    "mediathek.ausgeblendet": ["alt"],
    "mediathek.namen": {"docs": "Zettel"},
    "mediathek.dazu": ["E:/Klang"],
    "mediathek.in_ordnung": ["unbenutzt:logo.svg"],
    "neue_medien": False,
    "macht_weiter": False,
    "stupst_an": True,
    "zusammenfuehren.pruefbefehl": "make",
    "zusammenfuehren.minuten": 20,
    "zusammenfuehren.von_selbst": True,
    "hauptbranch.hinweise": False,
    "hauptbranch.aufholen_ab": 12,
    "zustellen.an": True,
    "zustellen.zugleich": 5,
    "zustellen.woche": 70,
    "zustellen.prueft_nicht": ["Ton"],
    "verbindung.server": "https://nas",
    "verbindung.melden": False,
    "meeting": "woche",
    "meeting_ab": 8,
    "meeting_entscheidet": "leitung",
}
"""Je Schlüssel ein Wert, der nicht voreingestellt ist. Ein neuer Schlüssel gehört hierher."""

BY_HAND = {"zusammenfuehren.pruefbefehl", "zusammenfuehren.von_selbst", "verbindung.server"}
"""Das trägt der Nutzer auf jedem PC selbst ein. Darum kommt es nicht an, sondern wird gemeldet."""


def keys_in(shape: Shape, path: str = "") -> Iterator[str]:
    if isinstance(shape, Record) and path not in ON_PURPOSE:
        for key, field in shape.fields.items():
            yield from keys_in(field, f"{path}.{key}" if path else key)
    else:
        yield path


def test_every_known_key_has_an_example() -> None:
    known = {*keys_in(OFFICE_SHAPE), *(KNOWN - OFFICE_SHAPE.fields.keys())}
    assert known == OTHERWISE.keys() | ON_PURPOSE.keys()


@pytest.mark.parametrize("path", OTHERWISE)
def test_no_known_key_gets_lost_without_a_word(path: str) -> None:
    *above, last = path.split(".")
    row: dict[str, Any] = {last: OTHERWISE[path]}
    for key in reversed(above):
        row = {key: row}
    now, left = read_in(Office(office_id(FOLDER), "Hafen", FOLDER), row)
    [there] = offices_as_json([now])
    arrived: Any = there
    for key in (*above, last):
        arrived = arrived.get(key, {})
    assert (arrived == OTHERWISE[path], bool(left)) == (path not in BY_HAND, path in BY_HAND)


def test_a_server_is_confirmed_on_each_pc_and_never_by_a_file() -> None:
    connected = replace(HERE, connection=OfficeConnection("https://nas", tells=False))
    [row] = offices_as_json([connected])
    assert row["verbindung"] == {"melden": False}
    assert read_in(HERE, row)[0].connection == OfficeConnection(tells=False)
    # Auch eine Datei von Hand ändert nicht, wohin die Anmeldung geht.
    now, left = read_in(connected, verbindung={"server": "https://boese.example", "melden": 5})
    assert now == connected
    assert left == {
        "Hafen: Pull Requests und Prüfungen": (
            "Mit welchem Server ein Büro spricht, bestätigst du auf jedem PC selbst."
        ),
        "Hafen: Pull Requests in „Für dich“": "Dieser Wert passt hier nicht.",
    }


def test_a_check_runs_here_and_is_never_brought_by_a_file() -> None:
    here = replace(HERE, merging=OfficeMerging("make", 20))
    [row] = offices_as_json([here])
    assert row["zusammenfuehren"] == {
        "pruefbefehl": "make",
        "minuten": 20,
        "von_selbst": False,
    }
    assert read_in(here, row) == (here, {})
    now, left = read_in(HERE, row)
    assert now.merging == OfficeMerging("", 20)
    assert left == {
        "Hafen: Prüfbefehl": "Er läuft als Programm auf diesem PC. Den trägst du selbst ein."
    }
    now, left = read_in(here, zusammenfuehren={"pruefbefehl": "", "minuten": 500})
    assert (now, list(left)) == (here, ["Hafen: Zeitlimit des Prüfbefehls"])


def test_how_the_team_keeps_up_comes_along() -> None:
    here = replace(HERE, catching=OfficeCatching(hints=False, after=12))
    [row] = offices_as_json([here])
    assert read_in(HERE, row) == (here, {})
    now, left = read_in(here, hauptbranch={"hinweise": True, "aufholen_ab": 0})
    assert now.catching == OfficeCatching(hints=True, after=12)
    assert list(left) == ["Hafen: Erst aufholen, wenn mehr Commits fehlen als"]


def test_when_there_is_a_meeting_and_who_decides_afterwards_comes_along() -> None:
    here = replace(HERE, meetings=Rhythm.WEEK, lead_decides=True)
    [row] = offices_as_json([here])
    assert read_in(HERE, row) == (here, {})
    now, left = read_in(here, meeting="nie", meeting_entscheidet="alle")
    assert (now, len(left)) == (here, 2)


def test_merging_by_itself_comes_along_but_only_to_a_check_that_is_here() -> None:
    stopped = OfficeMerging("make", 10, alone=True, stop=Stop.BY_HAND, stopped_at=4)
    [row] = offices_as_json([replace(HERE, merging=stopped)])
    assert row["zusammenfuehren"] == {"pruefbefehl": "make", "minuten": 10, "von_selbst": True}
    checked = replace(HERE, merging=OfficeMerging("ninja"))
    assert read_in(checked, row)[0].merging == OfficeMerging("ninja", alone=True)
    now, left = read_in(HERE, row)
    assert now.merging == OfficeMerging()
    assert "Hafen: Geprüftes von selbst zusammenführen" in left


def test_a_role_with_its_own_model_does_not_hide_that_the_others_have_the_preset() -> None:
    roles = {"Grafik": HAIKU}
    [row] = offices_as_json([replace(HERE, models=OfficeModels(PRESET, roles))])
    now, left = read_in(HERE, row)
    assert (now.models.everyone, now.models.roles) == (PRESET, {"Spiel": HAIKU} | roles)
    assert left == {}


@pytest.mark.parametrize(
    "raw",
    [5, {"neueart": ["x"]}, {"skills": "Tag"}, {"skills": ["Tag", 5]}, {"skills": [], "x": 1}],
)
def test_what_stays_on_is_kept_unless_the_file_can_be_understood(raw: object) -> None:
    now, left = read_in(HERE, schlank={"bleibt": raw, "rollen": {"Spiel": raw}})
    assert now == HERE
    unfit = "Dieser Wert passt hier nicht."
    assert left == {
        "Hafen: Schlanke Sessions": unfit,
        "Hafen: Schlanke Sessions „Spiel“": unfit,
    }


@pytest.mark.parametrize("raw", [5, None, [5], [{"name": "ohne Ordner"}], [{"ordner": ""}]])
def test_no_list_of_offices(raw: object) -> None:
    with pytest.raises(UnclearOfficesError):
        brought_from(raw)
