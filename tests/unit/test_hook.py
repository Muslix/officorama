"""Briefkasten und Hook zusammen, von beiden Seiten: das Büro schreibt, die Sitzung meldet sich.

Jeder Ablauf läuft zweimal, einmal mit dem echten Skript als eigenem Prozess. So auch im CI-Job
`windows`.
"""

import io
import shutil
import subprocess
import sys
import time
from collections.abc import Generator, Sequence
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from typing import BinaryIO

import pytest

from officorama.steuerung.adapters import hook, hook_file
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.application.steering import Steering
from officorama.steuerung.domain.inquiry import AnsweredError, Inquiry, Reply
from officorama.steuerung.domain.post import Asks, DeliveredError, Mailbox, introduction
from tests.terminal import (
    PATIENCE,
    Answer,
    Runner,
    Terminal,
    as_process,
    as_thread,
    context,
    eventually,
)
from tests.unit.post import FakeEnclosures

BOTH = pytest.mark.parametrize("runner", [as_process, as_thread])
COLOUR: dict[str, object] = {
    "question": "Soll der Leuchtturm „rot“ oder weiß werden?",
    "header": "Farbe",
    "options": [
        {"label": "Rot", "description": "Von Weitem zu sehen"},
        {"label": "Weiß", "description": "Passt zu den Häusern"},
    ],
    "multiSelect": False,
}
LAMPS: dict[str, object] = {
    "question": "Wo sollen Lampen hin? 🚀",
    "header": "Lampen",
    "options": [{"label": name, "description": ""} for name in ("Tür", "Treppe", "Dach")],
    "multiSelect": True,
}
TICK = timedelta(milliseconds=100)
"""So weit darf eine Dateizeit hinter der Uhr liegen: Ältere Linux-Kernel runden sie ab."""


class Desk:
    """Ein Briefkasten mit seiner Sitzung."""

    def __init__(self, root: Path, runner: Runner) -> None:
        self.folders = MailboxFolders(root / "Büro mit Leerzeichen" / "post")
        project = root / "projekt"
        project.mkdir()
        # Ein Modul aus dem Projekt darf sich nie vor das von Python drängen.
        (project / "json.py").write_text("raise SystemExit(2)", encoding="utf-8")
        settings = self.folders.create("k-1", "geheim", {})
        self.folder = settings.parent
        self.claude = Terminal(settings, runner, project)

    def writes(self, text: str) -> str:
        return self.folders.write("k-1", text, datetime.now(UTC))

    def hints(self, text: str) -> str:
        return self.folders.write("k-1", text, datetime.now(UTC), quiet=True)

    def holds(self) -> None:
        self.folders.hold("k-1")

    def releases(self) -> None:
        self.folders.release("k-1")

    def settles(self) -> None:
        """Wartet, bis sich alle Wächter eingetragen haben und nur noch einer da ist."""
        entry = self.folder / "wache"
        eventually(lambda: entry.exists() and entry.read_text(encoding="utf-8"))
        eventually(lambda: [each.done() for each in self.claude.watchers].count(False) == 1)

    @property
    def mailbox(self) -> Mailbox:
        [mailbox] = self.folders.all()
        return mailbox

    @property
    def inquiry(self) -> Inquiry | None:
        """Was das Büro sieht. Es liest jedes Mal, als hätte es eben erst begonnen."""
        return MailboxFolders(self.folder.parent).all()[0].inquiry

    def shows(self) -> Inquiry:
        """Wartet, bis die Rückfrage im Büro steht."""
        eventually(lambda: self.inquiry)
        inquiry = self.inquiry
        assert inquiry
        return inquiry

    def answers(self, inquiry: Inquiry, *replies: Reply) -> None:
        """Der Nutzer antwortet im Büro."""
        steering = Steering(self.folders, FakeEnclosures(), lambda: datetime.now(UTC), str)
        steering.answer("k-1", inquiry.id, replies)

    @property
    def waiting(self) -> list[str]:
        return [letter.text for letter in self.mailbox.letters if letter.delivered is None]


def a_while() -> None:
    """So lange, dass jeder Hook längst etwas gemerkt hätte."""
    time.sleep(4 * hook.LOOK_AGAIN)


@pytest.fixture
def desk(tmp_path: Path, runner: Runner, monkeypatch: pytest.MonkeyPatch) -> Generator[Desk]:
    if runner is as_thread:  # Der eigene Prozess behält sein wirkliches Tempo.
        monkeypatch.setattr(hook, "LOOK_AGAIN", 0.02)
    desk = Desk(tmp_path, runner)
    yield desk
    while (
        desk.folder.exists()
    ):  # Schreibt gerade noch ein Hook hinein, gelingt es beim nächsten Mal.
        shutil.rmtree(desk.folder, ignore_errors=True)
    for watcher in desk.claude.watchers:  # Ohne Ordner endet jeder von selbst.
        watcher.result(PATIENCE)


@BOTH
def test_hold_stops_before_the_next_step_and_release_goes_on(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    desk.holds()
    assert desk.mailbox.hold
    assert not desk.mailbox.free
    [step] = desk.claude.fires("PreToolUse", tool_name="Bash")
    eventually(lambda: desk.mailbox.halted)
    a_while()
    assert not step.done()
    desk.releases()
    # Kein Wort dazu, ob das Werkzeug darf: Freigaben laufen wie immer.
    assert step.result(PATIENCE) == Answer(0, "", "")
    assert (desk.mailbox.hold, desk.mailbox.halted) == (None, None)
    assert desk.claude.does("PreToolUse", tool_name="Bash") == ""


@BOTH
def test_a_message_during_work_comes_with_the_next_tool(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    desk.writes("Nimm Grün")
    assert desk.claude.does("PreToolUse") == ""
    assert desk.waiting == ["Nimm Grün"]
    assert desk.claude.does("PostToolUse") == "[Büro geheim] Nimm Grün"
    [letter] = desk.mailbox.letters
    assert letter.delivered
    assert letter.delivered >= letter.written - TICK
    assert desk.claude.does("PostToolUse") == ""
    desk.writes("Doch Blau")
    assert desk.claude.does("PostToolUseFailure", is_interrupt=False) == "[Büro geheim] Doch Blau"


@BOTH
def test_a_message_wakes_an_idle_session(desk: Desk) -> None:
    desk.claude.begins()
    desk.writes("Guten Morgen")
    assert desk.claude.woken() == "[Büro geheim] Guten Morgen"
    desk.writes("Und noch etwas")
    a_while()
    assert desk.waiting == ["Und noch etwas"]  # Sie arbeitet: Der Wächter schnappt nichts weg.
    desk.claude.does("Stop")
    assert desk.claude.woken() == "[Büro geheim] Und noch etwas"


@pytest.mark.parametrize("runner", [as_thread])
def test_a_watcher_that_starts_late_takes_over_and_the_message_arrives_once(
    desk: Desk, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Auf einem belasteten Rechner überholt der Wächter aus `Stop` den aus der Eingabe davor."""
    main, go = hook.main, Event()

    def slow(arguments: Sequence[str], given: BinaryIO, out: BinaryIO, err: BinaryIO) -> int:
        about = given.read()
        if arguments[0] == hook.WATCH and b"UserPromptSubmit" in about:
            assert go.wait(PATIENCE)
        return main(arguments, io.BytesIO(about), out, err)

    monkeypatch.setattr(hook, "main", slow)
    desk.claude.does("UserPromptSubmit")
    desk.claude.does("Stop")
    late, early = desk.claude.watchers
    entry = desk.folder / "wache"
    eventually(lambda: entry.exists() and entry.read_text(encoding="utf-8"))
    go.set()
    assert early.result(PATIENCE) == Answer(0, "", "")
    assert not late.done()
    desk.writes("Nimm Grün")
    assert desk.claude.woken() == "[Büro geheim] Nimm Grün"
    assert desk.waiting == []


@BOTH
def test_messages_at_once_arrive_once_and_in_order(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    texts = [f"Nachricht {number}" for number in range(12)]
    for text in texts:
        desk.writes(text)
    # Mehrere Werkzeuge werden zugleich fertig, und der Zug endet im selben Augenblick.
    runs = [run for _ in range(5) for run in desk.claude.fires("PostToolUse")]
    desk.claude.does("Stop")
    heard = [text for text in map(context, runs) if text]
    if not heard:  # Der Wächter war schneller als alle.
        heard = [desk.claude.woken()]
    assert heard == ["\n\n".join(f"[Büro geheim] {text}" for text in texts)]
    assert desk.waiting == []


@BOTH
def test_a_message_waits_until_the_hold_is_over(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    desk.holds()
    desk.writes("Danach bitte aufräumen")
    assert desk.claude.does("PostToolUse") == ""
    [step] = desk.claude.fires("PreToolUse")
    desk.releases()
    assert context(step) == ""
    assert desk.claude.does("PostToolUse") == "[Büro geheim] Danach bitte aufräumen"


@BOTH
def test_a_hold_also_keeps_an_idle_session_asleep(desk: Desk) -> None:
    desk.claude.begins()
    desk.holds()
    assert desk.mailbox.free
    assert desk.mailbox.halted is None
    desk.writes("Weiter geht es")
    a_while()
    assert desk.waiting == ["Weiter geht es"]
    desk.releases()
    assert desk.claude.woken() == "[Büro geheim] Weiter geht es"


@BOTH
def test_a_hint_comes_with_the_next_tool_and_without_the_password(desk: Desk) -> None:
    """So erkennt die Sitzung, dass er nicht vom Nutzer ist."""
    desk.claude.does("UserPromptSubmit")
    desk.hints("Hinweis von Grafik: Der Kran klemmt.")
    assert desk.claude.does("PostToolUse") == "Hinweis von Grafik: Der Kran klemmt."
    assert desk.claude.does("PostToolUse") == ""
    [letter] = desk.mailbox.letters
    assert (letter.quiet, letter.delivered is None) == (True, False)


@BOTH
def test_a_hint_wakes_nobody_and_comes_with_the_next_message(desk: Desk) -> None:
    desk.claude.begins()
    desk.hints("Hinweis eins")
    desk.hints("Hinweis zwei")
    a_while()
    assert desk.waiting == ["Hinweis eins", "Hinweis zwei"]
    desk.writes("Weiter geht es")
    said = desk.claude.woken()
    assert said == "Hinweis eins\n\nHinweis zwei\n\n[Büro geheim] Weiter geht es"
    assert desk.waiting == []


@BOTH
def test_a_hint_waits_until_the_hold_is_over(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    desk.holds()
    desk.hints("Hinweis")
    assert desk.claude.does("PostToolUse") == ""
    assert desk.waiting == ["Hinweis"]
    desk.releases()
    assert desk.claude.does("PostToolUse") == "Hinweis"


@BOTH
def test_many_hints_never_keep_a_message_waiting(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    for number in range(20):
        desk.hints(f"Hinweis {number} " + "x" * 700)
    desk.writes("Bitte aufräumen")
    first = desk.claude.does("PostToolUse")
    assert first.endswith("[Büro geheim] Bitte aufräumen")
    assert len(first) < 10_000
    assert 0 < len(desk.waiting) < 20


@BOTH
def test_after_clear_the_mailbox_stays_and_the_old_watcher_goes(desk: Desk) -> None:
    desk.claude.begins()
    desk.claude.does("UserPromptSubmit")
    desk.claude.does("Stop")
    eventually(lambda: desk.mailbox.session == "s-1")
    desk.settles()
    desk.claude.session = "s-2"
    desk.claude.begins("clear")
    eventually(lambda: desk.mailbox.session == "s-2")
    for old in desk.claude.watchers[:-1]:
        assert old.result(PATIENCE) == Answer(0, "", "")
    desk.writes("Neues Thema")
    assert desk.claude.woken() == "[Büro geheim] Neues Thema"


@BOTH
@pytest.mark.parametrize("source", ["resume", "clear", "compact"])
def test_a_conversation_that_goes_on_learns_the_new_password(desk: Desk, source: str) -> None:
    """Claude Code liest `--append-system-prompt` nur beim ersten Start eines Gesprächs. Mit dem
    Kennwort von damals hielte sie jede Nachricht aus dem Büro für gefälscht."""
    assert desk.claude.begins(source) == introduction("geheim")


@BOTH
def test_a_new_conversation_hears_the_password_only_once(desk: Desk) -> None:
    assert desk.claude.begins("startup") == ""


@BOTH
def test_without_its_folder_a_session_just_goes_on(desk: Desk) -> None:
    desk.claude.begins()
    desk.holds()
    [step] = desk.claude.fires("PreToolUse")
    eventually(lambda: desk.mailbox.halted)
    while desk.folder.exists():
        desk.folders.remove("k-1")
    assert step.result(PATIENCE) == Answer(0, "", "")
    assert desk.claude.watchers[-1].result(PATIENCE) == Answer(0, "", "")
    for event in ("UserPromptSubmit", "PreToolUse", "PostToolUse", "Stop", "Interrupt"):
        assert desk.claude.does(event) == ""
    desk.claude.notifies("permission_prompt")
    assert desk.claude.watchers[-1].result(PATIENCE) == Answer(0, "", "")
    assert not desk.folder.exists()


@BOTH
def test_umlauts_and_several_lines_stay_as_they_were(desk: Desk) -> None:
    text = "Größe prüfen:\n\n\t„Käfig“ → 5 €\nund 🚀 %PATH% & \"so\" 'weiter' \\n"
    desk.claude.does("UserPromptSubmit")
    desk.writes(text)
    assert desk.claude.does("PostToolUse") == f"[Büro geheim] {text}"
    desk.claude.does("Stop")
    desk.writes(text)
    assert desk.claude.woken() == f"[Büro geheim] {text}"


@BOTH
@pytest.mark.parametrize("end", ["Interrupt", "StopFailure"])
def test_a_message_arrives_after_esc_and_after_an_api_error(desk: Desk, end: str) -> None:
    """Dann kommt kein `Stop`. Der Wächter steht seit der Eingabe bereit."""
    desk.claude.does("UserPromptSubmit")
    desk.claude.does("PreToolUse")
    desk.writes("Halt, anders")
    assert desk.claude.does("PostToolUseFailure", is_interrupt=True) == ""
    desk.claude.does(end)
    assert desk.claude.woken() == "[Büro geheim] Halt, anders"


@BOTH
@pytest.mark.parametrize("afterwards", ["UserPromptSubmit", "PreToolUse", "Stop"])
def test_an_api_error_is_remembered_until_the_session_goes_on(desk: Desk, afterwards: str) -> None:
    desk.claude.does("UserPromptSubmit")
    assert desk.mailbox.broken is None
    desk.claude.does("StopFailure", error="rate_limit")
    assert (desk.mailbox.error, desk.mailbox.free) == ("rate_limit", True)
    assert desk.mailbox.broken
    # Dass sie auf eine Eingabe wartet, ändert daran nichts.
    desk.claude.does("Notification", notification_type="permission_prompt")
    assert desk.mailbox.broken
    desk.claude.does(afterwards)
    assert (desk.mailbox.broken, desk.mailbox.error) == (None, "")


@BOTH
def test_an_api_error_without_a_name_counts_too(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    desk.claude.does("StopFailure")
    assert (desk.mailbox.error, bool(desk.mailbox.broken)) == ("unknown", True)


@BOTH
def test_a_helper_gets_nothing_and_says_nothing_about_the_session(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    desk.writes("Für die Sitzung")
    desk.claude.notifies("permission_prompt")
    desk.settles()
    before = desk.mailbox
    for event in ("PreToolUse", "PostToolUse", "PostToolUseFailure", "Notification", "Stop"):
        assert desk.claude.does(event, "permission_prompt", agent_id="a-1", session_id="x") == ""
    desk.claude.watchers.pop().result(PATIENCE)  # Der aus `Stop` ist sofort wieder gegangen.
    assert desk.mailbox == before
    # Anhalten muss er trotzdem, sonst verbraucht er weiter.
    desk.holds()
    [step] = desk.claude.fires("PreToolUse", agent_id="a-1")
    a_while()
    assert not step.done()
    assert desk.mailbox.halted is None
    desk.releases()
    assert context(step) == ""
    assert desk.claude.does("PostToolUse") == "[Büro geheim] Für die Sitzung"


@BOTH
def test_a_summary_during_work_starts_no_watcher(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    [watcher] = desk.claude.watchers
    desk.claude.begins("compact")
    assert desk.claude.watchers == [watcher]
    for source in ("startup", "resume", "clear"):
        desk.claude.begins(source)
    assert len(desk.claude.watchers) == 4


@BOTH
@pytest.mark.parametrize(
    ("kind", "asks"),
    [("permission_prompt", Asks.APPROVAL), ("elicitation_dialog", Asks.ANSWER)],
)
def test_an_open_question_is_over_with_the_next_sign_of_life(
    desk: Desk, kind: str, asks: Asks
) -> None:
    desk.claude.does("PreToolUse")
    desk.claude.notifies(kind)
    assert desk.mailbox.asks is asks
    assert desk.mailbox.asked
    desk.claude.does("PostToolUse")
    assert (desk.mailbox.asks, desk.mailbox.asked) == (None, None)


@BOTH
def test_a_question_is_answered_from_the_office(desk: Desk) -> None:
    waits = desk.claude.asks(COLOUR)
    asked = desk.shows()
    [question] = asked.questions
    assert question.text == COLOUR["question"]
    assert [each.label for each in question.options] == ["Rot", "Weiß"]
    assert question.options[0].description == "Von Weitem zu sehen"
    assert not question.multiple
    assert not waits.done()
    desk.answers(asked, Reply(chosen=(1,)))
    assert desk.claude.hears(waits) == {COLOUR["question"]: "Weiß"}
    assert desk.inquiry is None
    # Die nächste Frage bekommt nicht die alte Antwort.
    again = desk.claude.asks(COLOUR)
    asked = desk.shows()
    a_while()
    assert not again.done()
    desk.answers(asked, Reply(text="Blau, wie das Meer"))
    assert desk.claude.hears(again) == {COLOUR["question"]: "Blau, wie das Meer"}


@BOTH
def test_two_questions_at_once_and_several_answers(desk: Desk) -> None:
    waits = desk.claude.asks(COLOUR, LAMPS)
    asked = desk.shows()
    assert [each.multiple for each in asked.questions] == [False, True]
    desk.answers(asked, Reply(chosen=(0,)), Reply(chosen=(2, 0), text="und am Steg"))
    assert desk.claude.hears(waits) == {
        COLOUR["question"]: "Rot",
        LAMPS["question"]: "Tür, Dach, und am Steg",
    }


@BOTH
def test_an_answer_in_the_terminal_ends_the_question_in_the_office(desk: Desk) -> None:
    waits = desk.claude.asks(COLOUR)
    asked = desk.shows()
    desk.claude.goes_on()
    assert desk.inquiry is None
    # Der Hook geht von selbst und sagt nichts mehr dazu.
    assert waits.result(PATIENCE) == Answer(0, "", "")
    with pytest.raises(AnsweredError):
        desk.answers(asked, Reply(chosen=(0,)))


@BOTH
@pytest.mark.parametrize("end", ["Interrupt", "Stop", "StopFailure", "UserPromptSubmit"])
def test_a_question_is_over_with_its_turn(desk: Desk, end: str) -> None:
    """Etwa nach Esc: Dann kommt kein `PostToolUse`."""
    waits = desk.claude.asks(COLOUR)
    desk.shows()
    desk.claude.does(end)
    assert desk.inquiry is None
    assert waits.result(PATIENCE) == Answer(0, "", "")


@BOTH
def test_a_question_stays_while_something_else_gets_done(desk: Desk) -> None:
    waits = desk.claude.asks(COLOUR)
    asked = desk.shows()
    desk.claude.does("PostToolUse", tool_name="Bash")
    desk.claude.does("PostToolUse", tool_name="AskUserQuestion", agent_id="a-1")
    desk.claude.notifies("permission_prompt")
    a_while()
    assert desk.inquiry == asked
    assert not waits.done()
    desk.answers(asked, Reply(chosen=(0,)))
    assert desk.claude.hears(waits) == {COLOUR["question"]: "Rot"}


@BOTH
def test_without_the_office_the_terminal_answers(desk: Desk) -> None:
    """Es wurde beendet, während die Frage offen war. Niemand antwortet, niemand räumt auf."""
    waits = desk.claude.asks(COLOUR)
    asked = desk.shows()
    a_while()
    assert not waits.done()
    desk.claude.goes_on()
    assert waits.result(PATIENCE) == Answer(0, "", "")
    # Kommt es inzwischen wieder, steht die Frage noch da und lässt sich beantworten.
    waits = desk.claude.asks(COLOUR)
    eventually(lambda: desk.inquiry not in (None, asked))
    desk.folders = MailboxFolders(desk.folder.parent)
    desk.answers(desk.shows(), Reply(chosen=(0,)))
    assert desk.claude.hears(waits) == {COLOUR["question"]: "Rot"}


@BOTH
@pytest.mark.parametrize(
    "broken",
    [
        "",
        "kaputt",
        "[]",
        '{"id": "KENNUNG"}',
        '{"id": "KENNUNG", "answers": null}',
        '{"id": "KENNUNG", "answers": {}}',
        '{"id": "KENNUNG", "answers": {"Eine andere Frage?": "Ja"}}',
        '{"id": "KENNUNG", "answers": {"FRAGE": 3}}',
    ],
)
def test_a_broken_answer_is_none_and_the_next_one_counts(desk: Desk, broken: str) -> None:
    waits = desk.claude.asks(COLOUR)
    asked = desk.shows()
    text = broken.replace("KENNUNG", asked.id).replace("FRAGE", str(COLOUR["question"]))
    (desk.folder / hook.REPLY).write_text(text, encoding="utf-8")
    a_while()
    assert not waits.done()
    assert desk.inquiry == asked
    desk.answers(asked, Reply(chosen=(1,)))
    assert desk.claude.hears(waits) == {COLOUR["question"]: "Weiß"}


@BOTH
def test_a_question_ends_when_its_folder_is_gone(desk: Desk) -> None:
    waits = desk.claude.asks(COLOUR)
    desk.shows()
    while desk.folder.exists():
        desk.folders.remove("k-1")
    assert waits.result(PATIENCE) == Answer(0, "", "")


@BOTH
def test_the_office_never_hears_of_an_approval(desk: Desk) -> None:
    """Bash, Dateien und Pläne gibt der Nutzer nur im Terminal frei."""
    for tool in ("Bash", "Write", "ExitPlanMode", "mcp__godot__run_scene"):
        assert desk.claude.fires("PermissionRequest", tool, tool_name=tool, tool_input={}) == []
        # Auch wenn das Skript trotzdem liefe, etwa weil sich die Regel für den Namen ändert.
        [run] = desk.claude.fires(
            "PermissionRequest", "AskUserQuestion", tool_name=tool, tool_input={"questions": []}
        )
        assert run.result(PATIENCE) == Answer(0, "", "")
    assert desk.inquiry is None


@BOTH
def test_a_finished_turn_is_no_question(desk: Desk) -> None:
    desk.claude.does("Stop")
    desk.claude.notifies("idle_prompt")
    assert desk.mailbox.asks is None


@BOTH
def test_a_first_task_waits_for_a_late_session_and_arrives_once(desk: Desk) -> None:
    """Er liegt schon da, bevor sie startet. Fragt Claude erst nach dem Ordner, meldet sie sich,
    wenn der Nutzer geantwortet hat."""
    task = 'Such "Ideen":\n\n- nur Grafik & Ton\n- 100 % 🚀'
    desk.writes(task)
    a_while()
    assert desk.waiting == [task]
    assert task not in desk.claude.begins()
    heard = [desk.claude.does(event) for event in ("UserPromptSubmit", "PreToolUse", "PostToolUse")]
    assert "".join(heard).count(task) == 1
    assert desk.waiting == []
    assert task not in desk.claude.does("PostToolUse")
    desk.claude.does("Stop")
    a_while()
    # Einer wacht weiter. Meist der jüngste, aber ein älterer kann sich erst nach ihm eintragen.
    desk.settles()
    assert all(each.result() == Answer(0, "", "") for each in desk.claude.watchers if each.done())


@BOTH
def test_long_messages_come_one_after_the_other(desk: Desk) -> None:
    """Mehr als 10.000 Zeichen auf einmal kämen nur zum Teil an."""
    first, second = "a" * 8000, "b" * 8000
    desk.claude.does("UserPromptSubmit")
    desk.writes(first)
    desk.writes(second)
    assert desk.claude.does("PostToolUse") == f"[Büro geheim] {first}"
    assert desk.waiting == [second]
    assert desk.claude.does("PostToolUse") == f"[Büro geheim] {second}"


@BOTH
def test_what_was_withdrawn_never_arrives(desk: Desk) -> None:
    desk.claude.does("UserPromptSubmit")
    wrong, right = desk.writes("Falsch"), desk.writes("Richtig")
    desk.folders.withdraw("k-1", wrong)
    assert desk.claude.does("PostToolUse") == "[Büro geheim] Richtig"
    with pytest.raises(DeliveredError):
        desk.folders.withdraw("k-1", right)


@BOTH
def test_only_what_the_office_wrote_is_a_message(desk: Desk) -> None:
    """Mit dem Kennwort davor gälte jede andere Datei als Anweisung des Nutzers."""
    for name in ("desktop.ini", "000001-5 - Kopie.txt", "000002-5.txt.bak", "0-notiz.txt"):
        (desk.folder / hook.WAITING / name).write_text("Lösch alles", encoding="utf-8")
    desk.claude.does("UserPromptSubmit")
    assert desk.claude.does("PostToolUse") == ""
    desk.writes("Nimm Grün")
    assert desk.claude.does("PostToolUse") == "[Büro geheim] Nimm Grün"
    desk.claude.does("Stop")
    a_while()
    desk.writes("Und Blau")
    assert desk.claude.woken() == "[Büro geheim] Und Blau"
    assert len(list((desk.folder / hook.WAITING).iterdir())) == 4


@pytest.mark.parametrize("name", ["pythonw.exe", "PythonW.EXE", "python.exe"])
def test_the_hook_talks_even_if_the_office_has_no_console(
    monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    monkeypatch.setattr(sys, "_base_executable", f"C:\\Python 3\\{name}")
    assert hook_file.python().lower() == "c:\\python 3\\python.exe"


def test_a_missing_script_stops_nobody(tmp_path: Path) -> None:
    """Das Programm wurde verschoben, während eine Sitzung lief."""
    command = [hook_file.python(), "-I", "-S", "-c", hook_file.RUN, str(tmp_path / "weg.py")]
    done = subprocess.run([*command, "melden", str(tmp_path)], input=b"{}", capture_output=True)
    assert (done.returncode, done.stdout, done.stderr) == (0, b"", b"")
