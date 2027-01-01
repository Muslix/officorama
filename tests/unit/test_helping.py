"""Unteragenten von Claude: vom Protokoll bis zu „arbeitet woran, seit wann“."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.sitzungen.adapters.transcript_helpers import TranscriptHelpers
from officorama.sitzungen.application.helping import Employer, HelperFollower, Helping
from officorama.sitzungen.domain.helper import Does, Stage, Subagent
from tests.claude import BEGIN, FakeClaude, FakeHelper, FakeSession, line
from tests.unit.language import said


class Watch:
    def __init__(self, claude: FakeClaude, game: FakeSession) -> None:
        self.claude = claude
        self.game = game
        self.broken = False
        self.since: datetime | None = BEGIN
        files = TranscriptHelpers(claude.projects, self.open)
        self.follower = HelperFollower(files, claude.clock)

    def open(self, path: Path) -> BinaryIO:
        if self.broken:
            raise PermissionError
        return path.open("rb")

    def look(self) -> Helping:
        return self.follower.look([Employer(self.game.id, self.game.folder, self.since)])

    def one(self) -> Subagent:
        [(session, found)] = self.look().subagents
        assert session == self.game.id
        return found


@pytest.fixture
def watch(tmp_path: Path) -> Watch:
    claude = FakeClaude(tmp_path)
    return Watch(claude, claude.session("s-1", "Spiel"))


def about(helper: FakeHelper, content: object) -> None:
    helper.path.with_suffix(".meta.json").write_text(json.dumps(content), encoding="utf-8")


def ends(helper: FakeHelper, text: str) -> None:
    said_ = {"type": "text", "text": text}
    message = {"id": "m", "model": "claude-haiku-5-5", "content": [said_]}
    helper.write(line(helper.row("assistant", message=message | {"stop_reason": "end_turn"})))


def test_from_its_task_to_its_result(watch: Watch) -> None:
    helper = watch.game.helper("a1")
    helper.input("Suche alle Tore. Ändere nichts.")
    about(helper, {"agentType": "Explore", "description": "Tore suchen"})
    found = watch.one()
    assert (found.id, found.about.kind, found.about.title) == ("a1", "Explore", "Tore suchen")
    assert (found.task, found.stage, found.does) == (
        "Suche alle Tore. Ändere nichts.",
        Stage.WORKING,
        Does.THINKS,
    )
    watch.claude.play(4)
    helper.calls("r", "Read", file_path="E:\\tor.gd")
    assert (watch.one().does, said(watch.one().sentence)) == (Does.READS, "Liest tor.gd")
    helper.ends("r")
    helper.calls("w", "Write", file_path="E:\\liste.md")
    assert watch.one().does is Does.WRITES
    helper.ends("w")
    helper.calls("g", "Bash", command="godot --test")
    assert watch.one().does is Does.RUNS
    helper.ends("g")
    helper.calls("c", "Bash", command="cat tor.gd")
    assert watch.one().does is Does.READS
    helper.ends("c")
    assert (watch.one().does, watch.one().sentence) == (Does.THINKS, "")
    usage = {"input_tokens": 5, "cache_read_input_tokens": 90, "output_tokens": 7}
    helper.answers({"type": "text", "text": "Gleich."}, model="claude-haiku-5-5", usage=usage)
    watch.claude.play(8)
    ends(helper, "Drei Tore.")
    found = watch.one()
    assert (found.stage, found.does, found.result) == (Stage.DONE, Does.NOTHING, "Drei Tore.")
    assert (found.model, found.tokens) == ("claude-haiku-5-5", 102)
    assert (found.began, found.last) == (BEGIN, BEGIN + timedelta(seconds=8))
    # Die Sitzung schickt ihm noch etwas hinterher.
    helper.input("Und die Türen?")
    found = watch.one()
    assert (found.stage, found.task) == (Stage.WORKING, "Suche alle Tore. Ändere nichts.")


def test_two_at_once_each_for_itself(watch: Watch) -> None:
    first, second = watch.game.helper("a1"), watch.game.helper("a2")
    first.input("Eins")
    second.input("Zwei")
    ends(first, "Fertig")
    stages = {found.id: found.stage for _, found in watch.look().subagents}
    assert stages == {"a1": Stage.DONE, "a2": Stage.WORKING}


def test_an_interruption_and_an_error_end_it(watch: Watch) -> None:
    first, second = watch.game.helper("a1"), watch.game.helper("a2")
    first.input("Eins")
    first.input("[Request interrupted by user for tool use]")
    second.input("Zwei")
    text = {"type": "text", "text": "API Error: 529 Overloaded"}
    second.answers(text, model="<synthetic>", isApiErrorMessage=True)
    stages = {found.id: found.stage for _, found in watch.look().subagents}
    assert stages == {"a1": Stage.ABORTED, "a2": Stage.FAILED}


def test_without_an_ending_it_goes_with_its_session(watch: Watch) -> None:
    watch.game.helper("a1").input("Los")
    watch.since = None
    assert watch.one().stage is Stage.ABORTED
    watch.since = BEGIN + timedelta(seconds=1)  # Sie läuft wieder, aber er begann davor.
    assert watch.one().stage is Stage.ABORTED


def test_ten_silent_minutes_end_it_unless_a_tool_runs(watch: Watch) -> None:
    helper = watch.game.helper("a1")
    helper.input("Los")
    watch.claude.play(601)
    assert watch.one().stage is Stage.ABORTED
    helper.calls("g", "Bash", command="godot --test")
    watch.claude.play(5000)
    assert watch.one().stage is Stage.WORKING


def test_an_ending_before_a_missing_piece_is_not_the_last(watch: Watch) -> None:
    helper = watch.game.helper("a1")
    helper.input("Los")
    ends(helper, "Gefunden.")
    filler = line({"type": "progress", "data": "." * 1000})
    helper.write(filler * 1_500)
    helper.input("Und nun das Tor.")
    helper.write(filler * 1_500)
    helper.says("Ich bin dabei.")
    found = watch.one()
    assert (found.stage, found.task) == (Stage.WORKING, "Los")


def test_only_who_wrote_today_is_there(watch: Watch) -> None:
    watch.claude.now = BEGIN - timedelta(days=1)
    watch.game.helper("alt").input("Gestern")
    watch.claude.now = BEGIN
    assert watch.look() == Helping()
    watch.game.helper("neu").input("Heute")
    assert watch.one().id == "neu"


def test_strange_and_half_lines_change_nothing(watch: Watch) -> None:
    helper = watch.game.helper("a1")
    helper.write(b'{"type":"assistant"\n[1,"type":"user"]\n["x",{"type":"user"}]\n')
    helper.write(line({"type": "user", "message": {"content": "ohne Zeit"}}))
    helper.write(line({"type": "system"}))
    helper.write(line(helper.row("attachment", about={"type": "user"})))
    assert watch.look() == Helping()
    helper.input("Los")
    helper.input("", isMeta=True)
    helper.says(" ")
    helper.write(b'{"type":"assis')
    assert watch.one().task == "Los"
    assert watch.one().result == ""


@pytest.mark.parametrize("content", [[1], {"agentType": 5}])
def test_what_stands_beside_it_may_be_anything(watch: Watch, content: object) -> None:
    helper = watch.game.helper("a1")
    helper.input("Los")
    about(helper, content)
    assert (watch.one().about.kind, watch.one().about.title) == ("", "")


def test_its_folder_moves_along_into_a_worktree(watch: Watch) -> None:
    watch.game.user("Los")
    helper = watch.game.helper("a1")
    helper.input("Suche")
    assert watch.one().stage is Stage.WORKING
    old = watch.game.folder
    watch.game.moves_to(old + "\\.claude\\worktrees\\tor")
    new, watch.game.folder = watch.game.folder, old  # Das Büro weiß noch nichts davon.
    assert watch.one().task == "Suche"
    watch.game.folder = new
    assert watch.one().task == "Suche"


def test_a_missing_folder_is_not_searched_for_every_time(watch: Watch) -> None:
    assert watch.look() == Helping()
    watch.game.helper("a1").input("Suche")
    home, watch.game.folder = watch.game.folder, "F:\\Anderswo"
    watch.claude.play(29)
    assert watch.look() == Helping()
    watch.claude.play(30)
    assert watch.one().task == "Suche"
    assert home != watch.game.folder


def test_a_log_that_goes_away_while_it_is_read(watch: Watch) -> None:
    helper = watch.game.helper("a1")
    helper.input("Los")

    def vanishing(path: Path) -> BinaryIO:
        path.unlink()
        return path.open("rb")

    files = TranscriptHelpers(watch.claude.projects, vanishing)
    employer = Employer(watch.game.id, watch.game.folder, BEGIN)
    assert HelperFollower(files, watch.claude.clock).look([employer]) == Helping()


def test_an_unreadable_log_is_said_so_and_nobody_vanishes(watch: Watch) -> None:
    helper = watch.game.helper("a1")
    helper.input("Los")
    watch.look()
    helper.says("Ich fange an.")
    watch.broken = True
    look = watch.look()
    assert look.unreadable
    assert len(look.subagents) == 1
