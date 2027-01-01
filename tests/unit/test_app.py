"""Die App über echtes HTTP, so wie der Browser sie sieht."""

import json
import threading
import time
from collections.abc import Generator, Iterator
from contextlib import contextmanager
from dataclasses import replace
from datetime import date
from itertools import count
from pathlib import Path
from urllib.parse import quote

import httpx2
import pytest

from officorama.__main__ import Server, server
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.events import Arrival, Message
from officorama.shared.language import sentence
from officorama.sitzungen.domain.fit import Finding, Fit, Part
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.enclosures import LARGEST
from officorama.steuerung.domain.inquiry import Inquiry, Option, Question
from officorama.steuerung.domain.post import DeliveredError, UnknownLetterError
from tests.claude import FakeClaude
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.post import FakeEnclosures, FakeMailboxes


@contextmanager
def running(building: Building) -> Generator[tuple[httpx2.Client, Server, threading.Thread]]:
    app = server(building, 0)
    # Port 0 nimmt irgendeinen freien; der Schutz kennt hier darum nur `127.0.0.1:0`.
    thread = threading.Thread(target=app.run)
    thread.start()
    try:
        while not app.started:
            time.sleep(0.005)
        port = app.servers[0].sockets[0].getsockname()[1]
        headers = {"Host": "127.0.0.1:0"}
        # Der Server schließt, was fünf Sekunden still war. Täte der Client das erst zur selben
        # Zeit, träfe seine nächste Frage manchmal eine Verbindung, die gerade zugeht.
        quiet = httpx2.Limits(keepalive_expiry=1)
        with httpx2.Client(
            base_url=f"http://127.0.0.1:{port}", headers=headers, timeout=30, limits=quiet
        ) as client:
            yield client, app, thread
    finally:
        app.should_exit = True
        thread.join(10)


def messages(lines: Iterator[str]) -> Iterator[tuple[str, dict[str, object]]]:
    name = ""
    for line in lines:
        if line.startswith("event: "):
            name = line.removeprefix("event: ")
        elif line.startswith("data: "):
            yield name, json.loads(line.removeprefix("data: "))


def test_without_sources_the_state_is_empty_and_says_why() -> None:
    with running(Building(not_connected(), lambda: NOON)) as (client, _, _):
        assert client.get("/health").json() == {"status": "ok", "programm": "officorama"}
        assert "Officorama" in client.get("/").text
        assert client.get("/openapi.json").status_code == 404
        state = client.get("/api/stand").json()
    assert (state["bueros"], state["fuer_dich"], state["rechner"]) == ([], [], None)
    assert state["feierabend"]["bereit"] is False
    assert len(state["quellen"]) == 12
    assert {source["hinweis"] for source in state["quellen"]} == {"noch nicht angeschlossen"}


@pytest.mark.parametrize(
    ("path", "kind"),
    [
        ("app.mjs", "text/javascript"),
        ("room/scene.mjs", "text/javascript"),
        ("style.css", "text/css"),
        ("icon.svg", "image/svg+xml"),
        ("texts/de.json", "application/json"),
        ("fonts/Onest.woff2", "font/woff2"),
    ],
)
def test_the_browser_gets_files_as_what_they_are(path: str, kind: str) -> None:
    with running(Building(not_connected(), lambda: NOON)) as (client, _, _):
        assert client.get(f"/static/{path}").headers["Content-Type"].startswith(kind)


def test_the_window_icon_shows_how_many_wait() -> None:
    with running(Building(not_connected(), lambda: NOON)) as (client, _, _):
        for waiting, badge in [(1, "1"), (9, "9"), (10, "9+")]:
            answer = client.get(f"/symbol/{waiting}.svg")
            assert answer.headers["Content-Type"].startswith("image/svg+xml")
            assert answer.text.endswith(f">{badge}</text></svg>")
        assert client.get("/symbol/viele.svg").status_code == 422


def test_the_stream_sends_the_same_state_and_then_events() -> None:
    world = FakeWorld()
    building = Building(world.sources(), lambda: NOON, Pace(publish=0.01))
    with running(building) as (client, _, _), client.stream("GET", "/api/strom") as stream:
        assert stream.headers["Content-Type"].startswith("text/event-stream")
        news = messages(stream.iter_lines())
        assert next(news) == ("stand", client.get("/api/stand").json())
        world.people.events = [Arrival("hafen", NOON, "p1")]
        seen = next(data for name, data in news if name == "ereignis")
        assert (seen["art"], seen["person"]) == ("kommt", "p1")


HEADERS = {"Origin": "http://127.0.0.1:0"}


def test_the_hour_of_load_ends_with_what_the_state_shows() -> None:
    with running(Building(*demo(standing_at=62), Pace(publish=0.01))) as (client, _, _):
        moments = client.get("/api/last").json()["momente"]
        machine = client.get("/api/stand").json()["rechner"]
    assert (len(moments), moments[0]["zeit"]) == (121, "2026-12-28T14:02:00+01:00")
    assert moments[-1]["rechner"].items() <= machine.items()


def test_the_page_gets_a_text_whole_when_it_asks() -> None:
    world = FakeWorld()
    long = "Zeile\n" * 300 + "Los \ud83d"
    said = Message("hafen", NOON, "du", "p1", long)
    world.people.answer = (person("p1", messages=(said,)),)
    with running(Building(world.sources(), lambda: NOON)) as (client, _, _):
        [shown] = client.get("/api/stand").json()["bueros"][0]["personen"][0]["nachrichten"]
        assert (len(shown["text"]), shown["gekuerzt"]) == (140, True)
        whole = client.get(f"/api/personen/p1/texte/{shown['id']}")
        assert whole.json() == {"text": "Zeile\n" * 300 + "Los \ufffd"}
        world.people.answer = (person("p1"),)
        while client.get("/api/stand").json()["bueros"][0]["personen"][0]["nachrichten"]:
            time.sleep(0.005)
        gone = client.get(f"/api/personen/p1/texte/{shown['id']}")
        assert (gone.status_code, gone.json()) == (
            404, {"detail": "Der Rest ist nicht mehr zu finden."},
        )  # fmt: skip


def test_the_user_gives_somebody_a_role() -> None:
    with running(Building(*demo(standing_at=62))) as (client, _, _):
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        headers = HEADERS | {"X-Officorama-Kennzeichen": token}

        def give(person: str, body: object) -> int:
            path = f"/api/personen/{person}/rolle"
            return client.post(path, json=body, headers=headers).status_code

        assert client.post("/api/personen/x/rolle", json={}, headers=HEADERS).status_code == 403
        assert give("mondhafen-leitung", {"rolle": " Ton "}) == 204
        assert give("mondhafen-leitung", {"rolle": None}) == 204
        assert give("niemand", {"rolle": "Ton"}) == 404
        for body in ({}, {"rolle": " "}, {"rolle": 5}, {"rolle": "x" * 41}):
            assert give("mondhafen-leitung", body) == 422


def test_a_role_that_cannot_be_kept_is_refused() -> None:
    class FullDisk:
        def give_role(self, person: str, role: str | None) -> None:
            raise OSError

        def last_held(self) -> dict[str, dict[str, date]]:
            return {}

    sources = replace(not_connected(), roles=FullDisk())
    with running(Building(sources, lambda: NOON)) as (client, app, _):
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        headers = HEADERS | {"X-Officorama-Kennzeichen": token}
        answer = client.post("/api/personen/p1/rolle", json={"rolle": "Ton"}, headers=headers)
        assert (answer.status_code, app.started) == (503, True)
        assert answer.json() == {"detail": "Die Rolle ließ sich nicht speichern."}


class Office:
    """Ein laufendes Büro mit zwei steuerbaren Sitzungen, einer fremden und einer ohne Büro."""

    def __init__(
        self, client: httpx2.Client, post: FakeMailboxes, enclosures: FakeEnclosures | None = None
    ) -> None:
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        self.client = client
        self.headers = HEADERS | {"X-Officorama-Kennzeichen": token}
        self.post = post
        self.enclosures = enclosures or FakeEnclosures()

    def encloses(self, name: str, data: bytes) -> tuple[int, dict[str, str]]:
        answer = self.client.post(
            "/api/anhaenge", params={"name": name}, content=data, headers=self.headers
        )
        return answer.status_code, answer.json()

    def says(self, path: str, **body: object) -> tuple[int, object]:
        # Selbst verpackt, denn der Client weigert sich, ein halbes Emoji zu verschicken.
        data = json.dumps(body).encode()
        headers = self.headers | {"Content-Type": "application/json"}
        answer = self.client.post(f"/api/{path}", content=data, headers=headers)
        return answer.status_code, answer.json() if answer.content else None

    @property
    def held(self) -> list[str]:
        return [name for name, box in self.post.boxes.items() if box.hold]


@pytest.fixture
def office(tmp_path: Path) -> Generator[Office]:
    claude, post, world = FakeClaude(tmp_path), FakeMailboxes(), FakeWorld()
    enclosures = FakeEnclosures()
    for name in ("p1", "p2", "ohne"):
        claude.session(f"s-{name}", name)
        post.reports(f"k-{name}", session=f"s-{name}")
    secrets = count(0xA0)
    steering = Steering(post, enclosures, claude.clock, lambda: f"{next(secrets):x}")
    steering.look(claude.running())
    world.people.answer = (
        person("p1", mailbox="k-p1", steerable=True),
        person("p2", mailbox="k-p2", steerable=True),
        person("p3"),
    )
    building = Building(replace(world.sources(), controls=steering), lambda: NOON)
    with running(building) as (client, _, _):
        yield Office(client, post, enclosures)


def test_the_user_writes_to_somebody_and_takes_it_back(office: Office) -> None:
    assert office.says("personen/p1/nachrichten", text="  Nimm Grün\nund Blau ") == (
        201, {"id": "1"},
    )  # fmt: skip
    [letter] = office.post.boxes["k-p1"].letters
    assert letter.text == "Nimm Grün\nund Blau"
    assert office.says("personen/p1/nachrichten/1/zurueckziehen") == (204, None)
    assert office.post.boxes["k-p1"].letters == ()


def test_nobody_else_can_steer(office: Office) -> None:
    """Ohne das Kennzeichen aus der eigenen Seite."""
    for path in ("hold", "bueros/hafen/hold", "personen/p1/hold"):
        assert office.client.post(f"/api/{path}", headers=HEADERS).status_code == 403
    assert office.held == []


def test_half_an_emoji_does_not_lose_the_message(office: Office) -> None:
    assert office.says("personen/p1/nachrichten", text="Los \ud83d")[0] == 201
    assert [letter.text for letter in office.post.boxes["k-p1"].letters] == ["Los \ufffd"]


@pytest.mark.parametrize("text", ["", " \n", "a" * 8001, "🚀" * 4001, 5, None])
def test_a_message_has_to_be_a_text_that_arrives_whole(office: Office, text: object) -> None:
    assert office.says("personen/p1/nachrichten", text=text)[0] == 422
    assert office.says("bueros/hafen/nachrichten", text=text)[0] == 422
    assert all(box.letters == () for box in office.post.boxes.values())


PNG = b"\x89PNG\r\n\x1a\n" + bytes(20)


def test_a_picture_goes_with_a_message_and_leaves_with_it(office: Office) -> None:
    status, answer = office.encloses("Fehler im Menü.png", PNG)
    name = answer["id"]
    assert (status, office.enclosures.files) == (201, {name: PNG})
    assert name.endswith("-a0.png")
    wanted = {"text": " Der Kran überdeckt das Menü ", "anhaenge": [name, name]}
    assert office.says("personen/p1/nachrichten", **wanted) == (201, {"id": "1"})
    [letter] = office.post.boxes["k-p1"].letters
    assert letter.text == (
        f"Der Kran überdeckt das Menü\n\nAngehängt, bitte ansehen:\nC:\\Büro\\anhang\\{name}"
    )
    assert office.says("personen/p1/nachrichten/1/zurueckziehen") == (204, None)
    assert office.enclosures.files == {}


def test_a_picture_says_enough_without_a_word(office: Office) -> None:
    name = office.encloses("image.png", PNG)[1]["id"]
    assert office.says("bueros/hafen/nachrichten", text=" ", anhaenge=[name])[0] == 200
    for mailbox in ("k-p1", "k-p2"):
        [letter] = office.post.boxes[mailbox].letters
        assert letter.text == f"Angehängt, bitte ansehen:\nC:\\Büro\\anhang\\{name}"


def test_an_enclosure_that_is_empty_or_too_large_is_not_kept(office: Office) -> None:
    assert office.encloses("leer.txt", b"") == (422, {"detail": "Diese Datei ist leer."})
    assert office.encloses("film.mp4", bytes(LARGEST + 1)) == (
        413, {"detail": "Ein Anhang darf höchstens 25 MB haben."},
    )  # fmt: skip
    assert office.enclosures.files == {}
    assert office.encloses("film.mp4", bytes(LARGEST))[0] == 201


def test_a_refused_enclosure_is_explained_in_the_chosen_language(office: Office) -> None:
    office.client.post("/api/sprache", json={"sprache": "en"}, headers=office.headers)
    assert office.encloses("leer.txt", b"")[1] == {"detail": "This file is empty."}
    assert office.encloses("film.mp4", bytes(LARGEST + 1))[1] == {
        "detail": "An attachment can be at most 25 MB."
    }
    gone = {"detail": "An attachment is no longer there. Remove it and add it again."}
    for path in ("personen/p1/nachrichten", "bueros/hafen/nachrichten"):
        assert office.says(path, text="Hallo", anhaenge=["1-a.png"]) == (404, gone)


def test_only_the_own_page_encloses_something(office: Office) -> None:
    path = "/api/anhaenge?name=bild.png"
    assert office.client.post(path, content=PNG, headers=HEADERS).status_code == 403
    assert office.client.get(path).status_code == 405
    assert office.enclosures.files == {}


def test_an_enclosure_that_cannot_be_kept_is_refused(office: Office) -> None:
    office.enclosures.full = True
    assert office.encloses("bild.png", PNG) == (
        503, {"detail": "Das ließ sich gerade nicht speichern."},
    )  # fmt: skip


def test_half_an_enclosure_is_not_kept(office: Office) -> None:
    """Der Nutzer lädt die Seite neu, während sein Bild noch unterwegs ist."""

    def torn() -> Iterator[bytes]:
        yield PNG
        raise ConnectionAbortedError

    with pytest.raises(ConnectionAbortedError):
        office.client.post("/api/anhaenge?name=halb.png", content=torn(), headers=office.headers)
    whole = office.encloses("ganz.png", PNG)[1]["id"]
    assert list(office.enclosures.files) == [whole]


def test_without_its_enclosure_a_message_does_not_go_out(office: Office) -> None:
    known = office.encloses("bild.png", PNG)[1]["id"]
    gone = {"detail": "Ein Anhang ist nicht mehr da. Entferne ihn und füg ihn noch einmal ein."}
    for path in ("personen/p1/nachrichten", "bueros/hafen/nachrichten"):
        assert office.says(path, text="Hallo", anhaenge=[known, "1-a.png"]) == (404, gone)
        assert office.says(path, text="Hallo", anhaenge=[known] * 6)[0] == 422
    assert all(box.letters == () for box in office.post.boxes.values())


def test_hold_and_release_for_one_an_office_and_everybody(office: Office) -> None:
    assert office.says("personen/p1/hold") == (204, None)
    assert office.held == ["k-p1"]
    both = {"personen": ["p1", "p2"], "nicht_erreicht": []}
    assert office.says("bueros/hafen/hold") == (200, both)
    assert office.held == ["k-p1", "k-p2"]
    assert office.says("personen/p1/weiter") == (204, None)
    assert office.held == ["k-p2"]
    assert office.says("bueros/hafen/weiter") == (200, both)
    assert office.held == []
    # „Alle“ meint auch die Sitzung, deren Büro gerade geschlossen ist.
    everybody = {"personen": ["p1", "p2", "k-ohne"], "nicht_erreicht": []}
    assert office.says("hold") == (200, everybody)
    assert office.held == ["k-p1", "k-p2", "k-ohne"]
    assert office.says("weiter") == (200, everybody)
    assert office.held == []


def test_the_user_answers_an_inquiry(office: Office) -> None:
    colour = Question("Rot oder weiß?", options=(Option("Rot"), Option("Weiß")))
    lamps = Question("Wohin?", options=(Option("Tür"), Option("Dach")), multiple=True)
    office.post.reports("k-p1", inquiry=Inquiry("f-1", (colour, lamps), NOON))
    path = "personen/p1/rueckfrage/f-1"
    unfit = (422, {"detail": "Zu jeder Frage gehört eine Antwort, die zu ihr passt."})
    assert office.says(path, antworten=[{"gewaehlt": [0]}]) == unfit
    assert office.says(path, antworten=[{"gewaehlt": [5]}, {"text": " \n"}]) == unfit
    assert office.says(path)[0] == 422
    assert office.post.answered == {}
    given = [{"gewaehlt": [1]}, {"gewaehlt": [0, 1], "text": " und \ud83d in den Garten "}]
    assert office.says(path, antworten=given) == (204, None)
    assert office.post.answered == {
        "f-1": {"Rot oder weiß?": "Weiß", "Wohin?": "Tür, Dach, und \ufffd in den Garten"}
    }


def test_whoever_does_not_hear_is_named_and_not_reached(tmp_path: Path) -> None:
    claude, post, world = FakeClaude(tmp_path), FakeMailboxes(), FakeWorld()
    for name in ("p1", "p2"):
        claude.session(f"s-{name}", name)
        post.reports(f"k-{name}", session=f"s-{name}")
    steering = Steering(post, FakeEnclosures(), claude.clock, lambda: "a0")
    steering.look(claude.running())
    world.people.answer = tuple(
        person(name, mailbox=f"k-{name}", steerable=True) for name in ("p1", "p2")
    )
    silent = Finding(Part.HOOKS, sentence("fit.hooks_silent"), frozenset({"p1"}))
    world.fit.answer = Fit("2.2.0", True, (silent,))
    building = Building(replace(world.sources(), controls=steering), lambda: NOON)
    some = {"personen": ["p2"], "nicht_erreicht": ["p1"]}
    with running(building) as (client, _, _):
        office = Office(client, post)
        for path in ("hold", "bueros/hafen/hold"):
            assert office.says(path) == (200, some)
            assert office.held == ["k-p2"]
        assert office.says("bueros/hafen/nachrichten", text="Hallo") == (
            200, {"nachrichten": {"p2": "1"}, "nicht_erreicht": ["p1"]},
        )  # fmt: skip
        assert office.says("personen/p1/hold")[0] == 409
        assert office.says("personen/p1/nachrichten", text="Hallo")[0] == 409
        assert post.boxes["k-p1"].letters == ()
        # Lösen geht immer.
        assert office.says("weiter") == (200, {"personen": ["p1", "p2"], "nicht_erreicht": []})
        assert office.held == []


def test_too_late_to_answer(office: Office) -> None:
    given = [{"gewaehlt": [0]}]
    late = (409, {"detail": "Diese Frage ist schon beantwortet."})
    assert office.says("personen/p1/rueckfrage/f-1", antworten=given) == late
    question = Question("Rot?", options=(Option("Ja"),))
    office.post.reports("k-p1", inquiry=Inquiry("f-2", (question,), NOON))
    assert office.says("personen/p1/rueckfrage/f-1", antworten=given) == late
    assert office.says("personen/p1/rueckfrage/f-2", antworten=given) == (204, None)
    assert office.says("personen/p1/rueckfrage/f-2", antworten=given) == late
    assert office.says("sprache", sprache="en")[0] == 200
    assert office.says("personen/p1/rueckfrage/f-2", antworten=given) == (
        409, {"detail": "This question has already been answered."},
    )  # fmt: skip
    assert office.says("personen/niemand/rueckfrage/f-2", antworten=given)[0] == 404
    assert office.says("personen/p3/rueckfrage/f-2", antworten=given)[0] == 409
    office.post.broken.add("k-p1")
    assert office.says("personen/p1/rueckfrage/f-2", antworten=given)[0] == 503


def test_a_message_to_the_office_reaches_everybody_it_can(office: Office) -> None:
    office.post.broken.add("k-p1")
    assert office.says("bueros/hafen/nachrichten", text="Feierabend") == (
        200, {"nachrichten": {"p2": "1"}, "nicht_erreicht": ["p1"]},
    )  # fmt: skip


def test_the_office_says_why_something_does_not_work(office: Office) -> None:
    for command in ("hold", "weiter", "nachrichten", "nachrichten/1/zurueckziehen"):
        assert office.says(f"personen/niemand/{command}", text="Hallo") == (
            404, {"detail": "Diese Person ist nicht mehr da."},
        )  # fmt: skip
        assert office.says(f"personen/p3/{command}", text="Hallo") == (
            409, {"detail": "Diese Sitzung hat das Büro nicht gestartet."},
        )  # fmt: skip
    for command in ("hold", "weiter", "nachrichten"):
        assert office.says(f"bueros/nirgends/{command}", text="Hallo") == (
            404, {"detail": "Dieses Büro gibt es nicht."},
        )  # fmt: skip
    office.post.broken.add("k-p1")
    assert office.says("personen/p1/hold") == (
        503, {"detail": "Das ließ sich gerade nicht speichern."},
    )  # fmt: skip
    del office.post.boxes["k-p2"]
    assert office.says("personen/p2/hold")[0] == 409


@pytest.mark.parametrize(
    ("error", "status", "detail"),
    [
        (DeliveredError(), 409, "Die Nachricht ist schon zugestellt."),
        (UnknownLetterError(), 404, "Diese Nachricht gibt es nicht mehr."),
    ],
)
def test_too_late_to_withdraw(
    office: Office, monkeypatch: pytest.MonkeyPatch, error: Exception, status: int, detail: str
) -> None:
    def too_late(_mailbox: str, _letter: str) -> None:
        raise error

    monkeypatch.setattr(office.post, "withdraw", too_late)
    answer = office.says("personen/p1/nachrichten/1/zurueckziehen")
    assert answer == (status, {"detail": detail})


def test_the_user_understands_a_warning() -> None:
    def warnings() -> list[str]:
        state = page.client.get("/api/stand").json()
        return [row["id"] for row in state["fuer_dich"] if row["art"] == "warnung"]

    with running(Building(*demo(standing_at=100))) as (client, _, _):
        page = Office(client, FakeMailboxes())
        [warning] = warnings()
        path = f"warnungen/{quote(warning, safe='')}/verstanden"
        assert client.post(f"/api/{path}", headers=HEADERS).status_code == 403
        assert page.says(path) == (204, None)
        while warnings():
            time.sleep(0.01)
        assert page.says(path) == (204, None)
        assert page.says("warnungen/nichts/verstanden") == (
            404, {"detail": "Diese Warnung gilt nicht mehr."},
        )  # fmt: skip


def test_a_warning_stays_when_it_cannot_be_understood() -> None:
    class FullDisk:
        def acknowledge(self, alert: str) -> None:
            raise PermissionError(alert)

    for sources, answer in (
        (FakeWorld().sources(), (404, {"detail": "Diese Warnung gilt nicht mehr."})),
        (
            replace(FakeWorld().sources(), acknowledgements=FullDisk()),
            (503, {"detail": "Das ließ sich gerade nicht speichern."}),
        ),
    ):
        with running(Building(sources, lambda: NOON)) as (client, _, _):
            assert Office(client, FakeMailboxes()).says("warnungen/w1/verstanden") == answer


def test_where_nothing_can_be_steered_nobody_is_reached() -> None:
    with running(Building(FakeWorld().sources(), lambda: NOON)) as (client, _, _):
        office = Office(client, FakeMailboxes())
        assert office.says("hold") == (200, {"personen": [], "nicht_erreicht": []})
        assert office.says("personen/p1/hold")[0] == 409
        assert office.encloses("bild.png", PNG)[0] == 409


def test_an_open_page_does_not_hold_up_the_end() -> None:
    building = Building(*demo(standing_at=62))
    with (
        running(building) as (client, app, thread),
        client.stream("GET", "/api/strom") as stream,
    ):
        news = messages(stream.iter_lines())
        assert next(news)[0] == "stand"
        app.should_exit = True
        # Ein hart abgebrochener Strom würde hier eine Ausnahme werfen.
        assert all(name == "stand" for name, _ in news)
        thread.join(10)
        assert not thread.is_alive()


def test_only_the_own_page_closes_the_office_and_gets_an_answer() -> None:
    building = Building(*demo(standing_at=62))
    with (
        running(building) as (client, app, thread),
        client.stream("GET", "/api/strom") as stream,
    ):
        assert client.post("/api/beenden", headers=HEADERS).status_code == 403
        assert client.get("/api/beenden").status_code == 405
        assert not app.should_exit
        token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
        headers = HEADERS | {"X-Officorama-Kennzeichen": token}
        assert client.post("/api/beenden", headers=headers).status_code == 204
        assert all(name for name, _ in messages(stream.iter_lines()))
        thread.join(10)
        assert not thread.is_alive()
