import json
import os
from datetime import UTC, datetime
from pathlib import Path

import pytest

from officorama.sitzungen.adapters import registry_files
from officorama.sitzungen.adapters.registry_files import RegistryFiles
from officorama.sitzungen.domain.session import Status
from tests.unit.language import said


def test_reads_name_status_and_address(tmp_path: Path) -> None:
    entry = {
        "pid": 7,
        "sessionId": "s-1",
        "procStart": "134428314832012745",
        "name": "Grafik",
        "cwd": "E:\\Spiel",
        "status": "busy",
        "messagingSocketPath": "\\\\.\\pipe\\LOCAL\\cc-msg-1",
        "updatedAt": 5,
    }
    (tmp_path / "7.json").write_text(json.dumps(entry), encoding="utf-8")
    [session] = RegistryFiles(tmp_path).sessions()
    assert (session.id, session.pid, session.started) == ("s-1", 7, 134428314832012745)
    assert (session.name, session.folder, session.status) == (
        "Grafik", "E:\\Spiel", Status.BUSY,
    )  # fmt: skip
    assert (session.address, session.updated_ms) == ("\\\\.\\pipe\\LOCAL\\cc-msg-1", 5)


def test_missing_values_are_filled_in(tmp_path: Path) -> None:
    (tmp_path / "7.json").write_text('{"pid": 7, "sessionId": "abcdefghij"}', encoding="utf-8")
    [session] = RegistryFiles(tmp_path).sessions()
    assert (session.name, session.started, session.status) == ("abcdefgh", None, None)
    assert session.unnamed
    assert (session.address, session.updated_ms) == (None, 0)


@pytest.mark.parametrize("written", ["gestern", -5, 10**20, None])
def test_a_time_that_is_none_is_unknown(tmp_path: Path, written: object) -> None:
    entry = {"pid": 7, "sessionId": "s", "updatedAt": written}
    (tmp_path / "7.json").write_text(json.dumps(entry), encoding="utf-8")
    [session] = RegistryFiles(tmp_path).sessions()
    assert session.updated_ms == 0


def test_broken_files_and_keys_are_skipped(tmp_path: Path) -> None:
    (tmp_path / "1.json").write_text("{", encoding="utf-8")
    (tmp_path / "2.json").write_text("[]", encoding="utf-8")
    (tmp_path / "3.json").write_text('{"pid": "x"}', encoding="utf-8")
    (tmp_path / "7.geheim.key").write_text('{"pid": 7, "sessionId": "s"}', encoding="utf-8")
    assert RegistryFiles(tmp_path).sessions() == []


def test_missing_folder_means_no_sessions(tmp_path: Path) -> None:
    registry = RegistryFiles(tmp_path / "fehlt")
    assert (registry.sessions(), said(registry.hint())) == ([], "Sitzungsliste nicht gefunden")


@pytest.mark.parametrize(
    ("written", "status"),
    [
        ("idle", Status.IDLE),
        ("waiting", Status.WAITING),
        ("shell", Status.SHELL),
        ("etwas ganz Neues", Status.BUSY),
        (7, Status.BUSY),
        ({"art": "busy"}, Status.BUSY),
        (["busy"], Status.BUSY),
    ],
)
def test_an_unknown_status_counts_as_busy(tmp_path: Path, written: object, status: Status) -> None:
    entry = {"pid": 7, "sessionId": "s", "status": written, "waitingFor": "input needed"}
    (tmp_path / "7.json").write_text(json.dumps(entry), encoding="utf-8")
    [session] = RegistryFiles(tmp_path).sessions()
    assert (session.status, session.waiting_for) == (status, "input needed")


def test_entries_nobody_understands_are_reported(tmp_path: Path) -> None:
    registry = RegistryFiles(tmp_path)
    assert (registry.sessions(), registry.hint()) == ([], None)
    (tmp_path / "1.json").write_text('{"prozess": 1}', encoding="utf-8")
    assert registry.sessions() == []
    assert said(registry.hint()) == "Sitzungsliste hat Einträge, aber keiner ist verständlich"
    (tmp_path / "2.json").write_text('{"pid": 2, "sessionId": "s"}', encoding="utf-8")
    assert len(registry.sessions()) == 1
    assert registry.hint() is None


def test_whose_entry_nobody_understands_is_in_the_name_of_the_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = RegistryFiles(tmp_path)
    (tmp_path / "1.json").write_text("{", encoding="utf-8")
    os.utime(tmp_path / "1.json", (60, 60))
    (tmp_path / "2.json").write_text('{"pid": 2, "sessionId": "s"}', encoding="utf-8")
    (tmp_path / "liste.json").write_text("{", encoding="utf-8")
    registry.sessions()
    assert registry.unclear() == {1: datetime(1970, 1, 1, 0, 1, tzinfo=UTC)}
    # Sie verschwindet, bevor wir nachsehen, wann sie geschrieben wurde.
    (tmp_path / "2.json").write_text("{", encoding="utf-8")

    def gone(path: Path) -> None:
        path.unlink()

    monkeypatch.setattr(registry_files, "_read", gone)
    registry.sessions()
    assert registry.unclear() == {1: None, 2: None}
