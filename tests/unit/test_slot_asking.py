"""Das Werkzeug `platz` und der Befehl `officorama platz`: fragen, warten, starten, zurückgeben."""

import json
import os
import subprocess
import sys
from argparse import ArgumentParser, Namespace
from collections.abc import Callable, Sequence
from pathlib import Path

import pytest

from officorama import __main__ as command_line
from officorama.board.adapters.mcp import answer
from officorama.board.application.tools import ToolDesk
from officorama.plaetze.adapters import platz
from officorama.plaetze.adapters.line_file import NAME
from officorama.plaetze.adapters.programs import LocalPrograms
from officorama.plaetze.application.asking import PATIENCE, woken
from officorama.plaetze.application.queueing_up import CLOSED, NOT_FOUND, REFUSED, QueueingUp
from officorama.plaetze.domain.line import LAPSES, SILENT, Someone, Stand
from officorama.plaetze.ports.line_store import LineError
from officorama.shared.language import sentence
from tests.unit.boards import GAME, Desk
from tests.unit.language import german
from tests.unit.offices import NOON
from tests.unit.slots import Pc, Script, asked
from tests.unit.test_board_tools import Talk


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path, blender=1)


def taken(pc: Pc) -> None:
    assert pc.taken() == 1


def none(requests: object) -> None:
    assert requests == {}


# Das Werkzeug


def test_the_answer_says_until_when_the_slot_is_hers(pc: Pc) -> None:
    desk = pc.desk("spiel", command="platz.py")
    words = desk.ask("blender", 1)
    until = (NOON + LAPSES).astimezone()
    assert words.startswith(f"Frei: Starte Blender jetzt. Der Platz ist bis {until:%H:%M} Uhr")
    assert "`platz.py <Programm> -- <Befehl>`" in words
    pc.passes()
    assert pc.woken == []  # Sie weiß es schon.


def test_whoever_waits_is_woken_once_when_it_is_her_turn(pc: Pc) -> None:
    run = pc.starts("grafik")
    assert "Du bist Nummer 1 in der Schlange." in pc.asks("spiel")
    pc.ends(run)
    pc.passes()
    pc.passes()
    [(name, words)] = pc.woken
    assert name == "spiel"
    assert words.startswith("Du bist dran: Ein Platz für Blender ist frei.")


def test_asking_again_keeps_her_turn(pc: Pc) -> None:
    pc.limits = {"Blender": 2}
    pc.starts("")
    pc.starts("")
    pc.asks("spiel")
    pc.asks("grafik")
    assert "Nummer 1" in pc.asks("spiel")
    assert "Nummer 1" in pc.asks("spiel", many=2)  # Auch wenn sie jetzt mehr will.
    assert pc.waiting() == ["spiel", "grafik"]


def test_two_programs_need_two_slots(pc: Pc) -> None:
    pc.asks("spiel")
    pc.starts("spiel")
    pc.passes()
    assert "Nummer 1" in pc.asks("spiel")


def test_more_than_there_are_is_refused(pc: Pc) -> None:
    assert "1 Platz" in pc.asks("spiel", many=2)
    assert pc.requests() == {}


def test_a_closed_office_is_no_reason_to_wait(pc: Pc) -> None:
    pc.is_open = False
    begin = pc.now
    assert pc.asks("spiel").startswith("Das Büro antwortet nicht")
    assert (pc.now - begin).total_seconds() == PATIENCE
    assert pc.requests() == {}


def test_without_the_file_nobody_waits_either(pc: Pc, tmp_path: Path) -> None:
    (tmp_path / NAME).mkdir()
    assert pc.asks("spiel").startswith("Das Büro antwortet nicht")
    assert pc.desk("spiel").give_back("blender") == "Du hattest keinen Platz für Blender."


def test_giving_back_what_she_never_had(pc: Pc) -> None:
    pc.asks("grafik")
    assert pc.desk("spiel").give_back("Blender") == "Du hattest keinen Platz für Blender."
    assert pc.taken() == 1


def test_a_tool_that_was_broken_off_is_answered_by_the_office(pc: Pc) -> None:
    """Ihre Sitzung hörte die Antwort nicht mehr. Dann weckt sie das Büro."""
    with pc.store.changing() as sheet:
        sheet.put(asked(0, "spiel"))
    pc.passes(5)
    assert pc.woken == []
    pc.passes(6)
    assert [name for name, _ in pc.woken] == ["spiel"]


def test_waking_up_for_several() -> None:
    request = asked(0, "spiel", count=2, granted=NOON, stand=Stand.GRANTED)
    assert german(woken(request)).startswith("Du bist dran: 2 Plätze für Blender sind frei.")


def test_a_session_uses_the_tool(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    talk = Talk(tmp_path)
    pc = Pc(tmp_path, blender=1)
    pc.people = {talk.actor.id: Someone()}

    def passes(_seconds: float) -> None:
        pc.now = command_line.now()
        pc.looks()

    monkeypatch.setattr("time.sleep", passes)
    words = talk.reads("platz", programm="blender")
    assert words.startswith("Frei: Starte Blender jetzt.")
    assert f"platz.py {tmp_path} de <Programm> -- <Befehl>" in words.replace('"', "")
    assert talk.reads("platz", programm="Blender", anzahl=0) == (
        "Der Platz für Blender ist zurückgegeben."
    )
    for wrong in (-1, 17):
        assert talk.call("platz", {"programm": "blender", "anzahl": wrong})[1]


# Der Befehl


def test_a_script_waits_starts_and_frees_the_slot(pc: Pc) -> None:
    run = pc.starts("grafik")
    script = Script(pc, lasts=3, code=7)

    def ends_later() -> None:
        if (pc.now - run.started).total_seconds() > 30 and run in pc.runs:
            assert not script.started
            assert pc.waiting() == ["spiel"]
            pc.ends(run)

    pc.meanwhile = ends_later
    script.programs.during = lambda: taken(pc)
    assert script.run() == 7
    assert script.told == ["Wartet auf Blender, Platz 1"]
    assert script.programs.commands == [["blender", "-b", "kran.blend"]]
    assert pc.requests() == {}


def test_a_long_run_keeps_its_slot(pc: Pc) -> None:
    script = Script(pc, lasts=100)
    script.programs.during = lambda: taken(pc)
    assert script.run() == 0
    pc.passes()
    assert pc.taken() == 0


def test_a_script_that_was_killed_holds_no_slot(pc: Pc) -> None:
    with pc.store.changing() as sheet:
        sheet.put(asked(0, "", session="s-spiel", alive=pc.now))
    pc.passes()
    assert pc.taken() == 1
    pc.passes(SILENT.total_seconds() + 1)
    assert (pc.taken(), pc.requests()) == (0, {})


def test_with_a_closed_office_scripts_run_anyway(pc: Pc) -> None:
    pc.is_open = False
    script = Script(pc)
    assert script.run() == 0
    assert script.started
    assert script.told == ["Achtung: Das Büro antwortet nicht. Blender startet ohne Platz."]
    assert pc.requests() == {}


def test_without_a_slot_it_gives_no_sign_of_life(pc: Pc) -> None:
    pc.is_open = False
    script = Script(pc, lasts=4)
    script.programs.during = lambda: none(pc.requests())
    assert script.run() == 0


def test_when_the_office_closes_while_it_waits_it_runs_anyway(pc: Pc) -> None:
    pc.starts("grafik")
    begin = pc.now

    def closes() -> None:
        pc.is_open = (pc.now - begin).total_seconds() < 60

    pc.meanwhile = closes
    script = Script(pc)
    assert script.run() == 0
    assert len(script.told) == 2
    assert script.told[1].startswith("Achtung:")
    assert 60 <= (pc.now - begin).total_seconds() <= 60 + CLOSED + 10


def test_without_the_file_scripts_run_anyway(pc: Pc, tmp_path: Path) -> None:
    (tmp_path / NAME).mkdir()
    pc.is_open = False  # Auch das Büro kommt nicht an sie heran.
    script = Script(pc)
    assert (script.run(), script.started) == (0, True)


def test_when_the_file_breaks_later_the_program_runs_on(
    pc: Pc, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    script = Script(pc, lasts=3)

    def breaks() -> None:
        def changing() -> object:
            raise LineError(sentence("slots.no_command"))

        pc.is_open = False
        monkeypatch.setattr(pc.store, "changing", changing)

    script.programs.during = breaks
    assert script.run() == 0


def test_after_the_computer_slept_it_queues_up_again_where_it_was(pc: Pc) -> None:
    run = pc.starts("grafik")
    slept: list[float] = []

    def sleeps() -> None:
        if (pc.now - run.started).total_seconds() > 20 and not slept:
            slept.append(3600)
            pc.passes(3600)  # Für das Büro war der Befehl so lange still: Er ist beendet.
            pc.asks("tester")
            pc.ends(run)

    pc.meanwhile = sleeps
    script = Script(pc)
    assert script.run() == 0
    assert script.started


def test_more_than_there_are_ends_the_script(pc: Pc) -> None:
    script = Script(pc)
    assert (script.run(many=2), script.started) == (REFUSED, False)
    assert "1 Platz" in script.told[0]


def test_a_command_that_does_not_exist(pc: Pc) -> None:
    script = Script(pc)
    script.programs.missing = True
    assert script.run() == NOT_FOUND
    assert script.told == ["„blender“ lässt sich nicht starten."]
    assert pc.requests() == {}


def test_breaking_off_while_waiting_frees_the_turn(pc: Pc) -> None:
    pc.starts("grafik")

    def breaks_off() -> None:
        if pc.office.lines() and pc.waiting():
            raise KeyboardInterrupt

    pc.meanwhile = breaks_off
    with pytest.raises(KeyboardInterrupt):
        Script(pc).run()
    assert pc.requests() == {}


# Als eigenes Programm


@pytest.fixture
def python_slots(tmp_path: Path) -> Pc:
    """Ein Büro, das bei jedem Warten nachsieht und auf diesem Rechner zählt."""
    pc = Pc(tmp_path / "eigenes", python=1)
    pc.now = command_line.now()
    return pc


def looking(pc: Pc) -> Callable[[float], None]:
    def wait(_seconds: float) -> None:
        pc.now = command_line.now()
        pc.looks()

    return wait


def arguments(*words: str) -> Namespace:
    parser = ArgumentParser()
    platz.describe(parser, german)
    return parser.parse_args(words)


def test_what_runs_inside_gets_its_words_and_its_end(
    python_slots: Pc, tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    code = "import os, sys; print(os.environ['OFFICORAMA_PLATZ'], sys.argv[1:]); sys.exit(5)"
    given = arguments("python", "--anzahl", "1", "--", sys.executable, "-c", code, "--", "ä b")
    own = tmp_path / "eigenes"
    assert platz.carry_out(own, given, german, {}, looking(python_slots)) == 5
    assert capfd.readouterr() == (f"1:Python {['--', 'ä b']}\n", "")


def test_a_script_within_a_script_does_not_wait_for_itself(
    tmp_path: Path, capfd: pytest.CaptureFixture[str]
) -> None:
    inside = {platz.INSIDE: "1:Python"}
    command = ("--", sys.executable, "-c", "print('läuft')")

    def never(_seconds: float) -> None:
        pytest.fail("Es wartet.")

    one, two = (arguments("python", "--anzahl", each, *command) for each in ("1", "2"))
    assert platz.carry_out(tmp_path, one, german, inside, never) == 0
    assert platz.carry_out(tmp_path, two, german, inside, never) == REFUSED
    assert platz.carry_out(tmp_path, arguments("python"), german, {}, never) == REFUSED
    _, errors = capfd.readouterr()
    assert "wartete sonst auf sich selbst" in errors
    assert "Es fehlt, was starten soll" in errors


def test_ctrl_c_ends_it_like_every_command(tmp_path: Path) -> None:
    def breaks_off(_seconds: float) -> None:
        raise KeyboardInterrupt

    given = arguments("python", "--", sys.executable, "-c", "")
    assert platz.carry_out(tmp_path, given, german, {}, breaks_off) == platz.INTERRUPTED


def test_ctrl_c_waits_until_the_program_is_done(monkeypatch: pytest.MonkeyPatch) -> None:
    started = LocalPrograms({}).start([sys.executable, "-c", "import time; time.sleep(0.2)"])
    assert started.wait(0.01) is None
    waits: list[object] = []

    def wait(_process: object, timeout: float | None = None) -> int:
        waits.append(timeout)
        raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(subprocess.Popen, "wait", wait)
        with pytest.raises(KeyboardInterrupt):
            started.wait(1)
    assert waits == [1, None]  # Beendet hat es niemand.
    assert started.wait(10) == 0


@pytest.mark.parametrize("language", ["de", "en"])
def test_it_runs_with_nothing_but_the_standard_library(tmp_path: Path, language: str) -> None:
    """Ohne Büro: nach ein paar Sekunden, mit einer Warnung und ohne Platz."""
    command = [sys.executable, "-I", "-S", platz.__file__, str(tmp_path), language, "blender"]
    done = subprocess.run(
        [*command, "--", sys.executable, "-c", "print('fertig')"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        env=os.environ | {"PYTHONIOENCODING": "utf-8"},
        timeout=60,
        check=False,
    )
    assert (done.returncode, done.stdout) == (0, "fertig\n"), done.stderr
    assert done.stderr.startswith({"de": "Achtung:", "en": "Warning:"}[language])


def test_officorama_platz(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capfd: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    own = command_line.own_folder()
    own.mkdir(parents=True)
    settings = json.dumps({"sprache": "de"})
    (own / "einstellungen.json").write_text(settings, encoding="utf-8")
    monkeypatch.setenv(platz.INSIDE, "1:Blender")
    given = ["platz", "blender", "--", sys.executable, "-c", "print('fertig')"]
    assert command_line.main(given) == 0
    assert capfd.readouterr().out == "fertig\n"


@pytest.mark.parametrize(
    ("words", "many", "started"),
    [
        ("blender -- blender -b a.blend", 1, "blender -b a.blend"),
        ("blender --count 2 -- blender -b a.blend", 2, "blender -b a.blend"),
        ("--anzahl 3 blender -- blender -b a.blend", 3, "blender -b a.blend"),
        ("blender --anzahl=2 -- test --count 9 -- x", 2, "test --count 9 -- x"),
        ("blender blender -b a.blend", 1, "blender -b a.blend"),
        ("godot sh test.sh -- x", 1, "sh test.sh -- x"),
    ],
)
def test_the_count_may_stand_on_either_side(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, words: str, many: int, started: str
) -> None:
    seen: list[tuple[int, str]] = []

    def run(_line: object, _program: str, count: int, command: Sequence[str]) -> int:
        seen.append((count, " ".join(command)))
        return 0

    monkeypatch.setattr(QueueingUp, "run", run)
    assert platz.main([str(tmp_path), "de", *words.split()]) == 0
    assert command_line.main(["platz", *words.split()]) == 0
    assert seen == [(many, started)] * 2


def test_without_slots_there_is_no_tool(tmp_path: Path) -> None:
    desk = Desk(tmp_path)
    tools = ToolDesk(desk.board, desk.office, GAME, german, desk.clock)
    params = {"name": "platz", "arguments": {"programm": "blender"}}
    line = json.dumps({"id": 1, "method": "tools/call", "params": params}).encode()
    assert json.loads(answer(line, tools, german))["result"]["isError"]
