"""Das Wissen eines Büros: Wer darf was, was findet die Suche, und was wird aus einer Antwort."""

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.knowledge import Knowledge
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.history import What
from officorama.board.domain.insight import UNREAD, Insight, Kind
from officorama.board.domain.knowledge import (
    LONGEST_TEXT,
    Found,
    InsightDraft,
    fitting,
    folded,
    search,
)
from officorama.board.domain.refusals import BoardError, Reason
from tests.unit.boards import (
    ART,
    GAME,
    LEAD,
    NOBODY,
    NOON,
    SECOND_GAME,
    Desk,
    moved_out,
    refused,
    rename,
)

TURNING = InsightDraft(Kind.TECHNIQUE, "Schiffe erst drehen, dann anlegen lassen")
DECIDED = InsightDraft(Kind.DECISION, "Höchstens vier Kräne je Kai", "Mehr passen nicht.")


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    """Mit einer Karte: Erst dann gibt es ein Board."""
    desk = Desk(tmp_path)
    desk.add()
    return desk


def known(desk: Desk) -> Knowledge:
    return desk.board.knowledge


def valid(desk: Desk) -> list[int]:
    insights = desk.board.look("hafen").contents.insights.values()
    return [each.number for each in insights if each.is_valid]


def insight(number: int = 1, title: str = "Türen", text: str = "", **more: object) -> Insight:
    base = Insight(number, Kind.TECHNIQUE, title, text, GAME, NOON, NOON)
    return replace(base, **more)  # pyright: ignore[reportArgumentType]


def test_an_entry_keeps_everything_it_was_given(desk: Desk, tmp_path: Path) -> None:
    draft = InsightDraft(Kind.PITFALL, " Greifer ", "Fehlt\nim ersten Bild.", "kran.gd", ("Spiel",))
    number = known(desk).note("hafen", draft, GAME)
    # Karten, Fragen und Wissen teilen sich eine Nummernfolge.
    assert number == 2
    kept = Desk(tmp_path).board.knowledge.look("hafen", number)
    assert (kept.kind, kept.title, kept.text) == (draft.kind, "Greifer", draft.text)
    assert (kept.proof, kept.roles, kept.by) == ("kran.gd", ("Spiel",), GAME)
    assert kept.at == kept.read
    assert kept.is_valid
    assert desk.add() == 3


def test_for_everyone_is_for_no_role_in_particular(desk: Desk) -> None:
    draft = replace(TURNING, roles=("alle", ""))
    number = known(desk).note("hafen", draft, GAME)
    assert known(desk).look("hafen", number).roles == ()


def test_knowledge_may_be_the_first_thing_at_the_board(tmp_path: Path) -> None:
    """Jedes Büro arbeitet am Board, auch ohne eine Karte."""
    desk = Desk(tmp_path)
    assert known(desk).note("hafen", TURNING, GAME) == 1
    assert desk.add() == 2


def test_what_is_too_long_or_missing_is_refused(desk: Desk) -> None:
    for draft, reason in [
        (replace(TURNING, title=" "), Reason.MISSING),
        (replace(TURNING, title="x" * 141), Reason.TOO_LONG),
        (replace(TURNING, text="x" * (LONGEST_TEXT + 1)), Reason.TOO_LONG),
        (replace(TURNING, proof="x" * 301), Reason.TOO_LONG),
        (replace(TURNING, roles=tuple(f"Rolle {n}" for n in range(11))), Reason.TOO_MANY),
    ]:
        with refused(reason):
            known(desk).note("hafen", draft, GAME)
    known(desk).note("hafen", replace(TURNING, text="x" * LONGEST_TEXT), GAME)


@pytest.mark.parametrize("actor", [LEAD, GAME, NOBODY])
def test_no_session_touches_a_decision_of_the_user(desk: Desk, actor: Actor) -> None:
    number = known(desk).note("hafen", DECIDED, USER)
    before = known(desk).look("hafen", number)
    for attempt in (
        lambda: known(desk).outdate("hafen", number, actor),
        lambda: known(desk).confirm("hafen", number, actor),
        lambda: known(desk).note("hafen", replace(TURNING, replaces=number), actor),
        lambda: known(desk).note("hafen", DECIDED, actor),
    ):
        with refused(Reason.USER_DECIDED):
            attempt()
    assert known(desk).look("hafen", number) == before
    assert valid(desk) == [number]


@pytest.mark.parametrize(
    ("actor", "may"),
    [(GAME, True), (SECOND_GAME, True), (LEAD, True), (USER, True), (ART, False), (NOBODY, False)],
)
def test_a_technique_changes_who_wrote_it_their_role_and_the_lead(
    desk: Desk, actor: Actor, may: bool
) -> None:
    number = known(desk).note("hafen", TURNING, GAME)
    if may:
        known(desk).outdate("hafen", number, actor)
    else:
        with refused(Reason.NOT_YOUR_INSIGHT, "Weiter am Spiel"):
            known(desk).outdate("hafen", number, actor)
    assert (valid(desk) == []) == may


def test_replacing_leaves_the_old_one_readable_and_points_to_the_new(desk: Desk) -> None:
    old = known(desk).note("hafen", TURNING, GAME)
    new = known(desk).note("hafen", replace(TURNING, title="Beides zugleich", replaces=old), GAME)
    assert valid(desk) == [new]
    replaced = known(desk).look("hafen", old)
    assert (replaced.title, replaced.outdated, replaced.replaced_by) == (TURNING.title, True, new)
    # Zweimal ersetzen geht nicht, und zurück gilt er nicht mehr: Sonst gälte beides.
    with refused(Reason.REPLACED, str(new)):
        known(desk).note("hafen", replace(TURNING, replaces=old), GAME)
    with refused(Reason.REPLACED):
        known(desk).confirm("hafen", old, USER)
    assert valid(desk) == [new]


def test_outdated_twice_is_told_once_and_can_be_taken_back(desk: Desk, tmp_path: Path) -> None:
    number = known(desk).note("hafen", TURNING, GAME)
    for _ in range(2):
        known(desk).outdate("hafen", number, USER)
    assert valid(desk) == []
    known(desk).confirm("hafen", number, USER)
    assert valid(desk) == [number]
    with BoardFile(tmp_path).reading("hafen") as sheet:
        told = [entry.what for entry in sheet.entries(number)]
    assert told == [What.CREATED, What.OUTDATED, What.CONFIRMED]


def test_other_numbers_are_no_entry(desk: Desk) -> None:
    question = desk.ask()
    for number, reason in ((1, Reason.NO_INSIGHT), (question, Reason.NO_INSIGHT)):
        with refused(reason):
            known(desk).look("hafen", number)
    with refused(Reason.UNKNOWN):
        known(desk).look("hafen", 99)
    entry = known(desk).note("hafen", TURNING, GAME)
    with refused(Reason.NO_CARD):
        desk.board.take("hafen", entry, GAME)
    with refused(Reason.NO_QUESTION):
        desk.answer(entry)


def test_who_reads_it_keeps_it_fresh_but_writes_at_most_once_a_day(desk: Desk) -> None:
    number = known(desk).note("hafen", TURNING, GAME)
    first = known(desk).look("hafen", number)
    change = desk.board.look("hafen").change
    known(desk).read("hafen", number)
    assert known(desk).look("hafen", number).read == first.read
    desk.clock.now += timedelta(days=61)
    assert known(desk).look("hafen", number).check_from == first.at + UNREAD
    assert known(desk).look("hafen", number).check_from < desk.clock.now
    assert known(desk).read("hafen", number).title == TURNING.title
    assert known(desk).look("hafen", number).check_from > desk.clock.now
    # Gelesen ist keine Änderung: Sonst lüde jede Seite das Board neu.
    assert desk.board.look("hafen").change == change


def test_the_user_says_it_still_holds(desk: Desk) -> None:
    number = known(desk).note("hafen", TURNING, GAME)
    desk.clock.now += timedelta(days=70)
    known(desk).confirm("hafen", number, USER)
    assert known(desk).look("hafen", number).check_from > desk.clock.now


def test_a_hidden_entry_is_gone_for_sessions(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.add()
    number = known(desk).note("hafen", TURNING, GAME)
    with BoardFile(tmp_path).changing("hafen") as sheet:
        sheet.save_insights((replace(known(desk).look("hafen", number), hidden=True),))
    assert valid(desk) == []
    with refused(Reason.HIDDEN):
        known(desk).outdate("hafen", number, GAME)


# --- Aus einer Antwort ------------------------------------------------------------------------


def answered(desk: Desk, words: str, reason: str | None, number: int, version: int = 1) -> bool:
    return desk.board.answer("hafen", number, words, version, USER, reason=reason)


def test_an_answer_becomes_a_decision_only_if_the_user_wants_it(desk: Desk) -> None:
    question = desk.ask(1)
    desk.answer(question, "Ja")
    assert desk.board.look("hafen").contents.insights == {}
    question = desk.ask(1)
    assert answered(desk, "Nur bei Flut", "Sonst laufen sie auf Grund.", question)
    [entry] = desk.board.look("hafen").contents.insights.values()
    assert (entry.kind, entry.title, entry.text) == (
        Kind.DECISION,
        "Bei Sturm offen?",
        "Nur bei Flut",
    )
    assert (entry.reason, entry.question, entry.by) == (
        "Sonst laufen sie auf Grund.",
        question,
        USER,
    )


def test_a_new_answer_replaces_the_decision_even_without_asking_for_it(desk: Desk) -> None:
    question = desk.ask()
    answered(desk, "Ja", "Erst einmal.", question)
    [first] = valid(desk)
    answered(desk, "Nein", None, question, 2)
    [second] = valid(desk)
    assert known(desk).look("hafen", first).replaced_by == second
    assert known(desk).look("hafen", second).text == "Nein"


def test_the_same_answer_again_adds_nothing(desk: Desk) -> None:
    question = desk.ask()
    answered(desk, "Ja", "Darum.", question)
    before = desk.board.look("hafen").contents.insights
    for reason in (None, "", "Darum."):
        answered(desk, "Ja", reason, question, desk.board.question("hafen", question).version)
    assert desk.board.look("hafen").contents.insights == before
    # Nur ein neuer Grund ist etwas Neues.
    answered(desk, "Ja", "Deshalb.", question, desk.board.question("hafen", question).version)
    assert len(valid(desk)) == 1
    assert known(desk).look("hafen", valid(desk)[0]).reason == "Deshalb."


def test_an_answer_that_is_refused_leaves_no_decision(desk: Desk) -> None:
    question = desk.ask()
    with refused(Reason.STALE):
        answered(desk, "Ja", "Darum.", question, 7)
    with refused(Reason.TOO_LONG):
        answered(desk, "Ja", "x" * 301, question)
    assert desk.board.look("hafen").contents.insights == {}
    # Beides gilt oder nichts: Auch die Antwort steht nicht da.
    assert desk.board.question("hafen", question).answer is None


def test_a_long_answer_fits_and_shows_that_it_was_cut(desk: Desk) -> None:
    question = desk.ask()
    answered(desk, "A" * 2_000, "G" * 300, question)
    [entry] = desk.board.look("hafen").contents.insights.values()
    assert len(entry.text) + len(entry.reason) == LONGEST_TEXT
    assert entry.text.endswith("…")


# --- Suchen -----------------------------------------------------------------------------------


@pytest.mark.parametrize("words", ["Türen", "TÜREN", "tueren", "tu\u0308ren", "türe grün", "17"])
def test_umlauts_are_found_however_they_are_written(words: str) -> None:
    door = insight(17, "Große Türen", "Immer in Grün")
    assert search([insight(1, "Kran"), door], words) == [door]


def test_every_word_counts_and_a_title_comes_first() -> None:
    title = insight(1, "Kran dreht")
    text = insight(2, "Greifer", "Der Kran dreht zu weit", at=NOON + timedelta(days=1))
    newer = insight(3, "Der Kran dreht nicht", at=NOON + timedelta(days=2))
    assert search([title, text, newer], "kran dreht") == [newer, title, text]
    assert search([title, text, newer], "kran weit") == [text]
    assert search([title], "schiff") == []
    old = insight(4, "Kran", outdated=True)
    assert search([old, insight(5, "Kran", hidden=True)], "kran") == []


def test_reason_proof_and_role_are_searched_too() -> None:
    entry = insight(reason="zu laut", proof="messung.md", roles=("Grafik",))
    for words in ("laut", "messung", "grafik"):
        assert search([entry], words) == [entry]


@given(st.text(max_size=30))
def test_every_entry_finds_itself(title: str) -> None:
    entry = insight(title=title)
    assert search([entry], title) == [entry]
    assert folded(folded(title)) == folded(title)


def test_a_role_gets_what_is_for_it_and_first_what_fits() -> None:
    everyone, game = insight(1, "Kisten stapeln"), insight(2, "Greifer", roles=("spiel",))
    art = insight(3, "Farben", roles=("Grafik",))
    everything = [everyone, game, art, insight(4, "Alt", outdated=True)]
    assert fitting(everything, GAME, "") == [game, everyone]
    assert fitting(everything, GAME, "Der Kran lässt Kisten fallen") == [everyone, game]
    assert fitting(everything, NOBODY, "") == [everyone]


# --- Aus den Dateien --------------------------------------------------------------------------


def found(title: str, origin: str = "", **more: object) -> Found:
    draft = replace(TURNING, title=title, **more)  # pyright: ignore[reportArgumentType]
    return Found(draft, ART, NOON - timedelta(days=9), origin or title)


def test_taking_over_twice_brings_everything_once(desk: Desk) -> None:
    notes = [found("Drehen"), found("Zu lang", text="x" * 601), found("Anlegen")]
    taken = known(desk).take_over("hafen", notes)
    assert (taken.count, taken.left) == (2, ("Zu lang",))
    first, second = valid(desk)
    entry = known(desk).look("hafen", first)
    assert (entry.by, entry.at) == (ART, NOON - timedelta(days=9))
    # Auch was inzwischen überholt ist, kommt nicht wieder.
    known(desk).outdate("hafen", first, USER)
    assert known(desk).take_over("hafen", notes).count == 0
    assert valid(desk) == [second]


def test_two_that_take_over_at_once_bring_everything_once(desk: Desk) -> None:
    notes = [found(f"Zettel {number}") for number in range(5)]
    with ThreadPoolExecutor(4) as pool:
        tries = [pool.submit(known(desk).take_over, "hafen", notes) for _ in range(4)]
    taken = [each.result() for each in tries]
    assert sorted(each.count for each in taken) == [0, 0, 0, 5]
    assert len(valid(desk)) == 5


def test_what_an_old_backup_hid_can_be_taken_over_again(desk: Desk, tmp_path: Path) -> None:
    known(desk).take_over("hafen", [found("Drehen")])
    [number] = valid(desk)
    with BoardFile(tmp_path).changing("hafen") as sheet:
        sheet.save_insights((replace(known(desk).look("hafen", number), hidden=True),))
    assert Counting(BoardFile(tmp_path)).tallies()["hafen"].origins == frozenset()
    assert known(desk).take_over("hafen", [found("Drehen")]).count == 1


def test_if_the_decision_cannot_be_written_the_answer_does_not_count(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    question = desk.ask()

    def full(*_: object) -> None:
        raise sqlite3.OperationalError("disk is full")

    monkeypatch.setattr("officorama.board.adapters.board_file._Sheet.save_insights", full)
    with pytest.raises(BoardError):
        answered(desk, "Ja", "Darum.", question)
    assert desk.board.question("hafen", question).answer is None


def test_an_office_without_a_card_takes_over_what_is_in_its_files(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    known(desk).take_over("hafen", [found("Drehen")])
    [insight] = desk.board.look("hafen").contents.insights.values()
    assert insight.title == "Drehen"


def test_knowledge_was_never_laid_aside(desk: Desk) -> None:
    """In `AUFGABEN.md` stand es nie: Wer in einer älteren Version zur Datei zurückging, hat es
    weiter und schreibt es weiter."""
    number = known(desk).note("hafen", TURNING, GAME)
    moved_out(desk.folder)
    assert valid(desk) == [number]
    known(desk).confirm("hafen", number, USER)
    known(desk).take_over("hafen", [found("Drehen")])
    assert len(valid(desk)) == 2


# --- Die Datei --------------------------------------------------------------------------------


@pytest.mark.parametrize("steps", [1, 2])
def test_a_board_from_before_gets_its_knowledge_and_keeps_the_rest(
    tmp_path: Path, steps: int
) -> None:
    with BoardFile(tmp_path, STEPS[:steps]).changing("hafen"):
        pass
    with closing(sqlite3.connect(tmp_path / NAME, autocommit=True)) as file:
        file.execute(
            "INSERT INTO card (office, number, title, description, done_when, files, needs,"
            " version, stage, place, priority, builders, reopened, hidden)"
            " VALUES ('hafen', 1, 'Kran', '', '', '[]', '[]', 1, 'ideen', 0, 'normal', '[]', 0, 0)"
        )
    board = Board(BoardFile(tmp_path), lambda: NOON)
    number = board.knowledge.note("hafen", TURNING, GAME)
    assert number == 2
    assert board.card("hafen", 1).card.texts.title == "Kran"
    assert board.knowledge.look("hafen", 2).title == TURNING.title


def test_reading_works_even_if_nothing_can_be_written(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    number = known(desk).note("hafen", TURNING, GAME)
    desk.clock.now += timedelta(days=3)

    def locked(*_: object) -> None:
        raise sqlite3.OperationalError("database is locked")

    monkeypatch.setattr("officorama.board.adapters.board_file._Sheet.save_insights", locked)
    assert known(desk).read("hafen", number).title == TURNING.title


def test_a_role_that_is_renamed_keeps_its_knowledge(desk: Desk) -> None:
    number = known(desk).note("hafen", replace(TURNING, roles=("Spiel", "Grafik")), GAME)
    rename(desk.board, "hafen", "Spiel", "Hafen")
    assert known(desk).look("hafen", number).roles == ("Hafen", "Grafik")


def test_what_an_older_version_laid_aside_follows_its_role(desk: Desk) -> None:
    """Holt der Nutzer es wieder, hängt an der Rolle noch alles, was für sie war."""
    card = desk.add(meant_for=Meant("Spiel"))
    number = known(desk).note("hafen", replace(TURNING, roles=("Spiel",)), GAME)
    moved_out(desk.folder)
    rename(desk.board, "hafen", "Spiel", "Hafen")
    before = desk.board.before_move("hafen")
    assert before.contents.cards[card].meant_for == Meant("Hafen")
    assert before.contents.insights[number].roles == ("Hafen",)
