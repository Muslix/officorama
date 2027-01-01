"""Was eine Sitzung am Board liest und ihm mitgeben darf, ohne den Umweg über einen Prozess."""

import io
import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters import access_files, mcp_call, mcp_server, own_json
from officorama.board.adapters.access_files import AccessFiles
from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.adapters.mcp import offered
from officorama.board.adapters.mcp_call import main
from officorama.board.adapters.people_file import PEOPLE, actor_from
from officorama.board.adapters.work_file import VALID, WorkFiles
from officorama.board.application.board import Arrangement, Arrival
from officorama.board.application.delivering import Delivering
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Priority, Question, Texts
from officorama.board.domain.history import What
from officorama.board.domain.refusals import Reason
from officorama.board.domain.rules import Decision, Draft
from officorama.board.domain.same_files import Ground, Work
from officorama.buero.adapters.own_files import PeopleFile
from officorama.buero.domain.acquaintance import Acquaintance
from officorama.buero.domain.readings import Relief
from tests.unit.boards import ART, EXAMINER, FOR_GAME, GAME, LEAD, SECOND_GAME, Desk, refused
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.session import command_of, known


class Talk:
    """Eine Sitzung, die ihre Nachrichten ohne die Hülle schickt."""

    def __init__(self, folder: Path, actor: Actor = GAME) -> None:
        known(folder, (LEAD, GAME, SECOND_GAME, ART))
        self.folder = folder
        self.actor = actor

    def send(self, message: object) -> Any:
        out = io.BytesIO()
        given = [str(self.folder), "hafen", self.actor.id]
        assert main(given, io.BytesIO(json.dumps(message).encode()), out) == 0
        return json.loads(out.getvalue()) if out.getvalue() else None

    def call(self, tool: str, arguments: object = None) -> tuple[str, bool]:
        """Der Text und ob es eine Absage ist."""
        params = {"name": tool, "arguments": arguments}
        result = self.send({"id": 1, "method": "tools/call", "params": params})["result"]
        [content] = result["content"]
        return content["text"], result.get("isError", False)

    def reads(self, tool: str, **arguments: object) -> str:
        text, is_refusal = self.call(tool, arguments)
        assert not is_refusal, text
        return text


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


@pytest.fixture
def talk(tmp_path: Path) -> Talk:
    return Talk(tmp_path)


def test_all_descriptions_together_stay_small() -> None:
    """Jede Sitzung trägt sie die ganze Zeit mit. Gemessen mit Claude Code waren es 1.718 Tokens
    für die Leitung und 1.461 für alle anderen. Zeichen sind nur ein Ersatz dafür: Wer mehr
    braucht, misst neu. Für die anderen kamen mit ADR 0051 die Angaben zu einer Idee dazu, für alle
    mit ADR 0057 `aufgefallen`, mit ADR 0071 `fuer` in `fragen`, für die Leitung mit ADR 0064
    `braucht` und `grund` in `ordnen`. Mit ADR 0078 kamen `regeln` und für die Leitung
    `regel_vorschlagen` dazu, mit ADR 0082 `auftrag` in `aufgaben`, `aufgeteilt` in `melden` und
    für die Leitung `auftrag` in `anlegen` und `ordnen`, mit ADR 0087 die Antwort in `braucht`, mit
    ADR 0077 für die Leitung `regel_entscheiden`. Für die 0 in `melden` (ADR 0040) wurde anderes
    kürzer. Hochgerechnet sind es 2.568 und 2.023, das Ziel sind höchstens 2.600 für die
    Leitung und 2.050 für die anderen (ADR 0033)."""
    sizes = [
        len(json.dumps(offered(leads=leads), ensure_ascii=False, separators=(",", ":")))
        for leads in (True, False)
    ]
    assert (sizes[0] <= 4846, sizes[1] <= 3840) == (True, True)


def test_with_thirty_cards_my_tasks_stay_short(desk: Desk, talk: Talk) -> None:
    """Gemessen waren es mit so langen Titeln 377 Tokens, das Ziel sind höchstens 400."""
    for number in range(28):
        desk.add(f"Nummer {number} hat einen Titel, der viel länger ist, als es eine Liste mag")
    desk.board.take("hafen", 1, GAME)
    for _ in range(2):
        desk.in_column(Column.CHECKING, SECOND_GAME)
    text = talk.reads("aufgaben")
    lines = text.splitlines()
    assert lines[:4] == [
        "In Arbeit:",
        "1 Nummer 0 hat einen Titel, der viel länger ist, als es…",
        "Als Nächstes:",
        "2 Nummer 1 hat einen Titel, der viel länger ist, als es…",
    ]
    assert lines[9:] == [
        "… und 21 weitere, siehe `aufgaben` mit `spalte`",
        "Zu prüfen, nicht von dir gebaut:",
        "29 Kran",
        "30 Kran",
        "Ganzes Board: Ideen 0, Als Nächstes 27, In Arbeit 1, Prüfen 2, Fertig 0",
    ]
    assert len(text) < 700


def test_a_list_never_has_more_than_twenty_lines_and_goes_on(desk: Desk, talk: Talk) -> None:
    for number in range(30):
        desk.add(f"Karte {number}")
    first = talk.reads("aufgaben", spalte="als_naechstes").splitlines()
    assert (len(first), first[0]) == (20, "Als Nächstes, 1 bis 19 von 30 (weiter mit `ab` 20):")
    rest = talk.reads("aufgaben", spalte="als_naechstes", ab="20").splitlines()
    assert rest[0] == "Als Nächstes, 20 bis 30 von 30:"
    assert [line.split()[0] for line in first[1:] + rest[1:]] == [str(n) for n in range(1, 31)]
    assert talk.reads("aufgaben", spalte="als_naechstes", ab=99).splitlines()[1:] == rest[-1:]
    assert talk.reads("aufgaben", spalte="fertig") == "Unter „Fertig“ liegt nichts."


def test_the_latest_done_card_comes_first(desk: Desk, talk: Talk) -> None:
    for _ in range(2):
        desk.in_column(Column.DONE)
    assert [line[0] for line in talk.reads("aufgaben", spalte="fertig").splitlines()[1:]] == [
        "2",
        "1",
    ]


def test_my_tasks_show_what_matters_now(desk: Desk, talk: Talk) -> None:
    gate = desk.add("Tor", meant_for=None)
    assert talk.reads("aufgaben").startswith("Für dich steht gerade nichts an.\n")
    desk.add("x" * 100, needs=(gate,), priority=Priority.URGENT)
    desk.add("Fernes", meant_for=Meant("Grafik"))
    own, others = desk.in_column(Column.CHECKING), desk.in_column(Column.CHECKING, SECOND_GAME)
    hidden = desk.add("Versteckt")
    desk.board.hide_card("hafen", hidden, USER)
    lines = talk.reads("aufgaben").splitlines()
    assert lines[:4] == [
        "Als Nächstes:",
        f"2 {'x' * 54}… (dringend, wartet auf {gate})",
        "Zu prüfen, nicht von dir gebaut:",
        f"{others} Kran",
    ]
    assert str(own) not in [line.split()[0] for line in lines]
    assert "Noch nicht verteilt" not in "".join(lines)
    talk.actor = LEAD
    assert f"Noch nicht verteilt: {gate}" in talk.reads("aufgaben")
    column = talk.reads("aufgaben", spalte="als_naechstes")
    assert "3 Fernes (für Grafik)" in column
    assert "Versteckt" not in column
    desk.board.take("hafen", gate, USER)
    assert "1 Tor (hat der Nutzer)" in talk.reads("aufgaben", spalte="in_arbeit")


def test_many_numbers_do_not_make_a_long_line(desk: Desk, talk: Talk) -> None:
    for _ in range(12):
        desk.add(meant_for=None)
    talk.actor = LEAD
    assert "Noch nicht verteilt: 1, 2, 3, 4, 5, 6, 7, 8, 9, 10 …" in talk.reads("aufgaben")


def test_answers_reach_also_the_next_of_the_role_for_a_week(desk: Desk, tmp_path: Path) -> None:
    now = desk.clock.now

    def reads(actor: Actor, later: timedelta = timedelta()) -> str:
        return ToolDesk(desk.board, "hafen", actor, german, lambda: now + later).tasks()

    for number in range(1, 7):
        desk.ask(actor=GAME)
        if number < 5:
            desk.answer(number, f"Antwort {number}")
    desk.board.hide_question("hafen", 6, GAME)
    # Was sie noch nicht hat, steht einmal ganz da, das Älteste zuerst.
    first = reads(GAME)
    assert [first.count(f"Seine Antwort, in eigenen Worten: Antwort {n}") for n in (1, 4)] == [1, 1]
    for actor in (GAME, SECOND_GAME):
        words = reads(actor)
        # Die drei neuesten, das Neueste zuerst.
        assert [words.find(f"Antwort {number}") > 0 for number in (1, 2, 3, 4)] == [
            *(False, True, True, True),
        ]
        assert words.find("Antwort 4") < words.find("Antwort 2")
        assert "Noch ohne Antwort des Nutzers: 5\n" in words
    assert "Antwort 4" not in reads(ART)
    assert "Antwort 4" not in reads(GAME, timedelta(days=8))


def test_a_long_answer_is_cut_and_says_where_the_rest_is(desk: Desk, talk: Talk) -> None:
    desk.clock.now = now()
    number, long = desk.ask(), "Ja, aber " * 60
    desk.answer(number, long)
    assert long.strip() in talk.reads("aufgaben")
    assert f"… (ganz: Werkzeug `karte`, Nummer {number})" in talk.reads("aufgaben")
    assert long.strip() in talk.reads("karte", nummer=number)


def now() -> Any:
    from officorama.board.adapters.mcp_call import now

    return now()


def test_a_card_shows_all_there_is_to_know(desk: Desk, talk: Talk) -> None:
    gate = desk.add("Tor", meant_for=None)
    done = desk.in_column(Column.DONE)
    texts = Texts("Kran", "Mit Haken.", "Er dreht sich.", ("a.gd", "b.gd"), (gate, done))
    kran = desk.board.create("hafen", Draft(texts, Column.NEXT, Priority.HIGH, FOR_GAME), USER)
    question = desk.ask(kran)
    desk.board.comment("hafen", kran, "Bitte rot.", USER)
    lines = talk.reads("karte", nummer=kran).splitlines()
    assert lines == [
        "Karte 3: Kran",
        "Als Nächstes, hoch, für Spiel",
        "Fertig, wenn: Er dreht sich.",
        "Mit Haken.",
        "Dateien: a.gd, b.gd",
        "Braucht: 1 (noch offen), 2",
        "Frage 4 an den Nutzer: Bei Sturm offen? Antwort: noch keine",
        "Kommentare:",
        lines[-1],
    ]
    assert lines[-1].endswith(", der Nutzer: Bitte rot.")
    asked = talk.reads("karte", nummer=question).splitlines()
    assert asked == [
        "Frage 4 an den Nutzer: Bei Sturm offen?",
        "Zu Karte 3",
        "Zur Auswahl: Ja / Nein. Empfohlen: Ja",
        "Antwort: noch keine",
    ]
    facts = [talk.reads("karte", nummer=number).splitlines()[1] for number in (done, gate)]
    assert facts == ["Fertig, für Spiel, gebaut von Weiter am Spiel", "Als Nächstes"]


def test_what_happened_to_a_card_is_told(desk: Desk, talk: Talk) -> None:
    number = desk.in_column(Column.CHECKING)
    desk.board.reopen("hafen", number, ART, "Er quietscht.")
    desk.board.take("hafen", number, GAME)
    held = talk.reads("karte", nummer=number)
    assert "In Arbeit, für Spiel, hat Weiter am Spiel, " in held
    assert talk.reads("abgeben", nummer=number, zurueck=True, bemerkung="Keine Zeit.") == (
        "Karte 1 liegt unter „Als Nächstes“."
    )
    desk.board.hide_card("hafen", number, USER)
    whole = talk.reads("karte", nummer=number)
    assert "ausgeblendet" in whole.splitlines()[1]
    for words in ("Grafik, wieder offen: Er quietscht.", "zurückgelegt: Keine Zeit."):
        assert words in whole


def test_old_comments_come_only_when_asked_for(desk: Desk, talk: Talk) -> None:
    number = desk.add()
    for size in range(1, 5):
        desk.board.comment("hafen", number, f"{size}" * 5_000, GAME)
    short = talk.reads("karte", nummer=number)
    assert "Kommentare (2 ältere mit `alles`):" in short
    assert ("2222" in short, "3333" in short, "4444" in short) == (False, True, True)
    everything = talk.reads("karte", nummer=number, alles=True)
    assert ("1111" in everything, "ältere" in everything) == (True, False)


def test_a_question_from_the_file_may_have_no_answers_to_choose_from(
    desk: Desk, talk: Talk
) -> None:
    first = Question(5, "Wie laut?", "", (), "", LEAD, NOON, known_as="F4")
    second = Question(6, "Mit Musik?", "", ("Ja", "Nein"), "", LEAD, NOON)
    arrival = Arrival((), (first, second))
    desk.board.move_in("hafen", 0, "", lambda _: (arrival, ""))
    whole = talk.reads("karte", nummer=5)
    assert "5 (F4)" in whole
    assert "Wie laut?" in whole
    assert "empfohlen" not in whole.casefold()
    assert "Zur Auswahl: Ja / Nein" in talk.reads("karte", nummer=6)


def test_every_change_answers_with_one_line(desk: Desk, tmp_path: Path) -> None:
    lead, game, art = (Talk(tmp_path, actor) for actor in (LEAD, GAME, ART))
    plan = {"titel": "Tor", "spalte": "als_naechstes", "fuer": "Spiel"}
    question = {"frage": "Offen?", "antworten": ["Ja", "Nein"], "empfehlung": "Ja"}
    lines = [game.reads("vorschlagen", titel="Kran", braucht=[])]
    desk.board.decide("hafen", 1, Decision.DO, "", USER)
    lines += [
        lead.reads("ordnen", nummer=1, fuer="Spiel"),
        game.reads("nehmen", nummer=1),
        game.reads("melden", nummer=1, text="Erst\ndies,\ndann das."),
        game.reads("abgeben", nummer=1, bemerkung="Bitte\nansehen."),
        art.reads("pruefen", nummer=1, gut=False, grund="Er\nquietscht."),
        game.reads("nehmen", nummer="1"),
        game.reads("abgeben", nummer=1),
        art.reads("pruefen", nummer=1, gut=True),
        lead.reads("anlegen", **plan),
        game.reads("fragen", **question, hintergrund="Es\nstürmt.", karte=2),
    ]
    assert [line for line in lines if "\n" in line] == []
    assert (desk.card(1).column, desk.card(1).reopened) == (Column.DONE, 1)
    assert (desk.card(2).column, desk.card(2).meant_for) == (Column.NEXT, FOR_GAME)
    assert "\nEs\nstürmt.\n" in game.reads("karte", nummer=3)
    assert game.call("nehmen", {"nummer": 9})[1]
    listed = [
        {tool["name"] for tool in each.send({"id": 1, "method": "tools/list"})["result"]["tools"]}
        for each in (lead, game)
    ]
    assert listed[0] - listed[1] == {
        "anlegen",
        "ordnen",
        "regel_vorschlagen",
        "regel_entscheiden",
    }


def test_the_lead_arranges_in_one_step(desk: Desk, tmp_path: Path) -> None:
    talk = Talk(tmp_path, LEAD)
    for title in ("Kran", "Tor", "Mole"):
        desk.add(title)
    assert talk.reads("ordnen", nummer=3, prioritaet="niedrig") == (
        "Karte 3: Als Nächstes, niedrig, für Spiel."
    )
    talk.reads("ordnen", nummer=3, prioritaet="normal", vor=1)
    assert desk.titles(Column.NEXT) == ["Mole", "Kran", "Tor"]
    talk.reads("ordnen", nummer=3, nach=1)
    assert desk.titles(Column.NEXT) == ["Kran", "Mole", "Tor"]
    everything = {"spalte": "ideen", "prioritaet": "hoch", "fuer": "Grafik"}
    assert talk.reads("ordnen", nummer=2, **everything) == (
        "Karte 2: Ideen, von der Leitung zurückgestellt, hoch, für Grafik."
    )
    assert talk.reads("ordnen", nummer=1, fuer=" ") == "Karte 1: Als Nächstes."
    assert desk.card(1).meant_for is None


def test_the_lead_says_later_what_a_card_waits_for(desk: Desk, tmp_path: Path) -> None:
    talk = Talk(tmp_path, LEAD)
    kran, tor, mole = desk.add("Kran"), desk.add("Tor"), desk.add("Mole")
    talk.reads("ordnen", nummer=tor, braucht=[kran, mole])
    assert desk.detail(tor).waits_for == (kran, mole)
    entry = desk.detail(tor).entries[-1]
    assert (entry.what, entry.who) == (What.EDITED, LEAD)
    assert "needs" in entry.before or "braucht" in entry.before
    talk.reads("ordnen", nummer=tor, braucht=[mole])
    assert desk.card(tor).texts.needs == (mole,)
    history = desk.history(tor)
    talk.reads("ordnen", nummer=tor, braucht=[mole])
    assert desk.history(tor) == history  # Es stand schon so da.
    talk.reads("ordnen", nummer=tor, braucht=[])
    assert desk.card(tor).texts.needs == ()


@pytest.mark.parametrize(
    ("needs", "words"),
    [([2], "wartet Karte 2 auf sich selbst"), ([1], "auf sich selbst"), ([9], "Nummer 9")],
)
def test_what_cannot_be_needed_changes_nothing(
    desk: Desk, tmp_path: Path, needs: list[int], words: str
) -> None:
    desk.add("Kran", needs=())
    desk.add("Tor")
    talk = Talk(tmp_path, LEAD)
    talk.reads("ordnen", nummer=1, braucht=[2])
    before = desk.board.look("hafen")
    said, is_refusal = talk.call("ordnen", {"nummer": 2, "braucht": needs, "prioritaet": "hoch"})
    assert (is_refusal, words in said) == (True, True), said
    assert desk.board.look("hafen") == before


def test_only_the_lead_says_what_others_wait_for(desk: Desk) -> None:
    kran, tor = desk.add("Kran"), desk.add("Tor")
    with refused(Reason.ONLY_LEAD):
        desk.board.arrange("hafen", tor, Arrangement(needs=(kran,)), GAME)
    assert desk.card(tor).texts.needs == ()


def test_the_lead_puts_a_card_off_with_a_reason_and_brings_it_back(
    desk: Desk, tmp_path: Path
) -> None:
    desk.add("Kran")
    talk = Talk(tmp_path, LEAD)
    talk.reads("ordnen", nummer=1, spalte="ideen", grund="Erst das Tor")
    assert "1 Kran (für Spiel, von der Leitung zurückgestellt)" in talk.reads(
        "aufgaben", spalte="ideen"
    )
    assert "zurückgestellt: Erst das Tor" in talk.reads("karte", nummer=1)
    assert "Von der Leitung zurückgestellt: 1" in talk.reads("einstieg")
    assert talk.reads("ordnen", nummer=1, spalte="als_naechstes") == (
        "Karte 1: Als Nächstes, für Spiel."
    )
    assert "zurückgestellt: 1" not in talk.reads("einstieg")


def test_before_a_check_it_says_who_is_at_it(desk: Desk, tmp_path: Path) -> None:
    tester, examiner = (Actor(f"p-{role}", role, role) for role in ("Tester", "Prüfer"))
    first, second = desk.in_column(Column.CHECKING), desk.in_column(Column.CHECKING)
    crew = (GAME, ART, tester)
    assert Delivering(BoardFile(tmp_path), desk.clock).deliver("hafen", first, tester, crew)
    for_art = Talk(tmp_path, ART).reads("aufgaben").splitlines()
    head = for_art.index("Zu prüfen, nicht von dir gebaut:")
    assert for_art[head + 1 : head + 3] == [f"{second} Kran", f"{first} Kran (prüft schon Tester)"]
    assert "prüft schon Tester" in Talk(tmp_path, ART).reads("karte", nummer=first)
    assert "prüft schon Tester" in Talk(tmp_path, ART).reads("aufgaben", spalte="pruefen")
    mine = Talk(tmp_path, tester).reads("aufgaben")
    assert f"nicht von dir gebaut:\n{first} Kran (prüfst du)\n{second} Kran" in mine
    talk = Talk(tmp_path, examiner)
    known(tmp_path, (examiner,))
    assert "Zu prüfen" not in talk.reads("aufgaben")


def test_of_an_arrangement_all_counts_or_nothing(desk: Desk, tmp_path: Path) -> None:
    kran = desk.add("Kran")
    before = desk.detail(kran)
    wishes = {"prioritaet": "hoch", "fuer": "Grafik", "spalte": "fertig"}
    assert Talk(tmp_path, LEAD).call("ordnen", {"nummer": kran, **wishes})[1]
    assert desk.detail(kran) == before


@pytest.mark.parametrize(
    ("tool", "arguments", "words"),
    [
        ("nehmen", {}, "Die Angabe „nummer“ fehlt."),
        ("nehmen", {"nummer": 1, "buero": "x"}, "Eine Angabe „buero“ gibt es"),
        ("nehmen", {"nummer": None}, "Die Angabe „nummer“ fehlt."),
        ("nehmen", {"nummer": True}, "Die Angabe „nummer“ passt nicht."),
        ("nehmen", {"nummer": "eins"}, "Die Angabe „nummer“ passt nicht."),
        ("nehmen", [1], "Die Angabe „arguments“ passt nicht."),
        ("melden", {"nummer": 1, "text": 5}, "Die Angabe „text“ passt nicht."),
        ("pruefen", {"nummer": 1, "gut": "ja"}, "Die Angabe „gut“ passt nicht."),
        ("aufgaben", {"spalte": "muell"}, "Die Angabe „spalte“ passt nicht."),
        ("vorschlagen", {"titel": "x", "dateien": "a.gd"}, "Die Angabe „dateien“ passt nicht."),
        ("vorschlagen", {"titel": "x", "braucht": ["y"]}, "Die Angabe „braucht“ passt nicht."),
        ("ordnen", {"nummer": 1}, "Die Angabe „spalte“ fehlt."),
        ("lesen", {"pfad": "x"}, "Das Werkzeug „lesen“ gibt es nicht."),
    ],
)
def test_what_does_not_fit_is_refused_in_one_sentence(
    desk: Desk, talk: Talk, tool: str, arguments: object, words: str
) -> None:
    desk.add()
    before = desk.detail(1)
    text, is_refusal = talk.call(tool, arguments)
    assert (words in text, is_refusal) == (True, True)
    assert desk.detail(1) == before


def test_a_handover_needs_no_number_but_a_report_does(desk: Desk, talk: Talk) -> None:
    number = desk.in_column(Column.RUNNING)
    said = talk.reads("melden", uebergabe=True, text="Es fehlt das Laden.")
    assert said == f"Die Übergabe steht an Karte {number} und gilt statt der vorigen."
    assert talk.call("melden", {"text": "x"}) == ("Die Angabe „nummer“ fehlt.", True)
    # Mit 0 meint er die Rolle, obwohl er eine Karte hat. Ein Stand geht dort nicht hin.
    said = talk.reads("melden", uebergabe=True, nummer=0, text="Alles committet.")
    assert said.startswith("Die Übergabe steht am Board, für deine Rolle.")
    text, is_refusal = talk.call("melden", {"nummer": 0, "text": "x"})
    assert ("Die Nummer 0 gibt es" in text, is_refusal) == (True, True)


def test_the_first_words_depend_on_what_hangs_there(desk: Desk, talk: Talk) -> None:
    def welcome() -> str:
        hello = talk.send({"id": 1, "method": "initialize"})
        return hello["result"]["instructions"]

    assert "Leg sie nicht selbst an, sonst hängen sie doppelt da" in welcome()
    assert talk.reads("aufgaben").startswith("Am Board hängt noch nichts.")
    desk.clock.now = now()
    desk.answer(desk.ask(), "Nur bei Flut")
    # Dieser Text gilt für das ganze Gespräch. Was sich ändert, steht im Einstieg.
    [first] = welcome().splitlines()
    assert "Das Board gilt statt AUFGABEN.md" in first
    assert "`einstieg`" in first
    assert "Antwort auf Frage 1 „Bei Sturm offen?“: Nur bei Flut" in talk.reads("einstieg")
    (talk.folder / NAME).unlink()
    for rest in talk.folder.glob(f"{NAME}-*"):
        rest.unlink()
    (talk.folder / NAME).write_bytes(b"Das war einmal ein Board. " * 400)
    assert "gerade nicht zu lesen: board.db ist beschädigt" in welcome()
    text, is_refusal = talk.call("aufgaben")
    assert ("Arbeite ohne das Board weiter" in text, is_refusal) == (True, True)


def test_what_the_protocol_allows_is_answered(talk: Talk) -> None:
    out = io.BytesIO()
    main([str(talk.folder), "hafen", GAME.id], io.BytesIO(b"Hallo?"), out)
    assert json.loads(out.getvalue())["error"]["code"] == -32700
    assert talk.send({"method": "notifications/initialized"}) is None
    assert talk.send({"id": 1, "method": "ping"})["result"] == {}
    assert talk.send({"id": 1, "method": "prompts/list"})["error"]["code"] == -32601
    assert talk.send(5)["error"]["code"] == -32600
    hello = talk.send({"id": 1, "method": "initialize", "params": [1]})["result"]
    assert hello["protocolVersion"] == "2025-06-18"
    newer = {"id": 1, "method": "initialize", "params": {"protocolVersion": "2030-01-01"}}
    assert talk.send(newer)["result"]["protocolVersion"] == "2030-01-01"
    assert not (talk.folder / NAME).exists()  # Lesen legt nichts an.


def test_nobody_gets_in_as_the_user(desk: Desk) -> None:
    with pytest.raises(ValueError, match="nie der Nutzer"):
        ToolDesk(desk.board, "hafen", USER, german, desk.clock)


# Wer handelt, steht in `personen.json`.


def test_the_role_the_user_gave_counts_most(tmp_path: Path) -> None:
    rows = [{"id": "p1", "name": "Tore", "chosen_role": "Ton", "found_role": "Spiel"}, "Unsinn"]
    (tmp_path / PEOPLE).write_text(json.dumps(rows), encoding="utf-8")
    assert actor_from(tmp_path, "p1", "Jemand") == Actor("p1", "Tore", "Ton")
    assert actor_from(tmp_path, "p2", "Jemand") == Actor("p2", "Jemand")


def test_whoever_was_relieved_has_no_role_at_the_board_either(tmp_path: Path) -> None:
    """Sonst verteilte eine abgelöste Leitung weiter Karten, neben der frischen."""
    asked = Relief(NOON, "1", "Leitung")
    lead = Acquaintance("p1", ("s-1",), (1, 1), "Leitung (Hafen)", "hafen", NOON.date())
    lead = replace(lead, found_role="Leitung", chosen_role="Leitung", relief=asked)
    PeopleFile(tmp_path).save((lead,))
    assert actor_from(tmp_path, "p1", "Jemand").leads
    PeopleFile(tmp_path).save((replace(lead, relief=replace(asked, relieved=NOON)),))
    assert actor_from(tmp_path, "p1", "Jemand") == Actor("p1", "Leitung (Hafen)")


@pytest.mark.parametrize("content", [None, "{", "{}", "5"])
def test_without_a_list_of_people_nobody_has_a_role(tmp_path: Path, content: str | None) -> None:
    if content is not None:
        (tmp_path / PEOPLE).write_text(content, encoding="utf-8")
    assert actor_from(tmp_path, "p1", "Jemand") == Actor("p1", "Jemand")


@pytest.mark.parametrize(("refusals", "name"), [(2, GAME.name), (10**6, "Jemand")])
def test_a_list_that_is_just_being_replaced_is_read_a_moment_later(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, refusals: int, name: str
) -> None:
    known(tmp_path, (GAME,))
    whole, tries = Path.read_bytes, iter(range(refusals))

    def busy(path: Path) -> bytes:
        if next(tries, None) is not None:
            raise PermissionError
        return whole(path)

    monkeypatch.setattr(Path, "read_bytes", busy)
    monkeypatch.setattr(own_json, "PATIENCE", 0.1)
    assert actor_from(tmp_path, GAME.id, "Jemand").name == name


# Der Zugang und die Hülle.


def test_the_access_names_office_and_person_and_old_ones_go(tmp_path: Path) -> None:
    files = AccessFiles(tmp_path, sys.executable)
    old, other = files.write("hafen", "p-alt"), files.write("hafen", "p-2")
    long_ago = old.stat().st_mtime - access_files.KEPT - 60
    os.utime(old, (long_ago, long_ago))
    path = files.write("hafen", "p-1")
    os.utime(old.with_suffix(".rolle.json"), (long_ago, long_ago))
    path = files.write("hafen", "p-1")
    left = {path.name, other.name, "p-1.rolle.json", "p-2.rolle.json"}
    assert {each.name for each in path.parent.iterdir()} == left
    content = json.loads(path.read_text(encoding="utf-8"))
    assert content["mcpServers"]["officorama"]["alwaysLoad"] is True
    assert command_of(path)[-3:] == [str(tmp_path), "hafen", "p-1"]


REQUEST = b'{"jsonrpc":"2.0","id":7,"method":"tools/call","params":{"name":"aufgaben"}}'


def test_the_shell_hands_everything_on(desk: Desk, tmp_path: Path) -> None:
    desk.add("Kran")
    known(tmp_path, (GAME,))
    out = io.BytesIO()
    lines = io.BytesIO(b"\n" + REQUEST + b'\n{"method":"notifications/initialized"}\n')
    assert mcp_server.main([str(tmp_path), "hafen", GAME.id], lines, out) == 0
    [answer] = out.getvalue().splitlines()
    assert "1 Kran" in json.loads(answer)["result"]["content"][0]["text"]


def test_no_window_flashes_up(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[dict[str, object]] = []

    def run(_: list[str], **options: object) -> subprocess.CompletedProcess[bytes]:
        calls.append(options)
        return subprocess.CompletedProcess([], 0, b"{}")

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(mcp_server, "_NO_WINDOW", 0x08000000)
    assert mcp_server.handed_on([], REQUEST) == b"{}"
    assert [each["creationflags"] for each in calls] == [0x08000000]


def too_slow(*_: object, **__: object) -> None:
    raise subprocess.TimeoutExpired("python", 30)


def not_there(*_: object, **__: object) -> None:
    raise FileNotFoundError


@pytest.mark.parametrize(
    ("failing", "words"), [(too_slow, "zu lange gebraucht"), (not_there, "antwortet gerade nicht")]
)
def test_when_nothing_works_the_session_still_gets_a_sentence(
    monkeypatch: pytest.MonkeyPatch, failing: Callable[..., None], words: str
) -> None:
    monkeypatch.setattr(subprocess, "run", failing)
    answer = json.loads(mcp_server.handed_on([], REQUEST))
    assert (answer["id"], answer["result"]["isError"]) == (7, True)
    assert words in answer["result"]["content"][0]["text"]
    hello = json.loads(mcp_server.handed_on([], b'{"id": 1, "method": "initialize"}'))
    assert words in hello["error"]["message"]
    for silent in (b"Hallo?", b"5", b'{"method": "notifications/initialized"}'):
        assert mcp_server.handed_on([], silent) == b""


def test_a_session_notes_finds_reads_and_replaces(desk: Desk, talk: Talk) -> None:
    desk.add()
    entry = {"titel": "Türen erst ölen", "art": "stolperfalle", "text": "Sonst klemmen sie."}
    assert talk.reads("wissen", **entry, beleg="tor.gd", fuer="Spiel, Grafik") == (
        "Steht als Nummer 2 im Wissen, alle finden es mit `wissen`."
    )
    found = "2 Stolperfalle: Türen erst ölen\nGanz mit `karte` und der Nummer."
    # Ohne Wörter, was für die eigene Rolle ist.
    assert talk.reads("wissen", suche="TUEREN") == talk.reads("wissen") == found
    assert talk.reads("wissen", suche="Kai") == "Dazu steht nichts im Wissen."
    whole = talk.reads("karte", nummer=2)
    for line in ("Türen erst ölen", "für Spiel, Grafik", "Sonst klemmen sie.", "Beleg: tor.gd"):
        assert line in whole
    new = talk.reads("wissen", titel="Türen sind neu", art="technik", ueberholt=2)
    assert new == "Steht als Nummer 3 im Wissen und ersetzt 2."
    assert "ersetzt durch 3" in talk.reads("karte", nummer=2)
    assert talk.reads("wissen", ueberholt=3) == "Nummer 3 gilt als überholt."
    assert "Überholt" in talk.reads("karte", nummer=3)
    assert talk.reads("wissen", suche="Türen") == "Dazu steht nichts im Wissen."


def test_a_session_reads_a_decision_but_cannot_make_or_change_one(desk: Desk, talk: Talk) -> None:
    question = desk.ask(desk.add())
    desk.board.answer("hafen", question, "Nur bei Flut", 1, USER, reason="Zu flach.")
    whole = talk.reads("karte", nummer=3)
    for line in ("Entscheidung 3: Bei Sturm offen?", "Grund: Zu flach.", "Aus Frage 2", "`fragen`"):
        assert line in whole
    assert talk.call("wissen", {"ueberholt": 3})[1]
    text, is_refusal = talk.call("wissen", {"titel": "x", "art": "technik", "ueberholt": 3})
    assert (is_refusal, "Das entscheidet nur der Nutzer." in text) == (True, True)
    assert talk.call("wissen", {"titel": "x", "art": "entscheidung"})[1]
    # Ohne Art weiß niemand, was es ist.
    assert talk.call("wissen", {"titel": "x"})[1]
    assert "3 Entscheidung" in talk.reads("wissen", suche="Flut")


def test_a_long_list_of_hits_is_cut(desk: Desk, talk: Talk) -> None:
    desk.add()
    for number in range(12):
        talk.reads("wissen", titel=f"Weg {number}", art="technik")
    lines = talk.reads("wissen", suche="weg").splitlines()
    assert (len(lines), lines[0]) == (12, "13 Technik: Weg 11")
    assert lines[10] == "… und 2 weitere, suche genauer"


@pytest.mark.parametrize("role", ["Prüfer", "Examiner", "prüfer"])
def test_the_lead_reads_why_the_examiner_gets_no_card(
    desk: Desk, tmp_path: Path, role: str
) -> None:
    number, lead = desk.add("Farben prüfen", meant_for=None), Talk(tmp_path, LEAD)
    before = desk.detail(number)
    new = {"titel": "Farben zählen", "spalte": "als_naechstes", "fuer": role}
    for tool, given in (("ordnen", {"nummer": number, "fuer": role}), ("anlegen", new)):
        said, is_refusal = lead.call(tool, given)
        assert is_refusal
        assert said.startswith("Der Prüfer bekommt keine Karten: Er misst zum Rückblick")
    assert desk.detail(number) == before
    assert desk.titles(Column.NEXT) == ["Farben prüfen"]
    assert f"Noch nicht verteilt: {number}" in lead.reads("aufgaben")


@pytest.mark.parametrize("role", ["Prüfer", "Examiner"])
def test_a_card_from_before_is_the_leads_and_not_the_examiners(
    desk: Desk, tmp_path: Path, role: str
) -> None:
    number, examiner = desk.add_before(Meant(role)), replace(EXAMINER, role=role)
    lead, measures = Talk(tmp_path, LEAD), Talk(tmp_path, examiner)
    known(tmp_path, (LEAD, examiner))
    for tool in ("aufgaben", "einstieg"):
        assert "Farben prüfen" not in measures.reads(tool)
        assert f"Noch nicht verteilt: {number}" in lead.reads(tool)
    lead.reads("ordnen", nummer=number, fuer="Grafik")
    assert desk.card(number).meant_for == Meant("Grafik")


def test_who_became_the_examiner_reads_nothing_of_the_cards_from_before(
    desk: Desk, tmp_path: Path
) -> None:
    """Auch bei geschlossenem Büro, das sie ihm sonst gleich wieder abnimmt."""
    desk.add("Farben prüfen", meant_for=Meant(GAME.name, GAME.id))
    talk = Talk(tmp_path, GAME)
    for actor, reads_it in ((GAME, True), (replace(GAME, role="Prüfer"), False)):
        known(tmp_path, (actor,))
        for tool in ("aufgaben", "einstieg"):
            assert ("Farben prüfen" in talk.reads(tool)) is reads_it


CRANE, STATUS = "game/hafen/kran.gd", "docs/STATUS.md"
BEWARE = "Achtung, hier ist gerade noch jemand: {who}. Sprich dich ab, bevor du dort etwas änderst."


def crane(desk: Desk, who: Actor, *files: str) -> int:
    draft = Draft(Texts("Kran", files=files), Column.NEXT, meant_for=Meant(who.role or ""))
    return desk.board.create("hafen", draft, USER)


def take_second(desk: Desk, talk: Talk, *files: str) -> list[str]:
    """Was nach der Zeile steht, dass die Karte ihm gehört."""
    number = crane(desk, GAME, *(files or (CRANE,)))
    first, *rest = talk.reads("nehmen", nummer=number).split("\n")
    assert first.startswith(f"Karte {number} ist deine: Kran.")
    return rest


@pytest.mark.parametrize("state", ["läuft", "beim Prüfen", "zugestellt"])
def test_whoever_takes_a_card_hears_who_is_at_the_same_files(
    desk: Desk, talk: Talk, state: str
) -> None:
    number = crane(desk, ART, CRANE)
    if state == "zugestellt":
        assert Delivering(BoardFile(desk.folder), desk.clock).deliver("hafen", number, ART, [ART])
    else:
        desk.board.take("hafen", number, ART)
    if state == "beim Prüfen":
        desk.board.submit("hafen", number, ART)
    assert take_second(desk, talk) == [BEWARE.format(who=f"Karte {number} ändert {CRANE}")]


def test_whoever_takes_a_card_hears_what_only_git_sees(desk: Desk, talk: Talk) -> None:
    """Ein Branch ohne Karte und einer, an dessen Karte keine Dateien stehen."""
    number = crane(desk, ART)
    desk.board.take("hafen", number, ART)
    free = Ground(frozenset({CRANE}), "prototyp")
    hers = Ground(frozenset({CRANE}), "kran", "kran", people=frozenset({ART.id}))
    WorkFiles(desk.folder, mcp_call.now).note("hafen", Work((free, hers)))
    both = f"Karte {number} ändert {CRANE}; Branch prototyp ändert {CRANE}"
    assert take_second(desk, talk) == [BEWARE.format(who=both)]


def test_what_everybody_changes_is_no_reason_to_warn(desk: Desk, talk: Talk) -> None:
    desk.board.take("hafen", crane(desk, ART, STATUS, "game/texte.csv"), ART)
    assert take_second(desk, talk, STATUS) == []
    desk.board.give_back("hafen", 2, GAME)
    WorkFiles(desk.folder, mcp_call.now).note("hafen", Work(rules=("*.csv",)))
    assert take_second(desk, talk, "game/texte.csv") == []


def test_what_git_saw_long_ago_no_longer_counts(desk: Desk, talk: Talk) -> None:
    """Das Büro ist zu. Was ohnehin alle ändern, gilt weiter."""
    desk.board.take("hafen", crane(desk, ART, "game/texte.csv"), ART)
    closed = WorkFiles(desk.folder, lambda: mcp_call.now() - VALID - timedelta(seconds=1))
    closed.note("hafen", Work((Ground(frozenset({CRANE}), "prototyp"),), ("*.csv",)))
    assert take_second(desk, talk, CRANE, "game/texte.csv") == []


@pytest.mark.parametrize("broken", ["[]", "kaputt", "{}", '{"stand": 3}', '{"stand": "gestern"}'])
def test_taking_a_card_works_whatever_stands_in_the_file(
    desk: Desk, talk: Talk, broken: str
) -> None:
    (desk.folder / access_files.FOLDER).mkdir(exist_ok=True)
    path = desk.folder / access_files.FOLDER / "hafen.dateien.json"
    path.write_text(broken, encoding="utf-8")
    assert take_second(desk, talk) == []


def test_a_card_says_that_its_files_are_unknown(desk: Desk, talk: Talk) -> None:
    desk.add("Kran")
    assert "Dateien: unbekannt" in talk.reads("karte", nummer=1)
