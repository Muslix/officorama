"""Texte in zwei Sprachen und welche davon gerade gilt (ADR 0024)."""

import asyncio
import json
import threading
from dataclasses import replace
from pathlib import Path

import httpx2
import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.adapters.own_files import Settings
from officorama.buero.adapters.own_language import OwnLanguage
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.speech import Speech
from officorama.buero.domain.events import Arrival
from officorama.buero.domain.readings import Condition
from officorama.buero.ports.language import LanguageMemory
from officorama.shared.language import Catalogues, Language, Sentence, language_of, sentence
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import messages, running

DE, EN = Language.GERMAN, Language.ENGLISH
CATALOGUES = Catalogues(
    {
        DE: {
            "files": {"one": "eine Datei", "other": "{count} Dateien"},
            "hello": "Hallo {name}",
            "only_german": "Nur hier, {name}",
            "wrong_placeholder": "{name} geht",
            "half_plural": {"one": "einer", "other": "{count} Leute"},
            "team": "Das Team",
        },
        EN: {
            "files": {"one": "one file", "other": "{count} files"},
            "hello": "Hello {name}",
            "wrong_placeholder": "{nmae} leaves",
            "half_plural": {"one": "one"},
            "team": "The team",
        },
    }
)


@pytest.mark.parametrize(
    ("count", "german", "english"),
    [
        (0, "0 Dateien", "0 files"),
        (1, "eine Datei", "one file"),
        (2, "2 Dateien", "2 files"),
        (12345, "12.345 Dateien", "12,345 files"),
    ],
)
def test_one_and_many_in_the_numbers_of_each_language(
    count: int, german: str, english: str
) -> None:
    files = sentence("files", count=count)
    assert (CATALOGUES.say(files, DE), CATALOGUES.say(files, EN)) == (german, english)


@pytest.mark.parametrize(
    ("wanted", "text"),
    [
        (sentence("only_german", name="Kai"), "Nur hier, Kai"),
        (sentence("wrong_placeholder", name="Kai"), "Kai geht"),
        (sentence("half_plural", count=3), "3 Leute"),
        (sentence("hello"), "Hallo –"),
        (sentence("nowhere"), ""),
    ],
)
def test_what_does_not_fit_is_said_in_german_and_never_as_a_key(
    wanted: Sentence, text: str
) -> None:
    assert CATALOGUES.say(wanted, EN) == text


def test_what_people_wrote_stays_as_it_is() -> None:
    assert CATALOGUES.say(sentence("hello", name="{count} <b>Übergabe</b>"), EN) == (
        "Hello {count} <b>Übergabe</b>"
    )


def test_a_sentence_inside_another_speaks_the_same_language() -> None:
    assert CATALOGUES.say(sentence("hello", name=sentence("team")), EN) == "Hello The team"


@pytest.mark.parametrize(
    ("tag", "language"),
    [("de_DE", DE), ("de-AT", DE), ("DE", DE), ("en_US", EN), ("den_CA", EN), ("", EN)],
)
def test_whoever_does_not_read_german_reads_english(tag: str, language: Language) -> None:
    assert language_of(tag) is language


def test_at_first_windows_decides_and_then_the_user(tmp_path: Path) -> None:
    file = tmp_path / "einstellungen.json"
    file.write_text('{"bueros": [], "sprache": "klingonisch"}', encoding="utf-8")
    german = OwnLanguage(Settings(tmp_path), lambda: "de_DE")
    assert (german.language(), OwnLanguage(Settings(tmp_path), lambda: "").language()) == (DE, EN)
    german.remember(EN)
    assert OwnLanguage(Settings(tmp_path), lambda: "de_DE").language() is EN
    assert json.loads(file.read_text(encoding="utf-8")) == {"bueros": [], "sprache": "en"}


def test_broken_settings_are_never_overwritten(tmp_path: Path) -> None:
    file = tmp_path / "einstellungen.json"
    file.write_text("{kaputt", encoding="utf-8")
    sources = replace(not_connected(), language=OwnLanguage(Settings(tmp_path), lambda: "de_DE"))
    with running(Building(sources, lambda: NOON)) as (client, _, _):
        answer = say(client, "en")
        assert (answer.status_code, answer.json()["detail"]) == (
            503,
            "The language is set for now, but could not be remembered.",
        )
        assert '<html lang="en">' in client.get("/").text
    assert file.read_text(encoding="utf-8") == "{kaputt"


def say(client: httpx2.Client, language: str) -> httpx2.Response:
    token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
    headers = {"Origin": "http://127.0.0.1:0", "X-Officorama-Kennzeichen": token}
    return client.post("/api/sprache", json={"sprache": language}, headers=headers)


def test_the_page_and_the_reasons_of_the_light_change_together() -> None:
    def reasons() -> str:
        state = client.get("/api/stand").json()
        return " ".join(row["grund"] for row in state["feierabend"]["offen"])

    with running(Building(*demo(standing_at=62))) as (client, _, _):
        assert '<html lang="de">' in client.get("/").text
        assert "arbeitet noch." in reasons()
        assert say(client, "en").status_code == 200
        assert '<html lang="en">' in client.get("/").text
        assert "is still working." in reasons()
        assert "arbeitet noch." not in reasons()
        assert say(client, "fr").status_code == 422
        assert say(client, "de").status_code == 200
        assert "arbeitet noch." in reasons()


def test_an_open_page_hears_the_new_language_without_waiting_for_news() -> None:
    """Sonst käme der Stand erst nach zehn Sekunden wieder."""
    world = FakeWorld()
    world.people.answer = (person(condition=Condition.WORKING),)
    building = Building(world.sources(), lambda: NOON, Pace(publish=0.01))
    with running(building) as (client, _, _), client.stream("GET", "/api/strom") as stream:
        news = messages(stream.iter_lines())
        world.people.events = [Arrival("hafen", NOON, "p1")]
        assert next(name for name, _ in news if name == "ereignis")
        say(client, "en")
        reasons = next(str(data["feierabend"]) for name, data in news if name == "stand")
        assert "Sitzung p1 is still working." in reasons


def test_of_two_quick_clicks_the_last_one_is_remembered() -> None:
    first_saves, second_chosen = threading.Event(), threading.Event()

    class Slow(LanguageMemory):
        kept: Language = DE

        def language(self) -> Language:
            return DE

        def at_first(self) -> Language:
            return DE

        def remember(self, language: Language) -> None:
            first_saves.set()
            assert second_chosen.wait(5)
            self.kept = language

    memory = Slow()
    speech = Speech(memory, lambda: None)

    async def click() -> None:
        first = asyncio.create_task(speech.choose(EN))
        await asyncio.to_thread(first_saves.wait, 5)
        second = asyncio.create_task(speech.choose(DE))
        await asyncio.sleep(0)
        second_chosen.set()
        await asyncio.gather(first, second)

    asyncio.run(click())
    assert (memory.kept, speech.language) == (DE, DE)
