"""Die Vorführung auf Englisch: derselbe Tag, jeder Text übersetzt."""

import json
from collections.abc import Iterator
from typing import cast

import pytest

from officorama.buero.adapters.demo import SCRIPT, demo
from officorama.buero.adapters.demo_script import load_script
from officorama.shared.language import Language, Sentence, catalogues
from officorama.shared.roles import part_of

WORDS = cast(
    "dict[str, str]", json.loads(SCRIPT.with_suffix(".en.json").read_text(encoding="utf-8"))
)
NAMES = frozenset(
    # Zeiten, feste Wörter der Schnittstelle und Schlüssel
    {
        "beginn",
        "war_am",
        "id",
        "nr",
        "was",
        "art",
        "auf",
        "stand",
        "spalte",
        "spalten",
        "anlass",
        "mass",
    }
    | {
        "prioritaet",
        "wandfarbe",
        "tisch",
        "aufwand",
        "wer",
        "an",
        "von",
        "gebaut_von",
        "person",
        "bekamen",
    }
    | {"aufgabe", "braucht", "laeuft", "danach", "sitzung", "satz", "tool", "error", "said"}
    # Rollen, auch die, die in beiden Sprachen gleich heißen
    | {"rolle", "rollen_ausgeblendet", "neu", "fuer", "fuer_wen", "name"}
    # Wessen Tisch wie aussieht: Dort ist die Rolle der Schlüssel
    | {"Putzkraft", "Coder", "Leveldesign"}
    # Modelle, Dateien, Ordner und Erweiterungen
    | {
        "modell",
        "worktree",
        "docs",
        "dateien",
        "steht_in",
        "beleg",
        "ordner",
        "branches",
        "datei",
        "bild",
        "ausstattung",
        "pruefbefehl",
        "aenderung",
    }
    | {"plugins", "server", "skills", "uebernommen", "konflikte"}
    | {"what", "who", "program", "programm", "ende", "taetigkeit", "jeden", "um"}
    # Was ein erfundenes Forgejo sagt: Adresse, Branch, feste Wörter und Namen von Prüfungen
    | {"origin", "branch", "pruefungen", "freigabe", "rot"}
)
"""Felder, in denen auch etwas steht, das in beiden Sprachen gleich heißt."""

CODE = "aenderung"


def texts(part: object, field: str = "") -> Iterator[tuple[str, str]]:
    match part:
        case dict():
            for key, value in cast("dict[str, object]", part).items():
                # In `titel` und `spalten` einer Sicherung steht je Nummer ein Text.
                yield from texts(value, field if key.isdecimal() else key)
        case list():
            for each in cast("list[object]", part):
                yield from texts(each, field)
        case str():
            yield field, part
        case _:
            pass


FOUND = list(texts(json.loads(SCRIPT.read_text(encoding="utf-8"))))


def test_every_text_has_an_english_one() -> None:
    missing = {(field, text) for field, text in FOUND if text not in WORDS and field not in NAMES}
    assert missing == set()
    # In diesen Feldern stehen beide: ein ganzer Satz ist immer einer für Menschen.
    sentences = {
        text for field, text in FOUND if text not in WORDS and " " in text and field != CODE
    }
    assert sentences == {
        "Weitere Programme",  # So nennt es die Messung, die Seite übersetzt es.
        "String to replace not found in file",
        "docs/grafik/FARBEN.md + docs/grafik/MASSE.md",
        "API Error: 529 Overloaded",
    }


def test_there_is_nothing_left_over_and_nothing_left_german() -> None:
    assert WORDS.keys() <= {text for _, text in FOUND}
    assert [text for text, english in WORDS.items() if text == english or not english] == []


def test_the_day_is_the_same_only_in_english() -> None:
    german, english = load_script(SCRIPT), load_script(SCRIPT, Language.ENGLISH)
    assert [office.name for office in english.offices] == ["Moon Harbour", "Club Website"]
    for one, other in zip(german.offices, english.offices, strict=True):
        assert (one.id, one.people.keys()) == (other.id, other.people.keys())
        assert [step.second for step in one.steps] == [step.second for step in other.steps]
        assert [part_of(person.role) for person in one.people.values()] == [
            part_of(person.role) for person in other.people.values()
        ]
    leads = [person.role for office in english.offices for person in office.people.values()]
    assert "Lead" in leads
    assert "Leitung" not in leads


@pytest.mark.parametrize("language", list(Language))
def test_a_card_waits_for_an_answer_that_can_be_chosen(language: Language) -> None:
    board = load_script(SCRIPT, language).offices[0].board
    assert board
    choices = {row.number: row.answers for row in board.questions}
    [card] = [card for card in board.cards if card.only_if]
    for number, answers in card.only_if.items():
        assert number in card.needs
        assert set(answers) < set(choices[number])


def test_people_and_warnings_speak_english() -> None:
    sources, _ = demo(80, language=Language.ENGLISH)
    people = {person.id: person for person in sources.people.read().value}
    assert people["mondhafen-spiel"].name == "Kevin"
    [text] = [
        alert.text for alert in sources.alerts.read().value if alert.person == "mondhafen-industrie"
    ]
    assert isinstance(text, Sentence)
    assert catalogues().say(text, Language.ENGLISH) == (
        "Going round in circles: Edit has failed 5 times in a row, most recently with "
        "“String to replace not found in file”."
    )
