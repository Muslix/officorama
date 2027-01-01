"""Das Board über echtes HTTP, so wie die Seite es benutzt."""

import json
import sqlite3
import time
from collections.abc import Callable, Generator
from contextlib import closing, contextmanager
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from typing import Any, cast
from urllib.parse import quote

import httpx2
import pytest

from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.domain.actors import Meant
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Condition, Relief
from officorama.buero.ports.controls import Controls
from officorama.buero.ports.sources import SourceError
from officorama.shared.language import sentence
from officorama.steuerung.application.steering import Steering
from officorama.team.domain.team import Leftover, Note, Team
from tests.unit.boards import ART, GAME, LEAD, SECOND_GAME, Clock, Desk
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes
from tests.unit.test_app import HEADERS, messages, running
from tests.unit.test_wire import differences, example


@dataclass
class Site:
    """Die Seite des Nutzers in einem Büro."""

    client: httpx2.Client
    office: str = "hafen"
    token: str = ""

    def __post_init__(self) -> None:
        text = self.client.get("/").text
        self.token = text.split('name="kennzeichen" content="')[1].split('"')[0]

    def get(self, path: str) -> Any:
        answer = self.client.get(f"/api/bueros/{self.office}/{path}")
        assert answer.status_code == 200, answer.text
        return answer.json()

    def post(self, path: str, body: object = None) -> httpx2.Response:
        return self.client.post(
            f"/api/bueros/{self.office}/{path}",
            content=json.dumps(body),
            headers=HEADERS
            | {"X-Officorama-Kennzeichen": self.token, "Content-Type": "application/json"},
        )

    def speak(self, language: str) -> None:
        answer = self.client.post(
            "/api/sprache",
            json={"sprache": language},
            headers=HEADERS | {"X-Officorama-Kennzeichen": self.token},
        )
        assert answer.status_code == 200

    def tally(self) -> Any:
        offices = self.client.get("/api/stand").json()["bueros"]
        return next(office["board"] for office in offices if office["id"] == self.office)


@contextmanager
def opened(
    folder: Path, world: FakeWorld | None = None, post: Controls | None = None
) -> Generator[Site]:
    """Ein Büro „hafen“ mit einer echten `board.db`."""
    store = BoardFile(folder)
    sources = replace(
        (world or FakeWorld()).sources(),
        boards=OfficeBoards(Counting(store), lambda: NOON),
        board=Board(store, Clock()),
        controls=post,
    )
    building = Building(sources, lambda: NOON, Pace(publish=0.01))
    with running(building) as (client, _, _):
        yield Site(client)


@pytest.fixture
def site(tmp_path: Path) -> Generator[Site]:
    with opened(tmp_path) as site:
        yield site


def test_the_user_brings_a_card_all_the_way(site: Site) -> None:
    new = site.post("karten", {"titel": "Kran", "beschreibung": "a\nb", "dateien": ["kran.gd"]})
    assert new.status_code == 201
    card = new.json()
    assert (card["nummer"], card["spalte"], card["fuer"]) == (1, "ideen", None)
    assert (card["beschreibung"], card["dateien"]) == ("a\nb", ["kran.gd"])
    for path, body, field, value in [
        ("fuer", {"fuer": {"name": "Spiel"}}, "fuer", {"name": "Spiel", "person": None}),
        ("prioritaet", {"prioritaet": "hoch"}, "prioritaet", "hoch"),
        ("verschieben", {"spalte": "als_naechstes"}, "spalte", "als_naechstes"),
        ("verschieben", {"spalte": "in_arbeit"}, "hat", {"id": "du", "name": "du", "rolle": None}),
        ("verschieben", {"spalte": "pruefen"}, "hat", None),
        ("verschieben", {"spalte": "fertig"}, "spalte", "fertig"),
        ("verschieben", {"spalte": "als_naechstes", "grund": "fällt"}, "wieder_offen", 1),
        ("ausblenden", None, "ausgeblendet", True),
        ("einblenden", None, "ausgeblendet", False),
        ("fuer", {"fuer": None}, "fuer", None),
    ]:
        answer = site.post(f"karten/1/{path}", body)
        assert (answer.status_code, answer.json()[field]) == (200, value), path
    commented = site.post("karten/1/kommentare", {"text": "<b>Hallo</b>"}).json()
    [comment] = commented["kommentare"]
    assert (comment["text"], comment["wer"]["name"]) == ("<b>Hallo</b>", "du")
    assert commented == site.get("karten/1")
    assert [entry["was"] for entry in commented["verlauf"]][:3] == [
        "angelegt",
        "verteilt",
        "priorisiert",
    ]
    assert commented["verlauf"][-4]["text"] == "fällt"


def test_a_text_cut_in_the_middle_of_an_emoji_is_kept(site: Site) -> None:
    half = "Kran \ud83d"
    card = site.post("karten", {"titel": half, "dateien": [half], "fuer": {"name": half}}).json()
    assert (card["titel"], card["dateien"], card["fuer"]["name"]) == (
        "Kran \ufffd",
        ["Kran \ufffd"],
        "Kran \ufffd",
    )
    meant = {"fuer": {"name": "Spiel", "person": half}}
    assert site.post("karten/1/fuer", meant).json()["fuer"]["person"] == "Kran \ufffd"
    changed = site.post("karten/1", {"beschreibung": half, "fassung": 1}).json()
    assert changed["beschreibung"] == "Kran \ufffd"
    commented = site.post("karten/1/kommentare", {"text": half}).json()
    assert commented["kommentare"][0]["text"] == "Kran \ufffd"


def test_the_user_drags_a_card_to_the_end_of_a_column(site: Site) -> None:
    for title, urgency in [("d1", "dringend"), ("n1", "normal"), ("l1", "niedrig")]:
        site.post("karten", {"titel": title, "prioritaet": urgency})
    dragged = site.post("karten/1/verschieben", {"spalte": "ideen", "nach": 3})
    assert (dragged.status_code, dragged.json()["platz"]) == (200, 2)
    assert [card["titel"] for card in site.get("board")["karten"]] == ["n1", "l1", "d1"]


def test_the_state_shows_the_numbers_at_once(site: Site, tmp_path: Path) -> None:
    assert (site.tally()["aenderung"], site.tally()["ideen"]) == (0, 0)
    site.post("karten", {"titel": "Kran"})
    shown = None
    with site.client.stream("GET", "/api/strom") as stream:
        for _, data in messages(stream.iter_lines()):
            [office] = cast("Any", data)["bueros"]
            if (shown := office["board"])["ideen"]:
                break
    assert shown == {
        "fragen": 0,
        "ideen": 1,
        "als_naechstes": 0,
        "in_arbeit": 0,
        "pruefen": 0,
        "fertig": 0,
        "wieder_offen": 0,
        "neue_ideen": 0,
        "beitraege_offen": 0,
        "beitraege": [],
        "regeln": 0,
        "regeln_offen": 0,
        "aenderung": 1,
        "noch_in_dateien": 0,
        "umgestellt": False,
        "nur_in_datei": 0,
        "datei_noch_alt": False,
        "meeting": None,
    }
    assert site.get("board")["aenderung"] == 1
    assert (tmp_path / NAME).is_file()


def test_only_what_is_sent_changes_and_an_old_version_gets_the_new_one(site: Site) -> None:
    site.post("karten", {"titel": "Kran", "beschreibung": "alt", "fertig_wenn": "hält"})
    changed = site.post("karten/1", {"fassung": 1, "beschreibung": "neu"}).json()
    assert (changed["titel"], changed["beschreibung"], changed["fassung"]) == ("Kran", "neu", 2)
    assert changed["verlauf"][-1]["vorher"] == {"beschreibung": "alt"}
    late = site.post("karten/1", {"fassung": 1, "titel": "Zu spät"})
    assert late.status_code == 409
    assert late.json() == {
        "detail": "Nummer 1 hat inzwischen jemand geändert. Es gilt die neue Fassung.",
        "karte": site.get("karten/1"),
    }
    everything = {"titel": "T", "fertig_wenn": "", "dateien": ["a"], "braucht": []}
    after = site.post("karten/1", {"fassung": 2, **everything}).json()
    assert everything.items() <= after.items()


def test_only_this_answer_frees_the_card(site: Site, tmp_path: Path) -> None:
    question = Desk(tmp_path).ask()
    only = {"nummer": question, "antworten": ["Ja"]}
    made = site.post("karten", {"titel": "Endfassung", "braucht": [question], "nur_bei": [only]})
    card = f"karten/{made.json()['nummer']}"
    assert made.json()["nur_bei"] == [{**only, "stand": "offen", "antwort": None}]
    site.post(f"fragen/{question}/antwort", {"antwort": "Nein", "fassung": 1})
    held = site.get(card)
    assert held["nur_bei"] == [{**only, "stand": "andere_antwort", "antwort": "Nein"}]
    assert held["wartet_auf"] == [question]
    site.post(f"fragen/{question}/ausblenden")
    assert site.get(card)["nur_bei"][0]["stand"] == "ausgeblendet"
    # Eine Seite von gestern kennt das Feld nicht und nimmt die Bedingung nicht versehentlich weg.
    kept = site.post(card, {"fassung": 1, "titel": "Fassung"}).json()
    assert (kept["nur_bei"][0]["antworten"], kept["wartet_auf"]) == (["Ja"], [question])
    wrong = {"fassung": 2, "nur_bei": [{"nummer": question, "antworten": ["Vielleicht"]}]}
    refused = site.post(card, wrong)
    assert refused.status_code == 422
    assert refused.json()["detail"].endswith("Zur Wahl stehen: Ja / Nein.")
    free = site.post(card, {"fassung": 2, "nur_bei": []}).json()
    assert (free["nur_bei"], free["wartet_auf"]) == ([], [])
    assert free["verlauf"][-1]["vorher"] == {"nur_bei": f"{question}: Ja"}


def test_the_history_names_who_got_a_card_but_not_their_id(site: Site, tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    number = desk.add()
    desk.board.take(desk.office, number, GAME)
    desk.board.pass_on(desk.office, GAME.id, SECOND_GAME)
    last = site.get(f"karten/{number}")["verlauf"][-1]
    assert (last["was"], last["text"]) == ("weitergegeben", SECOND_GAME.name)
    assert last["vorher"] == {}


def test_the_user_answers_a_question_of_a_session(site: Site, tmp_path: Path) -> None:
    session = Desk(tmp_path)
    number = session.ask(session.add())
    [question] = site.get("board")["fragen"]
    assert (question["antwort"], question["karte"]) == (None, 1)
    path = f"fragen/{number}/antwort"
    answered = site.post(path, {"antwort": "Nur bei Tag", "fassung": 1})
    assert (answered.status_code, answered.json()["antwort"]) == (200, "Nur bei Tag")
    late = site.post(path, {"antwort": "Nein", "fassung": 1})
    assert (late.status_code, late.json()["frage"]) == (409, answered.json())
    assert site.get("karten/1")["fragen"] == [answered.json()]
    assert site.post(f"fragen/{number}/ausblenden").json()["ausgeblendet"] is True
    assert site.get("board")["fragen"] == site.get("karten/1")["fragen"] == []
    assert len(site.get("board?ausgeblendet=true")["fragen"]) == 1
    assert site.post(f"fragen/{number}/einblenden").json()["ausgeblendet"] is False


def test_hidden_cards_come_only_when_asked_for(site: Site) -> None:
    for title in ("Kran", "Kai"):
        site.post("karten", {"titel": title})
    site.post("karten/1/ausblenden")
    assert [card["titel"] for card in site.get("board")["karten"]] == ["Kai"]
    everything = site.get("board?ausgeblendet=true")["karten"]
    assert [(card["titel"], card["ausgeblendet"]) for card in everything] == [
        ("Kran", True),
        ("Kai", False),
    ]


def test_every_refusal_is_a_whole_sentence(site: Site, tmp_path: Path) -> None:
    session = Desk(tmp_path)
    card, question = session.add(), session.ask()
    session.board.take("hafen", card, GAME)
    for path, body, status, words in [
        ("karten/9/verschieben", {"spalte": "fertig"}, 404, "Die Nummer 9 gibt es"),
        (f"karten/{question}/ausblenden", None, 404, "ist keine Karte"),
        (f"fragen/{card}/ausblenden", None, 404, "ist keine Frage"),
        (f"karten/{card}/fuer", {"fuer": None}, 409, "hat gerade Weiter am Spiel"),
        (f"karten/{card}/verschieben", {"spalte": "fertig"}, 409, "liegt unter „In Arbeit“"),
        (f"karten/{card}", {"fassung": 1, "braucht": [card]}, 409, "wartet Karte 1 auf sich"),
        (f"karten/{card}", {"fassung": 1, "titel": " "}, 422, "Der Titel fehlt."),
        ("karten", {"titel": "x" * 141}, 422, "höchstens 140 Zeichen"),
        ("karten", {"titel": "x", "fuer": {"name": "x", "person": "x" * 81}}, 422, "höchstens 80"),
        ("karten", {"titel": "x", "fuer": {"name": "x", "person": ""}}, 422, "fehlt."),
        ("karten", {"titel": "x", "spalte": "fertig"}, 422, "beginnt unter „Ideen“"),
    ]:
        answer = site.post(path, body)
        assert (answer.status_code, words in answer.json()["detail"]) == (status, True), path
        assert answer.json()["detail"].endswith(".")
    # Der falsche Weg hat auch nichts ausgeblendet.
    assert len(site.get("board")["fragen"]) == len(site.get("board")["karten"]) == 1


def test_refusals_speak_the_language_of_the_page(site: Site) -> None:
    site.post("karten", {"titel": "Kran"})
    site.speak("en")
    for path, body, words in [
        ("karten/1/verschieben", {"spalte": "fertig"}, "Card 1 is in “Ideas”. That is not possi"),
        ("karten", {"titel": "x", "beschreibung": "x" * 20_001}, "the limit is 20,000 characters."),
        ("karten/1", {"fassung": 9, "titel": "Kräne"}, "Someone has changed number 1 in the mea"),
    ]:
        assert words in site.post(path, body).json()["detail"]
    site.office = "geschlossen"
    assert site.post("karten", {"titel": "x"}).json()["detail"] == "This office does not exist."


def test_a_closed_office_has_no_board_and_others_need_the_token(site: Site) -> None:
    assert site.client.post("/api/bueros/hafen/karten", json={"titel": "x"}).status_code == 403
    site.office = "geschlossen"
    assert site.client.get("/api/bueros/geschlossen/board").status_code == 404
    answer = site.post("karten", {"titel": "x"})
    assert (answer.status_code, answer.json()["detail"]) == (404, "Dieses Büro gibt es nicht.")


def test_a_broken_board_stops_nothing_else(tmp_path: Path) -> None:
    (tmp_path / NAME).write_bytes(b"kaputt " * 1000)
    with opened(tmp_path) as site:
        answer = site.post("karten", {"titel": "Kran"})
        assert answer.status_code == 503
        assert answer.json()["detail"] == "board.db ist beschädigt und bleibt, wie sie ist."
        state = site.client.get("/api/stand").json()
        site.speak("en")
        english = site.client.get("/api/stand").json()["quellen"]
    [source] = [source for source in state["quellen"] if source["name"] == "Board"]
    hints = [source["hinweis"] for source in english]
    assert "board.db is damaged and stays as it is" in hints
    assert (source["ok"], "beschädigt" in source["hinweis"]) == (False, True)
    assert (state["bueros"][0]["board"], state["feierabend"]["bereit"]) == (None, True)


def test_the_source_says_what_is_wrong(tmp_path: Path) -> None:
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        file.execute("PRAGMA user_version = 99")
    with pytest.raises(SourceError) as caught:
        OfficeBoards(Counting(BoardFile(tmp_path)), lambda: NOON).read()
    assert caught.value.hint == sentence("cards.file_newer", file="board.db")


def test_who_asked_gets_the_answer_as_a_message_and_only_once(tmp_path: Path) -> None:
    desk, post, world = Desk(tmp_path), FakeMailboxes(), FakeWorld()
    for number, actor in enumerate((GAME, ART, LEAD), 1):
        desk.ask(actor=actor)
        if actor is not LEAD:  # Die Leitung hat das Büro nicht gestartet.
            post.create(f"k-{number}", "x", {})
    desk.add("Kran")
    desk.ask(card=4)
    boxes = {GAME.id: "k-1", ART.id: "k-2", LEAD.id: None}
    world.people.answer = tuple(person(each, mailbox=box) for each, box in boxes.items())
    steering = Steering(post, FakeEnclosures(), lambda: NOON, lambda: "x")

    def letters(mailbox: str) -> list[str]:
        [box] = [each for each in post.all() if each.id == mailbox]
        return [letter.text for letter in box.letters]

    with opened(tmp_path, world, steering) as site:
        first = {"antwort": "Nein", "fassung": 1}
        for number in (1, 1, 3, 5):  # Noch einmal dasselbe schickt nichts noch einmal.
            assert site.post(f"fragen/{number}/antwort", first).status_code == 200
        assert site.post("fragen/1/antwort", {"antwort": "Ja", "fassung": 1}).status_code == 409
        changed = {"antwort": "Doch ja", "fassung": 2}
        assert site.post("fragen/1/antwort", changed).json()["antwort"] == "Doch ja"
        long = {"antwort": "Ja, " + "sehr gern, " * 400, "fassung": 1}
        assert site.post("fragen/2/antwort", long).status_code == 200
    head, asked = "Der Nutzer hat am Board selbst geantwortet.", "„Bei Sturm offen?“"
    assert letters("k-1") == [
        f"{head}\nFrage 1: {asked}\nSeine Antwort: „Nein“",
        f"{head}\nFrage 5 zu Karte 4 „Kran“: {asked}\nSeine Antwort: „Nein“",
        "Der Nutzer hat seine Antwort am Board selbst geändert. Es gilt nur noch diese.\n"
        f"Frage 1: {asked}\nSeine Antwort, in eigenen Worten: Doch ja",
    ]
    [cut] = letters("k-2")
    assert cut.endswith(" … (ganz: Werkzeug `karte`, Nummer 2)")
    assert 2_000 < len(cut) < 2_200
    assert desk.board.question("hafen", 3).answer == "Nein"


def test_after_a_relief_the_fresh_session_gets_the_answer(tmp_path: Path) -> None:
    """Die alte soll niemand mehr wecken: Beide arbeiten im selben Ordner."""
    desk, post, world = Desk(tmp_path), FakeMailboxes(), FakeWorld()
    for mailbox in ("k-1", "k-2", "k-3"):
        post.create(mailbox, "x", {})
    desk.ask(actor=GAME)
    desk.ask(actor=GAME)
    over = Relief(NOON, "0", "Spiel", relieved=NOON)
    old = person(GAME.id, mailbox="k-1", relief=over)
    gone = person("p8", role="Spiel", mailbox="k-3", condition=Condition.AWAY)
    fresh = person("p9", role="Spiel", mailbox="k-2")
    steering = Steering(post, FakeEnclosures(), lambda: NOON, lambda: "x")
    answer = {"antwort": "Nein", "fassung": 1}

    def reached(count: int) -> bool:
        return len(post.boxes["k-2"].letters) == count

    for number, people in ((1, (old, gone)), (2, (old, gone, fresh))):
        world.people.answer = people
        with opened(tmp_path, world, steering) as site:
            assert site.post(f"fragen/{number}/antwort", answer).status_code == 200
            assert site.get("board")["fragen"][0]["geht_an"] == "Spiel"
            until(partial(reached, 2 if fresh in people else 0))
    # Die erste kam vor der Neuen und wartete am Board auf sie.
    letters = {each.id: sorted(letter.text for letter in each.letters) for each in post.all()}
    assert letters == {
        "k-1": [],
        "k-2": [
            f"Der Nutzer hat am Board selbst geantwortet.\nFrage {number}: „Bei Sturm offen?“\n"
            "Seine Antwort: „Nein“"
            for number in (1, 2)
        ],
        "k-3": [],
    }


def test_the_user_takes_care_of_an_answer_the_office_cannot_deliver(tmp_path: Path) -> None:
    desk, world = Desk(tmp_path), FakeWorld()
    desk.ask(actor=ART)
    world.people.answer = (person(ART.id, role="Grafik"),)

    def rows() -> list[Any]:
        state = site.client.get("/api/stand").json()
        return [row for row in state["fuer_dich"] if row["art"] == "warnung"]

    with opened(
        tmp_path, world, Steering(FakeMailboxes(), FakeEnclosures(), lambda: NOON, lambda: "x")
    ) as site:
        assert site.post("fragen/1/antwort", {"antwort": "Ja", "fassung": 1}).status_code == 200
        until(lambda: bool(rows()))
        [row] = rows()
        assert (row["id"], row["person"]) == ("zustellung:hafen:1:2", ART.id)
        path = f"/api/warnungen/{quote(row['id'], safe='')}/verstanden"
        header = HEADERS | {"X-Officorama-Kennzeichen": site.token}
        assert site.client.post(path, json={}, headers=header).status_code == 204
        until(lambda: not rows())
        assert site.get("board")["fragen"][0]["zustellung"]["stand"] == "nur_am_board"
        assert site.client.post(path, json={}, headers=header).status_code == 404


def test_who_is_gone_does_not_keep_the_user_from_answering(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    desk.ask()
    with opened(tmp_path) as site:
        answer = site.post("fragen/1/antwort", {"antwort": "Ja", "fassung": 1})
    assert (answer.status_code, answer.json()["antwort"]) == (200, "Ja")


def test_the_user_keeps_an_answer_as_a_decision(site: Site, tmp_path: Path) -> None:
    question = Desk(tmp_path).ask()
    answer = {"antwort": "Nur bei Flut", "fassung": 1, "festhalten": True, "grund": "Zu flach."}
    assert site.post(f"fragen/{question}/antwort", answer).status_code == 200
    [entry] = site.get("board")["wissen"]
    kept = {key: entry[key] for key in ("nummer", "art", "titel", "text", "grund", "frage")}
    assert kept == {
        "nummer": 2,
        "art": "entscheidung",
        "titel": "Bei Sturm offen?",
        "text": "Nur bei Flut",
        "grund": "Zu flach.",
        "frage": question,
    }


def test_the_user_enters_replaces_and_judges(site: Site) -> None:
    site.post("karten", {"titel": "Kran"})
    new = {"art": "technik", "titel": "Erst drehen", "beleg": "kran.gd", "fuer": ["Spiel"]}
    first = site.post("wissen", new)
    assert (first.status_code, first.json()["nummer"], first.json()["fuer"]) == (201, 2, ["Spiel"])
    assert site.post("wissen", new | {"titel": "Beides", "ersetzt": 2}).json()["nummer"] == 3
    assert [each["ersetzt_durch"] for each in site.get("board")["wissen"]] == [3, None]
    assert site.post("wissen/3/ueberholt", {}).json()["ueberholt"]
    assert not site.post("wissen/3/gilt", {}).json()["ueberholt"]
    for path, status in [("2/gilt", 409), ("1/gilt", 404), ("9/ueberholt", 404), ("3/x", 422)]:
        assert site.post(f"wissen/{path}", {}).status_code == status
    assert site.post("wissen", {"art": "technik", "titel": " "}).status_code == 422
    assert [each["nummer"] for each in site.get("board/kopie?art=json")["wissen"]] == [2, 3]


def until(done: Callable[[], bool]) -> None:
    """Der Stand entsteht im Hintergrund."""
    for _ in range(300):
        if done():
            return
        time.sleep(0.01)
    raise AssertionError("Es steht nicht im Stand.")


def test_what_stands_in_the_files_comes_in_once_and_the_state_counts_it(tmp_path: Path) -> None:
    long = "Sehr " * 130 + "lang"
    left = Leftover(
        notes=(
            Note("21.12.2026", "Spiel", "Erst drehen", "kran.gd", "Industrie und Grafik"),
            Note("irgendwann", "", "Leise laden", "", "alle"),
            Note("", "Ton", long, "", ""),
        ),
        decisions=("Vier Kräne je Kai", "W" * 200),
    )
    world = FakeWorld()
    world.teams.answer = {"hafen": Team(leftover=left)}
    with opened(tmp_path, world) as site:
        site.post("karten", {"titel": "Kran"})
        until(lambda: site.tally() is not None and site.tally()["noch_in_dateien"] == 5)
        assert site.post("wissen/uebernehmen", {}).json() == {
            "uebernommen": 4,
            "bleibt": [long[:139].rstrip() + "…"],
        }
        assert site.post("wissen/uebernehmen", {}).json()["uebernommen"] == 0
        entries = site.get("board")["wissen"]
        until(lambda: site.tally()["noch_in_dateien"] == 1)
    assert [(each["art"], each["von"]["name"], each["fuer"]) for each in entries] == [
        ("technik", "Spiel", ["Industrie", "Grafik"]),
        ("technik", "BRETT.md", []),
        ("entscheidung", "du", []),
        ("entscheidung", "du", []),
    ]
    assert entries[0]["zeit"].startswith("2026-12-21")
    # Was für einen Titel zu lang ist, steht ganz im Text.
    assert (len(entries[3]["titel"]), entries[3]["text"]) == (140, "W" * 200)


def test_without_a_team_there_is_nothing_to_take_over(site: Site) -> None:
    site.post("karten", {"titel": "Kran"})
    assert site.post("wissen/uebernehmen", {}).json() == {"uebernommen": 0, "bleibt": []}


def test_the_demo_has_a_board_that_looks_like_the_example() -> None:
    with running(Building(*demo(standing_at=62), Pace(publish=0.01))) as (client, _, _):
        site = Site(client, "mondhafen")
        board, tally = site.get("board"), site.tally()
        cards = [site.get(f"karten/{card['nummer']}") for card in board["karten"]]
        moved = site.post("karten/21/verschieben", {"spalte": "als_naechstes"}).json()
        new = site.post("karten", {"titel": "Fähre"}).json()
        assert site.client.get("/api/bueros/vereinsseite/board").json() == {
            "aenderung": 0,
            "karten": [],
            "fragen": [],
            "wissen": [],
            "beitraege": [],
            "auftraege": [],
        }
    assert list(differences(example("/api/bueros/<id>/board"), board)) == []
    card_example = example("/api/bueros/<id>/karten/<nr>")
    for card in cards:
        assert list(differences(card_example, card)) == []
    counted = dict.fromkeys(("ideen", "als_naechstes", "in_arbeit", "pruefen", "fertig"), 0)
    for card in cards:
        counted[card["spalte"]] += 1
        assert (card["hat"] is None) == (card["spalte"] != "in_arbeit")
    assert counted.items() <= tally.items()
    assert (tally["fragen"], tally["wieder_offen"]) == (2, 1)
    # Dringendes steht in jeder Spalte vor weniger Dringendem.
    assert (moved["platz"], new["nummer"], moved["verlauf"][-1]["zeit"]) == (
        4,
        27,
        "2026-12-28T15:02:00+01:00",
    )
    assert {card["nummer"]: card["wartet_auf"] for card in cards if card["wartet_auf"]} == {
        17: [13],
        18: [8],
        19: [11],
    }


def test_the_user_adds_what_was_noticed_and_closes_it(site: Site) -> None:
    new = site.post("beitraege", {"art": "ablauf", "text": "Erst main holen", "beleg": "2 Mal"})
    assert (new.status_code, new.json()["neu"], new.json()["wissen"]) == (200, True, None)
    noticed = new.json()["beitrag"]
    assert (noticed["nummer"], noticed["ausgang"]) == (1, "vorgemerkt")
    assert (noticed["beleg"], noticed["von"]["id"]) == ("2 Mal", "du")
    assert site.get("board")["beitraege"] == [noticed]
    assert site.get("board/kopie?art=json")["beitraege"] == [noticed]
    again = site.post("beitraege", {"art": "ablauf", "text": "Erst main holen"}).json()
    assert (again["neu"], again["beitrag"]) == (False, noticed)
    until(lambda: site.tally()["beitraege_offen"] == 1)
    assert site.tally()["beitraege"] == [{"nummer": 1, "von": "du"}]
    closed = site.post("beitraege/1/schliessen", {"grund": "Machen wir"}).json()
    assert (closed["ausgang"], closed["geschlossen"]["grund"]) == ("geschlossen", "Machen wir")
    assert site.post("beitraege/1/schliessen", {"grund": "Noch einmal"}).status_code == 409
    assert site.post("beitraege/7/schliessen", {"grund": "Fehlt"}).status_code == 404
    assert site.post("beitraege/1/schliessen", {"grund": " "}).status_code == 422
    assert site.post("beitraege", {"art": "witz", "text": "Haha"}).status_code == 422
    assert site.post("beitraege", {"art": "ablauf", "text": "x" * 301}).status_code == 422


def test_what_the_user_wrote_before_is_known_already(site: Site) -> None:
    site.post("karten", {"titel": "Kran"})
    known = site.post("wissen", {"art": "technik", "titel": "Schiffe erst drehen"}).json()
    again = site.post("beitraege", {"art": "technik", "text": "Schiffe erst drehen"}).json()
    assert again == {"neu": False, "wissen": known["nummer"], "beitrag": None}


def test_the_user_searches_the_whole_card(site: Site) -> None:
    site.post("karten", {"titel": "Kran", "beschreibung": "Er ruft bremse() auf"})
    site.post("karten/1/kommentare", {"text": "100% dicht"})
    assert site.get("board/suche?wort=bremse")["treffer"] == [
        {
            "nummer": 1,
            "stellen": [
                {
                    "feld": "beschreibung",
                    "text": "Er ruft bremse() auf",
                    "wer": None,
                    "kommentar": None,
                }
            ],
        }
    ]
    [found] = site.get(f"board/suche?wort={quote('100%')}")["treffer"]
    assert found["stellen"][0]["kommentar"] == 0
    assert list(differences(example("/api/bueros/<id>/board/suche"), {"treffer": [found]})) == []
    assert site.get("board/suche?wort=") == {"treffer": []}
    path = "/api/bueros/{}/board/suche?wort={}"
    assert site.client.get(path.format("hafen", "x" * 201)).status_code == 422
    assert site.client.get(path.format("nirgends", "x")).status_code == 404


def test_only_what_was_done_says_so(site: Site) -> None:
    """Vom Prüfen zurück ist nicht fertig gewesen (TB-172)."""
    site.post("karten", {"titel": "Kran"})

    def moved(*columns: str) -> tuple[int, int]:
        for column in columns:
            body = {"spalte": column, "grund": "fällt"}
            assert site.post("karten/1/verschieben", body).status_code == 200
        card = site.get("karten/1")
        [same] = site.get("board")["karten"]
        counts = card["wieder_offen"], card["war_fertig"]
        assert counts == (same["wieder_offen"], same["war_fertig"])
        return counts

    assert moved("als_naechstes", "in_arbeit", "pruefen") == (0, 0)
    assert moved("als_naechstes") == (1, 0)
    assert moved("in_arbeit", "pruefen", "fertig") == (1, 0)
    assert moved("als_naechstes") == (2, 1)
    assert moved("in_arbeit", "pruefen", "als_naechstes") == (3, 1)


def test_no_card_of_the_page_goes_to_the_examiner(tmp_path: Path) -> None:
    """Auch nicht, wenn er anders heißt: Welche Rolle eine Person hat, weiß das Büro."""
    world = FakeWorld()
    world.people.answer = (person("p-kai", name="Kai", role="Prüfer"), person("p-bo", role="Spiel"))
    with opened(tmp_path, world) as site:
        site.post("karten", {"titel": "Kran", "spalte": "als_naechstes", "fuer": {"name": "Spiel"}})
        before = site.get("karten/1")
        for name, whom in [("Prüfer", None), ("Examiner", None), ("Kai", "p-kai")]:
            meant = {"name": name, "person": whom}
            new = {"titel": "Farben prüfen", "spalte": "als_naechstes", "fuer": meant}
            for path, body in [("karten", new), ("karten/1/fuer", {"fuer": meant})]:
                answer = site.post(path, body)
                assert answer.status_code == 409
                assert answer.json()["detail"].startswith("Der Prüfer bekommt keine Karten")
        assert [each["nummer"] for each in site.get("board")["karten"]] == [1]
        assert site.get("karten/1") == before
        given = site.post("karten/1/fuer", {"fuer": {"name": "Bo", "person": "p-bo"}})
        assert given.json()["fuer"] == {"name": "Bo", "person": "p-bo"}
        site.speak("en")
        refusal = site.post("karten/1/fuer", {"fuer": {"name": "Examiner"}}).json()["detail"]
        assert refusal.startswith("The examiner gets no cards")


def test_who_is_only_called_like_the_examiner_gets_cards(tmp_path: Path) -> None:
    """Die Rolle zählt. Der Name gilt erst, wenn das Büro sie nicht kennt."""
    world, meant = FakeWorld(), {"name": "Prüfer (Hafen)", "person": "p-kai"}
    new = {"titel": "Kran", "spalte": "als_naechstes", "fuer": meant}
    with opened(tmp_path, world) as site:
        assert site.post("karten", new).status_code == 409
        assert site.get("board")["karten"] == []
    world.people.answer = (person("p-kai", name="Prüfer (Hafen)", role="Spiel"),)
    with opened(tmp_path, world) as site:
        assert site.post("karten", new).status_code == 201
        assert site.get("karten/1")["fuer"] == meant


def test_the_page_shows_a_card_from_before_as_not_assigned(tmp_path: Path) -> None:
    number = Desk(tmp_path).add_before(Meant("Prüfer"))
    with opened(tmp_path) as site:
        [card] = site.get("board")["karten"]
        assert (card["nummer"], card["spalte"], card["fuer"]) == (number, "als_naechstes", None)
