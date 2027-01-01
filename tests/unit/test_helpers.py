"""Die Quelle „Helfer“ und was davon im Stand, auf Abruf und in der Vorführung steht."""

from collections.abc import Mapping
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.watched_helpers import WatchedHelpers
from officorama.buero.application.building import Building
from officorama.buero.domain.helpers import (
    FINISHED_SHOWN,
    CodexUse,
    Helper,
    HelperKind,
    Helpers,
    in_one_sentence,
)
from officorama.buero.domain.readings import Limit, Limits, Office, Offices, People
from officorama.buero.domain.state import Readings, State, assemble
from officorama.codex.adapters.rollout_files import RolloutFiles
from officorama.codex.application.following import CodexFollower
from officorama.codex.domain.entries import Tokens
from officorama.codex.domain.runs import Run
from officorama.sitzungen.adapters.transcript_helpers import TranscriptHelpers
from officorama.sitzungen.application.helping import HelperFollower
from officorama.sitzungen.domain.helper import Does, Stage
from tests.claude import BEGIN, FakeClaude
from tests.codex import HARBOUR, FakeCodex
from tests.unit.language import german, said
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import running
from tests.unit.test_wire import differences, example

OFFICE = Office("hafen", "Hafen", HARBOUR)


class World:
    """Ein PC mit einer Sitzung im Hafen, ihren Unteragenten und Codex."""

    def __init__(self, home: Path) -> None:
        self.claude, self.codex = FakeClaude(home), FakeCodex(home)
        self.game = self.claude.session("s-1", "Spiel", HARBOUR)
        self.offices: Offices = (OFFICE,)
        self.people: People = (person("p1", sessions=("s-0", "s-1"), folder=HARBOUR),)
        self.runs: tuple[Run, ...] | None = ()
        self.began: Mapping[str, datetime | None] = {"s-1": BEGIN}
        self.source = WatchedHelpers(
            CodexFollower(
                RolloutFiles(self.codex.sessions, lambda path: path.open("rb")), self.codex.clock
            ),
            HelperFollower(
                TranscriptHelpers(self.claude.projects, lambda path: path.open("rb")),
                self.claude.clock,
            ),
            lambda: self.offices,
            lambda: self.people,
            lambda: self.runs,
            lambda: self.began,
        )

    def state(self) -> State:
        helpers = self.source.read().value
        readings = Readings(offices=self.offices, people=self.people, helpers=helpers)
        return assemble(self.codex.now, readings, ())


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


def test_codex_and_subagents_stand_beside_the_person_who_sent_them(world: World) -> None:
    world.runs = (Run(7, BEGIN, "s-1"),)
    job = world.codex.job(folder=HARBOUR + "\\.claude\\worktrees\\tor")
    job.begins("# Tor umbauen\nErst messen. Dann bauen.")
    job.counts(3000, 2000, 100)
    world.game.helper("a1").input("Suche alle Tore. Ändere nichts.")
    [office] = world.state().offices
    [member] = office.members
    agent, codex = sorted(member.helpers, key=lambda each: each.kind, reverse=True)
    assert (codex.kind, codex.name, codex.title) == (HelperKind.CODEX, "Codex", "Tor umbauen")
    assert (codex.stage, codex.does, said(codex.sentence)) == (
        Stage.WORKING,
        Does.THINKS,
        "Denkt nach",
    )
    assert (codex.tokens, codex.model, codex.effort) == (3100, "gpt-5.6-codex", "high")
    assert (agent.kind, agent.title, said(agent.sentence)) == (
        HelperKind.SUBAGENT,
        "Suche alle Tore.",
        "Denkt nach",
    )
    assert office.guests == ()
    assert office.codex == CodexUse(1, Tokens(3000, 2000, 100))


def test_nobody_knows_who_sent_a_guest(world: World) -> None:
    world.runs = (Run(7, BEGIN, None),)
    world.codex.job().begins("Los")
    [office] = world.state().offices
    assert [each.title for each in office.guests] == ["Los"]
    assert office.members[0].helpers == ()


def test_what_works_elsewhere_is_not_the_business_of_the_office(world: World) -> None:
    world.runs = (Run(7, BEGIN, "s-1"),)
    world.codex.job(folder="D:\\Anderswo").begins("Los")
    assert world.source.read().value == Helpers()


def test_helpers_of_codex_only_add_their_tokens(world: World) -> None:
    job, nested = world.codex.job(), world.codex.job("c-2", source={"subagent": "review"})
    job.counts(10, 5, 1)
    nested.counts(20, 5, 2)
    [office] = world.state().offices
    assert [each.id for each in office.guests] == ["c-1"]
    assert office.codex == CodexUse(1, Tokens(30, 10, 3))


def test_what_has_ended_says_nothing_but_its_result(world: World) -> None:
    job, helper = world.codex.job(), world.game.helper("a1")
    job.begins("Los")
    job.runs("a", "godot")
    job.finishes("Gebaut.")
    helper.input("Los")
    helper.says("Gefunden.")
    world.began = {}
    [office] = world.state().offices
    [codex], [agent] = office.guests, office.members[0].helpers
    assert (codex.stage, codex.does, codex.sentence) == (Stage.DONE, Does.NOTHING, "")
    assert (codex.ended, codex.result) == (BEGIN, "Gebaut.")
    assert (agent.stage, agent.does, agent.sentence) == (Stage.ABORTED, Does.NOTHING, "")
    assert (agent.ended, agent.result) == (BEGIN, "Gefunden.")


def test_the_limit_of_codex_is_not_the_one_of_claude(world: World) -> None:
    resets = int((BEGIN + timedelta(hours=2)).timestamp())
    window = {"used_percent": 20, "window_minutes": 300, "resets_at": resets}
    world.codex.job().counts(1, limits={"primary": window, "secondary": None})
    state = world.state()
    assert state.limits is None
    assert state.codex_limits
    assert state.codex_limits.five_hours == Limit(20, BEGIN + timedelta(hours=2))
    assert state.codex_limits.week is None
    # Danach ist der Stand unbekannt, nicht der alte.
    world.codex.at(3 * 3600)
    state = world.state()
    assert state.codex_limits == Limits(None, None, BEGIN)


def test_the_source_says_that_a_log_looks_new(world: World) -> None:
    assert world.source.read().hint is None
    job = world.codex.job()
    job.path.write_bytes(b'{"type":"meta_v2"}\n')
    hint = world.source.read().hint
    assert said(hint) == "ein Protokoll von Codex sieht anders aus als erwartet"


def test_the_source_says_that_a_log_is_unreadable(world: World, tmp_path: Path) -> None:
    def refuses(_path: Path) -> None:
        raise PermissionError

    world.codex.job().begins("Los")
    files = RolloutFiles(world.codex.sessions, refuses)  # pyright: ignore[reportArgumentType]
    source = WatchedHelpers(
        CodexFollower(files, world.codex.clock),
        HelperFollower(
            TranscriptHelpers(tmp_path, lambda path: path.open("rb")), world.claude.clock
        ),
        lambda: world.offices,
        lambda: (),
        lambda: None,
        lambda: {},
    )
    assert said(source.read().hint) == "das Protokoll eines Helfers ist gerade nicht lesbar"


def helper(number: int, **values: object) -> Helper:
    base: dict[str, object] = {
        "kind": HelperKind.CODEX,
        "office": "hafen",
        "session": "p1",
        "name": "Codex",
        "title": "Los",
        "task": "Los. Und zwar schnell.",
        "stage": Stage.WORKING,
        "does": Does.THINKS,
        "sentence": "Denkt nach",
        "since": NOON + timedelta(minutes=number),
        "ended": None,
        "tokens": 5,
        "model": "gpt-5.6-codex",
        "effort": None,
        "folder": HARBOUR,
    }
    return Helper(id=f"h{number}", **(base | values))  # pyright: ignore[reportArgumentType]


def test_the_state_has_all_who_work_and_only_the_last_who_ended() -> None:
    ended = [helper(n, ended=NOON + timedelta(hours=1, minutes=n)) for n in range(9)]
    working = [helper(n) for n in (20, 10)]
    readings = Readings(
        offices=(OFFICE,), people=(person("p1"),), helpers=Helpers((*ended, *working))
    )
    [office] = assemble(NOON, readings, ()).offices
    shown = [each.id for each in office.members[0].helpers]
    assert shown == ["h10", "h20", "h8", "h7", "h6", "h5", "h4"]
    assert len(shown) == 2 + FINISHED_SHOWN


def test_who_works_for_somebody_unknown_is_a_guest_even_when_done() -> None:
    works = helper(1, session="weg")
    over = helper(2, session="weg", ended=NOON)
    other = helper(3, session=None, office="verein")
    mine = helper(4, ended=NOON)
    helpers = Helpers((works, over, other, mine))
    readings = Readings(offices=(OFFICE,), people=(person("p1"),), helpers=helpers)
    [office] = assemble(NOON, readings, ()).offices
    assert office.guests == (works, over)
    assert office.members[0].helpers == (mine,)


@pytest.mark.parametrize(
    ("task", "title"),
    [
        ("Bau das Tor um. Danach testen.", "Bau das Tor um."),
        ("\n\n## Auftrag: Tor\n\nBau es um.", "Auftrag: Tor"),
        ("- Version 1.2 bauen", "Version 1.2 bauen"),
        ("", ""),
        ("***\n", ""),
    ],
)
def test_a_task_in_one_sentence(task: str, title: str) -> None:
    assert in_one_sentence(task) == title


@given(st.text(max_size=3000))
def test_a_title_is_always_one_short_line(task: str) -> None:
    title = in_one_sentence(task)
    assert len(title) <= 140
    assert len(title.splitlines()) <= 1


def test_the_rest_comes_on_request_as_the_spec_says() -> None:
    world = FakeWorld()
    done = helper(2, ended=NOON, stage=Stage.DONE, does=Does.NOTHING, result="Da.", model="")
    world.helpers.answer = Helpers((helper(1, effort="high"), done))
    with running(Building(world.sources(), lambda: NOON)) as (client, _, _):
        found = client.get("/api/helfer/h1").json()
        ended = client.get("/api/helfer/h2").json()
        nobody = client.get("/api/helfer/h3")
        state = client.get("/api/stand").json()
    assert list(differences(example("/api/helfer/<id>"), found)) == []
    assert (found["ganzer_auftrag"], found["ergebnis"]) == ("Los. Und zwar schnell.", "")
    assert found["modell"] == {"kennung": "gpt-5.6-codex", "aufwand": "high"}
    assert (ended["ergebnis"], ended["modell"], ended["stand"]) == ("Da.", None, "fertig")
    assert (nobody.status_code, nobody.json()["detail"]) == (
        404,
        "Diesen Helfer kennt das Büro nicht mehr.",
    )
    [member] = state["bueros"][0]["personen"]
    assert [each["id"] for each in member["helfer"]] == ["h1", "h2"]
    assert "ganzer_auftrag" not in member["helfer"][0]


def shown(second: float) -> tuple[dict[str, tuple[str, str, str]], dict[str, str]]:
    """Je Helfer in der Vorführung seine Person, wie es steht und was er tut, dazu die Gäste."""
    sources, now = demo(second)
    readings = Readings(
        offices=sources.offices.read().value,
        people=sources.people.read().value,
        helpers=sources.helpers.read().value,
    )
    offices = assemble(now(), readings, ()).offices
    of_people = {
        each.id: (member.person.id, each.stage.value, said(each.sentence))
        for office in offices
        for member in office.members
        for each in member.helpers
    }
    return of_people, {each.id: each.stage.value for office in offices for each in office.guests}


def test_the_demo_has_everyone_from_beginning_to_end() -> None:
    assert shown(0) == ({}, {"codex-moewen": "abgebrochen"})
    assert shown(9)[0] == {"suche-kiste": ("mondhafen-spiel", "arbeitet", "Denkt nach")}
    of_people, guests = shown(70)
    assert of_people == {
        "codex-laternen": ("mondhafen-performance", "arbeitet", "Ändert laternen.gd"),
        "probe-greifer": ("mondhafen-spiel", "arbeitet", "Führt godot aus"),
        "suche-kiste": ("mondhafen-spiel", "fertig", ""),
    }
    assert guests == {"codex-wasser": "arbeitet", "codex-moewen": "abgebrochen"}


def test_in_the_demo_the_load_and_the_job_of_codex_begin_and_end_together() -> None:
    for second in range(180):
        sources, _ = demo(second)
        loads = {
            row.session
            for row in sources.usage.read().value.rows
            if any(program.name == "Codex" for program in row.load.programs)
        }
        jobs = {
            each.session
            for each in sources.helpers.read().value.helpers
            if each.kind is HelperKind.CODEX and each.session and each.ended is None
        }
        assert loads == jobs, second


def test_the_tokens_of_the_demo_grow_until_the_job_ends() -> None:
    used = [demo(second)[0].helpers.read().value.codex["mondhafen"] for second in range(180)]
    totals = [each.tokens.total for each in used]
    assert totals == sorted(totals)
    assert (used[0].jobs, used[-1].jobs) == (1, 3)
    limits = [demo(second)[0].helpers.read().value.limits for second in (0, 179)]
    first, last = (each and each.week and each.week.percent for each in limits)
    assert first
    assert last
    assert first < last


def test_words_come_from_the_catalogue() -> None:
    sources, _ = demo(70)
    sentences = [each.sentence for each in sources.helpers.read().value.helpers if each.sentence]
    assert sentences
    assert all(not isinstance(each, str) and german(each) for each in sentences)
