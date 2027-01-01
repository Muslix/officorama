"""`officorama pruefen` von der Zeile bis zur Ausgabe, mit erfundenen Protokollen."""

import json
import threading
from datetime import timedelta
from pathlib import Path

import pytest

from officorama import __main__ as command_line
from officorama.verlauf.adapters.history_file import NAME, HistoryFile
from officorama.verlauf.ports.storage import Round
from tests.claude import BEGIN, FakeClaude

pytestmark = pytest.mark.usefixtures("german_pc")


class Pc:
    def __init__(self, home: Path) -> None:
        self.own = home / "Local" / "Officorama"
        self.project = home / "Mein Spiel"
        self.project.mkdir()
        (home / ".claude").mkdir()
        claude = FakeClaude(home / ".claude")
        spiel = claude.session("s-1", "Spiel", str(self.project))
        for minute in (10, 70, 80):
            claude.now = BEGIN + timedelta(minutes=minute)
            spiel.calls(f"c-{minute}", "Read")
            spiel.sends(f"n-{minute}", "Grafik", f"Der Platz ist frei: {minute}")


@pytest.fixture
def pc(german_pc: None, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Pc:
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    pc = Pc(tmp_path)
    monkeypatch.chdir(pc.project)
    return pc


def printed(capsysbinary: pytest.CaptureFixture[bytes], *arguments: str) -> str:
    assert command_line.main(["pruefen", *arguments]) == 0
    return capsysbinary.readouterr().out.decode("utf-8")


def calls(report: dict[str, dict[str, dict[str, object]]]) -> object:
    return report["zahlen"]["aufrufe"]["wert"]


FROM = "2026-12-28T11:00:00+01:00"
TO = "2026-12-28T12:00:00+01:00"


def test_a_report(pc: Pc, capsysbinary: pytest.CaptureFixture[bytes]) -> None:
    text = printed(capsysbinary, "--von", FROM, "--bis", TO, "--wort", "Platz")
    assert text.startswith("# ")
    assert "Spiel → Grafik" in text
    assert "der Ordner hat kein Git" in text
    data = json.loads(printed(capsysbinary, "--von", FROM, "--bis", TO, "--json"))
    assert calls(data) == 4
    assert data["projekt"] == str(pc.project)
    assert not pc.own.exists()  # Wer nur liest, legt nichts an.


def test_a_folder_may_be_given_by_a_detour(
    pc: Pc, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    folder = str(Path("..") / pc.project.name)
    period = ("--von", FROM, "--bis", TO, "--json")
    data = json.loads(printed(capsysbinary, *period, "--ordner", folder))
    assert (data["projekt"], calls(data)) == (str(pc.project), 4)


def test_the_end_is_now_unless_given(pc: Pc, capsysbinary: pytest.CaptureFixture[bytes]) -> None:
    folder = ("--ordner", str(pc.project))
    data = json.loads(printed(capsysbinary, "--von", "2026-12-01", "--json", *folder))
    assert data["von"].startswith("2026-12-01T00:00:00")
    assert data["bis"] > data["von"]


@pytest.mark.usefixtures("pc")
@pytest.mark.parametrize(
    ("since", "before"), [([], 2), (["2026-12-28T10:05:00+01:00"], 0), ([FROM], None)]
)
def test_a_comparison(
    since: list[str], before: int | None, capsysbinary: pytest.CaptureFixture[bytes]
) -> None:
    given = ["--von", FROM, "--bis", TO, "--vergleich", *since]
    if before is None:
        with pytest.raises(SystemExit):
            command_line.main(["pruefen", *given])
        assert "ganz vor --von" in capsysbinary.readouterr().err.decode("utf-8")
        return
    if before == 0:
        with pytest.raises(SystemExit):  # 10:05 bis 11:05 reicht in den Zeitraum hinein.
            command_line.main(["pruefen", *given])
        since = ["2026-12-28T08:00:00+01:00"]
        given = ["--von", FROM, "--bis", TO, "--vergleich", *since]
    data = json.loads(printed(capsysbinary, *given, "--json"))
    assert calls(data["vorher"]) == before
    assert calls(data["nachher"]) == 4
    assert "Vorher" in printed(capsysbinary, *given)


def test_the_kept_rounds(pc: Pc, capsysbinary: pytest.CaptureFixture[bytes]) -> None:
    assert "Noch keine Runde" in printed(capsysbinary, "--runden")
    report = printed(capsysbinary, "--von", FROM, "--bis", TO, "--json")
    HistoryFile(pc.own).keep(Round(str(pc.project), 4, BEGIN, BEGIN + timedelta(hours=2), report))
    assert "Runde 4" in printed(capsysbinary, "--runden")
    [kept] = json.loads(printed(capsysbinary, "--runden", "--json"))
    assert calls(kept) == 4
    (pc.own / NAME).write_bytes(b"kaputt" * 100)
    with pytest.raises(SystemExit):
        command_line.main(["pruefen", "--runden"])


@pytest.mark.usefixtures("pc")
@pytest.mark.parametrize(
    ("arguments", "words"),
    [
        ([], "--von fehlt"),
        (["--von", TO, "--bis", FROM], "--von muss vor --bis liegen"),
        (["--von", "gestern"], "„gestern“ ist keine Zeit"),
        (["--von", FROM, "--ordner", "gibt-es-nicht"], "gibt es nicht"),
    ],
)
def test_what_does_not_work(
    arguments: list[str], words: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit):
        command_line.main(["pruefen", *arguments])
    assert words in capsys.readouterr().err


def test_own_files_live_in_the_home_folder_elsewhere(
    pc: Pc, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert command_line.own_folder() == pc.own
    monkeypatch.delenv("LOCALAPPDATA")
    assert command_line.own_folder() == Path.home() / ".local" / "share" / "Officorama"


def test_the_office_counts_a_round_beside_its_work(pc: Pc, monkeypatch: pytest.MonkeyPatch) -> None:
    done = threading.Event()

    def aside(action: object) -> None:
        assert callable(action)
        action()
        done.set()

    monkeypatch.setattr(command_line, "aside", aside)
    witness = command_line.witness()
    project = str(pc.project)
    witness._rounds.see(project, 3, BEGIN)  # pyright: ignore[reportPrivateUsage]
    witness._rounds.see(project, 4, BEGIN + timedelta(hours=1))  # pyright: ignore[reportPrivateUsage]
    assert done.is_set()
    [_, fourth] = HistoryFile(pc.own).rounds(project)
    assert fourth.numbers
    assert calls(json.loads(fourth.numbers)) == 2


def test_aside_does_not_hold_up_the_end() -> None:
    names: list[tuple[str, bool]] = []
    done = threading.Event()

    def action() -> None:
        thread = threading.current_thread()
        names.append((thread.name, thread.daemon))
        done.set()

    command_line.aside(action)
    assert done.wait(5)
    assert names == [("runde", True)]
