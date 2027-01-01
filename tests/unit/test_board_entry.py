"""Der Einstieg und die Übergaben am Board (docs/adr/0040-einstieg.md)."""

import io
import json
import re
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.board.adapters import entry_call, mcp_call, mcp_server
from officorama.board.adapters.access_files import FOLDER, AccessFiles
from officorama.board.adapters.board_file import BoardFile
from officorama.board.adapters.mcp_call import desk_of
from officorama.board.adapters.step_file import StepFiles
from officorama.board.application.board import Board
from officorama.board.application.briefing import LONGEST, Briefing
from officorama.board.application.counting import Counting
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Card, Column, Contents, Priority, Question, Texts
from officorama.board.domain.catching_up import CatchUp, first_step
from officorama.board.domain.handing_over import NO_CARD, Handed, Held
from officorama.board.domain.history import Entry, What
from officorama.board.domain.insight import Insight, Kind
from officorama.board.domain.knowledge import Found, InsightDraft
from officorama.board.domain.refusals import Reason
from officorama.board.domain.roster import BoardRole
from officorama.board.domain.rules import Draft
from officorama.board.domain.wording import LONGEST_HANDOVER, LONGEST_NAME, LONGEST_TITLE
from officorama.shared.language import Language, catalogues
from tests.unit.boards import (
    ART,
    FOR_GAME,
    GAME,
    LEAD,
    NOBODY,
    NOON,
    SECOND_GAME,
    Desk,
    moved_out,
    refused,
)
from tests.unit.language import german
from tests.unit.session import known

DOES = "Baut, was sich bewegt."
STAMP = r"\d\d\.\d\d\. \d\d:\d\d"


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def at_work(desk: Desk, actor: Actor = GAME, does: str = DOES) -> ToolDesk:
    return ToolDesk(desk.board, desk.office, actor, german, desk.clock, does)


def held(desk: Desk, texts: Texts, actor: Actor = GAME) -> int:
    draft = Draft(texts, Column.NEXT, meant_for=Meant(actor.name, actor.id))
    number = desk.board.create(desk.office, draft, USER)
    desk.board.take(desk.office, number, actor)
    return number


def test_the_entry_has_everything_to_begin_with(desk: Desk) -> None:
    crane = held(
        desk, Texts("Kran", "Er soll drehen.", "50 Kisten verladen sind", ("game/hafen/kran.gd",))
    )
    held(desk, Texts("Möwen", files=("game\\Hafen",)), ART)
    held(desk, Texts("Nebel", files=("game/nebel.gd", "game/haf")), LEAD)
    at_work(desk).hand_over(None, "Fertig: der Greifer.\nEs fehlt: das Laden.")
    desk.answer(desk.ask(crane), "Nur bei Flut")
    desk.ask(crane)
    assert at_work(desk).begin().splitlines() == [
        "Dein Einstieg vom Board, Stand 28.12. 12:11. Er reicht zum Anfangen, lies weitere Dateien "
        "erst, wenn du sie brauchst.",
        "Du bist Spiel.",
        "Deine Aufgabe: Baut, was sich bewegt.",
        "Deine Karte 1: Kran",
        "Fertig, wenn: 50 Kisten verladen sind",
        "Er soll drehen.",
        "Dateien: game/hafen/kran.gd",
        "Übergabe vom 28.12. 12:07, Weiter am Spiel: Fertig: der Greifer.",
        "Es fehlt: das Laden.",
        "An denselben Dateien arbeitet Grafik, Karte 2: game\\Hafen",
        "Antwort auf Frage 4 „Bei Sturm offen?“: Nur bei Flut",
        "Noch ohne Antwort des Nutzers: 5",
        "Kommentare und Verlauf: `karte` mit 1.",
        "Alles andere: `aufgaben`.",
    ]


def test_without_a_card_it_says_what_comes_next(desk: Desk) -> None:
    desk.add("Tor", priority=Priority.HIGH, needs=(desk.add("Fundament", meant_for=None),))
    for title in ("Mole", "Lampen", "Bojen"):
        desk.add(title)
    text = at_work(desk).begin()
    assert "Du hast gerade keine Karte.\nAls Nächstes für dich:\n2 Tor (hoch, wartet auf 1)" in text
    assert "… und 1 weitere mit `aufgaben`" in text
    assert "Noch nicht verteilt" not in text
    assert "Noch nicht verteilt: 1" in at_work(desk, LEAD).begin()
    # Wer keine Rolle hat, liest auch keine.
    nobody = at_work(desk, NOBODY).begin()
    assert "Du bist" not in nobody
    assert "Deine Aufgabe" not in nobody


def test_a_role_without_a_card_hands_over_to_its_next_session(desk: Desk) -> None:
    desk.add("Tor", meant_for=None)
    assert (
        at_work(desk)
        .hand_over(None, "Alles geprüft, nichts offen.")
        .startswith("Die Übergabe steht am Board, für deine Rolle.")
    )
    # `/clear` oder abgelöst: Die nächste mit dieser Rolle liest sie, andere nicht.
    assert "Weiter am Spiel: Alles geprüft, nichts offen." in at_work(desk, SECOND_GAME).begin()
    assert "Alles geprüft" not in at_work(desk, ART).begin()
    assert "Alles geprüft" not in at_work(desk, NOBODY).begin()


NOTHING_YET = (
    "Am Board hängt noch nichts. Stehen in docs/team/AUFGABEN.md Aufgaben, holt der Nutzer sie im "
    "Büro aufs Board. Leg sie nicht selbst an."
)


def says_that_the_tasks_may_wait_in_the_file(desk: Desk) -> None:
    """Sonst legte die Leitung sie an, und nach dem Übernehmen hingen sie doppelt da."""
    art = at_work(desk, ART)
    assert "Leg sie nicht selbst an, sonst hängen sie doppelt da" in art.welcome()
    assert (art.begin(), art.tasks(), art.unasked()) == (NOTHING_YET, NOTHING_YET, "")


def test_knowledge_alone_does_not_fill_the_board(desk: Desk) -> None:
    nets = Found(InsightDraft(Kind.TECHNIQUE, "Netze"), LEAD, NOON, "brett:netze")
    desk.board.knowledge.take_over(desk.office, [nets])
    begin = at_work(desk).begin()
    assert "Netze" in begin
    assert begin.endswith(f"\n{NOTHING_YET}")
    assert at_work(desk).tasks() == NOTHING_YET


def test_an_office_without_a_card_takes_a_handover(desk: Desk, tmp_path: Path) -> None:
    """Jedes Büro arbeitet am Board, auch wenn dort noch nichts hängt."""
    at_work(desk).hand_over(None, "Fertig: der Greifer.")
    [entry] = desk.board.handovers(desk.office)
    assert (entry.number, entry.who, entry.text) == (NO_CARD, GAME, "Fertig: der Greifer.")
    store = BoardFile(tmp_path)
    assert list(store.changes()) == [desk.office]
    assert [each.by for each in Counting(store).tallies()[desk.office].handed] == [GAME]
    # Die Nächste mit dieser Rolle liest sie, und jede, dass die Aufgaben noch kommen.
    begin = at_work(desk, SECOND_GAME).begin()
    assert "Fertig: der Greifer." in begin
    assert begin.endswith(f"\n{NOTHING_YET}")
    says_that_the_tasks_may_wait_in_the_file(desk)
    assert "Fertig: der Greifer." in at_work(desk, SECOND_GAME).unasked()
    assert "Greifer" not in at_work(desk, ART).begin()
    # Eine Karte, die es nicht gibt, bekommt auch hier keine.
    with refused(Reason.UNKNOWN, "1"):
        at_work(desk).hand_over(1, "Fertig: der Greifer.")
    desk.add("Kran")
    begin = at_work(desk, SECOND_GAME).begin()
    assert "Fertig: der Greifer." in begin
    assert NOTHING_YET not in begin
    assert "Das Board gilt statt AUFGABEN.md" in at_work(desk).welcome()
    assert NOTHING_YET not in at_work(desk).tasks()


def test_a_handover_goes_to_no_card_an_older_version_laid_aside(desk: Desk) -> None:
    crane = held(desk, Texts("Kran"))
    at_work(desk).hand_over(crane, "Fertig: der Greifer.")
    moved_out(desk.folder)
    with refused(Reason.HIDDEN):
        at_work(desk).hand_over(crane, "Es fehlt das Laden.")
    # Ohne Karte übergibt die Rolle.
    at_work(desk).hand_over(None, "Es fehlt das Laden.")
    entries = desk.board.handovers(desk.office)
    assert {entry.number for entry in entries} == {crane, NO_CARD}
    assert "Es fehlt das Laden." in at_work(desk, SECOND_GAME).unasked()
    begin = at_work(desk, SECOND_GAME).begin()
    assert "Es fehlt das Laden." in begin
    assert "der Greifer" not in begin
    assert begin.endswith(f"\n{NOTHING_YET}")
    says_that_the_tasks_may_wait_in_the_file(desk)
    # Wer abgelöst wird, holt sie damit nicht hervor.
    desk.board.pass_on(desk.office, GAME.id, SECOND_GAME)
    assert (desk.card(crane).holder, desk.card(crane).hidden) == (GAME, True)
    assert desk.board.before_move(desk.office).aside == {crane}


def test_the_entry_names_the_old_number_from_the_file(desk: Desk, tmp_path: Path) -> None:
    crane = held(desk, Texts("Kran"))
    with BoardFile(tmp_path).changing(desk.office) as sheet:
        sheet.save_cards([replace(desk.card(crane), known_as="5a")])
    assert f"{crane} (5a)" in at_work(desk).begin()


def test_the_latest_handover_counts_and_older_ones_stay_in_the_history(desk: Desk) -> None:
    crane = held(desk, Texts("Kran"))
    work = at_work(desk)
    assert work.hand_over(crane, "Erste.") == (
        "Die Übergabe steht an Karte 1 und gilt statt der vorigen."
    )
    work.report(crane, "Dazwischen.")
    work.hand_over(crane, "Zweite.")
    entry, card = work.begin(), work.card(crane)
    assert ("Zweite." in entry, "Erste." in entry) == (True, False)
    assert card.index("Zweite.") < card.index("Kommentare:") < card.index("Erste.")
    assert desk.history(crane)[-3:] == [What.HANDED_OVER, What.COMMENTED, What.HANDED_OVER]


def test_an_answer_in_between_is_in_the_next_entry(desk: Desk) -> None:
    crane = held(desk, Texts("Kran"))
    question = desk.ask(crane)
    before = at_work(desk).begin()
    desk.answer(question, "Nur bei Flut")
    after = at_work(desk).begin()
    assert "Noch ohne Antwort des Nutzers: 2" in before
    assert "Antwort auf Frage 2 „Bei Sturm offen?“: Nur bei Flut" in after
    desk.clock.now += timedelta(days=8)
    assert "Nur bei Flut" not in at_work(desk).begin()


def test_only_who_has_the_card_hands_it_over(desk: Desk) -> None:
    crane, idle = held(desk, Texts("Kran")), desk.add("Tor")
    with refused(Reason.NOT_YOURS, "nicht du"):
        at_work(desk, ART).hand_over(crane, "x")
    with refused(Reason.WRONG_COLUMN):
        at_work(desk).hand_over(idle, "x")
    with refused(Reason.TOO_LONG, "Die Übergabe"):
        at_work(desk).hand_over(crane, "x" * (LONGEST_HANDOVER + 1))
    with refused(Reason.MISSING, "Die Übergabe fehlt"):
        at_work(desk).hand_over(crane, "  ")
    held(desk, Texts("Mole"))
    with refused(
        Reason.WHICH_CARD,
        "Du hast mehrere Karten: 1, 3. Sag mit `nummer`, für welche die Übergabe ist, oder mit 0",
    ):
        at_work(desk).hand_over(None, "x")
    assert What.HANDED_OVER not in desk.history(crane)


def handed_in(desk: Desk) -> int:
    """Karte, an der Spiel eine falsche Übergabe schrieb, bevor es sie abgab."""
    crane = held(desk, Texts("Kran"))
    at_work(desk).hand_over(crane, "Falsch.")
    desk.board.submit(desk.office, crane, GAME)
    return crane


def test_whoever_handed_a_card_in_still_corrects_the_handover(desk: Desk) -> None:
    crane = handed_in(desk)
    held(desk, Texts("Mole"))  # Es hat schon die nächste und meint trotzdem die abgegebene.
    said = at_work(desk).hand_over(crane, "Richtig.")
    assert said == f"Die Übergabe steht an Karte {crane} und gilt statt der vorigen."
    card = desk.card(crane)
    assert (card.column, card.holder) == (Column.CHECKING, None)
    texts = [each.text for each in desk.detail(crane).entries if each.what is What.HANDED_OVER]
    assert texts == ["Falsch.", "Richtig."]
    read = at_work(desk, ART).card(crane)
    assert read.index("Richtig.") < read.index("Falsch.")


def test_once_a_card_is_open_again_or_done_nobody_corrects_it(desk: Desk) -> None:
    crane = handed_in(desk)
    desk.board.reopen(desk.office, crane, ART, "Er klemmt.")
    with refused(Reason.WRONG_COLUMN, "Als Nächstes"):
        at_work(desk).hand_over(crane, "Richtig.")
    desk.board.take(desk.office, crane, GAME)  # Wer sie wieder nimmt, übergibt wie immer.
    at_work(desk).hand_over(crane, "Richtig.")
    desk.board.submit(desk.office, crane, GAME)
    desk.board.approve(desk.office, crane, ART)
    with refused(Reason.WRONG_COLUMN, "Fertig"):
        at_work(desk).hand_over(crane, "Zu spät.")


def test_once_someone_else_took_the_card_only_they_hand_it_over(desk: Desk) -> None:
    crane = handed_in(desk)
    desk.board.reopen(desk.office, crane, ART, "Er klemmt.")
    desk.board.assign(desk.office, crane, FOR_GAME, USER)
    desk.board.take(desk.office, crane, SECOND_GAME)
    with refused(Reason.NOT_YOURS, "Spiel 2, nicht du"):
        at_work(desk).hand_over(crane, "Richtig.")
    desk.board.submit(desk.office, crane, SECOND_GAME)
    # Beide haben sie gebaut, berichtigen kann nur, wer es zuletzt war.
    with refused(Reason.NOT_LAST_BUILDER, "zuletzt Spiel 2 gebaut, nicht du"):
        at_work(desk).hand_over(crane, "Richtig.")
    at_work(desk, SECOND_GAME).hand_over(crane, "Richtig.")


def test_whoever_never_had_the_card_does_not_correct_it(desk: Desk) -> None:
    crane = handed_in(desk)
    for stranger in (ART, LEAD, SECOND_GAME):
        with refused(Reason.NOT_LAST_BUILDER, "Weiter am Spiel"):
            at_work(desk, stranger).hand_over(crane, "x")
    # Aus der Datei übernommen: Wer sie baute, weiß niemand.
    with BoardFile(desk.folder).changing(desk.office) as sheet:
        sheet.save_cards([replace(desk.card(crane), builders=())])
    with refused(Reason.WRONG_COLUMN):
        at_work(desk).hand_over(crane, "x")


@pytest.mark.parametrize("cards", [0, 1, 2])
def test_zero_means_the_role_however_many_cards_someone_has(desk: Desk, cards: int) -> None:
    mine = [held(desk, Texts(f"Karte {number}")) for number in range(cards)]
    said = at_work(desk).hand_over(NO_CARD, "Stand der Rolle.")
    assert said.startswith("Die Übergabe steht am Board, für deine Rolle.")
    [entry] = desk.board.handovers(desk.office)
    assert (entry.number, entry.text) == (NO_CARD, "Stand der Rolle.")
    assert all(What.HANDED_OVER not in desk.history(number) for number in mine)
    assert "Stand der Rolle." in at_work(desk, SECOND_GAME).begin()


def test_the_next_session_reads_the_corrected_handover(desk: Desk) -> None:
    """So geschah es: Die Übergabe zur Karte, gleich danach der allgemeine Stand, der auch an die
    Karte kam, und schon war sie abgegeben."""
    crane = held(desk, Texts("Kran"))
    work = at_work(desk)
    work.hand_over(crane, "An der Karte fehlt das Laden.")
    said = work.hand_over(None, "Allgemein: alles committet.")
    assert f"an Karte {crane}" in said
    work.submit(crane, proof="Probiert")
    work.hand_over(crane, "An der Karte fehlt das Laden.")
    work.hand_over(NO_CARD, "Allgemein: alles committet.")
    desk.board.reopen(desk.office, crane, ART, "Er klemmt.")
    desk.board.assign(desk.office, crane, FOR_GAME, USER)
    desk.board.take(desk.office, crane, SECOND_GAME)
    begin = at_work(desk, SECOND_GAME).begin()
    assert "Weiter am Spiel: An der Karte fehlt das Laden." in begin
    assert "Allgemein" not in begin


def test_several_cards_are_named(desk: Desk) -> None:
    for title in ("Kran", "Mole", "Tor", "Boje", "Netz"):
        held(desk, Texts(title))
    text = at_work(desk).begin()
    assert "Deine Karte 1: Kran" in text
    assert "Auch deine:\n2 Mole\n3 Tor\n4 Boje\n… und 1 weitere mit `aufgaben`" in text


def test_whoever_has_a_new_name_is_still_nobody_else(desk: Desk) -> None:
    held(desk, Texts("Kran", files=("game/kran.gd",)))
    held(desk, Texts("Haken", files=("game/kran.gd",)), Actor(GAME.id, "Kräne", "Hafen"))
    assert "An denselben Dateien" not in at_work(desk).begin()


def test_many_at_the_same_files_are_counted(desk: Desk) -> None:
    held(desk, Texts("Kran", files=("game/kran.gd",)))
    for number in range(5):
        held(desk, Texts(f"K{number}", files=("game/Kran.gd",)), Actor(f"p-{number}", f"P{number}"))
    text = at_work(desk).begin()
    assert text.count("An denselben Dateien arbeitet") == 3
    assert "Ebenso die Karten 5, 6" in text


LONG = "Wort " * 20_000


def test_the_longest_card_is_cut_where_everyone_can_see(desk: Desk) -> None:
    files = tuple(f"game/hafen/teil-{number}.gd" for number in range(20))
    crane = held(desk, Texts("K" * 140, "Wort " * 1_500, "man " * 100, files))
    work = at_work(desk, does=LONG)
    work.hand_over(crane, "Ü" * LONGEST_HANDOVER)
    text = work.begin()
    assert len(text) <= LONGEST
    # Die Übergabe steht ganz da, gekürzt ist die Beschreibung.
    assert "Ü" * LONGEST_HANDOVER in text
    assert f" … mehr mit Karte {crane}\nÜbergabe vom" in text
    assert text.endswith("Alles andere: `aufgaben`.")


@pytest.mark.parametrize("language", list(Language))
@pytest.mark.parametrize("busy", [True, False])
def test_the_handover_stays_whole_when_everything_is_long(
    desk: Desk, tmp_path: Path, busy: bool, language: Language
) -> None:
    lead = Actor("p-9", "N" * LONGEST_NAME, "Leitung")
    files = tuple(f"game/hafen/{'x' * 60}-{number}.gd" for number in range(20))
    texts = Texts("K" * LONGEST_TITLE, "Wort " * 1_500, "man " * 100, files)
    for number in range(5):
        needs = tuple(desk.add("Fundament", meant_for=None) for _ in range(4))
        meant = Meant("Leitung")
        desk.add("T" * LONGEST_TITLE, priority=Priority.URGENT, needs=needs, meant_for=meant)
        if busy:
            held(desk, texts, lead)
            held(desk, texts, Actor(f"p-{number}", f"{number}" * LONGEST_NAME))
    mine = next(
        (
            each.number
            for each in desk.board.look(desk.office).contents.cards.values()
            if each.holder == lead
        ),
        0,
    )
    for _ in range(5):
        desk.answer(desk.ask(mine or None, actor=lead), "A" * 200)
        desk.ask(mine or None, actor=lead)
    with BoardFile(tmp_path).changing(desk.office) as sheet:
        old = "5" * LONGEST_NAME
        sheet.save_cards([replace(card, known_as=old) for card in sheet.contents().cards.values()])
    work = ToolDesk(
        desk.board,
        desk.office,
        lead,
        lambda each: catalogues().say(each, language),
        desk.clock,
        LONG,
    )
    before = work.begin()
    work.hand_over(mine or None, "Ü" * LONGEST_HANDOVER)
    text = work.begin()
    assert len(before) <= LONGEST
    assert len(text) <= LONGEST
    assert "Ü" * LONGEST_HANDOVER in text
    # Was fehlt, steht da, und auch, womit man es liest.
    assert [line for line in text.splitlines() if line.startswith("… ") and "`spalte`" in line]
    if busy:
        assert f" {mine}\n" in text.split("Ü")[0]


def test_the_lists_give_way_before_the_answers(desk: Desk) -> None:
    for _ in range(4):
        desk.add("T" * LONGEST_TITLE, priority=Priority.URGENT, meant_for=Meant("Leitung"))
    for _ in range(3):
        desk.answer(desk.ask(None, actor=LEAD), "A" * 200)
    work = at_work(desk, LEAD, LONG)
    work.hand_over(None, "Ü" * LONGEST_HANDOVER)
    text = work.begin()
    assert text.count("Antwort auf Frage") == 3
    assert "weitere mit `aufgaben`" not in text
    cut = "… hier fehlt etwas: `aufgaben`, für die Karten anderer mit `spalte`, und `wissen`"
    assert text.splitlines()[-2:] == [cut, "Alles andere: `aufgaben`."]


def test_the_entry_names_the_team_and_what_each_role_does(desk: Desk) -> None:
    held(desk, Texts("Kran"))
    team = (BoardRole("Leitung", "verteilt"), BoardRole("Spiel", "baut"), BoardRole("Licht"))
    desk.board.roles.keep(desk.office, team)
    assert "Im Team: Leitung (verteilt), Licht" in at_work(desk).begin().splitlines()
    # Bei jeder nur der Anfang ihres Satzes, und ist gar kein Platz mehr, nur die Namen.
    desk.board.roles.keep(desk.office, (BoardRole("Leitung", "viel " * 40), *team[1:]))
    [line] = [each for each in at_work(desk).begin().splitlines() if each.startswith("Im Team")]
    assert line.startswith("Im Team: Leitung (viel viel")
    assert len(line) < 90
    for _ in range(3):
        desk.answer(desk.ask(None, actor=LEAD), "A" * 200)
    many = tuple(BoardRole(f"Rolle {number}", "viel " * 40) for number in range(11))
    desk.board.roles.keep(desk.office, (*team[:2], *many[:10]))
    work = at_work(desk, LEAD, LONG)
    work.hand_over(None, "Ü" * LONGEST_HANDOVER)
    names = ", ".join(each.name for each in many[:10])
    assert f"Im Team: Spiel, {names}" in work.begin().splitlines()


def test_the_entry_names_what_is_known_about_the_card(desk: Desk) -> None:
    held(desk, Texts("Kran lässt Kisten fallen"))
    note = desk.board.knowledge.note
    for title in (
        "Ton leiser",
        "Farben mischen",
        "Wege kürzen",
        "Kisten greifen, dann drehen",
    ):
        note(desk.office, InsightDraft(Kind.TECHNIQUE, title), ART)
    note(desk.office, InsightDraft(Kind.PITFALL, "Nur für Grafik", roles=("Grafik",)), ART)
    text = at_work(desk).begin()
    # Zuerst, was zur Karte passt, und nur, was für diese Rolle ist.
    assert "Aus dem Wissen:\n5 Kisten greifen, dann drehen\n4 Wege kürzen\n" in text
    assert "… und 1 weitere mit `wissen`" in text
    assert "Nur für Grafik" not in text
    assert "Nur für Grafik" in at_work(desk, ART).begin()


def test_an_empty_board_says_nothing_unasked(desk: Desk, tmp_path: Path) -> None:
    assert at_work(desk).unasked() == ""
    assert at_work(desk).begin().startswith("Am Board hängt noch nichts.")
    desk.add()
    assert at_work(desk).unasked().startswith("Dein Einstieg vom Board")
    (tmp_path / "board.db").write_bytes(b"Das war einmal ein Board. " * 400)
    for rest in tmp_path.glob("board.db-*"):
        rest.unlink()
    assert at_work(desk).unasked() == ""


words = st.text(st.sampled_from("abü \n„“{}…`"), max_size=9_000)
short = st.text(st.characters(codec="utf-8", exclude_categories=("C", "Z")), max_size=200)

titles = st.text(
    st.characters(codec="utf-8", exclude_categories=("C", "Z")), max_size=LONGEST_TITLE
)


@given(
    cards=st.lists(
        st.tuples(titles, words, words, st.lists(short, max_size=20), st.booleans()), max_size=9
    ),
    handover=st.text(st.sampled_from("abü \n{"), max_size=LONGEST_HANDOVER),
    answers=st.lists(st.tuples(words, words), max_size=6),
    known_titles=st.lists(titles, max_size=6),
    does=words,
    leads=st.booleans(),
    team=st.lists(st.text(max_size=200), max_size=12),
)
def test_the_entry_never_gets_longer(
    cards: Sequence[tuple[str, str, str, list[str], bool]],
    handover: str,
    answers: Sequence[tuple[str, str]],
    known_titles: Sequence[str],
    does: str,
    leads: bool,
    team: Sequence[str],
) -> None:
    me = Actor("p-1", "N" * 100, "Leitung" if leads else "R" * 100)
    other = Actor("p-2", "M" * 100)
    contents = Contents(
        {
            number: Card(
                number,
                Texts(title, description, done, tuple(files)),
                column=Column.RUNNING if number % 3 else Column.NEXT,
                place=number,
                holder=(me if mine else other) if number % 3 else None,
                meant_for=Meant(me.role or "") if mine else None,
            )
            for number, (title, description, done, files, mine) in enumerate(cards, 1)
        },
        {
            100 + index: Question(
                number=100 + index,
                text=text,
                background="",
                answers=("Ja", "Nein"),
                recommendation="Ja",
                asked_by=me,
                asked_at=NOON,
                answer=answer,
                answered_at=NOON,
            )
            for index, (text, answer) in enumerate(answers)
        },
        {
            200 + index: Insight(200 + index, Kind.TECHNIQUE, title, "", me, NOON, NOON)
            for index, title in enumerate(known_titles)
        },
    )
    handovers = [
        Entry(number, NOON, other, What.HANDED_OVER, handover) for number in (*contents.cards, 0)
    ]
    handovers.append(Entry(NO_CARD, NOON, me, What.HANDED_OVER, handover))
    roster = tuple(BoardRole(f"{number}" * 40, task) for number, task in enumerate(team))
    text = Briefing(contents, handovers, me, does, german, NOON, roster=roster).text()
    assert len(text) <= LONGEST
    assert text.endswith("Alles andere: `aufgaben`.")
    assert handover in text


# Weitergeben.


def test_whoever_takes_over_has_the_cards(desk: Desk) -> None:
    crane, idea = held(desk, Texts("Kran")), desk.add("Tor", meant_for=Meant("Spiel", GAME.id))
    rest = desk.add("Mole", meant_for=FOR_GAME)
    at_work(desk).hand_over(None, "Es fehlt das Laden.")
    before = desk.card(rest)
    desk.board.pass_on(desk.office, GAME.id, SECOND_GAME)
    card = desk.card(crane)
    assert (card.holder, card.builders) == (SECOND_GAME, (GAME, SECOND_GAME))
    assert desk.card(idea).meant_for == Meant(SECOND_GAME.name, SECOND_GAME.id)
    assert desk.card(rest) == before
    last = desk.detail(crane).entries[-1]
    assert (last.who, last.what, last.text) == (USER, What.PASSED_ON, SECOND_GAME.name)
    assert "Es fehlt das Laden." in at_work(desk, SECOND_GAME).begin()
    # Noch einmal ändert nichts mehr, und zurück geht es genauso.
    count = len(desk.history(crane))
    desk.board.pass_on(desk.office, GAME.id, SECOND_GAME)
    assert len(desk.history(crane)) == count
    desk.board.pass_on(desk.office, SECOND_GAME.id, GAME)
    assert desk.card(crane).holder == GAME


def test_without_cards_no_board_comes_into_being(tmp_path: Path) -> None:
    Board(BoardFile(tmp_path), lambda: NOON).pass_on("hafen", GAME.id, SECOND_GAME)
    assert list(tmp_path.iterdir()) == []


def test_the_office_sees_who_has_handed_over(desk: Desk, tmp_path: Path) -> None:
    held(desk, Texts("Kran"))
    held(desk, Texts("Mole"), ART)
    at_work(desk).hand_over(None, "Eins.")
    at_work(desk).hand_over(None, "Zwei.")
    at_work(desk, LEAD).hand_over(None, "Drei.")
    tally = Counting(BoardFile(tmp_path)).tallies()["hafen"]
    start = NOON + timedelta(minutes=6)
    assert tally.held == (Held(1, GAME, start), Held(2, ART, None))
    assert tally.handed == (Handed(GAME, start), Handed(LEAD, start + timedelta(minutes=1)))


# Der Hook und das Werkzeug.


def ran(command: Sequence[str]) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(command, capture_output=True, check=False)


def without_time(output: bytes) -> str:
    """Der Hook hat seine eigene Uhr: Zwischen zwei Aufrufen kann die Minute umspringen."""
    text, found = re.subn(rf"Stand {STAMP}\.", "Stand jetzt.", output.decode())
    assert found == 1
    return text


def test_the_hook_gives_the_entry_and_never_disturbs(
    desk: Desk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # Hier steht die Uhr, im Hook geht sie: Die Zeiten sind also immer verschieden.
    monkeypatch.setattr(mcp_call, "now", lambda: NOON)
    known(tmp_path, (GAME,))
    files = AccessFiles(tmp_path, sys.executable)
    files.write("hafen", GAME.id, "Spiel", "Baut Kräne.")
    command = files.entry("hafen", GAME.id)
    out = io.BytesIO()
    assert entry_call.main([str(tmp_path), "hafen", GAME.id], out) == 0
    assert out.getvalue() == b""
    held(desk, Texts("Kran"))
    assert entry_call.main([str(tmp_path), "hafen", GAME.id], out) == 0
    done = ran(command)
    assert without_time(done.stdout) == without_time(out.getvalue())
    assert (done.returncode, done.stderr) == (0, b"")
    assert done.stdout.isascii()
    said = json.loads(done.stdout)["hookSpecificOutput"]
    assert said["hookEventName"] == "SessionStart"
    assert "Deine Aufgabe: Baut Kräne.\nDeine Karte 1: Kran" in said["additionalContext"]
    moved = str(tmp_path / "weg")
    gone = [moved if each == mcp_server.SOURCES else each for each in command]
    nothing = ran(gone)
    assert (nothing.returncode, nothing.stdout, nothing.stderr) == (0, b"", b"")


def test_who_is_far_behind_reads_that_before_the_card(
    desk: Desk, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(mcp_call, "now", lambda: NOON)
    known(tmp_path, (GAME,))
    AccessFiles(tmp_path, sys.executable).write("hafen", GAME.id, "Spiel", "Baut Kräne.")
    held(desk, Texts("Kran"))
    steps = StepFiles(tmp_path)

    def entry() -> str:
        return mcp_call.desk_of(str(tmp_path), "hafen", GAME.id).unasked()

    plain = entry()
    steps.note(GAME.id, CatchUp("kran", "origin/main", 1, ("a.gd", "b.gd")))
    assert steps.of(GAME.id) == CatchUp("kran", "origin/main", 1, ("a.gd", "b.gd"))
    first = (
        "Dein erster Schritt, noch vor der Karte: Der Branch `kran` liegt 1 Commit hinter "
        "`origin/main` und stößt mit ihm zusammen: a.gd, b.gd. "
    )
    assert first in entry()
    assert entry().index(first) < entry().index("Deine Karte 1: Kran")
    many = tuple(f"ordner/{number}.gd" for number in range(400))
    steps.note(GAME.id, CatchUp("k" * 5000, "main", 40, many))
    assert len(entry()) <= LONGEST
    path = tmp_path / FOLDER / f"{GAME.id}.aufholen.json"
    for broken in ("[]", "kaputt", '{"branch": "kran"}'):
        path.write_text(broken, encoding="utf-8")
        assert entry() == plain
    row = '{"branch": "kran", "hauptbranch": "main", "hinter": 40, "dateien": 3}'
    path.write_text(row, encoding="utf-8")
    assert steps.of(GAME.id) == CatchUp("kran", "main", 40)
    for _ in range(2):  # Auch wenn schon nichts mehr dasteht.
        steps.note(GAME.id, None)
        assert entry() == plain
    StepFiles(tmp_path / "neu").note(GAME.id, CatchUp("kran", "main", 40))


def test_only_some_colliding_files_are_named() -> None:
    files = tuple(f"{number}.gd" for number in range(8))
    said = german(first_step(CatchUp("kran", "main", 2, files)))
    assert "zusammen: 0.gd, 1.gd, 2.gd, 3.gd, 4.gd und 3 weitere. Hol" in said


@pytest.mark.parametrize("noted", ['{"rolle": "Grafik", "macht": "Malt."}', "[]", "kaputt", None])
def test_another_role_does_not_get_the_old_job(
    desk: Desk, tmp_path: Path, noted: str | None
) -> None:
    desk.add()
    known(tmp_path, (GAME,))
    if noted:
        (tmp_path / "board").mkdir()
        (tmp_path / "board" / f"{GAME.id}.rolle.json").write_text(noted, encoding="utf-8")
    text = desk_of(str(tmp_path), "hafen", GAME.id).begin()
    assert "Du bist Spiel." in text
    assert "Deine Aufgabe" not in text
