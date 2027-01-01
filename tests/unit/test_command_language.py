"""Jeder Befehl in beiden Sprachen, von der Zeile bis zur Ausgabe (ADR 0024).

Die Sprache steht wie beim Nutzer in `einstellungen.json`. Auf Deutsch steht hier wörtlich, was die
Befehle schon sagten, als sie nur Deutsch konnten.
"""

import json
import sys
from datetime import timedelta
from pathlib import Path

import pytest

from officorama import __main__ as command_line
from officorama.last.application.meter import Measurement
from officorama.last.application.table import table
from officorama.last.domain.godot import Godot, GodotRun, Queue
from officorama.last.domain.processes import ENDED, Memory, Owner
from officorama.last.domain.programs import HELPERS, NAMELESS
from officorama.last.domain.usage import MORE, OTHERS, Load, Program, Row, Usage
from officorama.shared.language import Language, speaking
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.application.backstage import Backstage
from officorama.verlauf.adapters.history_file import NAME, HistoryFile
from officorama.verlauf.ports.storage import Round
from tests.claude import BEGIN, FakeClaude
from tests.unit.terminals import FakeTerminals

DE, EN = Language.GERMAN, Language.ENGLISH
GOLDEN = Path(__file__).parents[1] / "golden"
COMMANDS = ("", "messen", "weiter", "fenster", "start", "pruefen")
MIB = 1024 * 1024
FROM, TO = "2026-12-28T11:00:00+01:00", "2026-12-28T12:00:00+01:00"


class Pc:
    """Ein leeres Zuhause und ein Projekt, in dem der Nutzer gerade steht."""

    def __init__(self, home: Path) -> None:
        self.own = home / "Local" / "Officorama"
        self.own.mkdir(parents=True)
        self.project = home / "Mein Spiel"
        self.project.mkdir()
        (home / ".claude").mkdir()
        claude = FakeClaude(home / ".claude")
        spiel = claude.session("s-1", "Spiel", str(self.project))
        claude.now = BEGIN + timedelta(minutes=70)
        spiel.calls("c", "Read")

    def speaks(self, language: Language) -> None:
        settings = json.dumps({"sprache": language.value})
        (self.own / "einstellungen.json").write_text(settings, encoding="utf-8")


@pytest.fixture
def pc(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Pc:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    monkeypatch.setenv("COLUMNS", "100")
    monkeypatch.setenv("NO_COLOR", "1")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(command_line, "WindowsTerminals", FakeTerminals)
    pc = Pc(tmp_path)
    monkeypatch.chdir(pc.project)
    return pc


def refused(capsys: pytest.CaptureFixture[str], *arguments: str) -> str:
    """Der Satz hinter „error: “."""
    with pytest.raises(SystemExit) as end:
        command_line.main(arguments)
    assert end.value.code == 2
    return capsys.readouterr().err.partition("error: ")[2].rstrip("\n")


@pytest.mark.parametrize("language", Language)
def test_the_help_of_every_command(
    pc: Pc, capsys: pytest.CaptureFixture[str], language: Language
) -> None:
    pc.speaks(language)
    shown = ""
    for command in COMMANDS:
        arguments = [*([command] if command else []), "--help"]
        with pytest.raises(SystemExit) as end:
            command_line.main(arguments)
        assert end.value.code == 0
        shown += f"## {' '.join(arguments)}\n{capsys.readouterr().out}"
    assert shown == (GOLDEN / f"hilfe.{language}.txt").read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("system", "words"),
    [("de_AT", "das Büro starten"), ("fr_FR", "start the office"), ("", "start")],
)
@pytest.mark.usefixtures("pc")
def test_before_the_first_choice_windows_decides(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], system: str, words: str
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(command_line, "windows_language", lambda: system)
    with pytest.raises(SystemExit):
        command_line.main(["--help"])
    assert words in capsys.readouterr().out


HEAD = "{:<36}   CPU %   RAM MB   GPU %  VRAM MB  {}"


def row(name: str, cpu: float, ram: int, programs: str) -> str:
    return f"{name:<36}   {cpu:>5.1f}      {ram}     0.0        0  {programs}"


@pytest.mark.parametrize(
    ("language", "lines"),
    [
        (
            DE,
            [
                HEAD.format("Session", "Programme"),
                row("Unbekannte Session 0a1b2c3d", 30, 200, "Hilfsprogramme"),
                row("Grafik (beendet)", 20, 200, "Ohne Namen, Godot"),
                row("Übriges", 50, 400, "Weitere Programme"),
                row("Rechner", 100, 900, "von 32000 MB RAM und 12000 MB VRAM"),
                "Godot-Plätze: 1 Grafik (beendet), 2 ohne Session, jemand wartet auf einen Platz",
            ],
        ),
        (
            EN,
            [
                HEAD.format("Session", "Programs"),
                row("Unknown session 0a1b2c3d", 30, 200, "Helper programs"),
                row("Grafik (ended)", 20, 200, "No name, Godot"),
                row("Everything else", 50, 400, "More programs"),
                row("Computer", 100, 900, "of 32000 MB RAM and 12000 MB VRAM"),
                "Godot slots: 1 Grafik (ended), 2 without a session, someone is waiting for a slot",
            ],
        ),
    ],
)
def test_measuring(
    pc: Pc,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    language: Language,
    lines: list[str],
) -> None:
    def program(name: str, cpu: float, ram: int) -> Program:
        return Program(name, 1, Load(cpu, ram * MIB))

    gone = Owner("s-1", f"Grafik{ENDED}", "")
    rows = (
        Row(gone.name, gone, (program(NAMELESS, 20, 100), program("Godot", 0, 100))),
        Row(
            "Unbekannte Session 0a1b2c3d",
            Owner("0a1b2c3d-4", "Unbekannte Session 0a1b2c3d", ""),
            (program(HELPERS, 30, 200),),
        ),
        Row(OTHERS, None, (program(MORE, 50, 400),)),
    )
    memory = Memory(900 * MIB, 32000 * MIB, 0, 12000 * MIB)
    godot = Godot(((GodotRun(1, 8), gone), (GodotRun(2, 9), None)), Queue.ONE)
    measured = Measurement(Usage(Load(100, 900 * MIB), memory, rows), godot)

    class Meter:
        def measure(self) -> Measurement:
            return measured

    pc.speaks(language)
    monkeypatch.setattr(command_line, "open_meter", Meter)
    assert command_line.main(["messen"]) == 0
    assert capsys.readouterr().out.splitlines() == lines


def test_a_free_place_and_both_places() -> None:
    usage = Usage(Load(), Memory(0, 0, 0, 0), ())
    measured = Measurement(usage, Godot(((GodotRun(1, 8), None),), Queue.BOTH))
    last = {each: table(measured, speaking(each)).splitlines()[-1] for each in Language}
    assert last == {
        DE: "Godot-Plätze: 1 ohne Session, 2 frei, jemand wartet auf beide Plätze",
        EN: "Godot slots: 1 without a session, 2 free, someone is waiting for both slots",
    }


@pytest.mark.parametrize(
    ("language", "nobody", "released", "still"),
    [
        (
            DE,
            "Niemand war auf Hold.\n",
            "Hold gelöst: 1\n",
            "Noch angehalten: 1. Versuch es gleich noch einmal.\n",
        ),
        (EN, "Nobody was on hold.\n", "Resumed: 1\n", "Still on hold: 1. Try again in a moment.\n"),
    ],
)
def test_going_on(
    pc: Pc,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    language: Language,
    nobody: str,
    released: str,
    still: str,
) -> None:
    pc.speaks(language)
    assert command_line.main(["weiter"]) == 0
    assert capsys.readouterr().out == nobody
    starts = [command_line.open_steering().prepare({}) for _ in range(2)]
    for start in starts:
        command_line.mailboxes().hold(start.mailbox)
    release = MailboxFolders.release

    def stuck(self: MailboxFolders, mailbox: str) -> None:
        if mailbox == starts[0].mailbox:
            raise PermissionError
        release(self, mailbox)

    monkeypatch.setattr(MailboxFolders, "release", stuck)
    assert command_line.main(["weiter"]) == 1
    assert capsys.readouterr() == (released, still)


@pytest.mark.parametrize(
    ("language", "elsewhere", "none", "two"),
    [
        (
            DE,
            "Terminals im Hintergrund gibt es nur unter Windows.",
            "Kein Terminal ist versteckt.\n",
            "2 Terminals sind wieder zu sehen.\n",
        ),
        (
            EN,
            "Terminals in the background exist only on Windows.",
            "No terminal is hidden.\n",
            "2 terminals are visible again.\n",
        ),
    ],
)
def test_showing_every_window(
    pc: Pc,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    language: Language,
    elsewhere: str,
    none: str,
    two: str,
) -> None:
    pc.speaks(language)
    assert refused(capsys, "fenster") == elsewhere
    monkeypatch.setattr(sys, "platform", "win32")
    assert command_line.main(["fenster"]) == 0
    assert capsys.readouterr().out == none
    monkeypatch.setattr(Backstage, "show_all", lambda _backstage: 2)  # pyright: ignore[reportUnknownArgumentType, reportUnknownLambdaType]
    assert command_line.main(["fenster"]) == 0
    assert capsys.readouterr().out == two


@pytest.mark.parametrize(
    ("arguments", "german", "english"),
    [
        (
            ("start", "--zeit", "5"),
            "--zeit braucht --vorfuehrung und eine Sekunde ab 0",
            "--zeit needs --vorfuehrung and a second from 0",
        ),
        (
            ("start", "--ohne-board"),
            "--ohne-board braucht --vorfuehrung",
            "--ohne-board needs --vorfuehrung",
        ),
        (
            ("start", "--fenster"),
            "--fenster gibt es nur unter Windows",
            "--fenster exists only on Windows",
        ),
        (("pruefen",), "--von fehlt", "--von is missing"),
        (
            ("pruefen", "--von", TO, "--bis", FROM),
            "--von muss vor --bis liegen",
            "--von must be before --bis",
        ),
        (
            ("pruefen", "--von", FROM, "--bis", TO, "--vergleich", FROM),
            "der Zeitraum für --vergleich muss ganz vor --von liegen",
            "the period for --vergleich must lie entirely before --von",
        ),
        (
            ("pruefen", "--von", "gestern"),
            "argument --von: „gestern“ ist keine Zeit wie 2026-12-28 oder 2026-12-28T14:30",
            "argument --von: “gestern” is not a time like 2026-12-28 or 2026-12-28T14:30",
        ),
        (
            ("pruefen", "--von", FROM, "--ordner", "fehlt"),
            "den Ordner fehlt gibt es nicht",
            "the folder fehlt does not exist",
        ),
    ],
)
def test_what_does_not_work(
    pc: Pc,
    capsys: pytest.CaptureFixture[str],
    arguments: tuple[str, ...],
    german: str,
    english: str,
) -> None:
    for language, words in ((DE, german), (EN, english)):
        pc.speaks(language)
        assert refused(capsys, *arguments) == words


def test_examining(pc: Pc, capsysbinary: pytest.CaptureFixture[bytes]) -> None:
    def printed(*arguments: str) -> str:
        assert command_line.main(["pruefen", *arguments]) == 0
        return capsysbinary.readouterr().out.decode("utf-8")

    period = ("--von", FROM, "--bis", TO)
    pc.speaks(EN)
    assert "> Missing: commits and shared files. Reason: " in printed(*period)
    assert printed(*period, "--vergleich").startswith("# Before and after\n")
    assert json.loads(printed(*period, "--json"))["zahlen"]["aufrufe"]["titel"] == "Tool calls"
    assert printed("--runden") == (
        "No round stored yet. The office does it at every meeting, for the first time at the "
        "second one it sees.\n"
    )
    pc.speaks(DE)
    kept = printed(*period, "--json")
    HistoryFile(pc.own).keep(Round(str(pc.project), 4, BEGIN, BEGIN + timedelta(hours=2), kept))
    assert "| Aufrufe von Werkzeugen |" in printed("--runden")
    pc.speaks(EN)
    assert "| Tool calls |" in printed("--runden")
    [again] = json.loads(printed("--runden", "--json"))
    assert again["zahlen"]["aufrufe"]["titel"] == "Tool calls"


def test_a_broken_history_says_so_in_both_languages(
    pc: Pc, capsys: pytest.CaptureFixture[str]
) -> None:
    (pc.own / NAME).write_bytes(b"kaputt" * 100)
    said = set[str]()
    for language in Language:
        pc.speaks(language)
        said.add(refused(capsys, "pruefen", "--runden"))
    assert len(said) == 2
