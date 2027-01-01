"""Protokolle verfolgen, mit dem Drehbuch aus `tests/claude.py`: von der Zeile bis zum Neuen."""

from collections.abc import Callable, Mapping
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.sitzungen.adapters.transcript_files import (
    HELPER_DONE,
    LARGEST_BITE,
    TranscriptFiles,
)
from officorama.sitzungen.application.following import (
    FIRST_MESSAGES,
    FIRST_WORDS,
    FOREIGN_ROWS,
    Follower,
    Round,
    Tally,
)
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.events import (
    Compacted,
    Ending,
    MessageReceived,
    MessageSent,
    ToolFinished,
    ToolStarted,
    TurnEnded,
    UserWrote,
)
from officorama.sitzungen.domain.journal import Context, Heard, UsedModel, Work
from tests.claude import BEGIN, FakeClaude, FakeSession, line
from tests.unit.language import said


class Watch:
    """Das Büro sieht zu: ein nachgemachtes Claude und der echte Leser."""

    def __init__(self, home: Path) -> None:
        self.claude = FakeClaude(home)
        self.locked = False
        self.restart()

    def restart(self) -> None:
        files = TranscriptFiles(self.claude.projects, self._open)
        self.follower = Follower(files, self.claude.clock)

    def _open(self, path: Path) -> BinaryIO:
        if self.locked:
            raise PermissionError(path)
        return path.open("rb")

    def look(self) -> Round:
        return self.follower.read(self.claude.running())

    def work(self, session: FakeSession) -> Work:
        return self.look().work[session.id]

    def news(self) -> list[object]:
        return [item.event for item in self.look().news]


@pytest.fixture
def watch(tmp_path: Path) -> Watch:
    return Watch(tmp_path)


@pytest.fixture
def spiel(watch: Watch) -> FakeSession:
    """Eine Sitzung, der das Büro schon zusieht."""
    session = watch.claude.session("s-1", "Spiel")
    session.user("Bau ein Tor")
    watch.look()
    return session


def at(second: float) -> object:
    return BEGIN + timedelta(seconds=second)


def test_a_turn_from_the_first_word_to_the_end(watch: Watch) -> None:
    spiel = watch.claude.session("s-1", "Spiel")
    watch.look()
    given = {"command": "godot --path game", "description": "Startet das Spiel"}
    watch.claude.script = [
        (1, lambda: spiel.user("Bau ein Tor")),
        (3, lambda: spiel.calls("t-1", "Read", file_path="game/tor.gd")),
        (4, lambda: spiel.ends("t-1")),
        (6, lambda: spiel.starts("t-2", "Bash", **given)),
        (9, lambda: spiel.ends("t-2", "Exit code 1", failed=True)),
        (10, spiel.finishes),
    ]
    shown: list[tuple[float, bool, str, str, object]] = []
    news: list[object] = []
    for second in range(12):
        watch.claude.play(second)
        look = watch.look()
        news += [item.event for item in look.news]
        if work := look.work.get("s-1"):
            shown.append((second, work.working, work.activity, said(work.sentence), work.since))
    assert shown == [
        (1, True, "denkt", "", at(1)),
        (2, True, "denkt", "", at(1)),
        (3, True, "liest", "Liest tor.gd", at(3)),
        (4, True, "denkt", "", at(4)),
        (5, True, "denkt", "", at(4)),
        (6, True, "testet", "Startet das Spiel", at(6)),
        (7, True, "testet", "Startet das Spiel", at(6)),
        (8, True, "testet", "Startet das Spiel", at(6)),
        (9, True, "denkt", "", at(9)),
        (10, False, "nichts", "", at(10)),
        (11, False, "nichts", "", at(10)),
    ]
    assert [type(event) for event in news] == [
        UserWrote,
        ToolStarted,
        ToolFinished,
        ToolStarted,  # genau einmal, obwohl zwei Zeilen davon erzählen
        ToolFinished,
        TurnEnded,
    ]
    assert [event.failed for event in news if isinstance(event, ToolFinished)] == [False, True]


def test_the_past_is_known_but_never_news(watch: Watch) -> None:
    spiel = watch.claude.session("s-1", "Spiel")
    spiel.user("Bau ein Tor")
    spiel.sends("t-1", "Spiel", "Alt")
    spiel.starts("t-2", "Bash", command="blender -b tor.blend")
    look = watch.look()
    assert look.news == ()
    assert look.work["s-1"].activity is Activity.RENDERING
    spiel.ends("t-2")
    assert watch.news() == [ToolFinished(watch.claude.now, "t-2")]


def test_a_resumed_session_does_not_replay_its_past(watch: Watch, spiel: FakeSession) -> None:
    old = watch.claude.session("s-2", "Grafik")
    old.user("Alte Eingabe")
    entry = old.entry.read_bytes()
    old.entry.unlink()
    watch.claude.play(3600)
    watch.look()
    old.entry.write_bytes(entry)
    watch.claude.play(3601)
    old.user("Neue Eingabe")
    assert watch.news() == [UserWrote(watch.claude.now, "Neue Eingabe")]


def test_a_file_that_starts_again_tells_nothing_twice(watch: Watch, spiel: FakeSession) -> None:
    spiel.compacts(370_000)
    watch.look()
    content = spiel.path.read_bytes()
    watch.claude.play(5)
    spiel.path.write_bytes(content[content.index(b"\n") + 1 :])
    spiel.compacts(380_000)
    look = watch.look()
    assert [item.event for item in look.news] == [Compacted(watch.claude.now, 380_000)]
    assert look.work["s-1"].compactions == 2


def test_an_open_question_waits_for_the_user(watch: Watch, spiel: FakeSession) -> None:
    watch.claude.play(5)
    spiel.calls("t-1", "AskUserQuestion", questions=[{"question": "Tor oder Tür?"}])
    work = watch.work(spiel)
    assert (work.question, work.since) == ("Tor oder Tür?", watch.claude.now)
    spiel.ends("t-1", "Tor")
    work = watch.work(spiel)
    assert (work.question, work.working) == (None, True)


def test_a_question_from_before_a_crash_is_no_longer_open(watch: Watch, spiel: FakeSession) -> None:
    spiel.calls("t-1", "AskUserQuestion", questions=[{"question": "Tor oder Tür?"}])
    assert watch.work(spiel).question
    spiel.user("Mach weiter")
    spiel.says("Gut, ich nehme das Tor.")
    assert watch.work(spiel).question is None


def test_both_rows_of_a_call_count_whichever_comes_first(watch: Watch, spiel: FakeSession) -> None:
    question: dict[str, object] = {"questions": [{"question": "Tor oder Tür?"}]}
    row = {"type": "call-started", "toolUseId": "t-1", "name": "AskUserQuestion"}
    spiel.calls("t-1", "AskUserQuestion", **question)
    spiel.write(line(row | {"timestamp": spiel.stamp(), "input": question}))
    look = watch.look()
    assert (len(look.news), look.work["s-1"].question) == (1, "Tor oder Tür?")
    spiel.says("Nach dem Absturz geht es weiter.")
    assert watch.work(spiel).question is None


def test_tools_side_by_side(watch: Watch, spiel: FakeSession) -> None:
    spiel.answers(
        {"type": "tool_use", "id": "a", "name": "Read", "input": {"file_path": "a.gd"}},
        {"type": "tool_use", "id": "b", "name": "Read", "input": {"file_path": "b.gd"}},
    )
    assert said(watch.work(spiel).sentence) == "Liest b.gd"
    spiel.ends("b")
    assert said(watch.work(spiel).sentence) == "Liest a.gd"
    spiel.ends("a")
    assert said(watch.work(spiel).sentence) == ""


def test_the_end_of_a_call_whose_beginning_we_missed(watch: Watch, spiel: FakeSession) -> None:
    spiel.ends("davor")
    spiel.ends("davor")
    assert watch.news() == [ToolFinished(watch.claude.now, "davor")]
    spiel.calls("davor", "Read")  # Die Zeile vom Anfang kommt zu spät.
    assert watch.look().work["s-1"].sentence == ""


def test_interrupting_ends_the_turn_and_is_no_failure(watch: Watch, spiel: FakeSession) -> None:
    spiel.starts("t-1", "Bash", command="godot")
    watch.look()
    now = watch.claude.now
    spiel.ends("t-1", "The user doesn't want to proceed with this tool use.", failed=True)
    spiel.interrupted()
    look = watch.look()
    assert [item.event for item in look.news] == [
        ToolFinished(now, "t-1", failed=False, cancelled=True),
        TurnEnded(now, Ending.INTERRUPTED),
    ]
    assert (look.work["s-1"].working, look.work["s-1"].activity) == (False, Activity.NOTHING)


def test_a_tool_without_result_ends_with_the_turn(watch: Watch, spiel: FakeSession) -> None:
    spiel.starts("t-1", "Bash", command="godot")
    spiel.interrupted()
    assert watch.work(spiel).working is False


def test_an_api_error_ends_the_turn_and_its_reason_stays(watch: Watch, spiel: FakeSession) -> None:
    spiel.api_error("API Error: 529 Overloaded")
    spiel.finishes()
    broken = TurnEnded(watch.claude.now, Ending.BROKEN, reason="API Error: 529 Overloaded")
    look = watch.look()
    assert [item.event for item in look.news] == [broken]
    assert (look.work["s-1"].working, look.work["s-1"].last_turn) == (False, broken)
    spiel.user("Noch einmal")
    work = watch.work(spiel)
    assert (work.working, work.last_turn) == (True, None)


def test_what_helpers_do_belongs_to_the_session(watch: Watch, spiel: FakeSession) -> None:
    spiel.starts("t-1", "Agent", description="Sucht das Tor", prompt="Such das Tor")
    helper = spiel.helper("a1")
    helper.input("Such das Tor")
    helper.starts("h-1", "Grep", pattern="Tor")
    look = watch.look()
    calls = [item.event for item in look.news if isinstance(item.event, ToolStarted)]
    assert [(item.session, call.helper) for item, call in zip(look.news, calls, strict=True)] == [
        ("s-1", None),
        ("s-1", "a1"),
    ]
    assert said(look.work["s-1"].sentence) == "Sucht „Tor“"
    helper.ends("h-1")
    assert said(watch.work(spiel).sentence) == "Sucht das Tor"
    spiel.ends("t-1")
    assert watch.work(spiel).activity is Activity.THINKING


def test_a_turn_may_end_while_a_helper_still_works(watch: Watch, spiel: FakeSession) -> None:
    helper = spiel.helper("a1")
    helper.starts("h-1", "Read", file_path="tor.gd")
    spiel.starts("t-1", "Read", file_path="verloren.gd")
    spiel.finishes(helpers=1)
    look = watch.look()
    assert TurnEnded(watch.claude.now, Ending.DONE, helpers=1) in [i.event for i in look.news]
    work = look.work["s-1"]
    assert (work.working, said(work.sentence)) == (True, "Liest tor.gd")
    helper.ends("h-1")
    work = watch.work(spiel)
    assert (work.working, work.activity) == (True, Activity.THINKING)
    # Ist der Helfer fertig, meldet er sich bei der Sitzung, und die beendet den nächsten Zug.
    spiel.input("Helfer fertig", origin={"kind": "task-notification"})
    spiel.says("Das Tor ist gefunden.")
    spiel.finishes()
    work = watch.work(spiel)
    assert (work.working, work.activity) == (False, Activity.NOTHING)


def test_it_shows_whether_only_a_helper_still_works(watch: Watch, spiel: FakeSession) -> None:
    assert not watch.work(spiel).helpers
    helper = spiel.helper("a1")
    helper.starts("h-1", "Read", file_path="tor.gd")
    assert watch.work(spiel).helpers
    spiel.finishes(helpers=1)
    helper.ends("h-1")
    assert watch.work(spiel).helpers
    spiel.finishes()
    assert not watch.work(spiel).helpers


def test_a_helper_silent_for_long_is_done_but_we_know_when_it_last_wrote(
    watch: Watch, spiel: FakeSession
) -> None:
    helper = spiel.helper("a1")
    watch.claude.now += timedelta(minutes=5)
    helper.starts("h-1", "Read", file_path="tor.gd")
    wrote = watch.claude.now
    watch.claude.now += 2 * HELPER_DONE
    watch.restart()
    look = watch.look()
    assert not look.work["s-1"].helpers
    assert look.news == ()
    assert look.heard["s-1"] == Heard(watch.claude.now, wrote)


def test_what_the_user_wrote_first_is_remembered(watch: Watch) -> None:
    spiel = watch.claude.session("s-1", "Spiel")
    assert watch.look().opening == {}
    spiel.user("Du bist das Spiel. " + "x" * FIRST_WORDS)
    spiel.helper("a1").input("Du bist ein Helfer")
    [first] = watch.look().opening["s-1"]
    assert (first[:18], len(first)) == ("Du bist das Spiel.", FIRST_WORDS)
    for number in range(2, FIRST_MESSAGES + 3):
        spiel.user(f"Nachricht {number}")
        watch.look()
    assert watch.look().opening["s-1"] == (first, "Nachricht 2", "Nachricht 3")


def test_the_beginning_of_a_long_conversation_comes_from_the_beginning(watch: Watch) -> None:
    spiel = watch.claude.session("s-1", "Spiel")
    spiel.user("Du bist die Leitung")
    spiel.write(b"x" * LARGEST_BITE + b"\n")
    spiel.user("Weiter")
    look = watch.look()
    assert (look.opening["s-1"], look.news) == (("Du bist die Leitung",), ())
    spiel.user("Und weiter")
    assert watch.look().opening["s-1"] == ("Du bist die Leitung",)
    spiel.path.write_bytes(b"")
    spiel.user("Du bist der Tester")
    assert watch.look().opening["s-1"] == ("Du bist der Tester",)


def test_messages_find_their_recipient(watch: Watch, spiel: FakeSession) -> None:
    grafik = watch.claude.session("s-2", "Weiter an der Grafik")
    grafik.user("Mal ein Tor")
    watch.look()
    watch.claude.play(2)
    spiel.sends("t-1", "Weiter an der Grafik", "Das Tor ist fertig.", "Tor fertig")
    watch.claude.play(3)
    grafik.hears(spiel, "Das Tor ist fertig.")
    grafik.sends("t-2", f"uds:{spiel.address}", "Danke!")
    grafik.sends("t-3", "*", "An alle")
    grafik.sends("t-4", "Spiel", {"type": "shutdown_request"})
    look = watch.look()
    sent = [
        (item.session, item.event.recipient, item.event.text)
        for item in look.news
        if isinstance(item.event, MessageSent)
    ]
    assert sent == [
        ("s-1", "s-2", "Das Tor ist fertig."),
        ("s-2", "s-1", "Danke!"),
        ("s-2", None, "An alle"),
        ("s-2", None, ""),
    ]
    heard = [item.event for item in look.news if isinstance(item.event, MessageReceived)]
    assert [(event.name, event.text) for event in heard] == [("Spiel", "Das Tor ist fertig.")]


def test_an_old_address_still_finds_its_session(watch: Watch, spiel: FakeSession) -> None:
    grafik = watch.claude.session("s-2", "Grafik")
    grafik.hears(spiel, "Hallo")
    watch.look()
    old, spiel.address = spiel.address, "\\\\.\\pipe\\LOCAL\\cc-msg-neu"
    spiel.register()
    grafik.sends("t-1", f"uds:{old}", "Hallo zurück")
    [sent] = [event for event in watch.news() if isinstance(event, MessageSent)]
    assert sent.recipient == "s-1"


def test_news_of_all_sessions_come_in_order_of_time(watch: Watch, spiel: FakeSession) -> None:
    grafik = watch.claude.session("s-2", "Grafik")
    watch.claude.script = [
        (1, lambda: grafik.user("eins")),
        (2, lambda: spiel.user("zwei")),
        (3, lambda: grafik.user("drei")),
    ]
    watch.claude.play(4)
    texts = [event.text for event in watch.news() if isinstance(event, UserWrote)]
    assert texts == ["eins", "zwei", "drei"]


def test_the_title_the_user_chose_wins(watch: Watch, spiel: FakeSession) -> None:
    spiel.write(b'{"type":"custom-title","customTitle":"Mein Tor"}\n')
    assert watch.work(spiel).title == "Mein Tor"
    spiel.write(b'{"type":"ai-title","aiTitle":"Tor bauen"}\n')
    assert watch.work(spiel).title == "Mein Tor"
    grafik = watch.claude.session("s-2", "Grafik")
    grafik.write(b'{"type":"ai-title","aiTitle":"Tor malen"}\n')
    assert watch.work(grafik).title == "Tor malen"


def asks(effort: str | None) -> bytes:
    config = {"output_config": {"effort": effort}} if effort else {}
    return line({"type": "api-request", "params": config})


SPENT: Mapping[str, object] = {"input_tokens": 5, "output_tokens": 1}
WORD = {"type": "text", "text": "Fertig."}


def test_the_model_is_the_one_that_really_answered(watch: Watch, spiel: FakeSession) -> None:
    spiel.write(asks("xhigh"))
    assert watch.work(spiel).model is None
    spiel.answers(WORD, usage=SPENT)
    assert watch.work(spiel).model == UsedModel("claude-opus-5-6", "xhigh", watch.claude.now)
    # Der Nutzer wechselt im Terminal, und das neue Modell kennt keine Stufen.
    spiel.write(asks(None))
    spiel.answers(WORD, model="claude-haiku-4-5", usage=SPENT)
    assert watch.work(spiel).model == UsedModel("claude-haiku-4-5", None, watch.claude.now)


def test_a_helper_or_a_nameless_answer_says_nothing_about_the_model(
    watch: Watch, spiel: FakeSession
) -> None:
    spiel.write(asks("high"))
    spiel.answers(WORD, usage=SPENT)
    before = watch.work(spiel).model
    helper = spiel.helper("a-1")
    helper.write(asks("low"))
    helper.answers(WORD, model="claude-haiku-5-5", usage=SPENT)
    spiel.answers(WORD, model="", usage=SPENT)
    assert watch.work(spiel).model == before


def add_foreign_rows(session: FakeSession) -> None:
    session.write(b'{"art":"neu"}\n' * (FOREIGN_ROWS - 1))


def add_changed_rows(session: FakeSession) -> None:
    session.write(b'{"type":"user","text":"Aufbau neu"}\n' * (FOREIGN_ROWS - 1))


@pytest.mark.parametrize("add_rows", [add_foreign_rows, add_changed_rows])
def test_a_changed_format_is_reported(
    watch: Watch, spiel: FakeSession, add_rows: Callable[[FakeSession], None]
) -> None:
    add_rows(spiel)
    assert watch.look().hint is None  # Auch sonst stehen viele Zeilen da, die uns nichts angehen.
    spiel.write(b"kaputt\n")
    hint = "Protokoll hat Daten, aber keine Zeile ist verständlich: Spiel"
    assert said(watch.look().hint) == hint
    assert said(watch.look().hint) == hint  # auch wenn gerade nichts dazukommt
    assert watch.follower.tally("s-1") == Tally(FOREIGN_ROWS + 1, FOREIGN_ROWS, FOREIGN_ROWS)
    spiel.user("Wieder verständlich")
    assert watch.look().hint is None


def test_a_transcript_that_cannot_be_read_is_reported(watch: Watch, spiel: FakeSession) -> None:
    grafik = watch.claude.session("s-2", "Grafik")
    grafik.user("Mal ein Tor")
    spiel.user("Weiter")
    watch.locked = True
    look = watch.look()
    assert said(look.hint) == "Protokoll nicht lesbar: Spiel, Grafik"
    assert look.work["s-1"].working  # Was wir wissen, bleibt stehen.
    watch.locked = False
    look = watch.look()
    assert (look.hint, len(look.news)) == (None, 2)


def test_nothing_is_known_about_a_session_without_a_transcript(watch: Watch) -> None:
    watch.claude.session("s-1", "Spiel")
    assert watch.look() == Round(work={}, news=(), opening={}, hint=None)
    assert watch.follower.tally("s-1") == Tally()


def test_what_an_answer_costs_is_no_news(watch: Watch, spiel: FakeSession) -> None:
    spiel.user("Bau ein Tor")
    before = watch.look().work["s-1"]
    spiel.answers({"type": "text", "text": "Hm"}, usage={"output_tokens": 7})
    look = watch.look()
    assert look.news == ()
    assert look.work["s-1"].working == before.working


FIVE_MINUTES = {
    "input_tokens": 10,
    "cache_creation_input_tokens": 2000,
    "cache_read_input_tokens": 100_000,
    "output_tokens": 500,
}
ONE_HOUR = FIVE_MINUTES | {
    "cache_creation": {"ephemeral_5m_input_tokens": 0, "ephemeral_1h_input_tokens": 2000}
}
ONLY_READ = FIVE_MINUTES | {"cache_creation_input_tokens": 0}
TEXT = {"type": "text", "text": "Hm"}


def test_the_context_is_what_the_last_answer_read(watch: Watch, spiel: FakeSession) -> None:
    assert watch.work(spiel).context is None
    watch.claude.now += timedelta(minutes=1)
    spiel.answers(TEXT, usage=FIVE_MINUTES)
    minute = timedelta(minutes=1)
    assert watch.work(spiel).context == Context(102_010, None, BEGIN + 6 * minute)
    watch.claude.now += minute
    spiel.answers(TEXT, usage=ONE_HOUR)
    assert watch.work(spiel).context == Context(102_010, None, BEGIN + 62 * minute)
    watch.claude.now += minute
    spiel.answers(TEXT, usage=ONLY_READ)  # Auch Lesen hält ihn warm, so lange wie zuvor.
    assert watch.work(spiel).context == Context(100_010, None, BEGIN + 63 * minute)


def test_after_a_compaction_the_context_is_unknown_until_the_next_answer(
    watch: Watch, spiel: FakeSession
) -> None:
    spiel.answers(TEXT, usage=FIVE_MINUTES)
    spiel.compacts(370_000)
    assert watch.work(spiel).context is None
    spiel.answers(TEXT, usage=ONLY_READ)
    context = watch.work(spiel).context
    assert context
    assert (context.tokens, context.full_at) == (100_010, 370_000)


def test_a_helper_and_an_error_do_not_change_the_context(watch: Watch, spiel: FakeSession) -> None:
    spiel.answers(TEXT, usage=ONLY_READ)
    before = watch.work(spiel).context
    assert before == Context(100_010, None, None)  # Wie lange der Cache hält, stand nirgends.
    spiel.helper("a1").answers(TEXT, usage=FIVE_MINUTES)
    spiel.answers(TEXT, usage={"output_tokens": 0})
    assert watch.work(spiel).context == before
