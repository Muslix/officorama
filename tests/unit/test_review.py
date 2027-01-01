"""Tagesverlauf und „Während du weg warst“: vom Stand bis zur Antwort des Servers."""

import asyncio
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.domain.card import Column
from officorama.board.domain.tally import EMPTY, CardInBrief, OpenQuestion, Tally
from officorama.buero.adapters.demo import Day as ScriptedPeople
from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.demo_days import DemoDays
from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.adapters.recorded_days import RecordedDays
from officorama.buero.adapters.recorded_history import RecordedHistory
from officorama.buero.adapters.wire import state_as_json
from officorama.buero.adapters.wire_days import absence_as_json, commits_as_json, day_as_json
from officorama.buero.application.building import Building
from officorama.buero.application.reviewing import Reviewing
from officorama.buero.domain.absence import Absence, absence
from officorama.buero.domain.events import Event, MeetingBegins, Message, TaskDone
from officorama.buero.domain.marks import WHOLE_PC, marks
from officorama.buero.domain.needs import Needs
from officorama.buero.domain.readings import Alert, Checkout, Condition, Offices, People
from officorama.buero.domain.spending import Consumption, Former
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.ports.sources import SourceError, Sources
from officorama.git.domain.repository import Commit, Repository
from officorama.shared.language import Language
from officorama.sitzungen.domain.fit import Doubt
from officorama.steuerung.domain.inquiry import Reply
from officorama.steuerung.domain.models import PRESET
from officorama.verbrauch.domain.booking import LedgerError, Sums
from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.looking_back import LookingBack
from officorama.verlauf.application.recorder import Recorder
from officorama.verlauf.domain.days import Day, Findings, News, ProjectDay
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import (
    Footprint,
    HistoryError,
    Mark,
    MarkKind,
    Said,
    Stretch,
    beginning,
)
from tests.unit.language import german
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import running
from tests.unit.test_wire import differences, example

FOLDER = "D:\\Hafen"
MINUTE = timedelta(minutes=1)


def question(text: str, number: int = 1, minutes: int = 0) -> OpenQuestion:
    return OpenQuestion(number, text, NOON - minutes * MINUTE)


def state(**values: Any) -> State:
    world = FakeWorld()
    base: dict[str, Any] = {
        "offices": world.offices.read().value,
        "people": (person("p1"),),
        "checkouts": world.checkouts.read().value,
    }
    return assemble(NOON, Readings(**(base | values)), ())


def noted(state: State, *events: Event) -> list[tuple[MarkKind, str | None, str, bool]]:
    return [
        (each.kind, each.person, each.text, each.again) for each in marks(state, events, german)
    ]


def test_commits_belong_to_whoever_made_them() -> None:
    own, other = (Commit(name, NOON - MINUTE, f"Commit {name}") for name in ("a", "b"))
    copy = replace(own, id="c")  # Übernommen in einen zweiten Branch.
    repository = Repository(asked=NOON, commits=(own, other, copy))
    checkout = Checkout(repository, {"a": ("p1",), "c": ("p1",)})
    found = list(marks(state(checkouts={"hafen": checkout}), (), german))
    assert {(each.person, each.text) for each in found} == {("p1", "Commit a"), (None, "Commit b")}
    assert len({each.key for each in found}) == 2
    assert {each.at for each in found} == {NOON - MINUTE}


def test_what_is_done_and_asked_counts_from_when_it_was_seen() -> None:
    done = (CardInBrief(1, "Tor", "p1"), CardInBrief(2, "Rad", None))
    board = replace(EMPTY, done=done, asked=(question("Rot oder blau?", 3, 1),))
    seen = state(boards={"hafen": board})
    assert noted(seen) == [
        (MarkKind.DONE, "p1", "Tor", False),
        (MarkKind.DONE, None, "Rad", False),
        (MarkKind.QUESTION, None, "Rot oder blau?", False),
    ]
    assert [each.at for each in marks(seen, (), german)] == [NOON, NOON, NOON - MINUTE]
    just_now = TaskDone("hafen", NOON, "p9", "Tor")
    assert noted(seen, just_now, replace(just_now, office="weg"))[0] == (
        MarkKind.DONE,
        "p1",
        "Tor",
        True,
    )


def test_warnings_and_meetings() -> None:
    alerts = (
        Alert("kreis:p1", office="hafen", person="p1", text="Seit 5 min im Kreis", since=NOON),
        Alert("viele", office=None, person=None, text="Zu viele", since=NOON),
        # Das Büro wurde eben geschlossen, die Warnungen wissen es noch nicht.
        Alert("kreis:p2", office="weg", person="p2", text="Im Kreis", since=NOON),
    )
    begins = MeetingBegins("hafen", NOON)
    found = list(marks(state(alerts=alerts), (begins, replace(begins, office="weg")), german))
    assert [(each.kind, each.project, each.person) for each in found] == [
        (MarkKind.WARNING, FOLDER, "p1"),
        (MarkKind.WARNING, WHOLE_PC, None),
        (MarkKind.MEETING, FOLDER, None),
    ]
    later = state(alerts=(replace(alerts[0], text="Seit 6 min im Kreis"),))
    assert next(marks(later, (), german)).key == found[0].key


def test_a_warning_is_written_down_in_the_language_of_the_page() -> None:
    since = datetime.fromisoformat("2026-12-28T14:30:00+01:00")

    def warnings(language: Language) -> list[str]:
        sources, _ = demo(90, language=language)
        assert sources.daybook
        found = sources.daybook.news(sources.offices.read().value, since)
        return [each.text for each in found.marks if "ampel.gd" in each.text]

    [german_text], [english_text] = warnings(Language.GERMAN), warnings(Language.ENGLISH)
    assert german_text.startswith("Hier ändern Greta")
    assert english_text.startswith("The same files are being changed here by Greta")


def test_who_left_keeps_commits_and_name_after_a_restart(tmp_path: Path) -> None:
    commit = Commit("a", NOON - MINUTE, "Hafen gebaut")
    boards = {"hafen": replace(EMPTY, done=(CardInBrief(1, "Hafen", "p1"),))}
    rounds: Any = None  # Ohne Rückblick fragt niemand danach.

    def run(minutes: int, worker: str) -> None:
        """Das Programm läuft kurz. Wer jetzt im Worktree arbeitet, dem gibt Git den Commit."""
        office = RecordedHistory(Recorder(HistoryFile(tmp_path)), rounds)
        checkout = Checkout(Repository(asked=NOON, commits=(commit,)), {"a": (worker,)})
        seen = state(people=(person(worker),), checkouts={"hafen": checkout}, boards=boards)
        for second in (0, 2):
            office.see(
                replace(seen, at=NOON + minutes * MINUTE + timedelta(seconds=second)), (), german
            )
        office.close()

    run(0, "p1")
    run(180, "p2")
    past, now = LookingBack(HistoryFile(tmp_path)), NOON + 200 * MINUTE
    found = past.news([FOLDER], NOON - 5 * MINUTE, now)
    assert [(each.kind, each.person) for each in found.marks] == [
        (MarkKind.COMMIT, "p1"),
        (MarkKind.DONE, "p1"),
    ]
    later = state(people=(person("p2"),), boards=boards)
    answer: Any = absence_as_json(absence(later, found, None, NOON - 5 * MINUTE))
    [done] = answer["fertig"]
    assert answer["namen"][done["person"]] == "Session p1"


def test_cards_and_questions_of_the_board_count_once() -> None:
    crane = CardInBrief(12, "Kran", "p1", reopened=1)
    asked = OpenQuestion(11, "Bei Sturm?", NOON - MINUTE)
    columns = dict.fromkeys(Column, 0)
    board = Tally(1, columns, 1, 7, asked=(asked,), done=(crane, CardInBrief(9, "Kai", None)))
    seen = state(boards={"hafen": board})
    assert [(each.key, each.person, each.at) for each in marks(seen, (), german)] == [
        ("board 12 1", "p1", NOON),
        ("board 9 0", None, NOON),
        ("board 11", None, NOON - MINUTE),
    ]
    just_now = TaskDone("hafen", NOON + MINUTE, "p1", "Kran")
    first = next(marks(seen, (just_now,), german))
    assert (first.at, first.again) == (NOON + MINUTE, True)
    [notice] = seen.for_you
    assert (notice.id, notice.text, notice.number) == ("aufgabe:hafen:11", "Bei Sturm?", 11)
    # Dieselben Worte standen früher schon in der Datei: Das ist eine andere Frage.
    old = Mark(NOON, FOLDER, MarkKind.QUESTION, "Bei Sturm?", None, "Bei Sturm?")
    assert absence(seen, News((old,), {}), None, NOON - 9 * MINUTE).questions == ()
    fresh = Mark(NOON, FOLDER, MarkKind.QUESTION, "board 11", None, "Bei Sturm?")
    assert absence(seen, News((fresh,), {}), None, NOON - 9 * MINUTE).questions == (notice,)


def news(kind: MarkKind, key: str, project: str = FOLDER, minutes: int = 5) -> Mark:
    return Mark(NOON - minutes * MINUTE, project, kind, key, None, key)


def test_what_happened_while_the_user_was_away() -> None:
    since = NOON - 60 * MINUTE

    def waiting(name: str, began: datetime) -> Any:
        waits = Condition.WAITING_FOR_USER
        return person(name, condition=waits, since=began, sentence=name)

    alert = Alert("kreis:p1", office="hafen", person=None, text="Im Kreis", since=NOON)
    asked = (question("Rot?", 1), question("Schon länger da?", 2, minutes=61))
    now = state(
        people=(waiting("neu", NOON), waiting("alt", since - MINUTE)),
        boards={"hafen": replace(EMPTY, asked=asked)},
        alerts=(alert,),
    )
    [current] = [each for each in marks(now, (), german) if each.kind is MarkKind.WARNING]
    past = (
        news(MarkKind.DONE, "Tor", minutes=1),
        news(MarkKind.DONE, "Rad", minutes=9),
        news(MarkKind.QUESTION, "board 1"),
        news(MarkKind.QUESTION, "Inzwischen beantwortet?"),
        news(MarkKind.WARNING, "vorüber", WHOLE_PC),
        current,
    )
    found = absence(now, News(past, {"p9": "Grafik"}), Consumption(5, 1), since)
    assert found.names == {"p9": "Grafik"}
    assert [each.mark.text for each in found.done] == ["Rad", "Tor"]
    assert {each.text for each in found.questions} == {"neu", "Rot?"}
    assert [(each.office, each.over) for each in found.warnings] == [(None, True), ("hafen", False)]
    assert (found.since, found.until, found.spent) == (since, NOON, Consumption(5, 1))


def test_the_answers_in_words() -> None:
    offices = state().offices[0].office
    period = Period(NOON - timedelta(hours=12), NOON + timedelta(hours=12))
    commit = Mark(NOON, FOLDER, MarkKind.COMMIT, "k", "p1", "Tor")
    project = ProjectDay(
        FOLDER,
        (
            Stretch("p1", "arbeitet", NOON, NOON + MINUTE),
            Stretch("p1", "weg", NOON + MINUTE, NOON + 2 * MINUTE),
            Stretch("p2", "weg", NOON, NOON + MINUTE),
        ),
        (Said(NOON + MINUTE, FOLDER, "p1", "p2", "Hallo"),),
        (commit, replace(commit, kind=MarkKind.DONE)),
    )
    answer: Any = day_as_json((offices,), Day(period, (project,), (), None, {"p1": "Spiel"}))
    assert (answer["tag"], answer["erster_tag"], answer["aufgezeichnet"]) == (
        "2026-12-28",
        None,
        [],
    )
    [office] = answer["bueros"]
    assert [each["id"] for each in office["personen"]] == ["p1"]  # Wer nur weg war, fehlt.
    assert [each["zustand"] for each in office["personen"][0]["zeiten"]] == ["arbeitet"]
    assert [each["art"] for each in office["marken"]] == ["commit", "nachricht"]
    nothing: Any = absence_as_json(Absence(NOON, NOON, (), (), (), None, {}))
    assert nothing["verbrauch"] is None


class FakePast:
    """Merkt sich, wonach gefragt wurde."""

    def __init__(self) -> None:
        self.asked: list[object] = []
        self.failure = False

    def _answer[T](self, question: object, answer: T) -> T:
        if self.failure:
            raise HistoryError("verlauf.db lässt sich nicht lesen")
        self.asked.append(question)
        return answer

    def day(self, projects: Sequence[str], period: Period) -> Day:
        return self._answer((*projects, period), Day(period, ()))

    def search(self, projects: Sequence[str], words: str, now: datetime) -> Findings:
        return self._answer((*projects, words, now), Findings())

    def commits(
        self, projects: Sequence[str], wanted: Callable[[str], bool], now: datetime
    ) -> Findings:
        return self._answer(
            (*projects, wanted("Karte 7: Tor"), wanted("Karte 77"), now), Findings()
        )

    def news(self, projects: Sequence[str], since: datetime, now: datetime) -> News:
        return self._answer((*projects, since, now), News())

    def footprints(self, project: str, since: datetime, now: datetime) -> Sequence[Footprint]:
        return self._answer((project, since, now), [Footprint("p1", 60, 500)])

    def message(self, projects: Sequence[str], message: str) -> Said | None:
        return self._answer((*projects, message), None)


def midnight(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=NOON.tzinfo)


def test_at_the_real_computer_the_open_minute_is_written_before_reading() -> None:
    past, flushed = FakePast(), [0]
    offices: Offices = FakeWorld().offices.read().value

    def flush() -> None:
        flushed[0] += 1

    def sums(office: str, since: datetime) -> Sums:
        if past.failure:
            raise LedgerError("noch nicht gelesen")
        assert (office, since) == ("hafen", NOON)
        return Sums()

    doubts: dict[str, Doubt] = {}
    recalled = {"a": "Ganz"}
    days = RecordedDays(
        past,  # pyright: ignore[reportArgumentType]
        flush,
        sums,
        lambda: doubts,
        lambda: NOON,
        midnight,
        lambda said: recalled.get(said.text),
        lambda: {"s-1": Former("p1", "Kran", "Spiel")},
    )
    days.day(offices, NOON.date())
    days.search(offices, "Kran")
    days.commits(offices, 7)
    assert days.news(offices, NOON) == News()
    assert days.message(offices, "7-x") is None
    said = Said(NOON, FOLDER, "p1", "p2", "a")
    assert (days.whole(said), days.whole(replace(said, text="b"))) == ("Ganz", None)
    whole = Period(midnight(NOON.date()), midnight(NOON.date() + timedelta(days=1)))
    assert past.asked == [
        (FOLDER, whole),
        (FOLDER, "Kran", NOON),
        (FOLDER, True, False, NOON),
        (FOLDER, WHOLE_PC, NOON, NOON),
        (FOLDER, "7-x"),
    ]
    assert flushed == [5]
    week = NOON - timedelta(days=7)
    assert days.needs(offices[0], week) == Needs({"Spiel": 500}, 500)
    assert past.asked[-1] == (FOLDER, week, NOON)
    assert days.spent(offices, NOON) == Consumption(0, 0)
    doubts["s-1"] = Doubt("verein", NOON)
    assert days.spent(offices, NOON) == Consumption(0, 0)
    doubts["s-2"] = Doubt("hafen", NOON)
    assert days.spent(offices, NOON) is None
    doubts.clear()
    past.failure = True
    assert days.spent(offices, NOON) is None
    with pytest.raises(SourceError, match="nicht lesen"):
        days.news(offices, NOON)


def test_without_a_history_there_is_nothing_to_look_back_on() -> None:
    with running(Building(not_connected(), lambda: NOON)) as (client, _, _):
        assert client.get("/api/verlauf?tag=2026-12-28").status_code == 404


def test_the_demo_answers_about_its_days() -> None:
    sources, clock = demo(120)
    with running(Building(sources, clock)) as (client, _, _):
        yesterday = client.get("/api/verlauf", params={"tag": "2026-12-27"}).json()
        assert [each["von"][11:16] for each in yesterday["aufgezeichnet"]] == ["14:00", "15:15"]
        assert client.get("/api/verlauf?tag=2026-12-26").json()["aufgezeichnet"] == []
        assert client.get("/api/verlauf?tag=9999-12-31").status_code == 422
        assert client.get("/api/verlauf?tag=morgen").status_code == 422
        found = client.get("/api/verlauf/suche", params={"wort": "kran kiste"}).json()
        assert found["treffer"]
        assert {each["buero"] for each in found["treffer"]} == {"mondhafen"}
        assert client.get("/api/verlauf/suche", params={"wort": "x" * 201}).status_code == 422
        since = {"seit": "2026-12-28T14:30:00+01:00"}
        away = client.get("/api/abwesenheit", params=since).json()
        assert [each["zeit"][11:16] for each in away["fertig"]] == ["15:20", "15:28", "15:46"]
        overnight = {"seit": "2026-12-27T20:00:00+01:00"}
        longer = client.get("/api/abwesenheit", params=overnight).json()
        assert longer["verbrauch"]["antworten"] > away["verbrauch"]["antworten"] > 0
        assert client.get("/api/abwesenheit?seit=2026-12-28T14:30:00").status_code == 422


def test_what_the_user_understood_or_closed_does_not_disturb_the_demos_past() -> None:
    sources, _ = demo(120)
    assert sources.daybook
    assert sources.acknowledgements
    assert sources.attachments
    since = datetime.fromisoformat("2026-12-28T14:30:00+01:00")
    offices = sources.offices.read().value

    def warnings(offices: Offices) -> list[str]:
        assert sources.daybook
        found = sources.daybook.news(offices, since)
        return [each.text.split()[0] for each in found.marks if each.kind is MarkKind.WARNING]

    assert warnings(offices) == ["Der", "Dreht", "Hier", "Abgerissen,"]
    for alert in sources.alerts.read().value:
        sources.acknowledgements.acknowledge(alert.id)
    assert sources.alerts.read().value == ()
    assert warnings(offices) == ["Der", "Dreht", "Hier", "Abgerissen,"]
    sources.attachments.close("vereinsseite")
    assert warnings(sources.offices.read().value) == ["Der", "Dreht", "Hier"]


def test_questions_at_the_same_time_replay_a_finished_day_only_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    replayed: Counter[float] = Counter()
    people = ScriptedPeople.people

    def counted(day: ScriptedPeople, elapsed: float) -> People:
        replayed[elapsed] += 1
        return people(day, elapsed)

    monkeypatch.setattr(ScriptedPeople, "people", counted)

    def before_today(questions: int) -> dict[float, int]:
        replayed.clear()
        sources, _ = demo(0)
        offices, daybook = sources.offices.read().value, sources.daybook
        assert daybook
        with ThreadPoolExecutor(questions) as pool:
            assert all(pool.map(daybook.search, [offices] * questions, ["Kiste"] * questions))
        return {second: times for second, times in replayed.items() if second < 0}

    assert before_today(1)
    assert before_today(3) == before_today(1)


def test_one_question_replays_today_only_once(monkeypatch: pytest.MonkeyPatch) -> None:
    replayed: Counter[float] = Counter()
    people = ScriptedPeople.people

    def counted(day: ScriptedPeople, elapsed: float) -> People:
        replayed[elapsed] += 1
        return people(day, elapsed)

    sources, _ = demo(120)
    offices, daybook = sources.offices.read().value, sources.daybook
    assert daybook
    assert daybook.news(offices, NOON).marks  # Danach sind die Tage davor fertig.
    monkeypatch.setattr(ScriptedPeople, "people", counted)
    daybook.news(offices, NOON)
    once = replayed.copy()
    assert once
    for asked in (lambda: daybook.search(offices, "Kiste"), lambda: daybook.commits(offices, 12)):
        replayed.clear()
        assert asked().found
        assert replayed == once


def quiet(_sources: Sources) -> None:
    """Der Nutzer sieht nur zu."""


def busy(sources: Sources) -> None:
    """Er hält jemanden mitten im Schritt an, beantwortet eine Rückfrage und startet jemanden."""
    assert sources.controls
    assert sources.starts
    asked = {each.id: each.inquiry for each in sources.people.read().value if each.inquiry}
    assert asked
    for each, inquiry in asked.items():
        assert inquiry
        replies = [Reply((0,)) for _ in inquiry.questions]
        sources.controls.answer(each, inquiry.id, replies)
    sources.controls.hold("mondhafen-spiel")
    [harbour, *_] = sources.offices.read().value
    sources.starts.start(harbour.id, harbour.folder, PRESET, "Prüfer (Mondhafen)")


@pytest.mark.parametrize(
    ("options", "acts"),
    [({}, quiet), ({}, busy), ({"with_board": False}, busy), ({"newer_claude": True}, quiet)],
)
def test_the_demo_leaves_out_only_seconds_in_which_nothing_changes(
    monkeypatch: pytest.MonkeyPatch,
    options: dict[str, Any],
    acts: Callable[[Sources], None],
) -> None:
    """Der Verlauf ist derselbe, als hätte sie auf jede Sekunde einzeln geschaut."""

    looks = 0
    people = ScriptedPeople.people

    def counted(day: ScriptedPeople, elapsed: float) -> People:
        nonlocal looks
        looks += 1
        return people(day, elapsed)

    def past() -> tuple[list[Day], News, int]:
        nonlocal looks
        now = 0.0
        sources, _ = demo(clock=lambda: now, **options)
        now = 51.5
        acts(sources)
        now = 2 * 180 + 10.0  # Zwei Tage sind vorbei, der dritte hat begonnen.
        offices, daybook = sources.offices.read().value, sources.daybook
        assert daybook
        looks, first = 0, date(2026, 12, 25)
        days = [daybook.day(offices, first + timedelta(days=more)) for more in range(6)]
        return days, daybook.news(offices, NOON - timedelta(days=9)), looks

    def every_second(day: ScriptedPeople, _number: int) -> range:
        return range(day.duration)

    monkeypatch.setattr(ScriptedPeople, "people", counted)
    days, news, some = past()
    monkeypatch.setattr(ScriptedPeople, "changes", every_second)
    assert past()[:2] == (days, news)
    assert some < looks / 2


def test_a_message_of_any_day_can_be_read_whole() -> None:
    sources, clock = demo(120)
    with running(Building(sources, clock)) as (client, _, _):
        found = client.get("/api/verlauf/suche", params={"wort": "kiste fallen"}).json()["treffer"]
        assert [each["zeit"][:10] for each in found] == ["2026-12-28", "2026-12-25"]
        for hit in found:
            assert (hit["gekuerzt"], len(hit["text"]) <= 140) == (True, True)
            text = client.get(f"/api/verlauf/nachrichten/{hit['id']}").json()["text"]
            assert len(text) >= 1500
            assert "\n\n" in text
            assert text.startswith(hit["text"][:-1])
        gone = client.get("/api/verlauf/nachrichten/17-0000000000000000")
        assert gone.status_code == 404
        assert "nur dieser Anfang" in gone.json()["detail"]


class OneMessage(DemoDays):
    """Kennt eine einzige Nachricht. Was im Protokoll steht, sagt der Test."""

    def __init__(self, said: Said, transcript: str | OSError | None) -> None:
        self.said = said
        self.transcript = transcript

    def message(self, offices: Offices, message: str) -> Said | None:
        return self.said if message == self.said.id else None

    def whole(self, said: Said) -> str | None:
        if isinstance(self.transcript, OSError):
            raise self.transcript
        return self.transcript


def test_the_whole_text_comes_from_memory_or_else_from_the_transcript() -> None:
    long = "Der Kran steht. " * 20
    message = Message("hafen", NOON, "p1", "p2", long)
    said = Said(NOON, FOLDER, "p1", "p2", beginning(long))

    def ask(remembered: Message, transcript: str | OSError | None) -> tuple[int, str]:
        world = FakeWorld()
        world.people.answer = (person("p1", messages=(remembered,)),)
        sources = replace(world.sources(), daybook=OneMessage(said, transcript))
        with running(Building(sources, lambda: NOON)) as (client, _, _):
            answer = client.get(f"/api/verlauf/nachrichten/{said.id}")
            return answer.status_code, next(iter(answer.json().values()))

    # Steht sie im Speicher, wird kein Protokoll dafür angefasst.
    assert ask(message, OSError()) == (200, long)
    for other in (
        replace(message, at=NOON - MINUTE),
        replace(message, recipient="p3"),
        replace(message, text="Doch nicht. " * 20),
    ):
        assert ask(other, f"{long}\ud83d") == (200, f"{long}�")
    status, detail = ask(replace(message, sender="p3"), None)
    assert (status, "nur dieser Anfang" in detail) == (404, True)
    status, detail = ask(replace(message, sender="p3"), PermissionError())
    assert (status, "gerade nicht zu lesen" in detail) == (503, True)


def without_names(answer: dict[str, Any]) -> dict[str, Any]:
    """Die Schlüssel in `namen` sind Kennungen und im Beispiel nur gemeint."""
    assert all(isinstance(name, str) for name in answer["namen"].values())
    return answer | {"namen": {}}


def test_the_answers_look_like_the_examples_in_the_spec() -> None:
    sources, clock = demo(120)
    day = example("/api/verlauf?")
    findings, away = example("/api/verlauf/suche"), example("/api/abwesenheit")
    event, message = day["bueros"][0]["marken"]
    with running(Building(sources, clock)) as (client, _, _):
        actual = client.get("/api/verlauf?tag=2026-12-28").json()
        for office in actual["bueros"]:
            for mark in office["marken"]:
                expected = message if mark["art"] == "nachricht" else event
                assert list(differences(expected, mark)) == []
            office["marken"] = []
        assert list(differences(without_names(day), without_names(actual))) == []
        found = client.get("/api/verlauf/suche?wort=umgebaut").json()
        commits = [each for each in found["treffer"] if each["art"] == "commit"]
        assert commits
        found["treffer"] = commits
        assert list(differences(without_names(findings), without_names(found))) == []
        actual = client.get("/api/abwesenheit", params={"seit": "2026-12-28T14:30:00+01:00"})
        assert list(differences(without_names(away), without_names(actual.json()))) == []


def test_a_card_knows_the_commits_that_name_it() -> None:
    sources, clock = demo(120)
    path = "/api/bueros/{}/karten/{}/commits"
    with running(Building(sources, clock)) as (client, _, _):
        found = client.get(path.format("mondhafen", 12)).json()
        # Jeden Tag geschieht in der Vorführung dasselbe, nur gestern war das Büro da gerade zu.
        assert [each["zeit"][:10] for each in found["commits"]] == [
            "2026-12-28",
            "2026-12-27",
            "2026-12-25",
        ]
        assert {each["text"].split(":")[0] for each in found["commits"]} == {"Karte 12"}
        assert client.get(path.format("mondhafen", 13)).json()["commits"] == []
        assert client.get(path.format("weg", 12)).json()["commits"] == []
        wanted = example("/api/bueros/<id>/karten/<nr>/commits")
        assert list(differences(without_names(wanted), without_names(found))) == []


class Behind:
    """Ein Verlauf, der den neuesten Commit noch nicht mitgeschrieben hat."""

    def __init__(self, *written: Mark) -> None:
        self.written = written

    def commits(self, _offices: Offices, _card: int) -> Findings:
        return Findings(self.written, names={"p7": "Früher"})


def test_a_card_knows_a_commit_as_soon_as_the_office_does() -> None:
    old, new, other = (
        Commit(name, NOON - minutes * MINUTE, title)
        for name, minutes, title in (
            ("a", 9, "Karte 1: Tor gebaut"),
            ("b", 1, "Tor gestrichen (Karte 1)"),
            ("c", 2, "Karte 12: Kran"),
        )
    )
    repository = Repository(asked=NOON, commits=(new, other, old))
    seen = state(checkouts={"hafen": Checkout(repository, {"b": ("p1",)})})
    [before] = [each for each in marks(seen, (), german) if each.text == old.title]
    before = replace(before, person="p7")
    offices = FakeWorld().offices.read().value

    def asked(behind: Behind, office: str = "hafen", card: int = 1) -> Findings:
        reviewing = Reviewing(behind, lambda: offices, lambda: seen)  # pyright: ignore[reportArgumentType]
        return asyncio.run(reviewing.commits(office, card))

    found = asked(Behind(before))
    assert [(each.text, each.person) for each in found.found if isinstance(each, Mark)] == [
        (new.title, "p1"),
        (old.title, "p7"),
    ]
    assert (found.names["p7"], found.names["p1"]) == ("Früher", person("p1").name)
    # Hat der Verlauf ihn mitgeschrieben, steht er nicht doppelt da.
    assert asked(Behind(*(each for each in found.found if isinstance(each, Mark)))).found == (
        found.found
    )
    assert asked(Behind(), card=3).found == ()
    assert asked(Behind(), office="weg").found == ()


def test_a_fresh_commit_has_the_time_of_this_computer() -> None:
    """Git nennt sie in UTC, und die Seite schneidet die Uhrzeit aus dem Text."""
    here = datetime.fromisoformat("2026-12-28T00:30:00+01:00")
    made = Commit("a", datetime.fromisoformat("2026-12-27T23:20:00+00:00"), "Tor (Karte 1)")
    world = FakeWorld()
    offices = world.offices.read().value
    readings = Readings(
        offices=offices,
        people=(person("p1"),),
        checkouts={"hafen": Checkout(Repository(here, commits=(made,)), {"a": ("p1",)})},
    )
    seen = assemble(here, readings, ())
    reviewing = Reviewing(Behind(), lambda: offices, lambda: seen)  # pyright: ignore[reportArgumentType]
    answer: Any = commits_as_json(asyncio.run(reviewing.commits("hafen", 1)))
    assert [each["zeit"] for each in answer["commits"]] == ["2026-12-28T00:20:00+01:00"]
    shown: Any = state_as_json(seen, german)
    [member] = shown["bueros"][0]["personen"]
    assert [each["zeit"] for each in member["commits_heute"]] == ["2026-12-28T00:20:00+01:00"]


def test_what_cannot_be_read_is_said() -> None:
    sources, clock = demo(0)
    past = FakePast()
    past.failure = True

    def sums(_office: str, _since: datetime) -> Sums:
        raise LedgerError("fehlt")

    broken = RecordedDays(past, lambda: None, sums, dict, clock, midnight, lambda _: None, dict)  # pyright: ignore[reportArgumentType]
    with running(Building(replace(sources, daybook=broken), clock)) as (client, _, _):
        for path in ("verlauf?tag=2026-12-28", "verlauf/suche?wort=x", "verlauf/nachrichten/7-x"):
            answer = client.get(f"/api/{path}")
            assert answer.status_code == 503
            assert "nicht lesbar: verlauf.db" in answer.json()["detail"]
