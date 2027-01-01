"""Was das Büro selbst schreibt: Einstellungen und wen es kennt."""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path

import pytest

from officorama.buero.adapters import own_files
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.own_files import DayEndsFile, PeopleFile, PlacesFile, Settings
from officorama.buero.domain.acquaintance import Acquaintance
from officorama.buero.domain.crew import Added, Change, OfficeRoles
from officorama.buero.domain.day_end import DayEnd, Finished, Ran, Step
from officorama.buero.domain.dispatch import OfficeDispatch
from officorama.buero.domain.evening import MORE, Evening, MeetingStage, Told
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offices import opened, with_model, with_outfit
from officorama.buero.domain.outfits import Outfit
from officorama.buero.domain.readings import Desk, Fresh, Office, Offices, Relief, WallColour
from officorama.buero.domain.slimming import OfficeSlim
from officorama.buero.ports.sources import SourceError
from officorama.shared.office import office_id
from officorama.steuerung.domain.models import PRESET, ModelChoice
from officorama.steuerung.domain.slim import Extra, Kind
from officorama.team.domain.team import Job
from tests.unit.offices import NOON
from tests.unit.proposing import proposing

PERSON = Acquaintance(
    id="p1",
    sessions=("s-1", "s-2"),
    process=(7, 134428314832012745),
    name="Käthe",
    office="hafen",
    seen=date(2026, 12, 28),
    chosen_role="Ton und Musik",
    desk=Desk.FREE_2,
    seated_as="Ton und Musik",
)


@pytest.fixture
def file(tmp_path: Path) -> Path:
    return tmp_path / "einstellungen.json"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(tmp_path)


def test_at_first_there_is_no_office(tmp_path: Path) -> None:
    assert Settings(tmp_path / "fehlt").offices() == ()


def test_saved_offices_come_back_and_other_settings_stay(settings: Settings, file: Path) -> None:
    file.write_text('{"modelle": {"Spiel": "opus"}}', encoding="utf-8")
    office = Office("egal", "Mein Hafen", "E:\\Häfen\\Hafen 1", wall=WallColour.CLAY)
    settings.change_offices(lambda _: (office,))
    [saved] = settings.offices()
    assert saved == replace(office, id=office_id(office.folder))
    assert json.loads(file.read_text(encoding="utf-8")) == {
        "modelle": {"Spiel": "opus"},
        "bueros": [{"ordner": "E:\\Häfen\\Hafen 1", "name": "Mein Hafen", "wandfarbe": "ton"}],
    }
    settings.change_offices(lambda _: ())
    assert settings.offices() == ()
    assert [path.name for path in file.parent.iterdir()] == [file.name]


SONNET, HAIKU = ModelChoice("sonnet", "medium"), ModelChoice("haiku", "low")


def test_the_models_of_an_office_come_back(settings: Settings, file: Path) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"), Office("", "T", "D:\\T")))
    [harbour, _] = settings.offices()
    assert harbour.models == OfficeModels()

    def choose(role: str | None, choice: ModelChoice) -> dict[str, object]:
        settings.change_offices(lambda offices: with_model(offices, harbour.id, role, choice))
        [first, second] = json.loads(file.read_text(encoding="utf-8"))["bueros"]
        assert "modelle" not in second  # Jedes Büro hat seine eigene Wahl.
        return first.get("modelle", {})

    sonnet = {"modell": "sonnet", "aufwand": "medium"}
    assert choose("Ton und Musik", SONNET) == {"rollen": {"Ton und Musik": sonnet}}
    choose("spiel", HAIKU)
    models = settings.offices()[0].models
    assert [models.of(role) for role in ("Spiel", "Ton und Musik", "Grafik", None)] == [
        HAIKU, SONNET, PRESET, PRESET,
    ]  # fmt: skip
    assert choose(None, SONNET) == {"alle": sonnet}  # Auch wer etwas Eigenes hatte.
    models = settings.offices()[0].models
    assert [models.of(role) for role in ("Spiel", None)] == [SONNET, SONNET]
    choose("Spiel", PRESET)
    assert settings.offices()[0].models.of("Spiel") == PRESET
    assert choose("Spiel", SONNET) == {"alle": sonnet}  # Wie alle: dann ist es keine eigene.
    assert choose(None, PRESET) == {}


@pytest.mark.parametrize(
    "models",
    [
        5,
        {"rollen": 5},
        {"alle": "opus", "rollen": {"Spiel": {"modell": "opus"}}},
        {"alle": {"modell": "claude 2", "aufwand": "low"}},
        {"rollen": {"Spiel": {"modell": "opus", "aufwand": "ultra"}}},
    ],
)
def test_a_model_nobody_understands_costs_only_the_choice(
    settings: Settings, file: Path, models: object
) -> None:
    entries = [{"ordner": "D:\\Hafen", "modelle": models}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    [office] = settings.offices()
    assert office.models == OfficeModels()


def test_what_stands_on_a_desk_comes_back(settings: Settings, file: Path) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"), Office("", "T", "D:\\T")))
    [harbour, _] = settings.offices()

    def choose(role: str, outfit: Outfit | None) -> list[object]:
        settings.change_offices(lambda offices: with_outfit(offices, harbour.id, role, outfit))
        entries = json.loads(file.read_text(encoding="utf-8"))["bueros"]
        return [entry.get("ausstattung") for entry in entries]

    assert choose("Regatten", Outfit.TEXTS) == [{"Regatten": "texte"}, None]
    assert choose(" Bau  halle ", Outfit.SOUND) == [
        {"Regatten": "texte", "Bau halle": "ton"},
        None,
    ]
    assert settings.offices()[0].outfits == {"Regatten": Outfit.TEXTS, "Bau halle": Outfit.SOUND}
    assert choose("Bau halle", None) == [{"Regatten": "texte"}, None]
    assert choose("Regatten", None) == [None, None]


@pytest.mark.parametrize("outfits", [5, ["texte"], {"Regatten": 5}])
def test_an_outfit_nobody_understands_leaves_the_desk_plain(
    settings: Settings, file: Path, outfits: object
) -> None:
    entries = [{"ordner": "D:\\Hafen", "ausstattung": outfits}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    assert settings.offices()[0].outfits == {}


def test_one_unknown_outfit_does_not_cost_the_others(settings: Settings, file: Path) -> None:
    entries = [{"ordner": "D:\\Hafen", "ausstattung": {"Regatten": "segel", "Bau": "ton"}}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    assert settings.offices()[0].outfits == {"Bau": Outfit.SOUND}


def test_the_places_come_back_and_nonsense_starts_anew(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    file = PlacesFile(tmp_path)
    assert file.load() == {}
    places = {"hafen": {"Leitung": Desk.LEAD, "Ton und Musik": Desk.FREE_1}}
    file.save(places)
    assert PlacesFile(tmp_path).load() == places
    (tmp_path / "plaetze.json").write_text('{"hafen": {"Ton": "balkon"}}', encoding="utf-8")
    assert file.load() == {}
    assert "plaetze.json" in caplog.text


def test_what_happens_after_a_card_comes_back(settings: Settings, file: Path) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"),))
    chosen = OfficeFreshness(Mode.ALONE, 120_000)
    settings.change_offices(lambda offices: (replace(offices[0], freshness=chosen),))
    assert settings.offices()[0].freshness == chosen
    [entry] = json.loads(file.read_text(encoding="utf-8"))["bueros"]
    assert entry["nach_der_karte"] == {"art": "von_selbst", "unter": 120_000}


@pytest.mark.parametrize("raw", [5, {"art": "immer"}, {"art": "von_selbst", "unter": -1}])
def test_what_nobody_understands_never_starts_anything_alone(
    settings: Settings, file: Path, raw: object
) -> None:
    entries = [{"ordner": "D:\\Hafen", "nach_der_karte": raw}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    assert settings.offices()[0].freshness == OfficeFreshness()


TOLD = {
    "spiel": Told(NOON, NOON + MORE, "Mach fertig", NOON, "b-1", hurried=True),
    "grafik": Told(NOON, NOON + MORE, without=True, gone=True, heard=True),
}


@pytest.mark.parametrize(
    "evening",
    [Evening(NOON, True, TOLD), Evening(NOON, False, TOLD, over=NOON, stays=("grafik",))],
)
def test_an_evening_goes_on_after_a_restart(settings: Settings, evening: Evening) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen", evening=evening),))
    assert settings.offices()[0].evening == evening
    settings.change_offices(lambda offices: (replace(offices[0], evening=None),))
    assert settings.offices()[0].evening is None


@pytest.mark.parametrize("raw", [5, {}, {"seit": "gestern", "nach_hause": True, "personen": {}}])
def test_an_evening_nobody_understands_sends_nobody_home(
    settings: Settings, file: Path, raw: object
) -> None:
    entries = [{"ordner": "D:\\Hafen", "feierabend": raw}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    [office] = settings.offices()
    assert (office.name, office.evening) == ("Hafen", None)


def test_after_a_card_each_half_of_the_choice_counts_for_itself(
    settings: Settings, file: Path
) -> None:
    def written(raw: object) -> OfficeFreshness:
        entries = [{"ordner": "D:\\Hafen", "nach_der_karte": raw}]
        file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
        return settings.offices()[0].freshness

    assert written({"art": "aus", "unter": "viel"}) == OfficeFreshness(Mode.OFF)
    newer = written({"art": "spaeter", "unter": 50_000})
    assert newer == OfficeFreshness(Mode.ASK, 50_000)
    wider = replace(newer, small=70_000)
    settings.change_offices(lambda offices: (replace(offices[0], freshness=wider),))
    [entry] = json.loads(file.read_text(encoding="utf-8"))["bueros"]
    assert entry["nach_der_karte"] == {"art": "spaeter", "unter": 70_000}


def test_what_stays_on_in_an_office_comes_back(settings: Settings, file: Path) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"),))

    def choose(slim: OfficeSlim) -> object:
        settings.change_offices(lambda offices: (replace(offices[0], slim=slim),))
        assert settings.offices()[0].slim == slim
        return json.loads(file.read_text(encoding="utf-8"))["bueros"][0].get("schlank")

    kept = frozenset({Extra(Kind.PLUGIN, "karten@laden"), Extra(Kind.TOOL, "helfer")})
    everybody = {"plugins": ["karten@laden"], "werkzeuge": ["helfer"]}
    assert choose(OfficeSlim(True, kept)) == {"an": True, "bleibt": everybody}
    # Abgeschaltet bleibt die Auswahl stehen.
    grafik = {"Grafik": frozenset({Extra(Kind.SERVER, "blender")})}
    assert choose(OfficeSlim(False, kept, grafik)) == {
        "an": False,
        "bleibt": everybody,
        "rollen": {"Grafik": {"server": ["blender"]}},
    }
    assert choose(OfficeSlim()) is None


@pytest.mark.parametrize(
    ("raw", "slim"),
    [
        (5, OfficeSlim()),
        ({"rollen": 5}, OfficeSlim()),
        ({"an": "ja"}, OfficeSlim()),
        ({"an": True, "bleibt": 5, "rollen": {"Grafik": {"server": "blender"}}}, OfficeSlim(True)),
        (
            {"an": True, "bleibt": {"server": ["blender", 5], "neues": ["x"]}},
            OfficeSlim(True, frozenset({Extra(Kind.SERVER, "blender")})),
        ),
    ],
)
def test_a_choice_nobody_understands_costs_no_office(
    settings: Settings, file: Path, raw: object, slim: OfficeSlim
) -> None:
    office = {"ordner": "D:\\Hafen", "name": "Hafen", "schlank": raw}
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"bueros": [office]}), encoding="utf-8")
    assert settings.offices()[0].slim == slim


def test_how_cards_are_delivered_comes_back(settings: Settings, file: Path) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"),))

    def choose(dispatch: OfficeDispatch) -> object:
        settings.change_offices(lambda offices: (replace(offices[0], dispatch=dispatch),))
        assert settings.offices()[0].dispatch == dispatch
        return json.loads(file.read_text(encoding="utf-8"))["bueros"][0].get("zustellen")

    assert choose(OfficeDispatch(on=True)) == {"an": True, "zugleich": 4, "woche": 90}
    resting = datetime(2026, 12, 28, 18, tzinfo=UTC)
    assert choose(OfficeDispatch(True, 2, 80, resting)) == {
        "an": True,
        "zugleich": 2,
        "woche": 80,
        "ruht_seit": "2026-12-28T18:00:00+00:00",
    }
    spared = OfficeDispatch(spared=frozenset({"Ton", "Grafik"}))
    assert choose(spared) == {
        "an": False,
        "zugleich": 4,
        "woche": 90,
        "prueft_nicht": ["Grafik", "Ton"],
    }
    assert choose(OfficeDispatch()) is None


@pytest.mark.parametrize(
    "raw", [5, {"an": "ja"}, {"an": True, "zugleich": 0}, {"an": True, "ruht_seit": "gestern"}]
)
def test_what_nobody_understands_delivers_nothing(
    settings: Settings, file: Path, raw: object
) -> None:
    office = {"ordner": "D:\\Hafen", "name": "Hafen", "zustellen": raw}
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"bueros": [office]}), encoding="utf-8")
    assert settings.offices()[0].dispatch == OfficeDispatch()


def test_a_role_nobody_understands_is_not_spared(settings: Settings, file: Path) -> None:
    chosen = {"an": True, "prueft_nicht": ["Ton", 5, None]}
    office = {"ordner": "D:\\Hafen", "name": "Hafen", "zustellen": chosen}
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(json.dumps({"bueros": [office]}), encoding="utf-8")
    assert settings.offices()[0].dispatch == OfficeDispatch(True, spared=frozenset({"Ton"}))


def test_the_roles_of_an_office_come_back(settings: Settings, file: Path) -> None:
    roles = OfficeRoles(
        own=(Job("Leitung", ""), Job("Ton", "macht Klänge")),
        added=(Added("Licht", "leuchtet"),),
        changed=(Change("Spiel", "Bau", "baut", "macht das Spiel"),),
        hidden=("Grafik",),
    )
    office = Office("", "Hafen", "D:\\Hafen", roles=roles)
    settings.change_offices(lambda _: (office, Office("", "T", "D:\\T")))
    [harbour, other] = settings.offices()
    assert (harbour.roles, other.roles) == (roles, OfficeRoles())
    [saved, plain] = json.loads(file.read_text(encoding="utf-8"))["bueros"]
    assert "rollen" not in plain
    assert saved["rollen"] == {
        "eigene": [
            {"rolle": "Leitung", "aufgabe": ""},
            {"rolle": "Ton", "aufgabe": "macht Klänge"},
        ],
        "dazu": [{"rolle": "Licht", "aufgabe": "leuchtet"}],
        "geaendert": [
            {"rolle": "Spiel", "neu": "Bau", "aufgabe": "baut", "bisher": "macht das Spiel"}
        ],
        "ausgeblendet": ["Grafik"],
    }


@pytest.mark.parametrize(
    "roles",
    [
        5,
        {"eigene": 5},
        {"eigene": [5, {"rolle": "Ton; del"}, {}], "ausgeblendet": [5]},
        {"dazu": [{"aufgabe": "ohne Namen"}, {"rolle": "Ton; del"}]},
        {"geaendert": [{"rolle": "Ton"}, {"rolle": "Ton", "neu": "$(calc)"}]},
    ],
)
def test_a_role_nobody_understands_does_not_count(
    settings: Settings, file: Path, roles: object
) -> None:
    entries = [{"ordner": "D:\\Hafen", "rollen": roles}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    [office] = settings.offices()
    assert office.roles == OfficeRoles()


def test_a_list_written_by_hand_is_enough(settings: Settings, file: Path) -> None:
    entries = [
        {"ordner": "E:/Projekte/Hafen"},
        {"ordner": "e:\\projekte\\hafen\\", "name": "Derselbe"},
        {"ordner": "D:\\", "name": ""},
    ]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8-sig")
    offices = settings.offices()
    assert [office.name for office in offices] == ["Hafen", "D:\\"]
    assert len({office.id for office in offices}) == 2


def test_the_files_everybody_changes_are_kept_as_the_user_wrote_them(
    settings: Settings, file: Path
) -> None:
    file.write_text(
        """{"bueros": [{"ordner": "D:/Eins", "gemeinsame_dateien": ["docs/", "*.lock"]},
        {"ordner": "D:/Zwei", "gemeinsame_dateien": []}, {"ordner": "D:/Drei"}]}""",
        encoding="utf-8",
    )
    assert [office.shared_files for office in settings.offices()] == [("docs/", "*.lock"), (), None]
    settings.change_offices(lambda offices: offices)
    saved = json.loads(file.read_text(encoding="utf-8"))["bueros"]
    assert [entry.get("gemeinsame_dateien") for entry in saved] == [["docs/", "*.lock"], [], None]


@pytest.mark.parametrize(
    ("written", "understood"),
    [("docs/", ("docs/",)), (["docs/", 5], None), ({"docs/": True}, None), (7, None)],
)
def test_a_slip_in_the_shared_files_costs_no_office(
    settings: Settings, file: Path, written: object, understood: tuple[str, ...] | None
) -> None:
    entries = [{"ordner": "D:/Eins", "gemeinsame_dateien": written}, {"ordner": "D:/Zwei"}]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    assert [office.shared_files for office in settings.offices()] == [understood, None]
    settings.change_offices(lambda offices: offices)
    saved = json.loads(file.read_text(encoding="utf-8"))["bueros"]
    assert saved[0]["gemeinsame_dateien"] == written  # Damit er es noch berichtigen kann.


def test_models_and_shared_files_of_one_office_do_not_push_each_other_out(
    settings: Settings, file: Path
) -> None:
    models = '{"rollen": {"Spiel": {"modell": "sonnet", "aufwand": "medium"}}}'
    file.write_text(
        '{"bueros": [{"ordner": "D:/Eins", "gemeinsame_dateien": ["docs/"], '
        f'"modelle": {models}}}]}}',
        encoding="utf-8",
    )
    settings.change_offices(lambda offices: offices)
    [saved] = json.loads(file.read_text(encoding="utf-8"))["bueros"]
    assert saved["gemeinsame_dateien"] == ["docs/"]
    assert saved["modelle"] == json.loads(models)


def test_terminals_start_in_the_background_until_the_user_wants_windows(
    settings: Settings, file: Path
) -> None:
    assert settings.in_background()
    settings.keep_in_background(False)
    assert not settings.in_background()
    settings.keep_in_background(True)
    assert (settings.in_background(), json.loads(file.read_text(encoding="utf-8"))) == (True, {})
    # Was niemand versteht, hält keinen Start auf und wird nicht überschrieben.
    file.write_text("{", encoding="utf-8")
    assert settings.in_background()
    with pytest.raises(SourceError):
        settings.keep_in_background(False)
    assert file.read_text(encoding="utf-8") == "{"


def test_every_office_gets_its_own_wall(settings: Settings, file: Path) -> None:
    entries = [
        {"ordner": "D:\\Eins"},
        {"ordner": "D:\\Zwei", "wandfarbe": "salbei"},
        {"ordner": "D:\\Drei", "wandfarbe": "rosa"},
    ]
    file.write_text(json.dumps({"bueros": entries}), encoding="utf-8")
    walls = [office.wall for office in settings.offices()]
    assert walls == [WallColour.CLAY, WallColour.SAGE, WallColour.SKY]


def test_two_changes_at_once_are_both_kept(settings: Settings) -> None:
    def open_office(number: int) -> None:
        def change(offices: Offices) -> Offices:
            return opened(offices, Office("", f"Büro {number}", f"D:\\{number}"))[0]

        settings.change_offices(change)

    with ThreadPoolExecutor(8) as threads:
        list(threads.map(open_office, range(24)))
    assert {office.name for office in settings.offices()} == {f"Büro {n}" for n in range(24)}


@pytest.mark.parametrize(
    ("content", "complaint"),
    [
        ("{", "einstellungen.json ist nicht verständlich"),
        ("[]", "einstellungen.json ist nicht verständlich"),
        ('{"bueros": 5}', "„bueros“ in einstellungen.json ist nicht verständlich"),
        ('{"bueros": [{"name": "x"}]}', "„bueros“ in einstellungen.json ist nicht verständlich"),
    ],
)
def test_settings_nobody_understands_are_reported(
    settings: Settings, file: Path, content: str, complaint: str
) -> None:
    file.write_text(content, encoding="utf-8")
    with pytest.raises(SourceError, match=complaint):
        settings.offices()


def test_settings_nobody_understands_are_never_overwritten(settings: Settings, file: Path) -> None:
    file.write_text('{"bueros": [', encoding="utf-8")
    with pytest.raises(SourceError):
        settings.change_offices(lambda _: ())
    assert file.read_text(encoding="utf-8") == '{"bueros": ['


def test_a_locked_file_is_reported(settings: Settings, file: Path) -> None:
    file.mkdir()
    with pytest.raises(SourceError, match="nicht lesbar"):
        settings.offices()


def test_an_interrupted_save_leaves_the_old_file(
    settings: Settings, file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings.change_offices(lambda _: (Office("a", "A", "D:\\A"),))

    def broken(_source: object, _target: object) -> None:
        raise PermissionError

    monkeypatch.setattr(os, "replace", broken)
    with pytest.raises(PermissionError):
        settings.change_offices(lambda _: ())
    assert [office.name for office in settings.offices()] == ["A"]


def test_an_office_without_its_folder_stays_and_is_marked(settings: Settings, file: Path) -> None:
    there, gone = file.parent / "da", file.parent / "weg"
    there.mkdir()
    both = (Office("", "Da", str(there)), Office("", "Weg", str(gone)))
    settings.change_offices(lambda _: both)
    offices = AttachedOffices(settings, Folders(), proposing())
    assert [office.found for office in offices.current()] == [True, True]  # noch nicht nachgesehen
    assert [office.found for office in offices.read().value] == [True, False]
    assert offices.current() == offices.read().value
    gone.mkdir()
    assert [office.found for office in offices.read().value] == [True, True]


def test_while_the_settings_are_broken_the_last_offices_stay(
    settings: Settings, file: Path
) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"),))
    offices = AttachedOffices(settings, Folders(), proposing())
    before = offices.read().value
    file.write_text("{", encoding="utf-8")
    with pytest.raises(SourceError):
        offices.read()
    assert offices.current() == before


def test_people_come_back_as_they_were(tmp_path: Path) -> None:
    file = PeopleFile(tmp_path / "neu")
    assert file.load() == ()
    # Eine zweite, für die gerade eine frische Sitzung weitermacht.
    relief = Relief(NOON, "000001-5", "Spiel", relieved=NOON)
    fresh = Fresh(NOON, 14, NOON, "s-1", "b-1", 210_000, 18)
    people = (PERSON, replace(PERSON, id="p2", relief=relief, fresh=fresh))
    file.save(people)
    assert PeopleFile(tmp_path / "neu").load() == people


def test_people_saved_before_there_was_a_handover_come_back_too(tmp_path: Path) -> None:
    file = PeopleFile(tmp_path)
    file.save((PERSON,))
    path = tmp_path / "personen.json"
    [person] = json.loads(path.read_text(encoding="utf-8"))
    del person["relief"], person["fresh"]
    path.write_text(json.dumps([person]), encoding="utf-8")
    assert file.load() == (PERSON,)


def test_people_nobody_understands_are_put_aside(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "personen.json").write_text('[{"id": 5}]', encoding="utf-8")
    file = PeopleFile(tmp_path)
    assert file.load() == ()
    assert "personen.defekt.json" in caplog.text
    assert (tmp_path / "personen.defekt.json").read_text(encoding="utf-8") == '[{"id": 5}]'
    file.save((PERSON,))
    assert file.load() == (PERSON,)


@pytest.mark.parametrize("refusals", [1, own_files.ATTEMPTS, own_files.ATTEMPTS + 1])
def test_a_file_somebody_is_reading_is_replaced_a_moment_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refusals: int
) -> None:
    """So ist es unter Windows, wenn eine Sitzung nachsieht, wer sie am Board ist."""
    file, tries, really = PeopleFile(tmp_path), iter(range(refusals)), os.replace
    waited: list[float] = []

    def busy(draft: Path, path: Path) -> None:
        if next(tries, None) is not None:
            raise PermissionError
        really(draft, path)

    monkeypatch.setattr(os, "replace", busy)
    monkeypatch.setattr(own_files.time, "sleep", waited.append)
    if refusals > own_files.ATTEMPTS:
        with pytest.raises(PermissionError):
            file.save(())
    else:
        file.save(())
        assert file.load() == ()
        assert (tmp_path / own_files.PEOPLE).exists()
    assert len(waited) == min(refusals, own_files.ATTEMPTS)


def test_the_end_of_each_day_comes_back(tmp_path: Path) -> None:
    file = DayEndsFile(tmp_path)
    assert file.load() == {}
    end = DayEnd(
        date(2026, 12, 28),
        NOON,
        NOON,
        complete=True,
        done=(Finished(NOON, "Der Kran hält", None),),
        steps=(
            Step(
                "spiel",
                "Kräne",
                "Spiel",
                "14 Kran",
                "50 Kisten",
                NOON,
                owes=True,
                ran=Ran("neu-1", None),
            ),
        ),
        questions=("Ja?",),
        meeting=MeetingStage.HELD,
        change="Kürzer.",
        running=("Godot",),
        spent=5,
    )
    ends = {"hafen": (DayEnd(date(2026, 12, 27), NOON, NOON), end)}
    file.save(ends)
    assert DayEndsFile(tmp_path).load() == ends


def test_a_page_from_before_the_models_can_still_be_read(tmp_path: Path) -> None:
    step = '{"person": "spiel", "name": "Kräne", "role": "Spiel", "hired": false}'
    day = f'{{"day": "2026-12-28", "begun": "{NOON}", "at": "{NOON}", "steps": [{step}]}}'
    (tmp_path / own_files.DAY_ENDS).write_text(f'{{"hafen": [{day}]}}', encoding="utf-8")
    [end] = DayEndsFile(tmp_path).load()["hafen"]
    assert end.steps == (Step("spiel", "Kräne", "Spiel"),)


def test_days_nobody_understands_are_put_aside(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / own_files.DAY_ENDS).write_text('{"hafen": 5}', encoding="utf-8")
    assert DayEndsFile(tmp_path).load() == {}
    assert "tagesabschluss.defekt.json" in caplog.text
    aside = tmp_path / "tagesabschluss.defekt.json"
    assert aside.read_text(encoding="utf-8") == '{"hafen": 5}'
