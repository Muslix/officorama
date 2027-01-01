"""Zählen in Protokollen: Grenzen des Zeitraums, doppelte Zeilen, Signale nach agentsview."""

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.sitzungen.adapters.transcript_archive import TranscriptArchive
from officorama.sitzungen.domain.events import QUESTION
from officorama.verlauf.domain.directory import Directory
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.tally import Counts, SessionCount, Tally
from tests.claude import BEGIN, PROJECT, FakeClaude, line

DAY = 24 * 3600


def at(seconds: float) -> datetime:
    return BEGIN + timedelta(seconds=seconds)


class Case:
    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.spiel = self.claude.session("s-spiel", "Spiel")
        self.grafik = self.claude.session("s-grafik", "Grafik")

    def when(self, second: float, action: Callable[[], object]) -> None:
        self.claude.now = at(second)
        action()

    def counts(self, begin: float = 0, end: float = 1000) -> Counts:
        tally = Tally(Period(at(begin), at(end)))
        archive = TranscriptArchive(self.claude.projects, lambda path: path.open("rb"))
        for transcript in archive.transcripts(PROJECT):
            counting = tally.transcript(transcript.session, transcript.helper)
            for row in transcript.rows():
                counting.add_row(row or ())
            counting.close()
        return tally.counts(Directory(self.claude.running()))

    def spiel_counts(self, begin: float = 0, end: float = 1000) -> SessionCount:
        return self.counts(begin, end).sessions.get("s-spiel", SessionCount())


@pytest.fixture
def case(tmp_path: Path) -> Case:
    return Case(tmp_path)


def pairs(counts: Counts) -> list[tuple[str, str, str]]:
    return [(each.sender, each.recipient, each.text) for each in counts.messages]


def test_a_message_counts_once_though_both_ends_have_it(case: Case) -> None:
    case.when(1, lambda: case.spiel.sends("m-1", "Grafik", "Das Tor ist fertig"))
    case.when(2, lambda: case.grafik.hears(case.spiel, "Das Tor ist fertig"))
    assert pairs(case.counts()) == [("Spiel", "Grafik", "Das Tor ist fertig")]


def test_a_message_belongs_to_the_period_in_which_it_was_sent(case: Case) -> None:
    case.when(99, lambda: case.spiel.sends("m-1", "Grafik", "Kurz davor"))
    case.when(100, lambda: case.spiel.sends("m-2", "Grafik", "Genau dann"))
    case.when(101, lambda: case.grafik.hears(case.spiel, "Kurz davor"))
    case.when(102, lambda: case.grafik.hears(case.spiel, "Genau dann"))
    assert [text for *_, text in pairs(case.counts(0, 100))] == ["Kurz davor"]
    assert [text for *_, text in pairs(case.counts(100, 200))] == ["Genau dann"]
    assert pairs(case.counts(101, 200)) == []


def test_an_address_becomes_a_name(case: Case) -> None:
    case.when(1, lambda: case.spiel.sends("m-1", f"uds:{case.grafik.address}", "Über die Adresse"))
    case.when(2, lambda: case.spiel.sends("m-2", "uds:\\\\.\\pipe\\LOCAL\\cc-msg-weg", "Verloren"))
    case.when(3, lambda: case.spiel.sends("m-3", "*", "An alle"))
    case.when(4, lambda: case.spiel.sends("m-4", "Helfer Lars", "An einen Helfer"))
    recipients = [recipient for _, recipient, _ in pairs(case.counts())]
    assert recipients == ["Grafik", "unbekannt", "alle", "Helfer Lars"]


def test_the_same_words_to_several_people_are_several_messages(case: Case) -> None:
    tester = case.claude.session("s-tester", "Tester")
    case.when(1, lambda: case.spiel.sends("m-1", "Grafik", "Meeting"))
    case.when(2, lambda: case.spiel.sends("m-2", "Tester", "Meeting"))
    case.when(3, lambda: tester.hears(case.spiel, "Meeting"))
    case.when(4, lambda: case.grafik.hears(case.spiel, "Meeting"))
    assert pairs(case.counts()) == [("Spiel", "Grafik", "Meeting"), ("Spiel", "Tester", "Meeting")]


def test_to_everyone_is_one_message_however_many_hear_it(case: Case) -> None:
    tester = case.claude.session("s-tester", "Tester")
    case.when(1, lambda: case.spiel.sends("m-1", "*", "Meeting"))
    case.when(2, lambda: tester.hears(case.spiel, "Meeting"))
    case.when(3, lambda: case.grafik.hears(case.spiel, "Meeting"))
    assert pairs(case.counts()) == [("Spiel", "alle", "Meeting")]


def test_a_message_read_days_later_counts_when_it_was_sent(case: Case) -> None:
    case.when(0, lambda: case.spiel.sends("m-1", "Grafik", "Schönes Wochenende"))
    case.when(3 * DAY, lambda: case.grafik.hears(case.spiel, "Schönes Wochenende"))
    days = [len(case.counts(day * DAY, (day + 1) * DAY).messages) for day in range(4)]
    assert days == [1, 0, 0, 0]


@pytest.mark.parametrize("by_address", [False, True])
@pytest.mark.parametrize("arrived", ["Das Tor ist fertig", "Spiel sagt: Das Tor ist fertig"])
def test_clearing_a_session_changes_no_number(case: Case, by_address: bool, arrived: str) -> None:
    """Nach `/clear` kennt die Sitzungsliste die alte Kennung nicht mehr."""
    to = f"uds:{case.grafik.address}" if by_address else "Grafik"
    case.when(1, lambda: case.spiel.sends("m-1", to, "Das Tor ist fertig"))
    case.when(2, lambda: case.grafik.hears(case.spiel, arrived))
    case.when(3, lambda: case.grafik.calls("a", "Read", file_path="tor.gd"))
    before = case.counts()
    case.when(2000, lambda: case.grafik.clears("s-grafik-2"))
    case.when(2001, lambda: case.grafik.user("Weiter"))
    case.when(2002, lambda: case.spiel.clears("s-spiel-2"))
    after = case.counts()
    assert after.sessions == before.sessions
    assert len(after.messages) == len(before.messages) == 1
    [(_, recipient, _)] = pairs(after)
    assert recipient == "Grafik"


def test_a_session_keeps_its_name_after_clearing(case: Case) -> None:
    case.when(1, lambda: case.spiel.sends("m-1", "Grafik", "Das Tor ist fertig"))
    case.when(2, lambda: case.grafik.hears(case.spiel, "Das Tor ist fertig"))
    case.when(3, lambda: case.spiel.clears("s-spiel-2"))
    case.when(4, lambda: case.grafik.clears("s-grafik-2"))
    assert pairs(case.counts()) == [("Spiel", "Grafik", "Das Tor ist fertig")]
    directory = Directory(case.claude.running())
    directory.addressed("s-grafik", "Grafik")
    assert directory.name("s-grafik") == "Grafik"
    directory.addressed("s-grafik", f"uds:{case.spiel.address}")
    assert directory.name("s-grafik") == "Spiel"
    directory.addressed("s-tester", "*")
    directory.addressed("s-tester", "uds:weg")
    assert directory.name("s-tester") == "s-tester"


def test_without_the_transcript_of_the_sender_the_recipient_counts(case: Case) -> None:
    elsewhere = case.claude.session("s-fremd", "Nachbar", "D:\\Anderes")
    case.when(1, lambda: elsewhere.sends("m-1", "Grafik", "Hallo"))
    case.when(2, lambda: case.grafik.hears(elsewhere, "Hallo"))
    case.when(2, lambda: case.grafik.hears(elsewhere, "Hallo"))  # dieselbe Zeile noch einmal
    case.when(3, lambda: case.spiel.sends("m-2", "Grafik", "Hallo"))
    case.when(4, lambda: case.grafik.hears(case.spiel, "Hallo"))
    assert pairs(case.counts()) == [("Nachbar", "Grafik", "Hallo"), ("Spiel", "Grafik", "Hallo")]


def test_a_text_that_arrives_changed_is_still_the_same_message(case: Case) -> None:
    case.when(1, lambda: case.spiel.sends("m-1", "Grafik", "Das Tor ist fertig"))
    case.when(2, lambda: case.grafik.hears(case.spiel, "Spiel sagt: Das Tor ist fertig"))
    case.when(900, lambda: case.grafik.hears(case.spiel, "Viel später etwas anderes"))
    assert pairs(case.counts()) == [
        ("Spiel", "Grafik", "Das Tor ist fertig"),
        ("Spiel", "Grafik", "Viel später etwas anderes"),
    ]


def test_what_never_arrived_and_what_is_no_text_does_not_count(case: Case) -> None:
    case.when(1, lambda: case.spiel.sends("m-1", "Niemand", "Hallo?"))
    case.when(2, lambda: case.spiel.ends("m-1", "Kein Empfänger", failed=True))
    case.when(3, lambda: case.spiel.sends("m-2", "Grafik", {"type": "shutdown_request"}))
    assert pairs(case.counts()) == []


def test_calls_count_once_though_they_stand_in_two_lines(case: Case) -> None:
    case.when(1, lambda: case.spiel.starts("a", "Read", file_path="tor.gd"))
    case.when(2, lambda: case.spiel.ends("a", "Zeile 12 fehlt", failed=True))
    double = case.spiel.path.read_bytes()
    case.when(3, lambda: case.spiel.write(double))
    counts = case.counts()
    assert (counts.sessions["s-spiel"].calls, counts.sessions["s-spiel"].failed) == (1, 1)
    assert counts.failures == {"Zeile # fehlt": 1}


def test_a_copied_conversation_counts_where_it_happened(case: Case) -> None:
    usage = {"output_tokens": 10}
    text = {"type": "text", "text": "Hm"}
    case.when(1, lambda: case.spiel.answers(text, usage=usage))
    case.when(2, lambda: case.spiel.calls("a", "Read", file_path="tor.gd"))
    case.when(3, lambda: case.spiel.compacts(1000))
    case.when(4, case.spiel.interrupted)
    rows = case.spiel.path.read_bytes().splitlines(keepends=True)
    fork = case.claude.session("a-kopie", "Kopie")  # steht im Alphabet vor dem Original
    copied = (row.replace(b"{", b'{"forkedFrom":{"sessionId":"s-spiel"},', 1) for row in rows)
    case.when(5, lambda: fork.write(b"".join(copied)))
    case.when(6, lambda: fork.calls("b", "Read", file_path="tor.gd"))
    sessions = case.counts().sessions
    original, copy = sessions["s-spiel"], sessions["a-kopie"]
    assert (original.answers, original.calls, original.compactions, original.interrupted) == (
        1, 1, 1, 1,
    )  # fmt: skip
    assert (copy.answers, copy.calls, copy.compactions, copy.interrupted) == (0, 1, 0, 0)


def test_failures_in_a_row(case: Case) -> None:
    for number, failed in enumerate([True, True, False, True, True, True, False]):
        case.when(number, lambda n=number: case.spiel.calls(f"c-{n}", "Bash", command=f"tor {n}"))
        case.when(number, lambda n=number, f=failed: case.spiel.ends(f"c-{n}", failed=f))
    count = case.spiel_counts()
    assert (count.failed, count.longest_failure) == (5, 3)
    assert case.spiel_counts(4).longest_failure == 2  # Was davor scheiterte, zählt dort.


def test_repeating_the_same_call(case: Case) -> None:
    commands = ["a", "a", "a", "a", "b", "b", "a", "a", "a"]
    for number, command in enumerate(commands):
        call = f"c-{number}"
        case.when(number, lambda c=call, x=command: case.spiel.starts(c, "Bash", command=x))
    assert case.spiel_counts().repeated == 2
    assert case.spiel_counts(3).repeated == 1  # Die erste Reihe war schon vorher eine.


def work(case: Case, second: float, tools: str) -> None:
    names = {"B": "Bash", "R": "Read", "G": "Grep", "W": "Write"}
    for number, tool in enumerate(tools):
        call = f"w-{second}-{number}"
        case.when(second + number, lambda c=call, t=tool: case.spiel.calls(c, names[t], x=c))


@pytest.mark.parametrize(
    ("before", "after", "mid_task"),
    [
        ("BRBR", "BR", 1),
        ("BRBR", "BBBBBR", 0),  # Das zweite gleiche Werkzeug kommt erst nach fünf Aufrufen.
        ("RBBBBBBBBBB", "BR", 0),  # Vor der Zusammenfassung liegt es zu weit zurück.
        ("BBBB", "BBBBB", 0),  # Ein Werkzeug allein sagt nichts.
        ("BR", "GW", 0),
        ("BR", "", 0),
        ("", "BR", 0),
    ],
)
def test_compacting_in_the_middle_of_a_task(
    case: Case, before: str, after: str, mid_task: int
) -> None:
    work(case, 0, before)
    case.when(50, lambda: case.spiel.compacts(300_000))
    work(case, 60, after)
    count = case.spiel_counts()
    assert (count.compactions, count.compactions_mid_task) == (1, mid_task)
    assert case.spiel_counts(51).compactions == 0


def test_after_the_end_nothing_counts_even_for_what_happened_before(case: Case) -> None:
    work(case, 0, "BR")
    case.when(50, lambda: case.spiel.compacts(300_000))
    work(case, 60, "BR")
    assert case.spiel_counts(end=61).compactions_mid_task == 0


USAGE = {
    "input_tokens": 100,
    "cache_creation_input_tokens": 1000,
    "cache_creation": {"ephemeral_1h_input_tokens": 400},
    "cache_read_input_tokens": 2000,
    "output_tokens": 10,
}
TEXT = {"type": "text", "text": "Hm"}


def test_an_answer_counts_once_with_its_largest_line(case: Case) -> None:
    case.when(1, lambda: case.spiel.answers(TEXT, TEXT, usage=USAGE))
    more = USAGE | {"output_tokens": 50}
    message = {"id": "msg_s-spiel_1", "model": "claude-opus-5-6", "content": [TEXT], "usage": more}
    case.when(2, lambda: case.spiel.write(line(case.spiel.row("assistant", message=message))))
    count = case.spiel_counts()
    assert count.answers == 1
    assert count.tokens.output == 50
    # 100 + 600 · 1,25 + 400 · 2 + 2000 · 0,05 + 50 · 5
    assert count.weighted == pytest.approx(2000)
    assert case.spiel_counts(2).answers == 0  # Es gilt, wann die Antwort begann.


def test_reading_everything_again_after_compacting(case: Case) -> None:
    case.when(1, lambda: case.spiel.answers(TEXT, usage=USAGE))
    case.when(2, lambda: case.spiel.compacts(300_000))
    case.when(3, lambda: case.spiel.answers(TEXT, usage=USAGE))
    case.when(4, lambda: case.spiel.answers(TEXT, usage=USAGE))
    assert case.spiel_counts().reread == pytest.approx(100 + 600 * 1.25 + 400 * 2)


def test_helpers_count_for_their_session(case: Case) -> None:
    helper = case.spiel.helper("h-1")
    case.when(1, lambda: helper.answers(TEXT, usage=USAGE, model="claude-neu-9"))
    case.when(2, lambda: helper.calls("h", "Read", file_path="tor.gd"))
    counts = case.counts()
    assert (counts.sessions["s-spiel"].answers, counts.sessions["s-spiel"].calls) == (1, 1)
    assert counts.unknown_models == ("claude-neu-9",)


def ask(case: Case, second: float, call: str) -> None:
    question = [{"question": "Welche Farbe?"}]
    case.when(second, lambda: case.spiel.starts(call, QUESTION, questions=question))


def test_waiting_for_the_user(case: Case) -> None:
    ask(case, 10, "q-1")
    case.when(70, lambda: case.spiel.ends("q-1", "Rot"))
    count = case.spiel_counts()
    assert (count.waited, count.unanswered, count.waiting) == (60, 0, 0)
    first, second = case.spiel_counts(end=40), case.spiel_counts(begin=40)
    assert (first.waited, first.unanswered, first.waiting) == (0, 1, 30)
    assert (second.waited, second.unanswered) == (30, 0)


def test_stopping_a_question_is_an_answer_too(case: Case) -> None:
    ask(case, 10, "q-1")
    case.when(30, case.spiel.interrupted)
    count = case.spiel_counts()
    assert (count.waited, count.unanswered, count.interrupted) == (20, 0, 1)


def test_nobody_waits_for_a_question_from_a_session_that_ended(case: Case) -> None:
    ask(case, 10, "q-1")
    case.when(500, lambda: case.spiel.says("Weiter geht es"))
    count = case.spiel_counts()
    assert (count.waited, count.unanswered) == (0, 0)


def test_the_user_steps_in(case: Case) -> None:
    def meanwhile(text: str) -> None:
        queued = {"type": "queued_command", "commandMode": "prompt", "prompt": text}
        case.spiel.write(line(case.spiel.row("attachment", attachment=queued)))

    case.when(1, lambda: case.spiel.user("Bau ein Tor"))
    case.when(2, lambda: meanwhile("Nein, größer"))
    case.when(2, lambda: meanwhile("Nein, größer"))
    assert case.spiel_counts().corrected == 1


def test_stopping_counts_once_however_many_lines_it_takes(case: Case) -> None:
    refused = "The user doesn't want to proceed with this tool use."
    for call in "ab":
        case.when(1, lambda c=call: case.spiel.calls(c, "Bash", command=c))
    for call in "ab":
        case.when(2, lambda c=call: case.spiel.ends(c, refused, failed=True))
    case.when(3, case.spiel.interrupted)
    case.when(4, lambda: case.spiel.calls("c", "Bash", command="c"))
    case.when(5, lambda: case.spiel.ends("c", refused, failed=True))  # nur abgelehnt
    case.when(6, lambda: case.spiel.user("Anders"))
    case.when(7, case.spiel.interrupted)
    count = case.spiel_counts()
    assert (count.interrupted, count.failed) == (3, 0)


def test_a_question_over_the_weekend_counts_on_every_day(case: Case) -> None:
    """Gefragt am Freitag um 18 Uhr, beantwortet am Montag um 9 Uhr. Freitag beginnt bei 0."""
    ask(case, 18 * 3600, "q-1")
    case.when(3 * DAY + 9 * 3600, lambda: case.spiel.ends("q-1", "Rot"))
    days = [case.spiel_counts(day * DAY, (day + 1) * DAY) for day in range(5)]
    hours = [(each.waited / 3600, each.unanswered, each.waiting / 3600) for each in days]
    assert hours == [(0, 1, 6), (0, 1, 24), (0, 1, 24), (9, 0, 0), (0, 0, 0)]
    whole = case.spiel_counts(0, 5 * DAY)
    assert (whole.waited / 3600, whole.unanswered, whole.waiting) == (63, 0, 0)
    assert sum(waited + waiting for waited, _, waiting in hours) == 63


def test_a_question_stopped_or_given_up_days_later(case: Case) -> None:
    ask(case, 0, "q-1")
    case.when(2 * DAY + 60, case.spiel.interrupted)
    assert case.spiel_counts(2 * DAY, 3 * DAY).waited == 60
    ask(case, 3 * DAY, "q-2")
    case.when(6 * DAY, lambda: case.spiel.says("Weiter geht es"))  # Die Sitzung war beendet.
    assert case.spiel_counts(4 * DAY, 5 * DAY).unanswered == 1
    later = case.spiel_counts(6 * DAY, 7 * DAY)
    assert (later.waited, later.unanswered) == (0, 0)


def test_a_question_answered_in_a_copy_of_the_conversation(case: Case) -> None:
    ask(case, 10, "q-1")
    fork = case.claude.session("s-spiel-kopie", "Kopie")
    copied = case.spiel.path.read_bytes().replace(b"{", b'{"forkedFrom":{},', 1)
    case.when(20, lambda: fork.write(copied))
    case.when(30, lambda: fork.ends("q-1", "Rot"))
    count = case.spiel_counts()
    assert (count.waited, count.unanswered) == (20, 0)


def test_a_background_task_that_reports_back_is_nobodys_message(case: Case) -> None:
    report = {"kind": "task-notification"}
    case.when(1, lambda: case.spiel.input("Der Test ist fertig", origin=report))
    counts = case.counts()
    assert (counts.messages, case.spiel_counts().corrected) == ((), 0)
