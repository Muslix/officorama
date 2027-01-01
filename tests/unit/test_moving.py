"""Von `AUFGABEN.md` aufs Board. Geprüft wird, was am Ende am Board hängt und was in der Datei
bleibt: Nichts darf verloren gehen."""

import re
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from itertools import chain
from pathlib import Path
from random import Random
from threading import Barrier
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.board import Arrival, Before, Board, Overview
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import (
    Card,
    Column,
    Contents,
    Priority,
    Question,
    Texts,
    Verdict,
    called,
)
from officorama.board.domain.guidelines import Pace
from officorama.board.domain.history import OFFICE, Entry, What
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.board.domain.tally import Known
from officorama.board.domain.wording import LONGEST_DESCRIPTION
from officorama.buero.adapters.demo_board import DemoBoard
from officorama.buero.domain import moving
from officorama.buero.domain.moving import (
    IDEA,
    STAYS,
    Aspect,
    Move,
    Moved,
    Wish,
    Wishes,
    move,
)
from officorama.buero.domain.readings import Condition, Person
from officorama.buero.domain.returning import (
    REFERENCE,
    as_reference,
    as_task_file,
    done_since,
    stamp_of,
    staying,
)
from officorama.buero.domain.strays import only_in_file
from officorama.shared.language import Language
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.team.domain.inventory import Passage, take_stock
from officorama.team.domain.team import Review
from tests.unit.boards import LEAD, NOON, Clock, move_out, moved_out, refused, rename
from tests.unit.language import german
from tests.unit.offices import person

SAMPLES = Path(__file__).parents[1] / "team_files"
ROLES = ("Leitung", "Spiel", "Grafik", "Industrie", "Performance", "Tester")
EMPTY = Before(Contents())


def sample(name: str) -> str:
    return (SAMPLES / name / "docs" / "team" / "AUFGABEN.md").read_text(encoding="utf-8")


def here(*roles: str, condition: Condition = Condition.WORKING) -> list[Person]:
    return [
        person(f"p-{role.casefold()}", name=f"{role} (Hafen)", role=role, condition=condition)
        for role in roles
    ]


def moved(
    text: str,
    before: Before = EMPTY,
    people: list[Person] | None = None,
    **wishes: object,
) -> Move:
    team = here(*ROLES) if people is None else people
    return move(take_stock(text, NOON), before, team, ROLES, Wishes(**wishes))  # pyright: ignore[reportArgumentType]


def tasks(*rows: str, title: str = "Als Nächstes") -> str:
    head = "| Nr. | Aufgabe | Wer | Fertig, wenn … | Braucht |\n| --- | --- | --- | --- | --- |"
    return "\n".join((f"## {title}", "", head, *rows)) + "\n"


def questions(*rows: str) -> str:
    head = "| Nr. | Frage | Antworten | Empfehlung | Steht in |\n| --- | --- | --- | --- | --- |"
    return "\n".join(("## Fragen an den Nutzer", "", head, *rows)) + "\n"


def written_out(found: Move) -> str:
    """Die Datei, nachdem die Leitung sie ersetzt hat."""
    return as_reference(found.stays)


def given_out(contents: Contents, left: str) -> str:
    """So legte eine ältere Version das Board wieder in die Datei, neben das, was darin blieb."""

    def told(passages: Iterable[Passage]) -> str:
        return as_reference(passages).partition(REFERENCE)[2]

    rest = staying(take_stock(left, NOON).rest, Contents())
    loose = [each for each in rest if {*each.under} <= {"Aufgaben"} and each.text[0] != "#"]
    before, stamp, board = as_task_file(contents, 7).partition("Stand 7 -->\n")
    headed = told(each for each in rest if each not in loose)
    return f"{before}{stamp}{told(loose)}{board}{headed}"


def the_card(found: Move, title: str) -> Card:
    return at(found, title).item


def at(found: Move, title: str) -> Moved[Card]:
    return next(each for each in found.cards if each.item.texts.title == title)


def doubts(each: Moved[Card] | Moved[Question]) -> dict[Aspect, str]:
    return {aspect: german(words) for aspect, words in each.doubts}


def everything_said(found: Move) -> str:
    """Alles, was nach dem Umstellen noch irgendwo steht."""
    said = [found.counted]
    for passage in found.stays:
        said += [*passage.under, passage.text]
    for each in found.cards:
        card = each.item
        said += [called(card), card.texts.title, card.texts.description, card.texts.done_when]
        said += [card.meant_for.name if card.meant_for else "", f"wieder offen ({card.reopened})"]
        said += map(str, card.texts.needs)
    for each in found.questions:
        asked = each.item
        said += [called(asked), asked.text, asked.background, asked.recommendation, *asked.answers]
    return "\n".join(said)


def board_of(found: Move) -> object:
    """Was am Board zählt, ohne Kennungen und ohne die Zeit der Frage."""
    cards = [replace(each.item, version=1) for each in found.cards]
    asked = [replace(each.item, asked_at=NOON, version=1) for each in found.questions]
    return cards, asked


# --- Hin ---------------------------------------------------------------------------------------


def test_tidy_and_messy_files_give_the_same_board() -> None:
    tidy, messy = moved(sample("ordentlich")), moved(sample("unordentlich"))
    assert board_of(tidy) == board_of(messy)
    assert [(called(each.item), each.item.column) for each in tidy.cards] != []


def test_a_grown_file_arrives_whole() -> None:
    found = moved(sample("gewachsen"))
    by_name = {
        called(each.item).partition(" ")[2] or called(each.item): each for each in found.cards
    }
    assert len(found.questions) == 2
    # Fünf offene, zwei fertige und drei Ideen.
    assert len(found.cards) == 10
    assert found.counted.startswith("Fertige Aufgaben seit dem letzten Rückblick")
    lamp = by_name["(5a)"].item
    assert (lamp.column, lamp.holder) == (
        Column.RUNNING,
        Actor("p-grafik", "Grafik (Hafen)", "Grafik"),
    )
    assert "Eine Umdrehung dauert acht Sekunden." in lamp.texts.description
    assert "Danach: 5b, aber erst nach dem Test" in lamp.texts.description
    assert by_name["(5b)"].item.texts.needs == (lamp.number,)
    reopened = by_name["7"].item
    assert (reopened.reopened, reopened.texts.title) == (1, "Speichern mit fahrenden Kränen")
    f3 = next(each.item for each in found.questions if each.item.known_as == "F3")
    assert reopened.texts.needs == (2, f3.number)
    assert "Zuletzt hingen zwei Kisten in der Luft" in reopened.texts.description
    assert "standen die Kräne trotzdem still" in f3.background
    band = by_name["11"]
    assert "das neue Modell" in doubts(band)[Aspect.NEEDS]
    assert band.item.texts.needs == (7,)
    assert (band.item.meant_for, "Industrie, Grafik" in doubts(band)[Aspect.ROLE]) == (
        Meant("Industrie"),
        True,
    )
    ideas = [each.item.texts.title for each in found.cards if each.item.column is Column.IDEAS]
    assert ideas == ["Möwen", "Ein Zug fährt die Container ins Hinterland", "Jahreszeiten"]
    stays = "\n".join(each.text for each in found.stays)
    for kept in (
        "Nie zwei Leute",
        "auch bei kleinen Änderungen",
        "F1: Schiffe hupen",
        "Pause, weil",
        "Wasser glitzert",
    ):
        assert kept in stays, kept


@pytest.mark.parametrize("name", ["ordentlich", "unordentlich", "verteilt", "gewachsen"])
def test_no_paragraph_gets_lost(name: str) -> None:
    """Jeder Absatz hängt an einer Karte oder steht unter „Bleibt in der Datei“."""
    text = sample(name)
    found = moved(text)
    said = everything_said(found)
    stock = take_stock(text, NOON)
    passages = [*stock.rest]
    for each in (*stock.listed, *stock.asked):
        passages += each.passages
    for passage in passages:
        assert passage.text in said or passage.text.strip(" .") in said, passage
    assert len(found.cards) == len(stock.listed)
    assert len(found.questions) == len(stock.asked)


WORD = st.integers(0, 10**6).map(lambda number: f"wort{number}x")
SENTENCE = st.lists(WORD, min_size=1, max_size=4).map(" ".join)
BEYOND = st.lists(st.one_of(SENTENCE, st.just("")), max_size=2)
"""Zellen hinter der letzten Spalte: Dort steht ein „|“ zu viel."""


def worded(*patterns: str) -> st.SearchStrategy[str]:
    """Eines der Muster, mit Wörtern, die es sonst nirgends gibt."""
    return st.tuples(st.sampled_from(patterns), SENTENCE).map(lambda two: two[0].format(two[1]))


NUMBER = st.one_of(st.sampled_from(["1", "2", "5a", "12", ""]), worded("7 {}", "~~{}~~ 8"))
TITLE = st.tuples(
    SENTENCE,
    worded(
        *("", "", ", wieder offen (1)", " (wieder offen (2), weil {})", " (wieder offen, {})"),
        *(" ~~{}~~", " (wieder offen 3 mal: {}) am Kai", " [Kai](docs/{}.md)", " <!-- {} -->"),
    ),
).map("".join)
WHO = worded(
    "Grafik", "Grafik", "", "{}", "Grafik, {}", "{}, wieder offen (2)", "Leitung und Spiel"
)
NEEDS = worded("", "{}", "2, F1", "2 {}", "wieder offen (2), {}", "keine")
ROW = st.tuples(NUMBER, TITLE, WHO, SENTENCE, NEEDS, BEYOND).map(
    lambda row: f"| {' | '.join([*row[:5], *row[5]])} |"
)
PLAN = st.tuples(
    st.one_of(WHO, st.just("Tester")),
    st.one_of(NUMBER, SENTENCE, worded("2 und 5a", "5a ({})")),
    NEEDS,
).map(lambda row: f"| {' | '.join(row)} |")
BLOCK = st.one_of(
    SENTENCE,
    st.lists(SENTENCE.map("- {}".format), min_size=1, max_size=3).map("\n".join),
    st.tuples(SENTENCE, SENTENCE).map(lambda two: f"- **{two[0]}:** {two[1]}\n  {two[1]}"),
    SENTENCE.map("**5a:** {}".format),
    SENTENCE.map("### Zu 12: {}".format),
    SENTENCE.map("### {}".format),
    SENTENCE.map("> {}".format),
    SENTENCE.map("```\n# {}\n```".format),
    SENTENCE.map("<!-- {} -->".format),
    st.lists(ROW, min_size=1, max_size=3).map(lambda rows: tasks(*rows)),
    st.lists(ROW, min_size=1, max_size=2).map(lambda rows: tasks(*rows, title="In Arbeit")),
    st.lists(ROW, min_size=1, max_size=2).map(lambda rows: questions(*rows)),
    st.lists(PLAN, min_size=1, max_size=2).map(
        lambda rows: "\n".join(
            ("## In Arbeit", "", "| Wer | Läuft | Danach |", "| --- | --- | --- |", *rows)
        )
    ),
    worded(
        "Fertige Aufgaben seit dem letzten Rückblick: **2**",
        "Fertige Aufgaben seit dem letzten Rückblick: **2**. {}",
        "{}: Fertige Aufgaben seit dem letzten Rückblick: 2",
    ),
    st.tuples(SENTENCE, SENTENCE).map(
        lambda two: f"## Ideen des Nutzers\n\n- {two[0]}\n\n{two[1]}"
    ),
    SENTENCE.map(lambda one: f"| Was | Wert |\n| --- | --- |\n| {one} | 3 |"),
)


@settings(max_examples=150, deadline=None)
@given(st.lists(BLOCK, min_size=1, max_size=7).map("\n\n".join))
def test_no_word_gets_lost_whatever_the_file_looks_like(text: str) -> None:
    said = everything_said(moved(text))
    assert set(re.findall(r"wort\d+x", text)) <= set(re.findall(r"wort\d+x", said))


@settings(max_examples=200, deadline=None)
@given(
    st.lists(BLOCK, min_size=1, max_size=6).map("\n\n".join),
    st.sampled_from([40, LONGEST_DESCRIPTION]),
    st.randoms(use_true_random=False),
)
def test_no_word_gets_lost_wherever_the_user_puts_it(text: str, limit: int, chance: Random) -> None:
    """Was immer der Nutzer in der Vorschau verschiebt: Jedes Wort steht danach am Board oder in der
    Datei, und was in der Datei bleibt, überlebt auch das nächste Lesen."""
    with patch.multiple(moving, LONGEST_DESCRIPTION=limit, LONGEST_NOTE=limit):
        planned = moved(text)
        goals = [STAYS, IDEA, *(each.key for each in (*planned.cards, *planned.questions))]
        stock = take_stock(text, NOON)
        attached = [each.passages for each in (*stock.listed, *stock.asked)]
        wishes = {
            passage.key: chance.choice(goals)
            for passage in (*stock.rest, *chain.from_iterable(attached))
            if chance.random() < 0.5
        }
        found = moved(text, passages=wishes)
    wanted = set(re.findall(r"wort\d+x", text))
    assert wanted <= set(re.findall(r"wort\d+x", everything_said(found)))
    rest = written_out(found)
    left = "\n".join(line for each in found.stays for line in (*each.under, each.text))
    assert set(re.findall(r"wort\d+x", left)) <= set(re.findall(r"wort\d+x", rest))


def test_a_heading_that_only_names_a_card_is_no_paragraph() -> None:
    """Sonst ließe sich nichts als Idee wählen, und daraus würde eine Karte ohne Titel."""
    text = "### wort0x\n\n" + tasks("| 1 | wort0x | Grafik | wort0x |  |")
    stock = take_stock(text, NOON)
    attached = chain.from_iterable(each.passages for each in stock.listed)
    wishes = {each.key: IDEA for each in (*stock.rest, *attached)}
    found = moved(text, passages=wishes)
    assert [each.item.texts.title for each in found.cards] == ["wort0x"]


@pytest.mark.parametrize("passage", ["- #", "—", "- —", "- **:** ", "~~wort1x~~", "- ~~wort1x~~"])
@pytest.mark.parametrize("head", ["", "## Ideen des Nutzers\n\n"])
def test_an_idea_that_reads_like_nothing_has_a_title(passage: str, head: str) -> None:
    text = f"{head}{passage}\n"
    found = moved(text, passages={each.key: IDEA for each in take_stock(text, NOON).rest})
    assert [bool(each.item.texts.title) for each in found.cards] == [True]
    words = set(re.findall(r"wort\d+x", text))
    assert words <= set(re.findall(r"wort\d+x", everything_said(found)))


@pytest.mark.parametrize("title", ["Nichts Neues", "Keine Aufgaben", "…"])
def test_a_card_whose_title_reads_like_nothing_comes_back_once(title: str) -> None:
    """In einer Tabelle heißt so ein Titel, dass dort nichts steht. Am Board ist es eine Karte, und
    eine ältere Version gab sie trotzdem in die Datei aus."""
    texts = Texts(title, "Warum das so ist.", "", (), ())
    cards = {
        1: Card(1, texts, column=Column.NEXT),
        2: Card(2, Texts("Kran", "", "", (), ()), column=Column.NEXT),
    }
    contents = Contents(cards)
    file = as_task_file(contents, 7) + "\n## Regeln\n\nNie zwei Leute an einer Datei.\n"
    assert file.count(f"| 1 | {title} |") == 1
    again = moved(file, Before(contents, 7, contents.cards.keys()))
    assert [each.text for each in again.stays] == ["Nie zwei Leute an einer Datei."]
    assert again.leaves == ()


def test_a_text_that_begins_with_another_number_goes_where_the_user_wants_it() -> None:
    """„Zu 12: …“ hängt an Karte 1, weil der Nutzer es so wollte."""
    text = (
        tasks("| 12 | Kran | Grafik | | |", "| 1 | Kai | Grafik | | |")
        + "\n### Zu 12: Farben\n\n- **Rot:** wie das Schiff\n  im Hafen\n"
    )
    kran, kai = take_stock(text, NOON).listed
    key = next(each.key for each in moved(text).cards if each.item.number == 1)
    found = moved(text, passages={each.key: key for each in kran.passages})
    assert (kai.passages, "Zu 12: Farben" in the_card(found, "Kai").texts.description) == ((), True)
    assert everything_said(found).count("wie das Schiff") == 1


@pytest.mark.parametrize("row_is_gone", [False, True])
def test_a_text_that_leaves_its_card_stays_in_the_file(row_is_gone: bool) -> None:
    """Auch wenn eine ältere Version ihn selbst ausgab: Hängt er nicht mehr am Board, steht er sonst
    nirgends."""
    cards = {1: Card(1, Texts("Kran", "Er dreht sich.", "", (), ()), column=Column.NEXT)}
    contents = Contents(cards)
    file = as_task_file(contents, 7)
    if row_is_gone:
        file = file.replace("| 1 | Kran |  |  |  |\n", "")
    stock = take_stock(file, NOON)
    attached = [each for item in stock.listed for each in item.passages]
    before = Before(contents, 7, contents.cards.keys())
    again = moved(file, before, passages={each.key: STAYS for each in attached})
    assert all(each.item.texts.description == "" for each in again.cards)
    assert "Er dreht sich." in "\n".join(each.text for each in again.stays)


def test_a_card_called_open_again_is_known_when_it_comes_back() -> None:
    """In der Tabelle zählt „wieder offen (2)“ nicht zum Titel. Fremd ist die Zeile nicht."""
    title = "Kran, wieder offen (2), am Kai"
    cards = {1: Card(1, Texts(title, "", "", (), ()), column=Column.NEXT)}
    file = as_task_file(Contents(cards), 7)
    known = Known(frozenset({title}))
    assert only_in_file(take_stock(file, NOON), known, issued=True) == ()


def test_every_heading_comes_back_once_with_its_own_text_first() -> None:
    """Ein Absatz nach einem Unterabschnitt gehörte beim nächsten Lesen sonst zu diesem."""
    rest = [
        Passage("Leise bauen.", ("Regeln", "Nachts")),
        Passage("Nie zwei Leute.", ("Regeln",)),
        Passage("Ohne Licht.", ("Regeln", "Nachts")),
        Passage("### Nachts"),
        Passage("### Kran"),
        Passage("## Kran"),
    ]
    kept = staying(rest, Contents())
    file = as_reference(kept)
    assert file.endswith(
        "## Regeln\n\nNie zwei Leute.\n\n### Nachts\n\nLeise bauen.\n\nOhne Licht.\n\n## Kran\n"
    )
    assert as_reference(staying(take_stock(file, NOON).rest, Contents())) == file


def test_why_it_is_open_again_goes_to_the_card() -> None:
    text = tasks(
        "| 7 | Speichern (wieder offen (2), weil zwei Kisten in der Luft hingen) | | | |",
        "| 8 | Kran (wieder offen, 26.12.) | | | |",
        "| 9 | Kai, wieder offen (3) | | | |",
    )
    found = moved(text)
    saving = at(found, "Speichern").item
    assert saving.reopened == 2
    assert saving.texts.description == ("wieder offen (2), weil zwei Kisten in der Luft hingen")
    assert at(found, "Kran").item.texts.description == "wieder offen, 26.12."
    assert at(found, "Kai").item.texts.description == ""


def test_who_was_meant_before_somebody_else_took_it_stays_in_the_file() -> None:
    running = "| Wer | Läuft | Danach |\n| --- | --- | --- |\n| Tester | 1 | |"
    found = moved(tasks("| 1 | Eins | Grafik | | |") + f"\n## In Arbeit\n\n{running}\n")
    assert the_card(found, "Eins").meant_for == Meant("Tester")
    assert "(1) Wer: Grafik" in [each.text for each in found.stays]


def test_only_a_line_that_counts_and_says_nothing_else_is_left_out() -> None:
    line = "Fertige Aufgaben seit dem letzten Rückblick: **2**"
    rule = f"{line}. Bei fünf ruft die Leitung alle zusammen."
    assert (moved(line).stays, moved(line).counted) == ((), line)
    assert ([each.text for each in moved(rule).stays], moved(rule).counted) == ([rule], "")
    # Stand sie allein unter einer Überschrift, die etwas sagt, bleibt die.
    [heading] = moved(f"# Aufgaben\n\n## Rückblick immer freitags\n\n{line}\n").stays
    assert heading.text == "## Rückblick immer freitags"


def test_an_idea_takes_its_title_along_to_another_card() -> None:
    text = tasks("| 1 | Eins | | | |") + "\n## Ideen des Nutzers\n\n### Zug\n\nEr fährt oft.\n"
    idea = at(moved(text), "Zug")
    [first] = idea.passages
    one = at(moved(text), "Eins").key
    found = moved(text, passages={first.key: one})
    assert the_card(found, "Eins").texts.description == "**Zug**\n\nEr fährt oft."
    # Bleibt sie, wo sie ist, ändert sich nichts.
    for goal in (IDEA, idea.key):
        assert board_of(moved(text, passages={first.key: goal})) == board_of(moved(text))


def test_a_number_a_text_still_speaks_of_goes_to_nobody_else() -> None:
    """12 ist lange fertig. Bekäme 5a die Nummer, meinte „Zu 12“ auf einmal 5a."""
    rows = ("| 11 | Elf | | | |", "| 5a | Laterne | | | 14 |", "| 5b | Boje | | | |")
    found = moved(tasks(*rows) + "\n### Zu 12: nur bei Wind\n\nErst messen, 200 MB, 13 % davon.\n")
    assert [each.item.number for each in found.cards] == [11, 13, 15]


def test_a_cell_too_many_is_named_and_the_card_says_so() -> None:
    text = tasks(
        "| 5a | Schalter a | b | Grafik | sie sich dreht | 7 |",
        "| 6 | Kran | Grafik | er steht | | |",
    ) + questions("| F1 | Hell | dunkel? | ja / nein | ja | Spec | mehr |")
    found = moved(text)
    torn = at(found, "Schalter a")
    assert "mehr Zellen als die Tabelle Spalten" in doubts(torn)[Aspect.ROW]
    assert "(5a) 7" in [each.text for each in found.stays]
    assert Aspect.ROW not in doubts(at(found, "Kran"))  # Eine leere Zelle verschiebt nichts.
    [question] = found.questions
    assert Aspect.ROW in doubts(question)
    assert "(F1) Spec; mehr" in [each.text for each in found.stays]


def test_a_torn_row_that_only_plans_marks_the_card_it_names() -> None:
    running = "| Wer | Läuft | Danach |\n| --- | --- | --- |\n| Grafik | 1 | 2 | noch was |"
    text = tasks("| 1 | Eins | | | |", "| 2 | Zwei | | | |") + f"\n## In Arbeit\n\n{running}\n"
    found = moved(text)
    assert Aspect.ROW in doubts(at(found, "Eins"))
    assert Aspect.ROW not in doubts(at(found, "Zwei"))
    assert "(1) noch was" in [each.text for each in found.stays]


def test_what_is_unclear_says_so() -> None:
    long = "Kran " * 40
    text = tasks(
        "| 1 | Eins | Niemand | | |",
        "| 1 | Noch eins | | | 1 |",
        f"| 3 | {long} | Grafik | | |",
        "| 4 | Vier | Grafik | | 5 |",
        "| 5 | Fünf | Grafik | | 4 |",
        "| 6 | Sechs | Grafik | | 6, 99 |",
    ) + tasks("| 7 | Sieben | Tester | | |", "| 8 | Acht | | | |", title="In Arbeit")
    found = moved(text, people=here("Leitung", "Grafik"))
    assert "Niemand" in doubts(at(found, "Eins"))[Aspect.ROLE]
    assert "Die Nummer 1 gibt es schon" in doubts(at(found, "Noch eins"))[Aspect.NUMBER]
    third = next(each for each in found.cards if each.item.number == 3)
    assert third.item.texts.title.endswith("…")
    assert long.strip() in third.item.texts.description
    assert Aspect.TITLE in doubts(third)
    waits = doubts(at(found, "Vier")) | doubts(at(found, "Fünf"))
    assert "auf sich selbst warten" in waits[Aspect.NEEDS]
    assert at(found, "Sechs").item.texts.needs == ()
    assert "Braucht: 6, 99" in at(found, "Sechs").item.texts.description
    seven, eight = at(found, "Sieben"), at(found, "Acht")
    assert (seven.item.column, eight.item.column) == (Column.NEXT, Column.NEXT)
    assert "Für „Tester“ ist gerade niemand da" in doubts(seven)[Aspect.COLUMN]
    assert "in der Datei steht niemand" in doubts(eight)[Aspect.COLUMN]
    # Woran jemand arbeitete, liegt vorn.
    first = sorted(
        (each.item for each in found.cards if each.item.column is Column.NEXT),
        key=lambda card: card.place,
    )
    assert [card.texts.title for card in first[:2]] == ["Sieben", "Acht"]


def test_who_works_on_it_is_a_role_a_person_or_several() -> None:
    twins = [*here("Grafik"), *here("Grafik")]
    twins[1] = replace(twins[1], id="p-zwei", name="Zweite Grafik")
    text = tasks("| 1 | Eins | grafik | | |", "| 2 | Zwei | Zweite Grafik | | |", title="In Arbeit")
    found = moved(text + tasks("| 3 | Drei | Grafik | | |", title="Fertig"), people=twins)
    one, two, three = (each.item for each in found.cards)
    assert (one.meant_for, one.column) == (Meant("Grafik"), Column.RUNNING)
    assert "Mehrere passen" in doubts(found.cards[0])[Aspect.COLUMN]
    assert two.meant_for == Meant("Zweite Grafik", "p-zwei")
    assert two.holder == Actor("p-zwei", "Zweite Grafik", "Grafik")
    # Wer von beiden es war, weiß niemand.
    assert (three.column, three.builders) == (Column.DONE, ())
    away = moved(text, people=here("Grafik", condition=Condition.AWAY))
    assert [each.item.column for each in away.cards] == [Column.NEXT, Column.NEXT]


def test_whose_start_failed_has_no_card() -> None:
    text = tasks("| 1 | Eins | Spiel | | |", title="In Arbeit")
    assert at(moved(text, people=here("Spiel")), "Eins").item.column is Column.RUNNING
    lost = Terminal("k-1", visible=False, since=NOON, trouble=Trouble.FAILED)
    found = moved(text, people=[replace(each, terminal=lost) for each in here("Spiel")])
    one = at(found, "Eins").item
    assert (one.column, one.holder, one.meant_for) == (Column.NEXT, None, Meant("Spiel"))


def test_questions_bring_their_answers() -> None:
    text = questions(
        "| F1 | Mit Musik? | Ja / Nein | Ja | README.md |",
        "| F2 | Wie laut? | | leise | |",
        f"| F3 | {'Warum ' * 60} | a / b / c / d / e / {'z' * 300} | | |",
    )
    first, second, third = moved(text, people=[]).questions
    assert (first.item.answers, first.item.recommendation) == (("Ja", "Nein"), "Ja")
    assert (first.item.background, first.doubts) == ("Steht in: README.md", ())
    assert first.item.asked_by.role == "Leitung"
    assert (second.item.answers, second.item.recommendation) == (("leise",), "leise")
    assert Aspect.ANSWERS in doubts(second)
    assert len(third.item.answers) == 4
    assert "z" * 300 in third.item.background
    assert ("Warum " * 60).strip() in third.item.background
    assert {Aspect.TITLE, Aspect.ANSWERS} <= doubts(third).keys()


def test_the_user_changes_what_is_unclear() -> None:
    text = sample("gewachsen")
    found = moved(text)
    band = at(found, "Förderband vom Kai zur Halle")
    lamp = at(found, "Laterne auf dem Leuchtturm")
    wish = {band.key: Wish(Column.RUNNING, "Grafik", "2"), lamp.key: Wish(column=Column.IDEAS)}
    after = moved(text, cards=wish)
    changed = at(after, "Förderband vom Kai zur Halle").item
    assert (changed.column, changed.meant_for) == (Column.RUNNING, Meant("Grafik"))
    assert changed.texts.needs == (2,)
    assert at(after, "Förderband vom Kai zur Halle").doubts == ()
    idea = the_card(after, "Laterne auf dem Leuchtturm")
    assert (idea.column, idea.holder) == (Column.IDEAS, None)


def test_a_wish_stays_with_its_task_when_a_line_comes_in_above() -> None:
    text = sample("gewachsen")
    found = moved(text)
    lamp, horn = at(found, "Laterne auf dem Leuchtturm"), found.stays[0]
    question = found.questions[-1]
    row = next(line for line in text.splitlines() if line.startswith("| 2 |"))
    asked = next(line for line in text.splitlines() if line.startswith("| F"))
    more = text.replace(row, f"| 98 | Boje streichen | Grafik | | |\n{row}")
    more = more.replace(asked, f"| F98 | Mit Nebel? | Ja / Nein | Ja | |\n{asked}", 1)
    wishes = {lamp.key: Wish(column=Column.IDEAS)}
    after = moved(more, cards=wishes, passages={horn.key: question.key})
    assert len(after.cards) == len(found.cards) + 1
    assert the_card(after, "Laterne auf dem Leuchtturm").column is Column.IDEAS
    ideas = [each for each in found.cards if each.item.column is Column.IDEAS or each is lamp]
    assert {each.item.texts.title for each in after.cards if each.item.column is Column.IDEAS} == {
        each.item.texts.title for each in ideas
    }
    [bearer] = [each.item for each in after.questions if horn.text in each.item.background]
    assert bearer.text == question.item.text
    # Heißt sie jetzt anders, ist es vielleicht eine andere: Dann gilt der Wunsch nicht mehr.
    other = moved(text.replace("Laterne auf dem Leuchtturm", "Leuchtfeuer"), cards=wishes)
    assert the_card(other, "Leuchtfeuer").column is not Column.IDEAS


def test_a_wish_for_one_of_two_that_look_alike_ends_when_there_is_another_number_of_them() -> None:
    head = "## Als Nächstes\n\n| Nr. | Aufgabe | Wer |\n| --- | --- | --- |\n"
    row = "| 7 | Kran | Grafik |\n"
    twice = moved(head + 2 * row)
    [first, second] = [each.key for each in twice.cards]
    assert first != second
    wishes = {first: Wish(column=Column.IDEAS)}
    columns = [each.item.column for each in moved(head + 2 * row, cards=wishes).cards]
    assert columns == [Column.IDEAS, Column.NEXT]
    for times in (1, 3):
        after = moved(head + times * row, cards=wishes)
        assert {each.item.column for each in after.cards} == {Column.NEXT}


def test_a_passage_goes_where_the_user_wants_it() -> None:
    text = sample("gewachsen")
    found = moved(text)
    rule = next(each for each in found.stays if "Nie zwei Leute" in each.text)
    horn = next(each for each in found.stays if "Schiffe hupen" in each.text)
    gulls = at(found, "Möwen")
    train = at(found, "Ein Zug fährt die Container ins Hinterland")
    unsure = next(each for each in train.passages if not each.sure)
    lamp = at(found, "Laterne auf dem Leuchtturm")
    asked = next(each for each in found.questions if each.item.known_as == "F4")
    after = moved(
        text,
        passages={
            rule.key: IDEA,
            horn.key: asked.key,
            gulls.passages[0].key: lamp.key,
            unsure.key: STAYS,
            train.passages[0].key: "weg",  # So eine Karte gibt es nicht: Es bleibt in der Datei.
        },
    )
    assert the_card(after, "Nie zwei Leute in derselben Szene.").column is Column.IDEAS
    question = next(each.item for each in after.questions if each.item.known_as == "F4")
    assert "Schiffe hupen" in question.background
    assert (
        "Sie sitzen auf den Kränen"
        in the_card(after, "Laterne auf dem Leuchtturm").texts.description
    )
    titles = [each.item.texts.title for each in after.cards]
    assert "Möwen" not in titles
    assert not [title for title in titles if title.startswith("Ein Zug")]
    stays = "\n".join(each.text for each in after.stays)
    assert unsure.text in stays
    assert "Ein Zug fährt" in stays
    words = re.compile(r"[^\W\d]{3,}")
    assert set(words.findall(everything_said(found))) <= set(words.findall(everything_said(after)))


def test_an_idea_of_a_few_words_does_not_say_them_twice() -> None:
    found = moved("## Ideen des Nutzers\n\n- Möwen.\n- Ebbe: nur im Herbst.\n")
    texts = [each.item.texts for each in found.cards]
    assert [(each.title, each.description) for each in texts] == [
        ("Möwen", ""),
        ("Ebbe", "Ebbe: nur im Herbst."),
    ]


def test_what_no_card_can_hold_stays_in_the_file() -> None:
    huge = "x" * 15_000
    text = tasks("| 1 | Eins | Grafik | | |") + f"\n### Zu 1\n\n{huge}\n\n**1:** {huge[1:]}\n"
    found = moved(text + f"\n**1:** {huge[2:]}\n")
    assert len(found.cards[0].item.texts.description) <= 20_000
    assert huge[2:] in everything_said(found)


# --- Am Board ----------------------------------------------------------------------------------


@dataclass
class Harbour:
    """Ein echtes Board und der Weg dorthin, ohne das Büro drumherum."""

    folder: Path

    def __post_init__(self) -> None:
        self.store = BoardFile(self.folder)
        self.board = Board(self.store, Clock())

    @property
    def now(self) -> Overview:
        return self.board.look("hafen")

    def move_in(self, text: str, change: int | None = None) -> Move:
        found: list[Move] = []

        def arrive(before: Before) -> tuple[Arrival, str]:
            found.append(moved(text, before))
            return found[-1].arrival, as_reference(found[-1].stays)

        wanted = self.board.before_move("hafen").change if change is None else change
        self.board.move_in("hafen", wanted, text, arrive)
        return found[-1]

    def given_out(self) -> str:
        """Die Datei, die eine ältere Version beim Zurückgehen ins Projekt legen ließ."""
        return given_out(self.now.contents, self.board.left_in_file("hafen"))

    def log(self) -> list[Entry]:
        with self.store.reading("hafen") as sheet:
            return list(sheet.entries(OFFICE))

    def shown(self) -> tuple[dict[int, Card], dict[int, Question]]:
        """Was der Nutzer sieht: ohne Fassung und wann etwas gefragt wurde."""
        contents = self.board.look("hafen").contents
        cards = {
            each.number: replace(each, version=1)
            for each in contents.cards.values()
            if not each.hidden
        }
        asked = {
            each.number: replace(each, version=1)
            for each in contents.questions.values()
            if not each.hidden
        }
        return cards, asked


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


@pytest.mark.parametrize("name", ["ordentlich", "unordentlich", "verteilt", "gewachsen"])
def test_what_an_older_version_gave_out_brings_the_same_board_back(
    harbour: Harbour, name: str
) -> None:
    harbour.move_in(sample(name))
    first, sheet = harbour.shown(), harbour.given_out()
    moved_out(harbour.folder)
    assert harbour.shown() == ({}, {})  # Bis der Nutzer es holt, ist das Board leer.
    again = harbour.move_in(sheet)
    assert harbour.shown() == first
    assert not [each for each in (*again.cards, *again.questions) if each.is_new]


def test_what_changed_in_the_file_meanwhile_reaches_the_same_card(harbour: Harbour) -> None:
    text = tasks(
        "| 1 | Eins | Grafik | hält | |", "| 2 | Zwei | Grafik | | 1 |", "| 5a | Drei | | | |"
    )
    text += questions("| F1 | Mit Musik? | Ja / Nein | Ja | |", "| F2 | Laut? | Ja / Nein | Ja | |")
    harbour.move_in(text + "\n**1:** Erst messen.\n")
    board = harbour.board
    board.comment("hafen", 1, "am Board", USER)
    board.prioritise("hafen", 2, board.card("hafen", 1).card.priority, USER)
    sheet = harbour.given_out()
    moved_out(harbour.folder)
    sheet = sheet.replace("| 1 | Eins | Grafik | hält |", "| 1 | Eins | Tester | hält fest |")
    sheet = sheet.replace("Erst messen.", "Zuerst messen.")
    sheet = re.sub(r"\| 2 \| Zwei .*\n", "", sheet)
    sheet = sheet.replace("| 5a | Drei |", "| | Drei |").replace(
        "| F2 | Laut? |", "| F2 | Leise? |"
    )
    sheet = re.sub(r"\| F1 \| .*\n", "", sheet)
    found = harbour.move_in(sheet)
    assert [each.item.number for each in found.cards] == [1, 3]
    one = board.card("hafen", 1)
    assert (one.card.meant_for, one.card.texts.done_when) == (Meant("Tester"), "hält fest")
    assert "Zuerst messen." in one.card.texts.description
    assert one.card.version == 2
    assert "am Board" in [entry.text for entry in one.entries]
    assert board.card("hafen", 2).card.hidden
    assert board.card("hafen", 2).entries[-1].what is What.HIDDEN
    asked = board.look("hafen").contents.questions
    assert [(each.text, each.hidden) for each in asked.values()] == [
        ("Mit Musik?", True),
        ("Leise?", False),
    ]


def test_what_the_lead_put_off_stays_theirs_after_a_detour_through_the_file(
    harbour: Harbour,
) -> None:
    harbour.move_in(tasks("| 1 | Eins | Grafik | hält | |"))
    board = harbour.board
    board.move("hafen", 1, Column.IDEAS, LEAD, reason="Erst der Kran.")
    sheet = harbour.given_out()
    moved_out(harbour.folder)
    changed = sheet.replace("Grafik", "Spiel")
    assert changed != sheet
    harbour.move_in(changed)
    card = board.card("hafen", 1).card
    assert (card.column, card.meant_for, card.verdict) == (
        Column.IDEAS,
        Meant("Spiel"),
        Verdict.SHELVED,
    )
    board.move("hafen", 1, Column.NEXT, LEAD)
    assert board.card("hafen", 1).card.column is Column.NEXT


def test_moving_twice_changes_nothing_the_second_time(harbour: Harbour) -> None:
    harbour.move_in(sample("gewachsen"))
    before, change = harbour.shown(), harbour.now.change
    with refused(Reason.MOVED_ALREADY):
        harbour.move_in(sample("ordentlich"))
    assert (harbour.shown(), harbour.now.change) == (before, change)


def test_two_at_once_move_only_once(harbour: Harbour) -> None:
    together = Barrier(4)

    def click(_: int) -> bool:
        together.wait(5)
        try:
            harbour.move_in(sample("gewachsen"), change=0)
        except RefusedError:
            return False
        return True

    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(click, range(4))) == [False, False, False, True]
    cards = harbour.now.contents.cards
    assert len(cards) == len(moved(sample("gewachsen")).cards)
    assert [entry.what for entry in harbour.log()] == [What.MOVED_IN]


def test_when_it_breaks_in_the_middle_nothing_has_happened(harbour: Harbour) -> None:
    harbour.board.create("hafen", Draft(Texts("Schon da"), Column.IDEAS), USER)
    before, change = harbour.shown(), harbour.now.change

    def breaks(before: Before) -> tuple[Arrival, str]:
        arrival = moved(sample("gewachsen"), before).arrival
        twice = replace(arrival.questions[0], card=999)  # Diese Karte gibt es nicht.
        return replace(arrival, questions=(twice, "kaputt")), ""  # pyright: ignore[reportArgumentType]

    with pytest.raises(AttributeError):
        harbour.board.move_in("hafen", change, "", breaks)
    assert (harbour.shown(), harbour.now.change) == (before, change)
    harbour.move_in(sample("gewachsen"))  # Danach geht es wieder.


def test_what_hangs_there_already_stays_beside_what_arrives(harbour: Harbour) -> None:
    board = harbour.board
    first = board.create("hafen", Draft(Texts("Schon da"), Column.NEXT), USER)
    found = harbour.move_in(tasks("| 1 | Eins | | | |", "| 2 | Zwei | | | 1 |"))
    assert first == 1
    one, two = (each.item for each in found.cards)
    assert (called(one), one.texts.title) == ("3 (1)", "Eins")
    assert (two.number, two.texts.needs) == (2, (3,))
    places = [board.card("hafen", number).card.place for number in (1, 3, 2)]
    assert places == sorted(places)


def test_an_arriving_card_never_takes_the_number_of_an_insight(harbour: Harbour) -> None:
    board = harbour.board
    board.create("hafen", Draft(Texts("Schon da"), Column.NEXT), USER)
    insight = board.knowledge.note("hafen", InsightDraft(Kind.DECISION, "Vier Kräne"), USER)
    assert insight == 2
    found = harbour.move_in(tasks("| 2 | Zwei | | | |", "| 5a | Fünf | | | |"))
    assert [called(each.item) for each in found.cards] == ["3 (2)", "4 (5a)"]
    assert board.knowledge.look("hafen", insight).title == "Vier Kräne"
    # Hin und zurück bleibt es da und ändert sich nicht.
    moved_out(harbour.folder)
    harbour.move_in(tasks("| 2 | Zwei | | | |", "| 5a | Fünf | | | |"))
    assert harbour.now.contents.insights[insight].is_valid


def test_what_hangs_there_with_the_same_title_is_named(harbour: Harbour) -> None:
    harbour.board.create("hafen", Draft(Texts("Kran bauen"), Column.NEXT), USER)
    gone = harbour.board.create("hafen", Draft(Texts("Kai"), Column.NEXT), USER)
    harbour.board.hide_card("hafen", gone, USER)
    text = tasks("| 5 | Kran bauen | | | |", "| 6 | Kai | | | |")
    found = harbour.move_in(text)
    assert "hängt schon 1 mit diesem Titel" in doubts(at(found, "Kran bauen"))[Aspect.TITLE]
    assert Aspect.TITLE not in doubts(at(found, "Kai"))
    # Nach dem Zurückgehen sind es dieselben Karten, keine doppelten.
    given = harbour.given_out()
    moved_out(harbour.folder)
    assert all(Aspect.TITLE not in doubts(each) for each in harbour.move_in(given).cards)


def test_what_was_only_hidden_comes_back_as_it_was(harbour: Harbour) -> None:
    """So sieht es aus, nachdem eine Sicherung von vor dem Umstellen zurückgeholt wurde."""
    board, text = harbour.board, sample("gewachsen")
    first = harbour.move_in(text)
    asked_first = first.questions[0].item
    lamp = at(first, "Laterne auf dem Leuchtturm").item
    assert lamp.column is Column.RUNNING
    board.comment("hafen", lamp.number, "Dreht zu schnell", USER)
    board.answer("hafen", asked_first.number, "Ja", 1, USER)
    for card in first.cards:
        board.hide_card("hafen", card.item.number, USER)
    for question in first.questions:
        board.hide_question("hafen", question.item.number, USER)
    moved_out(harbour.folder)

    again = moved(text, board.before_move("hafen"), people=here("Leitung"))
    assert again.leaves == ()
    numbers = [each.item.number for each in (*first.cards, *first.questions)]
    assert [each.item.number for each in (*again.cards, *again.questions)] == numbers
    assert not any(each.item.hidden or each.is_new for each in (*again.cards, *again.questions))
    # In der Datei ist die Frage offen, und an der Laterne arbeitet gerade niemand.
    assert again.questions[0].item.answer is None
    waiting = at(again, "Laterne auf dem Leuchtturm").item
    assert (waiting.column, waiting.holder) == (Column.NEXT, None)
    harbour.move_in(text)
    comments = [each.text for each in board.card("hafen", lamp.number).entries]
    assert "Dreht zu schnell" in comments
    # Eine andere Aufgabe mit einer alten Nummer ist nicht dieselbe.
    board.hide_card("hafen", lamp.number, USER)
    moved_out(harbour.folder)
    other = moved(tasks(f"| {lamp.number} | Ganz neu | | | |"), board.before_move("hafen"))
    assert the_card(other, "Ganz neu").number != lamp.number


def test_who_saw_an_old_board_has_to_look_again(harbour: Harbour) -> None:
    harbour.board.create("hafen", Draft(Texts("Eben dazu"), Column.IDEAS), USER)
    with refused(Reason.MOVED_ON):
        harbour.move_in(sample("ordentlich"), change=0)
    harbour.move_in(sample("ordentlich"))


def test_what_the_office_only_notes_does_not_age_the_preview(harbour: Harbour) -> None:
    board = harbour.board
    board.create("hafen", Draft(Texts("Eben dazu"), Column.IDEAS), USER)
    seen = board.before_move("hafen").change
    assert board.guidelines.set_pace("hafen", Pace(on=True, at_once=3))
    assert harbour.now.change != seen
    harbour.move_in(sample("ordentlich"), change=seen)


def test_after_an_older_version_everybody_works_at_the_board(harbour: Harbour) -> None:
    """Wer damals zur Datei zurückging, hat ein leeres Board, kein gesperrtes."""
    harbour.move_in(sample("ordentlich"))
    moved_out(harbour.folder)
    new = harbour.board.create("hafen", Draft(Texts("Neu"), Column.NEXT), USER)
    asks = harbour.board.ask("hafen", QuestionDraft("Noch?", ("a", "b"), "a"), USER)
    cards, asked = harbour.shown()
    assert (list(cards), list(asked)) == ([new], [asks])
    with refused(Reason.HIDDEN):
        harbour.board.comment("hafen", 13, "noch", USER)


@pytest.mark.parametrize("in_the_demo", [False, True])
def test_what_an_older_version_laid_aside_stays_there_until_the_user_wants_it(
    tmp_path: Path, in_the_demo: bool
) -> None:
    """Benennt der Nutzer ihre Rolle um oder kommt eine neue davor, kommt sie nicht hervor."""
    store = DemoBoard() if in_the_demo else BoardFile(tmp_path)
    board = Board(store, Clock())
    crane = board.create("hafen", Draft(Texts("Kran"), Column.NEXT, meant_for=Meant("Spiel")), USER)
    move_out(store)
    rename(board, "hafen", "Spiel", "Hafen")
    new = board.create("hafen", Draft(Texts("Neu"), Column.NEXT, Priority.URGENT), USER)
    cards = board.look("hafen").contents.cards
    assert (cards[crane].hidden, cards[new].hidden) == (True, False)
    before = board.before_move("hafen")
    left = before.contents.cards[crane]
    assert (set(before.aside), left.hidden, left.meant_for) == ({crane}, False, Meant("Hafen"))


def test_where_nothing_was_moved_there_is_no_letter(harbour: Harbour) -> None:
    with refused(Reason.NOT_MOVED):
        harbour.board.left_in_file("hafen")
    harbour.board.create("hafen", Draft(Texts("Kran"), Column.NEXT), USER)
    with refused(Reason.NOT_MOVED):
        harbour.board.left_in_file("hafen")


# --- So gab eine ältere Version es aus ------------------------------------------------------------


def contents_of(*items: Card | Question) -> Contents:
    cards = {each.number: each for each in items if isinstance(each, Card)}
    asked = {each.number: each for each in items if isinstance(each, Question)}
    return Contents(cards, asked)


def asked(number: int, text: str = "Mit Musik?", **values: object) -> Question:
    base = Question(number, text, "", ("Ja", "Nein"), "Ja", USER, NOON)
    return replace(base, **values)  # pyright: ignore[reportArgumentType]


def test_the_file_has_the_old_layout() -> None:
    lead, builder = Actor("p1", "Leitung (Hafen)", "Leitung"), Actor("p2", "Kräne")
    text = as_task_file(
        contents_of(
            Card(1, Texts("Eins | zwei\ndrei", "Lang\n\n# Titel <!-- x -->"), column=Column.NEXT),
            Card(
                2, Texts("Läuft", needs=(1,)), column=Column.RUNNING, holder=lead, builders=(lead,)
            ),
            Card(3, Texts("Geprüft"), column=Column.CHECKING, builders=(builder,), reopened=2),
            Card(4, Texts("Weg"), column=Column.DONE, hidden=True),
            Card(5, Texts("Idee"), column=Column.IDEAS, known_as="5a"),
            asked(6),
            asked(7, answer="Ja\nklar", answered_at=NOON),
            asked(8, answer="Weg", hidden=True),
        ),
        12,
    )
    assert "Stand 12" in text
    assert "| 1 | Eins \\| zwei drei |" in text
    assert "| 2 | Läuft | Leitung |" in text
    assert "| 3 | Geprüft, wieder offen (2) | Kräne |" in text
    assert "| 5a | Idee |" in text
    assert "Weg" not in text
    assert "- 7: Mit Musik? Antwort: Ja klar" in text
    assert "> # Titel <\\!-- x -->" in text
    stock = take_stock(text, NOON)
    assert next(each for each in stock.listed if each.task.number == "1").passages[0].text == (
        "Lang\n\n# Titel <!-- x -->"
    )


def test_two_cards_that_had_the_same_number_keep_apart() -> None:
    twins = contents_of(
        Card(3, Texts("Eins"), column=Column.NEXT, known_as="5a"),
        Card(4, Texts("Zwei", needs=(3,)), column=Column.NEXT, known_as="5A"),
        Card(5, Texts("Drei"), column=Column.NEXT, known_as="4"),
    )
    text = as_task_file(twins, 1)
    assert "| 3 | Eins |" in text
    assert "| 4 | Zwei | | | 3 |" in text.replace("|  |", "| |").replace("|  |", "| |")
    assert "| 5 | Drei |" in text


def test_only_our_own_note_is_left_out() -> None:
    """Eine Regel darf Officorama und Board nennen: Sie bleibt stehen."""
    rule = (
        "Fragen beantwortet der Nutzer in Officorama am Board, "
        "die Leitung trägt die Antwort unter Entscheidungen ein."
    )
    own = "Alle Aufgaben: siehe Board in Officorama."
    found = moved(f"# Aufgaben\n\n{REFERENCE}\n\n{own}\n\n## Regeln\n\n- {rule}\n")
    assert [each.text for each in found.stays] == [own, f"- {rule}"]
    assert as_reference(()) == f"# Aufgaben\n\n{REFERENCE}\n"
    assert stamp_of(REFERENCE) is None


@pytest.mark.parametrize(
    "before",
    [
        "Aufgaben und Fragen dieses Projekts stehen am Board im Teambüro, nicht hier.",
        "The tasks and questions of this project are on the board in Teambüro, not here.",
    ],
)
def test_our_own_note_from_before_the_new_name_is_left_out_too(before: str) -> None:
    """So steht er in Projekten, die vor der Umbenennung aufs Board umzogen (ADR 0085)."""
    assert moved(f"# Aufgaben\n\n{before}\n").stays == ()
    assert "Teambüro" not in "".join(as_reference((), each) for each in Language)


def test_what_is_done_counts_from_the_last_review() -> None:
    early, late = (datetime(2026, 12, day, tzinfo=UTC) for day in (20, 27))
    review = Review(1, "24.12.2026", "", (), datetime(2026, 12, 24, tzinfo=UTC))
    assert done_since((early, late), None) == 2
    assert done_since((early, late), review) == 1


def test_nothing_in_the_file_is_for_the_examiner() -> None:
    text = tasks("| 1 | Eins | Prüfer | | |", "| 2 | Zwei | Grafik | | |")
    people = here("Leitung", "Grafik", "Prüfer")
    text += tasks("| 3 | Drei | Prüfer | | |", title="Fertig")
    found = move(take_stock(text, NOON), EMPTY, people, (*ROLES, "Prüfer"), Wishes())
    one, two, three = (at(found, title) for title in ("Eins", "Zwei", "Drei"))
    assert [each.item.meant_for for each in (one, two, three)] == [None, Meant("Grafik"), None]
    assert "Diese Karte verteilt die Leitung." in doubts(one)[Aspect.ROLE]
    # Fertiges verteilt niemand mehr.
    assert Aspect.ROLE not in doubts(three)


def test_of_a_person_in_the_file_the_role_counts() -> None:
    text = tasks("| 1 | Eins | Kai | | |", "| 2 | Zwei | Prüfer (Hafen) | | |")
    kai = person("p-kai", name="Kai", role="Prüfer")
    other = person("p-bo", name="Prüfer (Hafen)", role="Spiel")
    found = moved(text, people=[kai, other])
    one, two = (at(found, title) for title in ("Eins", "Zwei"))
    assert one.item.meant_for is None
    assert "Diese Karte verteilt die Leitung." in doubts(one)[Aspect.ROLE]
    assert two.item.meant_for == Meant("Prüfer (Hafen)", "p-bo")
    assert Aspect.ROLE not in doubts(two)
