"""Verstehen wir eine neuere Version von Claude Code noch? Geprüft an nachgemachten Dateien."""

import json
import os
from collections.abc import Mapping
from dataclasses import replace
from datetime import timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.buero.adapters.claude_fit import ClaudeFit
from officorama.buero.adapters.session_people import SessionPeople
from officorama.buero.domain.readings import Condition, Pause, Person
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.domain.unknown import masked
from officorama.shared.language import sentence
from officorama.sitzungen.adapters.transcript_probe import TranscriptProbe
from officorama.sitzungen.application.fitting import Fitting
from officorama.sitzungen.domain.fit import TESTED, Finding, Fit, Part, Sample, is_newer
from officorama.steuerung.domain.background import Terminal, Trouble
from officorama.verbrauch.adapters.ledger_file import LedgerFile
from tests.claude import BEGIN, FakeSession, line
from tests.unit.language import said
from tests.unit.offices import NOON, person
from tests.unit.test_people import World

NEW = "2.2.0"
USAGE: Mapping[str, object] = {
    "input_tokens": 3,
    "output_tokens": 5,
    "cache_creation_input_tokens": 7,
    "cache_read_input_tokens": 11,
}


class Pc(World):
    """Ein PC, auf dem alle Sitzungen mit derselben Version laufen."""

    def __init__(self, home: Path) -> None:
        super().__init__(home)
        self.opened: list[Path] = []
        self.ledger = LedgerFile(home / "eigenes")
        fitting = Fitting(TranscriptProbe(self.claude.projects, self._open))
        self.source = ClaudeFit(fitting, self.sessions.seen, self.claude.clock, self.ledger)
        self.fit = Fit()
        self.line = ""

    @property
    def sessions(self) -> SessionPeople:
        return self._source

    def _open(self, path: Path) -> BinaryIO:
        self.opened.append(path)
        return path.open("rb")

    def check(self) -> tuple[Part, ...]:
        """Zweimal: Was nur einmal auffällt, ist noch kein Befund."""
        self.look()
        self.source.read()
        self.look()
        reading = self.source.read()
        self.fit, self.line = reading.value, said(reading.hint)
        return self.fit.parts

    def shown(self) -> dict[str, Person]:
        return {member.person.name: member.person for member in self.state().offices[0].members}

    def state(self) -> State:
        readings = Readings(tuple(self.offices), self.people, fit=self.fit)
        return assemble(self.claude.now, readings, ())


@pytest.fixture
def pc(tmp_path: Path) -> Pc:
    return Pc(tmp_path)


def begin(pc: Pc, name: str = "Spiel", version: str | None = NEW, **more: object) -> FakeSession:
    """Eine Sitzung mitten in der Arbeit, mit einer Antwort."""
    session = pc.claude.session(f"s-{name}", name)
    session.register("busy", version=version, **more)
    session.user("Bau ein geheimes Tor")
    session.answers({"type": "text", "text": "Gern"}, usage=USAGE)
    return session


@pytest.mark.parametrize(
    ("version", "newer"),
    [
        (TESTED, False),
        ("2.1.99", False),
        ("1.9.999", False),
        ("2.1.359", True),
        ("2.10.0", True),
        ("2.2.0-beta.1", True),
        (None, True),
        ("neu", True),
    ],
)
def test_a_version_is_compared_by_its_numbers(version: str | None, newer: bool) -> None:
    assert is_newer(version) is newer


def test_the_tested_version_is_not_checked(pc: Pc) -> None:
    session = begin(pc, version=TESTED)
    session.register("denkt nach", version=TESTED)
    assert (pc.check(), pc.line, pc.opened) == ((), "", [])
    assert (pc.fit.version, pc.fit.newer) == (TESTED, False)
    assert pc.shown()["Spiel"].condition is Condition.WORKING


def test_a_newer_version_without_changes_shows_nothing(pc: Pc) -> None:
    begin(pc)
    assert (pc.check(), pc.line) == ((), "")
    assert (pc.fit.version, pc.fit.newer) == (NEW, True)
    assert pc.shown()["Spiel"].condition is Condition.WORKING
    before = len(pc.opened)
    pc.check()
    assert len(pc.opened) == before  # Steht nichts Neues da, liest niemand noch einmal.


def test_a_newer_version_outside_the_offices_is_not_looked_into(pc: Pc) -> None:
    begin(pc, version=TESTED)
    stranger = pc.claude.session("s-9", "Fremd", "D:\\Woanders")
    stranger.register("reviewing", version=NEW)
    assert pc.check() == ()
    assert (pc.fit.version, pc.fit.newer, pc.fit.looked) == (NEW, True, False)
    begin(pc, "Grafik")
    pc.check()
    assert pc.fit.looked


def test_an_unknown_state_is_shown_as_unknown(pc: Pc) -> None:
    begin(pc).register("reviewing", version=NEW)
    begin(pc, "Grafik")
    assert pc.check() == (Part.STATES,)
    assert pc.line == "Zustände unbekannt, Version 2.2.0 ist neuer als geprüft"
    [finding] = pc.fit.findings
    assert said(finding.what) == "Die Session-Liste nennt einen unbekannten Zustand: reviewing"
    game, art = pc.shown()["Spiel"], pc.shown()["Grafik"]
    assert (game.condition, said(game.sentence)) == (Condition.UNKNOWN, "Zustand gerade unbekannt")
    assert art.condition is Condition.WORKING
    reasons = [said(each.reason) for each in pc.state().closing.obstacles]
    assert "Ob Spiel fertig ist, lässt sich gerade nicht sagen." in reasons


@pytest.mark.parametrize(
    "written",
    ["Der Nutzer will ein geheimes Tor", {"status": "geheim"}, ["geheim"]],
)
def test_a_state_that_is_a_text_is_never_quoted(pc: Pc, written: object) -> None:
    begin(pc)
    entry = next(pc.claude.registry.glob("*.json"))
    changed = json.loads(entry.read_text(encoding="utf-8")) | {"status": written}
    entry.write_text(json.dumps(changed), encoding="utf-8")
    assert pc.check() == (Part.STATES,)
    assert "geheim" not in "".join(said(each.what) for each in pc.fit.findings)


@pytest.mark.parametrize("field", ["procStart", "updatedAt"])
def test_a_missing_field_is_found(pc: Pc, field: str) -> None:
    begin(pc).register("busy", version=NEW, **{field: None})
    assert pc.check() == (Part.STATES,)
    assert said(pc.fit.findings[0].what) == f"In der Session-Liste fehlt das Feld {field}"


def test_without_a_folder_she_is_in_no_office_but_it_is_said(pc: Pc) -> None:
    begin(pc, cwd=None)
    assert (pc.check(), pc.people) == ((Part.STATES,), ())
    assert said(pc.fit.findings[0].what) == "In der Session-Liste fehlt das Feld cwd"


def test_without_any_time_nobody_knows_whose_process_it_is(pc: Pc) -> None:
    begin(pc)
    begin(pc, "Grafik", procStart=None, updatedAt=None)
    assert pc.check() == (Part.STATES,)
    assert pc.fit.findings == (Finding(Part.STATES, sentence("fit.entry_unreadable")),)


def test_a_state_missing_everywhere_is_gone(pc: Pc) -> None:
    """Kurz nach dem Start fehlt er auch sonst."""
    begin(pc).register(None, version=NEW)
    begin(pc, "Grafik")
    assert pc.check() == ()
    pc.claude.registry.joinpath("102.json").unlink()
    del pc.claude.processes[102]
    assert pc.check() == (Part.STATES,)
    assert said(pc.fit.findings[0].what) == "In der Session-Liste fehlt das Feld status"


def test_a_state_missing_before_the_first_answer_is_normal(pc: Pc) -> None:
    pc.claude.session("s-1", "Spiel").register(None, version=NEW)
    assert pc.check() == ()


def test_rows_nobody_understands_hide_what_she_does(pc: Pc) -> None:
    session = begin(pc)
    for _ in range(5):
        session.write(line({"type": "assistant", "worte": "Ein geheimes Tor"}))
    assert pc.check() == (Part.ROWS,)
    game = pc.shown()["Spiel"]
    assert (game.condition, game.context) == (Condition.WORKING, None)
    assert said(game.sentence) == "Was hier geschieht, ist gerade nicht lesbar"
    session.register("idle", version=NEW)
    pc.check()
    assert pc.shown()["Spiel"].condition is Condition.FREE


def test_rows_with_new_names_are_noticed_when_there_are_many(pc: Pc) -> None:
    session = pc.claude.session("s-1", "Spiel")
    session.register("busy", version=NEW)
    session.write(line({"type": "ai"}) * 199)
    assert pc.check() == ()
    session.write(line({"type": "ai"}))
    assert pc.check() == (Part.ROWS,)


def test_missing_tokens_are_unknown_and_not_zero(pc: Pc) -> None:
    session = begin(pc)
    session.answers({"type": "text", "text": "Fertig"}, usage={"input_tokens": 3, "output": 5})
    assert pc.check() == (Part.TOKENS,)
    assert said(pc.fit.findings[0].what).startswith("In Antworten fehlen Tokens: output_tokens, ")
    game = pc.shown()["Spiel"]
    assert (game.condition, game.context) == (Condition.WORKING, None)


def test_an_answer_claude_code_made_up_has_no_tokens(pc: Pc) -> None:
    session = begin(pc)
    session.api_error("Zu viel los", code="rate_limit")
    assert pc.check() == ()


def test_a_long_transcript_is_read_only_at_its_end(pc: Pc) -> None:
    session = begin(pc)
    for _ in range(5):
        session.write(line({"type": "assistant"}))
    session.write(line({"type": "progress", "data": "x" * 300_000}))
    for _ in range(3):
        session.answers({"type": "text", "text": "Fertig"}, usage=USAGE)
    session.write(b'{"type":"assist')  # Mitten im Schreiben.
    assert pc.check() == ()


def test_odd_lines_are_only_counted(pc: Pc) -> None:
    session = begin(pc)
    session.write(b"kaputt\n[1]\n")
    session.write(line({"type": "assistant", "message": "Text"}))
    assert pc.check() == ()


def test_a_transcript_that_is_locked_says_nothing(pc: Pc) -> None:
    session = begin(pc)
    for _ in range(5):
        session.write(line({"type": "assistant"}))

    def locked(_: Path) -> BinaryIO:
        raise PermissionError

    fitting = Fitting(TranscriptProbe(pc.claude.projects, locked))
    pc.source = ClaudeFit(fitting, pc.sessions.seen, pc.claude.clock, pc.ledger)
    assert pc.check() == ()


def test_what_is_seen_only_once_is_no_finding(pc: Pc) -> None:
    session = begin(pc)
    session.register("reviewing", version=NEW)
    pc.look()
    assert pc.source.read().value.findings == ()
    session.register("busy", version=NEW)
    assert pc.check() == ()


def test_an_unknown_version_is_checked_too(pc: Pc) -> None:
    begin(pc, version=None).register("reviewing")
    assert pc.check() == (Part.STATES,)
    assert pc.line == "Zustände unbekannt, die Version ist nicht zu erkennen"


def steered(pc: Pc, **mailbox: object) -> FakeSession:
    """Vom Büro gestartet, ihr letzter Zug ist zu Ende."""
    session = begin(pc)
    session.finishes()
    session.register("idle", version=NEW)
    pc.post.reports("k-1", session=session.id, reported=pc.claude.now, **mailbox)
    pc.look()
    return session


def test_a_hook_that_misses_the_end_is_silent(pc: Pc) -> None:
    session = steered(pc)
    assert pc.check() == ()
    pc.claude.now += timedelta(minutes=3)
    assert pc.check() == (Part.HOOKS,)
    game = pc.shown()["Spiel"]
    assert (game.steerable, game.mute) == (False, True)
    session.user("Weiter")
    session.register("busy", version=NEW)
    assert pc.check() == ()


@pytest.mark.parametrize("known", [{"free": True}, {"hold": BEGIN}, {"broken": BEGIN}])
def test_a_hook_that_reported_is_fine(pc: Pc, known: Mapping[str, object]) -> None:
    steered(pc, **known)
    pc.claude.now += timedelta(minutes=3)
    assert pc.check() == ()


def test_whoever_is_on_hold_can_always_be_released(pc: Pc) -> None:
    steered(pc, free=True)
    pc.look()
    held = tuple(replace(person, pause=Pause.STOPPED) for person in pc.people)
    silent = Finding(Part.HOOKS, sentence("fit.hooks_silent"), frozenset({"s-Spiel"}))
    pc.people, pc.fit = held, Fit(NEW, True, (silent,))
    assert pc.shown()["Spiel"].steerable


def test_a_start_whose_hooks_never_report(pc: Pc) -> None:
    pc.post.reports("k-1", reported=None)
    pc.claude.now += timedelta(seconds=5)
    begin(pc)
    assert pc.check() == ()
    pc.claude.now += timedelta(minutes=2)
    assert pc.check() == (Part.HOOKS,)
    assert pc.line == "Schreiben und Hold unbekannt, Version 2.2.0 ist neuer als geprüft"


def test_a_session_from_the_terminal_needs_no_hooks(pc: Pc) -> None:
    begin(pc)
    pc.claude.now += timedelta(minutes=5)
    assert pc.check() == ()


def test_an_empty_sample_is_nothing_to_worry_about() -> None:
    assert Fit().affected(*Part) == frozenset()
    assert Sample().ended is None


def test_nothing_is_written_and_no_key_is_read(pc: Pc) -> None:
    begin(pc)
    key = pc.claude.registry / "101.key"
    key.write_text("geheim", encoding="utf-8")
    before = {path: os.stat(path).st_mtime_ns for path in pc.claude.registry.parent.rglob("*")}
    key.chmod(0)
    pc.check()
    after = {path: os.stat(path).st_mtime_ns for path in pc.claude.registry.parent.rglob("*")}
    assert {path: at for path, at in after.items() if path in before} == before
    assert all(path.suffix == ".jsonl" for path in pc.opened)


def test_whoever_is_gone_or_never_came_needs_no_look_into_the_files() -> None:
    fit = Fit(
        "2.2.0", True, (Finding(Part.STATES, sentence("fit.entry_unreadable"), frozenset({"p1"})),)
    )
    gone = person("p1", condition=Condition.AWAY)
    lost = person("p1", terminal=Terminal("p1", None, NOON, Trouble.FAILED))
    assert masked((gone, lost), fit) == (gone, lost)
    [here] = masked((person("p1"),), fit)
    assert here.condition is Condition.UNKNOWN
