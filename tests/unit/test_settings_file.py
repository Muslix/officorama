"""`einstellungen.json`: was darin stand, bleibt; was niemand versteht, wird nie überschrieben."""

import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.buero.adapters.own_files import Settings
from officorama.buero.domain.freshness import Mode, OfficeFreshness
from officorama.buero.domain.known_settings import (
    BACKUPS,
    BRIGHTNESS,
    GENERAL,
    LANGUAGE,
    MOTION,
    OF_OFFICE,
    RETENTION,
    SOUND,
    TERMINALS,
)
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offices import renamed, with_model
from officorama.buero.domain.readings import Office
from officorama.buero.domain.settings import (
    Choice,
    Elsewhere,
    Folder,
    Kind,
    Line,
    Lines,
    Number,
    Option,
    Switch,
    UnfitValueError,
)
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import Language, catalogues, sentence
from officorama.steuerung.domain.models import ModelChoice
from tests.unit.language import german, said

OLD = {
    "sprache": "en",
    "terminals": "mit_fenster",
    "sicherungen": "E:\\Sicherungen",
    "verbindungen": {"werkbuch": True},
    "bueros": [
        {
            "ordner": "D:\\Hafen",
            "name": "Hafen",
            "wandfarbe": "ton",
            "modelle": {"alle": {"modell": "sonnet", "aufwand": "medium"}, "spaeter": 1},
            "rollen": {"dazu": "unklar", "farben": ["rot"]},
            "vorlagen": [{"name": "Nacht", "spaeter": 1}],
            "nach_der_karte": {"art": "immer", "spaeter": 1},
            "mediathek": {"dazu": ["D:/Filme"], "sortiert": "neu"},
            "zustellen": {"ab": 8},
        }
    ],
}
"""Wie sie vor den Einstellungen dastand, und mit Feldern, die erst ein neueres Officorama kennt."""


@pytest.fixture
def file(tmp_path: Path) -> Path:
    return tmp_path / "einstellungen.json"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(tmp_path)


def write(file: Path, content: object) -> None:
    file.write_text(json.dumps(content), encoding="utf-8")


def read(file: Path) -> Any:
    return json.loads(file.read_text(encoding="utf-8"))


def test_the_old_file_goes_on(settings: Settings, file: Path) -> None:
    write(file, OLD)
    assert settings.chosen(LANGUAGE) == "en"
    assert settings.language() is Language.ENGLISH
    assert settings.chosen(TERMINALS) == "mit_fenster"
    assert not settings.in_background()
    assert settings.chosen(BACKUPS) == settings.backup_folder() == "E:\\Sicherungen"
    assert settings.chosen(BRIGHTNESS) is None
    assert settings.retention() == timedelta(days=30)
    assert (settings.place, settings.adopts, settings.locked()) == (str(file), True, None)
    settings.keep({MOTION: False})
    assert read(file) == OLD | {"bewegung": False}


def test_only_what_differs_is_kept(settings: Settings, file: Path) -> None:
    settings.keep({MOTION: False, SOUND: False, RETENTION: 90, BRIGHTNESS: "dunkel"})
    assert read(file) == {"bewegung": False, "aufbewahrung": 90, "helligkeit": "dunkel"}
    assert settings.retention() == timedelta(days=90)
    settings.keep({MOTION: True, RETENTION: None, BRIGHTNESS: "system"})
    assert read(file) == {}


def test_what_a_newer_office_wrote_stays(settings: Settings, file: Path) -> None:
    write(file, OLD)
    [harbour] = settings.offices()
    settings.change_offices(lambda offices: renamed(offices, harbour.id, "Kai"))
    settings.keep_language(Language.GERMAN)
    [row] = OLD["bueros"]
    assert isinstance(row, dict)
    # Auch „dazu“, das so niemand versteht: Angefasst wird nur, was sich ändert.
    assert read(file) == OLD | {"sprache": "de", "bueros": [row | {"name": "Kai"}]}
    haiku = ModelChoice("haiku", "low")
    settings.change_offices(lambda offices: with_model(offices, harbour.id, None, haiku))
    [now] = read(file)["bueros"]
    assert now["modelle"] == {"alle": {"modell": "haiku", "aufwand": "low"}, "spaeter": 1}

    def plain(office: Office) -> Office:
        return replace(office, models=OfficeModels(), media=office.media.hide("output"))

    settings.change_offices(lambda offices: tuple(map(plain, offices)))
    [now] = read(file)["bueros"]
    assert now["modelle"] == {"spaeter": 1}
    assert now["mediathek"] == {
        "ausgeblendet": ["output"], "dazu": ["D:/Filme"], "sortiert": "neu",
    }  # fmt: skip
    assert now["vorlagen"] == [{"name": "Nacht", "spaeter": 1}]
    assert now["nach_der_karte"] == {"art": "immer", "spaeter": 1}
    assert now["zustellen"] == {"ab": 8}
    alone = OfficeFreshness(Mode.ALONE)
    settings.change_offices(lambda found: tuple(replace(each, freshness=alone) for each in found))
    [now] = read(file)["bueros"]
    assert now["nach_der_karte"] == {"art": "von_selbst", "unter": 80_000, "spaeter": 1}


@pytest.mark.parametrize(
    "content",
    [
        "{kaputt",
        "[1, 2]",
        '{"fassung": 2, "sprache": "de"}',
        '{"fassung": "zwei"}',
        '{"bueros": 5}',
    ],
)
def test_a_file_that_is_newer_or_unclear_is_never_overwritten(
    settings: Settings, file: Path, content: str
) -> None:
    file.write_text(content, encoding="utf-8")
    for change in (
        lambda: settings.keep({MOTION: False}, lambda offices: offices),
        lambda: settings.change_offices(lambda offices: offices),
    ):
        with pytest.raises(SourceError):
            change()
    if "bueros" not in content:
        assert settings.locked() is not None
        with pytest.raises(SourceError):
            settings.keep({MOTION: False})
    assert file.read_text(encoding="utf-8") == content


def test_a_newer_file_still_counts(settings: Settings, file: Path) -> None:
    file.write_text('{"fassung": 2, "sprache": "en", "aufbewahrung": 90}', encoding="utf-8")
    assert settings.language() is Language.ENGLISH
    assert settings.retention() == timedelta(days=90)
    assert "neueres" in said(settings.locked())


@pytest.mark.parametrize("raw", ["{kaputt", '{"aufbewahrung": 3}', '{"aufbewahrung": "lang"}'])
def test_while_the_retention_is_unclear_no_backup_may_go(
    settings: Settings, file: Path, raw: str
) -> None:
    file.write_text(raw, encoding="utf-8")
    assert settings.retention() is None
    assert settings.chosen(RETENTION) is None


def test_two_windows_at_once_lose_nothing(settings: Settings, file: Path, tmp_path: Path) -> None:
    settings.change_offices(lambda _: (Office("", "Hafen", "D:\\Hafen"),))
    [harbour] = settings.offices()
    changes = [
        lambda: settings.keep({MOTION: False}),
        lambda: settings.keep({SOUND: True}),
        lambda: settings.keep({RETENTION: 60}),
        lambda: settings.change_offices(lambda all_: renamed(all_, harbour.id, "Kai")),
    ]
    with ThreadPoolExecutor(8) as pool:
        for each in [pool.submit(change) for change in changes * 10]:
            each.result()
    now = read(file)
    assert (now["bewegung"], now["ton"], now["aufbewahrung"]) == (False, True, 60)
    assert now["bueros"][0]["name"] == "Kai"
    assert [path.name for path in tmp_path.iterdir()] == [file.name]


def test_breaking_off_leaves_the_old_file(settings: Settings, file: Path) -> None:
    write(file, OLD)

    def broken(_: object) -> tuple[Office, ...]:
        raise RuntimeError

    with pytest.raises(RuntimeError):
        settings.keep({MOTION: False}, broken)
    assert read(file) == OLD


CHOICE = Choice((Option("a", "A"),), lambda text: text.startswith("claude-"))
DAYS = Number(7, 365, sentence("setting.days"))


@pytest.mark.parametrize(
    ("kind", "good", "kept"),
    [
        (Switch(), True, True),
        (CHOICE, "a", "a"),
        (CHOICE, "claude-x", "claude-x"),
        (DAYS, 7, 7),
        (DAYS, 365, 365),
        (Line(5), "  Hafen ", "Hafen"),
        (Lines(2, 5), ["a", " b ", "", "a"], ("a", "b")),
        (Folder(), ' "E:\\Häfen" ', "E:\\Häfen"),
    ],
)
def test_what_fits(kind: Kind, good: object, kept: object) -> None:
    assert kind.check(good) == kept


@pytest.mark.parametrize(
    ("kind", "bad"),
    [
        (Switch(), 1),
        (Switch(), "an"),
        (CHOICE, "b"),
        (CHOICE, ["a"]),
        (DAYS, 6),
        (DAYS, 366),
        (DAYS, 30.5),
        (DAYS, True),
        (DAYS, "30"),
        (Line(5), "Häfen!"),
        (Line(5), "a\nb"),
        (Line(5), None),
        (Lines(2, 5), "a"),
        (Lines(2, 5), [1]),
        (Lines(2, 5), ["a", "b", "c"]),
        (Folder(), ' "" '),
        (Folder(), 5),
        (Elsewhere("crew"), "a"),
    ],
)
def test_what_does_not_fit_is_said_in_a_sentence(kind: Kind, bad: object) -> None:
    with pytest.raises(UnfitValueError) as refused:
        kind.check(bad)
    assert said(refused.value.why).endswith(".")


def test_every_setting_says_what_it_does_in_both_languages() -> None:
    everything = [*GENERAL, *(each.setting for each in OF_OFFICE)]
    assert len({each.key for each in GENERAL}) == len(GENERAL)
    assert len({each.key for each in OF_OFFICE}) == len(OF_OFFICE)
    for setting in everything:
        assert german(setting.explains).endswith("."), setting.key
        assert setting.default is None or setting.kind.check(setting.default) == setting.default
        for language in Language:
            assert catalogues().say(setting.name, language), setting.key
