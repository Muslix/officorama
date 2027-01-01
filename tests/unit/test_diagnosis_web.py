"""Die Ansicht „Diagnose“ über echtes HTTP: Quellen, Fehler, Absturz und Bericht."""

import re
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import httpx2
import pytest

from officorama.buero.adapters.demo import demo
from officorama.buero.adapters.own_files import AlertsFile
from officorama.buero.adapters.own_version import own_version
from officorama.buero.application.building import Building, Pace
from officorama.buero.application.lookout import Lookout
from officorama.buero.domain.alarms import straining
from officorama.buero.domain.readings import Alert, Condition, Office
from officorama.buero.domain.source_names import source_name
from officorama.buero.domain.unknown import in_one_line, masked, trusted
from officorama.diagnose.application.diagnostics import Diagnostics
from officorama.diagnose.application.notebook import Notebook
from officorama.diagnose.domain.trouble import Crash
from officorama.diagnose.domain.use import OwnUse
from officorama.shared.language import Language, Sentence, catalogues, sentence
from officorama.sitzungen.domain.fit import TESTED, Finding, Fit, Part
from tests.unit.language import said
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import HEADERS, running
from tests.unit.test_wire import differences, example

SAID = "Der Nutzer will ein geheimes Tor"
PASSWORD = "0123456789abcdef"  # noqa: S105 (erfunden)


class Idle:
    def use(self) -> OwnUse:
        return OwnUse(0.42, 118, NOON)


def diagnostics(crash: Crash | None = None) -> Diagnostics:
    return Diagnostics(Notebook(lambda: NOON), Idle(), "Windows", "Erika", crash, logs=False)


def demonstration(*, newer_claude: bool = False, after_crash: bool = False) -> Building:
    sources = demo(standing_at=62, newer_claude=newer_claude, after_crash=after_crash)
    return Building(*sources, pace=Pace(publish=0.01))


def allowed(client: httpx2.Client) -> dict[str, str]:
    """Was die Seite mitschickt, wenn sie etwas ändert."""
    token = client.get("/").text.split('name="kennzeichen" content="')[1].split('"')[0]
    return HEADERS | {"X-Officorama-Kennzeichen": token}


def test_the_answers_look_like_the_examples_in_the_spec() -> None:
    building = demonstration(newer_claude=True, after_crash=True)
    with running(building) as (client, _, _):
        seen = client.get("/api/diagnose").json()
        text = client.get("/api/diagnose/bericht").json()
    assert list(differences(example("/api/diagnose"), seen)) == []
    assert text.keys() == {"text"}


def test_the_demo_shows_a_newer_version_and_what_is_unknown() -> None:
    with running(demonstration(newer_claude=True)) as (client, _, _):
        state = client.get("/api/stand").json()
        seen = client.get("/api/diagnose").json()
    assert (seen["claude"]["version"], seen["claude"]["neuer"]) == ("2.2.0", True)
    assert [each["teil"] for each in seen["claude"]["befunde"]] == ["zustaende", "tokens"]
    people = [each for office in state["bueros"] for each in office["personen"]]
    assert [each["zustand"] for each in people].count("unbekannt") == 1
    assert [each["verbrauch_heute"] for each in people if each["zustand"] != "weg"].count(None) == 1
    assert state["bueros"][0]["verbrauch_heute"] is None
    assert state["bueros"][0]["verbrauch"]["heute"]["personen"] is None
    [hint] = [each["hinweis"] for each in state["quellen"] if not each["ok"]]
    assert hint == "Zustände und Tokens unbekannt, Version 2.2.0 ist neuer als geprüft"


def test_the_demo_runs_the_tested_version_by_itself() -> None:
    with running(demonstration()) as (client, _, _):
        state = client.get("/api/stand").json()
        seen = client.get("/api/diagnose").json()
    assert seen["claude"] == {
        "version": TESTED,
        "geprueft": TESTED,
        "neuer": False,
        "nachgesehen": False,
        "befunde": [],
    }
    assert (seen["absturz"], all(each["ok"] for each in state["quellen"])) == (None, True)
    assert [(each["art"], each["anzahl"]) for each in seen["fehler"]] == [
        ("TypeError", 1),
        ("TimeoutExpired", 3),
    ]


def test_after_a_crash_it_waits_in_for_you_until_understood() -> None:
    with running(demonstration(after_crash=True)) as (client, _, _):
        [notice] = [
            each
            for each in client.get("/api/stand").json()["fuer_dich"]
            if each["id"].startswith("absturz:")
        ]
        assert "ist beim letzten Mal abgestürzt, um 07:48 Uhr" in notice["text"]
        assert client.get("/api/diagnose").json()["absturz"]["art"] == "MemoryError"
        done = client.post(f"/api/warnungen/{notice['id']}/verstanden", headers=allowed(client))
        assert done.status_code == 204


def test_a_real_crash_is_understood_for_good(tmp_path: Path) -> None:
    crash = Crash(NOON - timedelta(days=1), NOON - timedelta(hours=1))
    lookout = Lookout(AlertsFile(tmp_path), lambda: NOON)
    [alert] = lookout.look((), None, None, {}, crash=crash)
    assert (alert.id, alert.since) == ("absturz:20261228T110000", crash.at)
    assert "um 11:00 Uhr" in said(alert.text)
    lookout.acknowledge(alert.id)
    again = Lookout(AlertsFile(tmp_path), lambda: NOON)
    assert again.look((), None, None, {}, crash=crash) == ()


def test_an_end_without_a_word_does_not_name_the_start_as_the_time_of_the_crash(
    tmp_path: Path,
) -> None:
    began = NOON - timedelta(hours=4)
    lookout = Lookout(AlertsFile(tmp_path), lambda: NOON)
    [alert] = lookout.look((), None, None, {}, crash=Crash(began))
    assert (alert.id, alert.since) == ("absturz:20261228T080000", began)
    assert said(alert.text) == (
        "Das Büro endete beim letzten Mal ohne ein Wort. Gestartet war es um 08:00 Uhr."
        " Unter „Diagnose“ steht, was bekannt ist."
    )


def test_the_day_in_the_demo_shows_when_the_state_became_unknown() -> None:
    with running(demonstration(newer_claude=True)) as (client, _, _):
        day = client.get("/api/verlauf", params={"tag": "2026-12-28"}).json()
        since = {"seit": "2026-12-28T14:30:00+01:00"}
        away = client.get("/api/abwesenheit", params=since)
    rows = [
        [each["zustand"] for each in person["zeiten"]]
        for office in day["bueros"]
        for person in office["personen"]
    ]
    [mixed] = [row for row in rows if "unbekannt" in row]
    assert mixed[0] != "unbekannt"
    assert (away.status_code, away.json().get("verbrauch")) == (200, None)


@pytest.fixture
def world() -> FakeWorld:
    return FakeWorld()


@pytest.fixture
def client_of(world: FakeWorld) -> Building:
    sources = replace(world.sources(), diagnostics=diagnostics(), version=lambda: "v1")
    return Building(sources, lambda: NOON, Pace(publish=0.01))


def test_a_source_that_breaks_is_told_with_its_time(world: FakeWorld, client_of: Building) -> None:
    world.usage.answer = ValueError(SAID)
    with running(client_of) as (client, _, _):
        seen = client.get("/api/diagnose").json()
    rows = {each["name"]: each for each in seen["quellen"]}
    assert rows["Last"]["hinweis"] == "unerwarteter Fehler (ValueError)"
    assert rows["Last"]["gelesen"] == rows["Git"]["gelesen"] == "2026-12-28T12:00:00+00:00"
    assert rows["Git"]["dauer_ms"] >= 0
    assert SAID not in str(seen)


def test_a_source_that_never_answered_has_no_time(world: FakeWorld) -> None:
    building = Building(
        replace(world.sources(), diagnostics=diagnostics()), lambda: NOON, Pace(publish=0.01)
    )
    pulses = building.pulses()
    assert {(each.read, each.seconds) for each in pulses} == {(None, None)}


def test_a_fault_in_the_page_is_told_and_the_report_quotes_nobody(
    world: FakeWorld, client_of: Building
) -> None:
    """Kein Gesprächstext und kein Kennwort, egal wo sie stehen."""
    world.people.answer = (
        person(sentence=SAID, title=f"[Büro {PASSWORD}] {SAID}", condition=Condition.FREE),
    )
    world.people.hint = SAID
    world.teams.answer = OSError(f"{SAID} {PASSWORD}")
    fault = {
        "art": "SyntaxError",
        "meldung": f"Unexpected token, {SAID} {PASSWORD}",
        "stapel": f"SyntaxError: {SAID}\n at x (http://127.0.0.1/static/panels/card.mjs:3:9)",
    }
    with running(client_of) as (client, _, _):
        assert client.post("/api/diagnose/fehler", json=fault, headers=HEADERS).status_code == 403
        headers = allowed(client)
        assert client.post("/api/diagnose/fehler", json=fault, headers=headers).status_code == 204
        too_long = fault | {"stapel": "x" * 5001}
        refused = client.post("/api/diagnose/fehler", json=too_long, headers=headers)
        assert refused.status_code == 422
        [trouble] = client.get("/api/diagnose").json()["fehler"]
        text = client.get("/api/diagnose/bericht").json()["text"]
    assert trouble == {
        "text": "Fehler in der Seite",
        "zuletzt": "2026-12-28T12:00:00+00:00",
        "anzahl": 1,
        "art": "SyntaxError",
        "stellen": ["panels/card.mjs:3:9"],
    }
    assert "`panels/card.mjs:3:9`" in text
    assert "- Personen: … · " in text
    for secret in (SAID, "geheim", PASSWORD):
        assert secret not in text


def test_an_office_in_the_home_of_the_user_keeps_its_whole_line(
    world: FakeWorld, client_of: Building
) -> None:
    world.offices.answer = (Office("heim", "Heim", r"C:\Users\Erika"),)
    with running(client_of) as (client, _, _):
        text = client.get("/api/diagnose/bericht").json()["text"]
    assert r"C:\Users\<Benutzer>, gefunden: ja, Modell: " in text
    assert "eigene Rollen: 0" in text
    assert "Erika" not in text


def test_every_source_has_a_name_in_every_language(client_of: Building) -> None:
    names = {pulse.status.name for pulse in client_of.pulses()} | {"Verlauf"}
    assert {name for name in names if isinstance(source_name(name), str)} == {"Claude Code"}


def test_only_warnings_about_someone_unknown_fall_away() -> None:
    """Der volle PC ist gemessen: Das stimmt auch, wenn wir von niemandem wissen, was er tut."""
    everyone = (person("p1"), person("p2"))
    full = straining(NOON, sentence("alert.strain", parts=sentence("alert.strain_cpu")))
    about = Alert("kreis:p1", "hafen", "p1", "Dreht sich im Kreis", NOON)

    def kept(*unknown: str) -> tuple[Alert, ...]:
        what = sentence("fit.status_unknown", status="paused")
        found = Finding(Part.STATES, what, frozenset(unknown))
        shown = masked(everyone, Fit("2.2.0", True, (found,)))
        return trusted((full, about), everyone, shown)

    assert [kept(), kept("p2"), kept("p1", "p2")] == [(full, about), (full, about), (full,)]


def test_the_report_speaks_the_language_of_the_page() -> None:
    building = Building(*demo(standing_at=62, language=Language.ENGLISH), pace=Pace(publish=0.01))
    with running(building) as (client, _, _):
        text = client.get("/api/diagnose/bericht").json()["text"]
    assert text.startswith("# Officorama, diagnosis\n")
    assert "- People: fine · " in text


def test_every_part_has_a_name() -> None:
    fit = Fit("2.2.0", True, tuple(Finding(part, sentence("fit.rows_unknown")) for part in Part))
    assert said(in_one_line(fit)).startswith(
        "Zustände und Tätigkeiten und Tokens und Schreiben und Hold unbekannt"
    )


def test_in_english_only_the_first_part_is_capitalised() -> None:
    def line(*parts: Part) -> str:
        fit = Fit(
            "2.2.0", True, tuple(Finding(part, sentence("fit.rows_unknown")) for part in parts)
        )
        hint = in_one_line(fit)
        assert isinstance(hint, Sentence)
        return catalogues().say(hint, Language.ENGLISH).split(" unknown")[0]

    assert line(Part.STATES, Part.TOKENS) == "States and tokens"
    assert line(Part.TOKENS) == "Tokens"
    assert line(*Part) == "States and activities and tokens and messages and Hold"


def test_the_own_version_comes_from_git(tmp_path: Path) -> None:
    assert re.fullmatch(r"v\d+\.\d+\.\d+(-\d+-g[0-9a-f]+)?|[0-9a-f]{7,}", own_version())
    assert own_version(tmp_path) == ""


def test_an_installed_version_says_itself_which_one_it_is(tmp_path: Path) -> None:
    (tmp_path / "VERSION").write_text("v0.13.0", encoding="utf-8")
    assert own_version(tmp_path) == "v0.13.0"
