"""Fehlerheft, Absturz und Bericht (docs/spec.md, 3.14)."""

import json
import logging
import os
from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.diagnose.adapters import run_file
from officorama.diagnose.adapters.log_watch import LogWatch, fault_of
from officorama.diagnose.adapters.own_process import ThisProcess
from officorama.diagnose.adapters.run_file import RunFile
from officorama.diagnose.application.diagnostics import Diagnostics
from officorama.diagnose.application.notebook import KEPT, Notebook
from officorama.diagnose.domain.discretion import discreet, without_user
from officorama.diagnose.domain.report import Fact, Report, SourceRow
from officorama.diagnose.domain.trouble import MOST_PLACES, Crash, Fault, Trouble, fault_in_page
from officorama.diagnose.domain.use import OwnUse
from officorama.shared.language import Sentence, sentence
from tests.unit.language import german, said
from tests.unit.offices import NOON

SAID = "Der Nutzer will ein geheimes Tor"
LATER = NOON + timedelta(hours=1)


class Clock:
    def __init__(self) -> None:
        self.now = NOON

    def __call__(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now


class Idle:
    def use(self) -> OwnUse:
        return OwnUse(0.42, 118, NOON)


@pytest.fixture
def notebook() -> Notebook:
    return Notebook(Clock())


@pytest.fixture
def log(notebook: Notebook) -> Iterator[logging.Logger]:
    logger, watch = logging.getLogger("officorama.probe"), LogWatch(notebook)
    logger.addHandler(watch)
    yield logger
    logger.removeHandler(watch)


def test_the_same_trouble_is_counted_and_does_not_push_others_out(notebook: Notebook) -> None:
    first = sentence("trouble.history")
    notebook.note(first, Fault("OSError"))
    for index in range(KEPT - 1):
        notebook.note(sentence("trouble.somewhere", part=f"{index}"), Fault())
    notebook.note(first, Fault("OSError"))
    latest, *others = notebook.troubles()
    assert (latest.said, latest.count, len(others)) == (first, 2, KEPT - 1)
    notebook.note(sentence("trouble.stream"), Fault())
    assert [said(each.said) for each in notebook.troubles()][-1] == "Fehler im Programm (1)"


def test_an_exception_in_the_log_leaves_its_kind_and_places(
    notebook: Notebook, log: logging.Logger
) -> None:
    log.info("nichts Schlimmes")
    try:
        json.loads(SAID)
    except ValueError:
        log.exception("Quelle %s", SAID, extra={"said": sentence("trouble.history")})
    [trouble] = notebook.troubles()
    assert (trouble.said, trouble.fault.kind) == (sentence("trouble.history"), "JSONDecodeError")
    assert trouble.fault.places[-1].startswith("json/decoder.py:")
    assert "unit/test_diagnostics.py:" in trouble.fault.places[0]
    assert SAID not in repr(trouble)


def test_a_warning_without_an_exception_names_where_it_was_said(
    notebook: Notebook, log: logging.Logger
) -> None:
    log.warning("%s ist beschädigt", SAID)
    [trouble] = notebook.troubles()
    assert said(trouble.said) == "Fehler im Programm (officorama.probe)"
    assert trouble.fault.kind == ""
    [place] = trouble.fault.places
    assert place.startswith("unit/test_diagnostics.py:")


def test_places_begin_at_the_program_and_never_at_the_home_of_the_user() -> None:
    code = compile("def f(): 1 / 0", r"C:\Users\Erika\Büro\src\officorama\last\meter.py", "exec")
    inside: dict[str, object] = {}
    exec(code, inside)  # noqa: S102 (nur so liegt die Datei unter Windows)
    with pytest.raises(ZeroDivisionError) as caught:
        inside["f"]()  # pyright: ignore[reportCallIssue]
    assert fault_of(caught.value).places[-1] == "officorama/last/meter.py:1 in f"
    bare = compile("1 / 0", "<string>", "exec")
    with pytest.raises(ZeroDivisionError) as caught:
        exec(bare, {})  # noqa: S102
    assert fault_of(caught.value).places[-1] == "<string>:1 in <module>"


@pytest.mark.parametrize(
    ("file", "place"),
    [
        (r"D:\Erika\officorama\src\officorama\last\meter.py", "officorama/last/meter.py"),
        ("/home/erika/officorama/officorama/tests/unit/test_x.py", "unit/test_x.py"),
        (r"D:\officorama\.venv\Lib\site-packages\fastapi\routing.py", "fastapi/routing.py"),
        ("/venv/site-packages/officorama/last/meter.py", "officorama/last/meter.py"),
    ],
)
def test_a_folder_named_like_the_program_is_not_the_program(
    notebook: Notebook, file: str, place: str
) -> None:
    record = logging.LogRecord("x", logging.WARNING, file, 7, "", None, None)
    LogWatch(notebook).emit(record)
    assert notebook.troubles()[0].fault.places == (f"{place}:7",)


def test_a_fault_in_the_page_is_only_its_name_and_own_places() -> None:
    stack = f"""SyntaxError: Unexpected token 'D', "{SAID}" is not valid JSON
        at JSON.parse (<anonymous>)
        at show (http://127.0.0.1:8787/static/panels/day.mjs:12:7)
        at http://127.0.0.1:8787/static/app.mjs:300:1
        at fremd (https://example.org/{SAID}.js:1:1)"""
    fault = fault_in_page("SyntaxError", stack)
    assert fault == Fault("SyntaxError", ("app.mjs:300:1", "panels/day.mjs:12:7"))
    assert fault_in_page(SAID, "") == Fault("Error", ())
    many = "\n".join(f"/static/app.mjs:{line}:1" for line in range(50))
    assert len(fault_in_page("Error", many).places) == MOST_PLACES


@pytest.mark.parametrize("logs", [True, False])
def test_a_fault_in_the_page_reaches_the_log(
    notebook: Notebook, caplog: pytest.LogCaptureFixture, logs: bool
) -> None:
    diagnostics = Diagnostics(notebook, Idle(), "Windows", "Erika", logs=logs)
    watch = LogWatch(notebook)
    logging.getLogger("officorama.diagnose").addHandler(watch)
    diagnostics.page_failed("TypeError", "a\n b" + "x" * 500, "/static/app.mjs:3:1")
    logging.getLogger("officorama.diagnose").removeHandler(watch)
    [trouble] = diagnostics.troubles()
    assert (said(trouble.said), trouble.fault.places) == ("Fehler in der Seite", ("app.mjs:3:1",))
    if logs:
        [record] = caplog.records
        assert "In der Seite: TypeError: a bxxx" in record.getMessage()
        assert len(record.getMessage()) < 300
    else:
        assert caplog.records == []


def test_the_own_process_is_measured_since_the_last_look() -> None:
    clock = [0.0]
    process = ThisProcess(lambda: clock[0])
    assert process.use().cpu == 0  # Die Uhr steht vor dem Beginn, also ist nichts messbar.
    began = process.use().since.timestamp()
    clock[0] = began + 1e9
    use = process.use()
    assert 0 <= use.cpu < 0.01
    assert use.ram_mb > 0
    clock[0] += 0.5
    assert process.use().cpu == use.cpu


def run(folder: Path, logon: float | None = 100.0) -> RunFile:
    return RunFile(folder, lambda: logon)


def test_an_orderly_end_leaves_nothing(tmp_path: Path) -> None:
    folder = tmp_path / "Officorama"
    first = run(folder)
    assert first.begin(NOON) is None
    assert (folder / "lauf.json").exists()
    first.end()
    assert list(folder.iterdir()) == []
    assert run(folder).begin(LATER) is None


def test_a_crash_is_told_once_at_the_next_start(tmp_path: Path) -> None:
    first, fault = run(tmp_path), Fault("OSError", ("officorama/main.py:1 in x",))
    first.begin(NOON)
    first.crashed(LATER, fault)
    # Auch nach dem Herunterfahren: Das hat jemand aufgeschrieben.
    second = run(tmp_path, logon=999.0)
    crash = second.begin(LATER)
    assert crash == Crash(NOON, LATER, fault)
    assert crash
    assert crash.moment == LATER
    second.end()
    assert run(tmp_path).begin(LATER) is None


def test_a_crash_before_the_start_is_told_too(tmp_path: Path) -> None:
    run(tmp_path).crashed(NOON, Fault("OSError"))
    assert run(tmp_path).begin(LATER) == Crash(NOON, NOON, Fault("OSError"))


@pytest.mark.parametrize(
    ("before", "now", "crashed"),
    [
        (100.0, 101.0, True),
        (100.0, 900.0, False),
        (None, 100.0, False),
        (100.0, None, False),
        (None, None, False),
    ],
)
def test_without_a_word_it_was_a_crash_only_in_the_same_logon(
    tmp_path: Path, before: float | None, now: float | None, crashed: bool
) -> None:
    """Herunterfahren beendet das Büro auch ohne ein Wort."""
    run(tmp_path, before).begin(NOON)
    crash = run(tmp_path, now).begin(LATER)
    assert crash == (Crash(NOON) if crashed else None)
    assert crash is None or crash.moment == NOON


@pytest.mark.parametrize("text", [b"", b"{", b"[]", b"\xff", b'{"begonnen": "gestern"}'])
def test_a_torn_file_is_no_crash(tmp_path: Path, text: bytes) -> None:
    (tmp_path / "lauf.json").write_bytes(text)
    assert run(tmp_path).begin(NOON) is None


def test_a_full_disk_does_not_stop_the_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    def full(*_: object, **__: object) -> None:
        raise OSError

    monkeypatch.setattr(os, "replace", full)
    file = run(tmp_path)
    assert file.begin(NOON) is None
    assert "ließ sich nicht schreiben" in caplog.text
    monkeypatch.setattr(Path, "unlink", full)
    file.end()
    assert "ließ sich nicht löschen" in caplog.text


def test_since_when_the_user_is_logged_on(monkeypatch: pytest.MonkeyPatch) -> None:
    class User:
        def __init__(self, started: float) -> None:
            self.started = started

    monkeypatch.setattr(run_file.psutil, "users", lambda: [User(3.0), User(7.0)])
    assert run_file.logged_on() == 7.0
    monkeypatch.setattr(run_file.psutil, "users", list[User])
    assert run_file.logged_on() is None


@pytest.mark.parametrize(
    ("path", "shown"),
    [
        (r"C:\Users\Erika\Büro", r"C:\Users\<Benutzer>\Büro"),
        (r"c:\users\erika", r"c:\users\<Benutzer>"),
        ("C:/Users/Erika Muster/Büro", "C:/Users/<Benutzer>/Büro"),
        (r"C:\\Users\\Erika\\Büro", r"C:\\Users\\<Benutzer>\\Büro"),
        ("/home/erika/büro", "/home/<Benutzer>/büro"),
        (r"D:\Daten\Erika\Hafen, gefunden", r"D:\Daten\<Benutzer>\Hafen, gefunden"),
        (r"D:\Erikas Spiel", r"D:\Erikas Spiel"),
        (r"\\server\erika, ja", r"\\server\<Benutzer>, ja"),
    ],
)
def test_the_user_is_replaced_in_paths(path: str, shown: str) -> None:
    assert without_user(path, "Erika") == shown


def test_without_a_name_only_the_homes_are_replaced() -> None:
    assert without_user(r"C:\Users\Erika\Büro", "") == r"C:\Users\<Benutzer>\Büro"
    assert without_user(r"D:\Erika", "") == r"D:\Erika"


@given(st.text())
def test_whatever_somebody_wrote_stays_out(text: str) -> None:
    hint = sentence("source.both", one=text, other=sentence("fit.field_missing", field="cwd"))
    assert discreet(text) == "…"
    assert discreet(hint) == sentence(
        "source.both", one="…", other=sentence("fit.field_missing", field="cwd")
    )


def test_numbers_and_own_words_stay() -> None:
    hint = sentence("source.unexpected", error="OSError", count=3, name=SAID)
    assert discreet(hint) == sentence("source.unexpected", error="OSError", count=3, name="…")


def report(**values: object) -> Report:
    base: dict[str, object] = {
        "at": NOON,
        "own_version": "v0.6.0",
        "claude_version": "2.2.0",
        "tested": "2.1.358",
        "system": "Windows-11, Python 3.14.2",
        "use": OwnUse(0.42, 118, NOON),
        "findings": (),
        "crash": None,
        "sources": (),
        "troubles": (),
        "settings": (),
    }
    return Report(**(base | values))  # pyright: ignore[reportArgumentType]


def test_the_report_is_plain_markdown() -> None:
    place = "officorama/git/x.py:3 in read"
    written = report(
        findings=(sentence("fit.status_unknown", status="reviewing"),),
        crash=Crash(NOON, LATER, Fault("OSError", ("officorama/main.py:9 in a", place))),
        sources=(
            SourceRow(sentence("source.people"), None, NOON, 0.0123),
            SourceRow("Claude Code", sentence("source.not_read"), None, None),
        ),
        troubles=(
            Trouble(sentence("trouble.page"), Fault("TypeError"), NOON),
            Trouble(sentence("trouble.stream"), Fault(places=(place,)), NOON, count=3),
        ),
        settings=(Fact(sentence("report.language"), "de"),),
    ).written(german, "Erika")
    assert (
        written
        == """# Officorama, Diagnose

- Erstellt: 2026-12-28 12:00:00+00:00
- Officorama: v0.6.0
- Claude Code: 2.2.0, geprüft mit 2.1.358
- System: Windows-11, Python 3.14.2
- Eigener Verbrauch: 0.4 % CPU, 118 MB RAM
- Läuft seit: 2026-12-28 12:00:00+00:00

## Absturz

- Gestartet: 2026-12-28 12:00:00+00:00
- Abgestürzt: 2026-12-28 13:00:00+00:00
  - OSError
  - `officorama/git/x.py:3 in read`
  - `officorama/main.py:9 in a`

## Bei Claude Code nicht verstanden

- Die Session-Liste nennt einen unbekannten Zustand: reviewing

## Quellen

- Personen: in Ordnung · 2026-12-28 12:00:00+00:00 · 12 ms
- Claude Code: noch nicht gelesen · – · –

## Fehler seit dem Start

- 2026-12-28 12:00:00+00:00 Fehler in der Seite
  - TypeError
- 2026-12-28 12:00:00+00:00 (3×) Die Seite bekam keinen neuen Stand
  - `officorama/git/x.py:3 in read`

## Einstellungen

- Sprache: de
"""
    )


def test_the_report_says_when_there_was_nothing() -> None:
    written = report(own_version="", crash=Crash(NOON)).written(german, "")
    assert "- Officorama: –\n" in written
    assert "## Fehler seit dem Start\n\n- keine\n" in written
    assert "- Abgestürzt: unbekannt, das Büro endete ohne Meldung\n" in written
    assert "nicht verstanden" not in written


def test_names_of_sessions_stay_out_of_the_report() -> None:
    hint: Sentence = sentence("source.transcript_unreadable", names=SAID)
    rows = (SourceRow("Git", hint, NOON, 0.1), SourceRow("Last", SAID, NOON, 0.1))
    written = report(sources=rows).written(german, "")
    assert SAID not in written
    assert "- Git: Protokoll nicht lesbar: … · " in written
