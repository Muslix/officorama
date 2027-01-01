"""Was Hook und Büro tun, wenn eine Datei fehlt, gesperrt ist oder nicht von ihnen stammt."""

import io
import json
import os
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pytest

from officorama.steuerung.adapters import hook
from officorama.steuerung.adapters.mailbox_folders import SHOWN, MailboxFolders
from officorama.steuerung.domain.inquiry import AnsweredError
from officorama.steuerung.domain.post import NotSteerableError, UnknownLetterError

NOW = datetime(2026, 12, 28, 9, tzinfo=UTC)


class DeadEnd(io.BytesIO):
    """Niemand hört mehr zu."""

    def write(self, _data: object, /) -> int:
        raise BrokenPipeError


@pytest.fixture
def folders(tmp_path: Path) -> MailboxFolders:
    folders = MailboxFolders(tmp_path)
    folders.create("k-1", "geheim", {})
    return folders


@pytest.fixture
def folder(folders: MailboxFolders, tmp_path: Path) -> Path:
    assert folders.all()
    return tmp_path / "k-1"


def after_tool(folder: Path, stdout: io.BytesIO | None = None, given: bytes | None = None) -> str:
    about = {"hook_event_name": "PostToolUse", "session_id": "s-1"}
    out = stdout or io.BytesIO()
    data = json.dumps(about).encode() if given is None else given
    assert hook.main(["melden", str(folder)], io.BytesIO(data), out, io.BytesIO()) == 0
    said = out.getvalue()
    return json.loads(said)["hookSpecificOutput"]["additionalContext"] if said else ""


def waiting(folders: MailboxFolders) -> list[str]:
    return [each.text for each in folders.all()[0].letters if each.delivered is None]


@pytest.mark.parametrize("given", [b"", b"kaputt", b"[]", b"{}", b"\xff"])
def test_an_unknown_input_stops_nobody(folder: Path, given: bytes) -> None:
    assert after_tool(folder, given=given) == ""


def test_an_unknown_notification_is_no_question(folders: MailboxFolders, folder: Path) -> None:
    about = {"hook_event_name": "Notification", "session_id": "s-1", "notification_type": "neu"}
    assert after_tool(folder, given=json.dumps(about).encode()) == ""
    assert folders.all()[0].asks is None


def test_without_the_folder_for_messages_there_are_none(
    folders: MailboxFolders, folder: Path
) -> None:
    (folder / hook.WAITING).rmdir()
    assert after_tool(folder) == ""
    assert folders.all()[0].letters == ()


def test_what_could_not_be_said_waits_for_the_next_time(
    folders: MailboxFolders, folder: Path
) -> None:
    folders.write("k-1", "eins", NOW)
    folders.write("k-1", "zwei", NOW)
    assert after_tool(folder, DeadEnd()) == ""
    assert waiting(folders) == ["eins", "zwei"]
    assert after_tool(folder) == "[Büro geheim] eins\n\n[Büro geheim] zwei"


def test_without_the_password_nothing_is_delivered(folders: MailboxFolders, folder: Path) -> None:
    folders.write("k-1", "eins", NOW)
    (folder / hook.PASSWORD).unlink()
    assert after_tool(folder) == ""
    assert waiting(folders) == ["eins"]


def test_only_one_delivers_at_a_time(folders: MailboxFolders, folder: Path) -> None:
    folders.write("k-1", "eins", NOW)
    inside: list[str] = []

    def second(_text: str) -> None:
        folders.write("k-1", "zwei", NOW)
        inside.append(after_tool(folder))

    assert hook.deliver(str(folder), second)
    assert inside == [""]
    assert after_tool(folder) == "[Büro geheim] zwei"


def test_nobody_overtakes_a_locked_message(folders: MailboxFolders, folder: Path) -> None:
    first = folders.write("k-1", "eins", NOW)
    folders.write("k-1", "zwei", NOW)
    (folder / hook.DELIVERED / f"{first}.txt").mkdir()  # So lässt sie sich nicht umbenennen.
    assert after_tool(folder) == ""
    (folder / hook.DELIVERED / f"{first}.txt").rmdir()
    assert after_tool(folder) == "[Büro geheim] eins\n\n[Büro geheim] zwei"


def test_withdrawn_in_the_very_moment_of_delivery(
    folders: MailboxFolders, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    first = folders.write("k-1", "eins", NOW)
    folders.write("k-1", "zwei", NOW)
    names = os.listdir(folder / hook.WAITING)
    folders.withdraw("k-1", first)

    def listed_before(_path: str) -> list[str]:
        return names

    monkeypatch.setattr(os, "listdir", listed_before)
    assert after_tool(folder) == "[Büro geheim] zwei"


def test_the_time_of_delivery_is_not_worth_a_failure(
    folders: MailboxFolders, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(_path: str) -> None:
        raise PermissionError

    monkeypatch.setattr(os, "utime", refuse)
    folders.write("k-1", "eins", NOW)
    assert after_tool(folder) == "[Büro geheim] eins"


def test_a_watcher_outlasts_a_locked_file(
    folders: MailboxFolders, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ohne ihn bliebe eine Nachricht liegen, bis der Nutzer im Terminal etwas eingibt."""
    folders.write("k-1", "eins", NOW)
    read: Callable[..., str] = getattr(hook, "_read")  # noqa: B009 (nur der Test greift hinein)
    refusals = ["einmal", "noch einmal"]

    def locked_at_first(folder: str, *name: str) -> str:
        if name == ("wache",) and refusals:
            refusals.pop()
            raise PermissionError
        return read(folder, *name)

    monkeypatch.setattr(hook, "_read", locked_at_first)
    given = json.dumps({"hook_event_name": "Stop", "session_id": "s-1"}).encode()
    err = io.BytesIO()
    assert hook.main(["wachen", str(folder)], io.BytesIO(given), io.BytesIO(), err) == 2
    assert (err.getvalue().decode(), refusals) == ("[Büro geheim] eins", [])


def test_the_office_shows_the_last_ones_and_all_that_wait(
    folders: MailboxFolders, folder: Path
) -> None:
    for number in range(SHOWN + 3):
        folders.write("k-1", f"alt {number}", NOW)
        assert after_tool(folder)
    ids = [folders.write("k-1", f"neu {number}", NOW) for number in range(2)]
    letters = folders.all()[0].letters
    assert [letter.text for letter in letters] == [
        *(f"alt {number}" for number in range(3, SHOWN + 3)), "neu 0", "neu 1",
    ]  # fmt: skip
    assert [letter.id for letter in letters[-2:]] == ids
    assert {letter.written for letter in letters} == {NOW}
    assert folders.all()[0].letters == letters


def test_what_is_not_ours_is_left_alone(
    folders: MailboxFolders, folder: Path, tmp_path: Path
) -> None:
    (tmp_path / "notiz.txt").write_text("liegt nur hier", encoding="utf-8")
    (folder / hook.WAITING / "desktop.ini").write_text("fremd", encoding="utf-8")
    [mailbox] = folders.all()
    assert mailbox.letters == ()
    folders.write("k-1", "eins", NOW)
    assert waiting(folders) == ["eins"]


def test_hold_and_release_may_be_pressed_twice(folders: MailboxFolders) -> None:
    folders.hold("k-1")
    since = folders.all()[0].hold
    folders.hold("k-1")
    assert since
    assert folders.all()[0].hold == since
    folders.release("k-1")
    folders.release("k-1")
    assert folders.all()[0].hold is None


def test_the_first_answer_to_an_inquiry_counts(folders: MailboxFolders, folder: Path) -> None:
    folders.answer("k-1", "f-1", {"Rot?": "Ja"})
    with pytest.raises(AnsweredError):
        folders.answer("k-1", "f-1", {"Rot?": "Nein"})
    assert json.loads((folder / hook.REPLY).read_text(encoding="utf-8"))["answers"] == {
        "Rot?": "Ja"
    }
    folders.answer("k-1", "f-2", {"Rot?": "Nein"})
    folders.answer("k-1", "f-1", {"Rot?": "Ja"})


def test_an_inquiry_outlasts_a_locked_file(
    folders: MailboxFolders, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Sonst nähme ein Blick des Büros im falschen Augenblick dem Nutzer die Antwort weg."""
    read: Callable[..., str] = getattr(hook, "_read")  # noqa: B009 (nur der Test greift hinein)
    refusals = ["einmal", "noch einmal"]

    def locked_at_first(place: str, *name: str) -> str:
        if name == (hook.INQUIRY,):
            if refusals:
                refusals.pop()
                raise PermissionError
            if inquiry := folders.inquiry("k-1"):
                folders.answer("k-1", inquiry.id, {"Rot?": "Ja"})
        return read(place, *name)

    monkeypatch.setattr(hook, "_read", locked_at_first)
    asked = {"questions": [{"question": "Rot?", "options": [{"label": "Ja"}]}]}
    given = json.dumps({"tool_name": hook.ASKING, "tool_input": asked}).encode()
    out = io.BytesIO()
    assert hook.main([hook.ASK, str(folder)], io.BytesIO(given), out, io.BytesIO()) == 0
    decision = json.loads(out.getvalue())["hookSpecificOutput"]["decision"]
    assert decision["updatedInput"]["answers"] == {"Rot?": "Ja"}
    assert refusals == []
    assert folders.inquiry("k-1") is None


def test_a_mailbox_that_is_gone_says_so(folders: MailboxFolders, folder: Path) -> None:
    letter = folders.write("k-1", "eins", NOW)
    folders.remove("k-1")
    assert not folder.exists()
    assert folders.all() == ()
    with pytest.raises(NotSteerableError):
        folders.write("k-1", "zwei", NOW)
    with pytest.raises(NotSteerableError):
        folders.hold("k-1")
    folders.release("k-1")
    with pytest.raises(NotSteerableError):
        folders.inquiry("k-1")
    with pytest.raises(NotSteerableError):
        folders.answer("k-1", "f-1", {"Rot?": "Ja"})
    with pytest.raises(UnknownLetterError):
        folders.withdraw("k-1", letter)
    assert not folder.exists()


@pytest.mark.parametrize("letter", ["", "000009-1", "../../k-1/kennwort", "..\\hold"])
def test_only_a_letter_can_be_withdrawn(folders: MailboxFolders, letter: str) -> None:
    with pytest.raises(UnknownLetterError):
        folders.withdraw("k-1", letter)


def test_without_any_start_there_are_no_mailboxes(tmp_path: Path) -> None:
    assert MailboxFolders(tmp_path / "post").all() == ()


def test_every_delivered_letter_counts_not_only_the_ones_shown(
    folders: MailboxFolders, tmp_path: Path
) -> None:
    written = [folders.write("k-1", f"Hinweis {number}", NOW, quiet=True) for number in range(9)]
    assert not any(folders.is_delivered("k-1", each) for each in written)
    folder = tmp_path / "k-1"
    for each in written:
        (folder / hook.WAITING / f"{each}.txt").rename(folder / hook.DELIVERED / f"{each}.txt")
    [box] = folders.all()
    assert len(box.letters) == SHOWN
    assert all(folders.is_delivered("k-1", each) for each in written)
    assert not folders.is_delivered("weg", written[0])
