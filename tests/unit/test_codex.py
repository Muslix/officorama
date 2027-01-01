"""Aufträge an Codex: vom Protokoll und den Prozessen bis zu „wer arbeitet woran, für wen“."""

from collections.abc import Iterator, Sequence
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.codex.adapters import rollout_files
from officorama.codex.adapters.rollout_files import RolloutFiles
from officorama.codex.application.following import CodexFollower, Look
from officorama.codex.domain.runs import Followed, Run
from officorama.shared.places import LARGEST_BITE
from officorama.sitzungen.domain.helper import Does, Stage
from tests.claude import BEGIN
from tests.codex import FakeCodex
from tests.unit.language import german


class Desk:
    """Codex, seine Prozesse und das Büro, das zusieht."""

    def __init__(self, home: Path) -> None:
        self.codex = FakeCodex(home)
        self.runs: list[Run] | None = []
        self.broken: set[str] = set()
        self.opened: list[Path] = []
        self.follower = self.fresh()

    def fresh(self) -> CodexFollower:
        return CodexFollower(RolloutFiles(self.codex.sessions, self.open), self.codex.clock)

    def open(self, path: Path) -> BinaryIO:
        self.opened.append(path)
        if path.name in self.broken:
            raise PermissionError
        return path.open("rb")

    def starts(self, pid: int, session: str | None = None) -> Run:
        run = Run(pid, self.codex.now, session)
        assert self.runs is not None
        self.runs.append(run)
        return run

    def look(self) -> Look:
        return self.follower.look(self.runs)

    def one(self) -> Followed:
        [found] = self.look().jobs
        return found


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


def told(jobs: Sequence[Followed]) -> dict[str, tuple[Stage, str | None]]:
    return {each.job.id: (each.stage, each.session) for each in jobs}


def test_a_running_job_says_who_sent_it_what_it_is_about_and_what_it_does(desk: Desk) -> None:
    desk.starts(7, "spiel")
    desk.codex.at(3)
    job = desk.codex.job()
    job.begins("Bau das Tor um. Danach testen.")
    found = desk.one()
    assert (found.stage, found.session, found.ended) == (Stage.WORKING, "spiel", None)
    assert (found.job.task, found.job.model, found.job.effort) == (
        "Bau das Tor um. Danach testen.",
        "gpt-5.6-codex",
        "high",
    )
    assert (found.job.does, german(found.job.sentence)) == (Does.THINKS, "Denkt nach")
    desk.codex.at(9)
    job.runs("a", "rg tor")
    assert (desk.one().job.does, german(desk.one().job.sentence)) == (Does.READS, "Liest mit rg")
    job.runs("b", "godot --test")
    assert (desk.one().job.does, german(desk.one().job.sentence)) == (
        Does.RUNS,
        "Führt godot aus",
    )
    job.ends_call("b")
    assert desk.one().job.does is Does.READS
    job.ends_call("a")
    assert desk.one().job.does is Does.THINKS
    # Auch eine Stunde ohne ein Wort: Sein Prozess läuft.
    desk.codex.at(3600)
    assert desk.one().stage is Stage.WORKING


def test_a_finished_job_has_its_result_and_all_its_tokens(desk: Desk) -> None:
    desk.starts(7, "spiel")
    job = desk.codex.job()
    job.begins("Bau das Tor um.")
    job.counts(1000, 800, 50)
    job.counts(3000, 2500, 90)
    desk.look()
    desk.codex.at(60)
    job.finishes("Das Tor geht auf.")
    desk.runs = []
    found = desk.one()
    assert (found.stage, found.session) == (Stage.DONE, "spiel")
    assert found.ended == BEGIN + timedelta(seconds=60)
    assert found.job.result == "Das Tor geht auf."
    assert (found.job.tokens.prompt, found.job.tokens.cached, found.job.tokens.total) == (
        3000,
        2500,
        3090,
    )


@pytest.mark.parametrize(
    ("event", "stage", "words"),
    [
        (("turn_aborted", {"reason": "interrupted"}), Stage.ABORTED, "Ich fange an."),
        (("task_complete", {"error": {"message": "Limit"}}), Stage.FAILED, "Limit"),
        (("turn_complete", {"last_agent_message": None}), Stage.DONE, "Ich fange an."),
    ],
)
def test_every_ending_in_the_log_counts(
    desk: Desk, event: tuple[str, dict[str, object]], stage: Stage, words: str
) -> None:
    desk.starts(7)
    job = desk.codex.job()
    job.begins("Los")
    said = [{"type": "output_text", "text": "Ich fange an."}]
    job.item("message", role="assistant", content=said)
    kind, values = event
    job.event(kind, **values)
    assert (desk.one().stage, desk.one().job.result) == (stage, words)


def test_a_job_without_an_ending_is_aborted_once_its_process_is_gone(desk: Desk) -> None:
    desk.starts(7, "spiel")
    job = desk.codex.job()
    job.begins("Los")
    desk.codex.at(5)
    job.runs("a", "godot")
    assert desk.one().stage is Stage.WORKING
    desk.codex.at(6)
    desk.runs = []
    desk.starts(8, "grafik")  # Ein anderes Codex läuft noch.
    found = desk.one()
    assert (found.stage, found.session) == (Stage.ABORTED, "spiel")
    assert found.ended == BEGIN + timedelta(seconds=5)


def test_a_job_whose_process_nobody_ever_saw(desk: Desk) -> None:
    desk.codex.job().begins("Los")
    desk.codex.at(9)  # Vielleicht steht er nur noch nicht in der Messung.
    assert desk.one().stage is Stage.WORKING
    desk.codex.at(11)
    assert desk.one().stage is Stage.ABORTED
    desk.starts(8)  # Lief lange danach an, ist also ein anderer. Welcher ihm gehört, ist unklar.
    assert desk.one().stage is Stage.WORKING
    desk.codex.at(601)
    assert desk.one().stage is Stage.ABORTED


def test_without_a_view_of_the_processes_silence_decides(desk: Desk) -> None:
    desk.runs = None
    desk.codex.job().begins("Los")
    desk.codex.at(599)
    assert told(desk.look().jobs) == {"c-1": (Stage.WORKING, None)}
    desk.codex.at(601)
    assert desk.one().stage is Stage.ABORTED


def test_one_failed_measurement_ends_nobody(desk: Desk) -> None:
    desk.starts(7, "spiel")
    desk.codex.job().begins("Los")
    desk.look()
    runs, desk.runs = desk.runs, None
    desk.codex.at(3600)
    assert told(desk.look().jobs) == {"c-1": (Stage.WORKING, "spiel")}
    desk.runs = runs
    assert told(desk.look().jobs) == {"c-1": (Stage.WORKING, "spiel")}


def test_two_at_once_for_one_session_end_each_on_their_own(desk: Desk) -> None:
    first = desk.starts(7, "spiel")
    desk.codex.at(1)
    one = desk.codex.job("c-1")
    one.begins("Erster")
    second = desk.starts(8, "spiel")
    desk.codex.at(2)
    desk.codex.job("c-2").begins("Zweiter")
    working = (Stage.WORKING, "spiel")
    assert told(desk.look().jobs) == {"c-1": working, "c-2": working}
    desk.runs = [first]
    assert told(desk.look().jobs) == {"c-1": working, "c-2": (Stage.ABORTED, "spiel")}
    desk.runs = [second]
    one.finishes()
    assert told(desk.look().jobs)["c-1"] == (Stage.DONE, "spiel")


def test_a_job_without_a_session_is_nobodys(desk: Desk) -> None:
    desk.starts(7, None)
    desk.codex.job().begins("Los")
    assert told(desk.look().jobs) == {"c-1": (Stage.WORKING, None)}


def test_a_job_goes_on_in_a_new_process(desk: Desk) -> None:
    """`codex exec resume` schreibt in dieselbe Datei."""
    desk.starts(7, "spiel")
    job = desk.codex.job()
    job.begins("Erst das Tor.")
    job.finishes()
    desk.look()
    desk.runs = []
    desk.look()
    desk.codex.at(300)
    job.begins("Jetzt die Brücke.")
    job.event("user_message", message="Und beeil dich.")
    found = desk.one()  # Der neue Prozess fehlt noch in der Messung.
    assert (found.stage, found.job.task) == (Stage.WORKING, "Jetzt die Brücke.")
    assert found.job.began == BEGIN + timedelta(seconds=300)
    desk.starts(9, "grafik")
    desk.codex.at(400)
    assert told(desk.look().jobs) == {"c-1": (Stage.WORKING, "grafik")}


def test_a_talk_in_a_terminal_belongs_to_a_session_only_if_there_is_no_doubt(desk: Desk) -> None:
    desk.starts(7, "spiel")
    desk.codex.at(900)
    talk = desk.codex.job(source="cli")
    talk.begins("Was meinst du?")
    desk.codex.at(1400)
    assert told(desk.look().jobs) == {"c-1": (Stage.WORKING, "spiel")}
    other = Desk(desk.codex.sessions.parents[1])
    other.codex.now = desk.codex.now
    other.runs = [Run(7, BEGIN, "spiel"), Run(8, BEGIN, None)]
    assert told(other.look().jobs) == {"c-1": (Stage.WORKING, None)}


def test_a_talk_that_broke_off_does_not_work_on_because_of_another_codex(desk: Desk) -> None:
    desk.starts(7)  # Etwa in VS Code, offen seit dem Morgen.
    desk.codex.at(900)
    talk = desk.codex.job(source="cli")
    talk.begins("Was meinst du?")
    desk.codex.at(1000)
    talk.runs("a", "godot --test")
    desk.codex.at(5000)  # Ein Werkzeug darf so lange laufen, dabei schreibt Codex nichts.
    assert desk.one().stage is Stage.WORKING
    talk.ends_call("a")
    desk.codex.at(5600)
    assert desk.one().stage is Stage.WORKING
    desk.codex.at(5601)
    found = desk.one()
    assert (found.stage, found.ended) == (Stage.ABORTED, BEGIN + timedelta(seconds=5000))
    talk.counts(5)  # Es war nur lange still.
    assert desk.one().stage is Stage.WORKING


def test_a_tool_keeps_no_talk_alive_once_its_codex_is_gone(desk: Desk) -> None:
    desk.starts(7)
    talk = desk.codex.job(source="cli")
    talk.begins("Was meinst du?")
    talk.runs("a", "godot --test")
    desk.runs = []
    desk.codex.at(60)
    assert desk.one().stage is Stage.ABORTED


def test_helpers_of_codex_itself_belong_to_nobody(desk: Desk) -> None:
    desk.starts(7, "spiel")
    desk.codex.job(source={"subagent": "review"}).begins("Prüfe")
    found = desk.one()
    assert (found.job.nested, found.session) == (True, None)


def test_only_what_runs_or_ended_today_is_there(desk: Desk) -> None:
    desk.codex.at(-86_400)
    old = desk.codex.job("alt")
    old.begins("Gestern")
    old.finishes()
    desk.codex.at(-6 * 86_400)
    long = desk.codex.job("lang", source="vscode")
    long.begins("Seit Tagen")
    desk.codex.job("vergessen").begins("Vor Tagen")
    desk.starts(3)
    desk.codex.at(0)
    long.counts(5)
    assert set(told(desk.look().jobs)) == {"lang"}


LIMITS = {
    "limit_id": "codex",
    "primary": {"used_percent": 12.5, "window_minutes": 300, "resets_at": 1_798_460_000},
    "secondary": {"used_percent": 40, "window_minutes": 10_080, "resets_at": 1_798_900_000},
}


def test_the_newest_limit_counts_even_from_days_ago(desk: Desk) -> None:
    desk.codex.at(-3 * 86_400)
    desk.codex.job("alt").counts(1, limits=LIMITS)
    desk.codex.at(0)
    limits = desk.look().limits
    assert limits
    assert limits.five_hours
    assert limits.week
    assert (limits.five_hours.percent, limits.week.percent) == (12.5, 40)
    assert limits.measured == BEGIN - timedelta(days=3)
    assert desk.look().jobs == ()
    newer = LIMITS | {"primary": None, "secondary": LIMITS["primary"]}
    desk.codex.job("neu").counts(1, limits=newer)
    limits = desk.look().limits
    assert limits
    assert (limits.week, limits.measured) == (None, BEGIN)
    # Eigene Limits einzelner Modelle sind nicht das des Abos.
    desk.codex.job("anders").counts(1, limits=LIMITS | {"limit_id": "codex_spark"})
    assert desk.look().limits == limits


def test_a_window_without_its_length_is_told_apart_by_its_end(desk: Desk) -> None:
    now = int(BEGIN.timestamp())
    desk.codex.job().counts(
        1,
        limits={
            "primary": {"used_percent": 1, "window_minutes": None, "resets_at": now + 86_400},
            "secondary": {"used_percent": 2, "resets_at": now + 3_600},
        },
    )
    limits = desk.look().limits
    assert limits
    assert limits.week
    assert limits.five_hours
    assert (limits.week.percent, limits.five_hours.percent) == (1, 2)


def test_without_codex_there_is_nothing_and_nothing_is_wrong(desk: Desk) -> None:
    assert desk.look() == Look()


def test_only_the_sessions_folder_is_touched(desk: Desk) -> None:
    desk.codex.job().begins("Los")
    (desk.codex.sessions.parent / "auth.json").write_text("geheim", encoding="utf-8")
    desk.look()
    assert {path.is_relative_to(desk.codex.sessions) for path in desk.opened} == {True}


def test_half_a_last_line_waits_for_its_rest(desk: Desk) -> None:
    desk.starts(7)
    job = desk.codex.job()
    job.begins("Los")
    whole = b'{"timestamp":"2026-12-28T10:00:01+01:00","type":"event_msg",'
    job.write(whole)
    assert desk.one().stage is Stage.WORKING
    job.write(b'"payload":{"type":"task_complete","last_agent_message":"Da"}}\n')
    assert (desk.one().stage, desk.one().job.result) == (Stage.DONE, "Da")


def test_a_file_that_just_begins_is_not_strange(desk: Desk) -> None:
    job = desk.codex.job()
    whole = job.path.read_bytes()
    job.path.write_bytes(b"")
    assert desk.look() == Look()
    job.path.write_bytes(whole[:20])
    assert desk.look() == Look()
    job.write(whole[20:])
    assert len(desk.look().jobs) == 1


STRANGE = (
    b"nicht einmal JSON\n",
    b'["task_started"]\n',
    b'[{"type":"task_started"}]\n',
    b'{"type":"event_msg","payload":{"type":"task_complete"}}\n',
    b'{"timestamp":"2026-12-28T10:00:01","type":"event_msg","payload":{"type":"task_complete"}}\n',
    b'{"timestamp":"gestern","type":"event_msg","payload":{"type":"task_complete"}}\n',
    b'{"timestamp":"2026-12-28T10:00:01Z","type":"event_msg","payload":{"type":"neu"}}\n',
    b'{"timestamp":"2026-12-28T10:00:01Z","type":"response_item","payload":{"type":"message"}}\n',
    b'{"timestamp":"2026-12-28T10:00:01Z","type":"response_item","payload":{"type":"function_call"}}\n',
    b'{"timestamp":"2026-12-28T10:00:01Z","type":"message","payload":"token_count"}\n',
    b'{"timestamp":"2026-12-28T10:00:01Z","type":"compacted","payload":{"type":"task_complete"}}\n',
    b'{"timestamp":"2026-12-28T10:00:01Z","type":"x","payload":[{"type":"task_complete"}]}\n',
)


def test_unknown_lines_change_nothing(desk: Desk) -> None:
    desk.starts(7)
    job = desk.codex.job()
    job.begins("Los")
    before = desk.one()
    for each in STRANGE:
        job.write(each)
    assert desk.one() == before
    assert not desk.look().strange


@given(st.lists(st.sampled_from(STRANGE) | st.binary(max_size=60).map(lambda x: x + b"\n")))
def test_no_line_ever_breaks_it(lines: list[bytes]) -> None:
    for each in lines:
        rollout_files.entries(each)


def test_a_new_format_is_said_so(desk: Desk) -> None:
    job = desk.codex.job()
    job.path.write_bytes(b'{"timestamp":"2026-12-28T10:00:01Z","type":"meta_v2"}\n')
    look = desk.look()
    assert (look.jobs, look.strange, look.unreadable) == ((), True, False)


def test_an_unreadable_file_hides_nobody_else(desk: Desk) -> None:
    desk.starts(7)
    desk.codex.job("c-1").begins("Los")
    second = desk.codex.job("c-2")
    second.begins("Auch")
    desk.look()
    desk.broken.add(second.path.name)
    second.finishes()
    look = desk.look()
    assert look.unreadable
    assert set(told(look.jobs)) == {"c-1", "c-2"}
    desk.broken.clear()
    look = desk.look()
    assert (look.unreadable, told(look.jobs)["c-2"][0]) == (False, Stage.DONE)


def test_a_file_that_goes_away_takes_its_job_along(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = desk.codex.job()
    job.begins("Los")
    real = rollout_files.written_at
    assert len(desk.look().jobs) == 1
    files = [job.path]

    def listed(*_: object) -> Iterator[Path]:
        return iter(files)

    monkeypatch.setattr(RolloutFiles, "_of_day", listed)
    job.path.unlink()  # Zwischen dem Auflisten und dem Lesen.
    assert real(job.path) == 0
    assert not desk.look().unreadable
    files.clear()
    assert desk.look() == Look()


FILLER = b'{"timestamp":"2026-12-28T10:00:01Z","type":"x","payload":"' + b"." * 1000 + b'"}\n'


def test_a_huge_log_is_read_only_at_both_ends(desk: Desk) -> None:
    desk.starts(7, "spiel")
    job = desk.codex.job()
    job.begins("Räum auf")
    job.runs("vorn", "godot")
    job.write(FILLER * 6_000)
    job.counts(9, 1, 1)
    job.write(FILLER * 3_000)
    job.write(FILLER * 12_000)
    job.runs("hinten", "rg tor")
    job.counts(99, 1, 1)
    job.write(FILLER * 10)
    read = 0

    class Counting:
        def __init__(self, path: Path) -> None:
            self._file = path.open("rb")

        def __enter__(self) -> Counting:
            return self

        def __exit__(self, *_: object) -> None:
            self._file.close()

        def seek(self, *where: int) -> int:
            return self._file.seek(*where)

        def read(self, size: int = -1) -> bytes:
            nonlocal read
            data = self._file.read(size)
            read += len(data)
            return data

    files = RolloutFiles(desk.codex.sessions, Counting)  # pyright: ignore[reportArgumentType]
    follower = CodexFollower(files, desk.codex.clock)
    [found] = follower.look(desk.runs).jobs
    assert read < 5 * 1024 * 1024 < job.path.stat().st_size
    assert (found.job.task, found.job.tokens.prompt) == ("Räum auf", 99)
    # Ob „vorn“ noch läuft, stand im Stück dazwischen. Behauptet wird es nicht.
    job.ends_call("hinten")
    [found] = follower.look(desk.runs).jobs
    assert found.job.does is Does.THINKS


def test_a_second_job_that_began_in_the_missing_piece_is_not_finished(desk: Desk) -> None:
    desk.runs = None
    job = desk.codex.job(source="vscode")
    job.begins("Erst das Tor.")
    desk.codex.at(60)
    job.finishes("Das Tor geht auf.")
    job.write(FILLER * 9_000)
    desk.codex.at(100)
    job.begins("Jetzt die Brücke.")
    job.write(FILLER * 9_000)
    desk.codex.at(200)
    job.runs("a", "rg tor")
    job.counts(99)
    found = desk.one()
    assert (found.stage, found.ended, found.job.does) == (Stage.WORKING, None, Does.READS)
    # Was es ist, stand im Stück dazwischen. Der alte Auftrag ist es nicht, sein Ende kam davor.
    assert (found.job.task, found.job.result) == ("", "")
    assert found.job.began == BEGIN + timedelta(seconds=60)
    desk.codex.at(210)
    job.event("user_message", message="Und beeil dich.")  # Nur ein Zuruf.
    assert desk.one().job.task == ""
    job.finishes("Die Brücke hält.")
    found = desk.one()
    assert (found.stage, found.job.result) == (Stage.DONE, "Die Brücke hält.")


def test_a_first_job_that_only_goes_on_keeps_what_it_is_about(desk: Desk) -> None:
    desk.runs = None
    job = desk.codex.job()
    job.begins("Räum auf")
    job.write(FILLER * 18_000)
    job.counts(99)
    found = desk.one()
    assert (found.stage, found.job.task, found.job.began) == (Stage.WORKING, "Räum auf", BEGIN)


def test_an_ending_counts_if_nothing_is_missing_after_it(desk: Desk) -> None:
    """Ohne Tokens am Ende lesen wir ein größeres Stück, bei dieser Größe alles."""
    job = desk.codex.job()
    job.begins("Los")
    job.finishes("Da.")
    job.write(FILLER * 4_000)
    assert (desk.one().stage, desk.one().job.result) == (Stage.DONE, "Da.")


def test_the_tokens_are_looked_for_further_ahead_if_the_end_does_not_say(desk: Desk) -> None:
    job = desk.codex.job()
    job.begins("Räum auf")
    job.write(FILLER * 4_000)
    job.counts(42)
    job.write(FILLER * 3_000)
    assert desk.one().job.tokens.prompt == 42
    job.write(FILLER * 9_000)
    desk.follower = desk.fresh()
    assert desk.one().job.tokens.prompt == 0  # Weiter vorn suchen wir nicht.


def test_a_huge_line_in_between_is_skipped(desk: Desk) -> None:
    job = desk.codex.job()
    job.begins("Los")
    desk.look()
    job.write(b"." * (LARGEST_BITE + 10))
    desk.look()
    job.write(b"\n")
    job.counts(7)
    desk.look()
    assert desk.one().job.tokens.prompt == 7


def test_many_new_files_come_in_a_few_rounds_the_newest_first(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(rollout_files, "AT_ONCE", 2)
    for number in range(3):
        desk.codex.at(number)
        desk.codex.job(f"c-{number}").begins("Los")
    assert set(told(desk.look().jobs)) == {"c-2", "c-1"}
    assert set(told(desk.look().jobs)) == {"c-2", "c-1", "c-0"}


def test_the_task_in_newer_logs(desk: Desk) -> None:
    job = desk.codex.job()
    job.event("turn_started")
    context = [{"type": "input_text", "text": "<environment_context>"}]
    job.item("message", role="user", content=context)
    asked = {"type": "UserMessage", "content": [{"type": "text", "text": "Bau das Tor um."}, 5]}
    job.event("item_completed", item=asked)
    job.event("item_completed", item={"type": "UserMessage", "content": "?"})
    job.event("item_completed", item={"type": "AgentMessage", "about": {"type": "UserMessage"}})
    job.event("user_message", message=" ")
    assert desk.one().job.task == "Bau das Tor um."


@pytest.mark.parametrize(
    ("kind", "payload", "does", "words"),
    [
        ("function_call", {"name": "shell", "arguments": '{"command":["bash","-lc","cat a"]}'},
         Does.READS, "Liest mit cat"),
        ("function_call", {"name": "shell", "arguments": '{"command":["git","push"]}'},
         Does.RUNS, "Führt git aus"),
        ("function_call", {"name": "write_stdin", "arguments": "kaputt"},
         Does.RUNS, "Benutzt write_stdin"),
        ("function_call", {"name": "write_stdin", "arguments": "[1]"},
         Does.RUNS, "Benutzt write_stdin"),
        ("function_call", {"name": "update_plan", "arguments": "{}"}, Does.THINKS, "Denkt nach"),
        ("function_call", {"name": "view_image", "arguments": "{}"},
         Does.READS, "Benutzt view_image"),
        ("local_shell_call", {"action": {"command": []}}, Does.RUNS, "Lässt einen Befehl laufen"),
        ("custom_tool_call",
         {"name": "apply_patch", "input": "*** Begin Patch\n*** Update File: spiel/tor.gd\n@@"},
         Does.WRITES, "Ändert tor.gd"),
        ("custom_tool_call", {"name": "apply_patch"}, Does.WRITES, "Ändert Dateien"),
    ],
)  # fmt: skip
def test_what_it_does_becomes_a_sentence(
    desk: Desk, kind: str, payload: dict[str, object], does: Does, words: str
) -> None:
    job = desk.codex.job()
    job.begins("Los")
    job.item(kind, call_id="a", **payload)
    found = desk.one().job
    assert (found.does, german(found.sentence)) == (does, words)
