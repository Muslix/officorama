"""Versionen, Releases und was seit der laufenden Fassung dazukam."""

import json
import os
import sys
from ast import literal_eval
from datetime import datetime
from pathlib import Path

import pytest

from officorama.fassung.adapters.github import REPOSITORIES, GitHub, installed_gh
from officorama.fassung.domain.release import (
    FIXED,
    NEW,
    Asset,
    Release,
    archives_of,
    news,
    section,
)
from officorama.fassung.domain.updating import UpdateError
from officorama.fassung.domain.version import Version
from tests.unit.offices import NOON

BODY = """## New

- Der Kran dreht sich (TB-12) (#34)
- Die Tür quietscht (leise) (TB-1, TB-2) (#35)

## Fixed

- Kein Strich

## Under the hood

- Aufgeräumt (#36)

6 merges since v0.12.0."""
BEFORE = BODY.replace("## New", "## Neu").replace("## Fixed", "## Behoben")


def a_release(tag: str, *new: str, archive: bool = True) -> Release:
    version = Version.exactly(tag)
    assert version
    asset = Asset(archives_of(version)[0], 10) if archive else None
    return Release(version, NOON, new, (f"Fehler vor {tag}",), asset)


@pytest.mark.parametrize(
    ("name", "exactly", "at_least"),
    [
        ("v0.12.0", "v0.12.0", "v0.12.0"),
        ("v0.12.0-3-gcf04c60", "None", "v0.12.0"),
        ("cf04c60", "None", "None"),
        ("0.12.0", "None", "None"),
        ("", "None", "None"),
        ("v1.2", "None", "None"),
    ],
)
def test_a_version_is_read_from_its_name(name: str, exactly: str, at_least: str) -> None:
    assert (str(Version.exactly(name)), str(Version.at_least(name))) == (exactly, at_least)


def test_versions_are_ordered_by_number_and_not_by_letter() -> None:
    names = ["v0.10.0", "v0.9.1", "v1.0.0", "v0.9.0"]
    ordered = sorted(version for name in names if (version := Version.exactly(name)))
    assert [str(each) for each in ordered] == ["v0.9.0", "v0.9.1", "v0.10.0", "v1.0.0"]


@pytest.mark.parametrize("body", [BODY, BEFORE])
def test_a_section_comes_without_the_keys_of_the_items(body: str) -> None:
    assert section(body, NEW) == ("Der Kran dreht sich", "Die Tür quietscht (leise)")
    assert section(body, FIXED) == ("Kein Strich",)
    assert section("", NEW) == ()


def test_news_are_everything_since_the_running_version_newest_first() -> None:
    releases = [a_release(f"v0.{minor}.0", f"Neu in {minor}") for minor in (12, 14, 13)]
    found = news(releases, Version(0, 12, 0))
    assert found
    assert str(found.release.version) == "v0.14.0"
    assert found.new == ("Neu in 14", "Neu in 13")
    assert found.fixed == ("Fehler vor v0.14.0", "Fehler vor v0.13.0")


def test_there_are_no_news_for_the_newest_and_for_a_state_behind_it() -> None:
    releases = [a_release("v0.12.0")]
    assert news(releases, Version(0, 12, 0)) is None
    assert news(releases, Version(0, 13, 0)) is None
    assert news([], None) is None


def test_a_release_without_files_is_nothing_to_install() -> None:
    old = a_release("v0.12.0", archive=False)
    assert news([old], Version(0, 11, 0)) is None
    # Ein neueres ohne Dateien zählt auch nicht zu dem, was man bekäme.
    found = news([a_release("v0.13.0", "x"), a_release("v0.14.0", "y", archive=False)], old.version)
    assert found
    assert (str(found.release.version), found.new) == ("v0.13.0", ("x",))


def test_if_nobody_knows_what_is_running_only_the_newest_counts() -> None:
    found = news([a_release("v0.12.0", "a"), a_release("v0.13.0", "b")], None)
    assert found
    assert found.new == ("b",)


# Über `gh`


def fake_gh(folder: Path, body: str) -> GitHub:
    """Ein Programm, das sich merkt, womit es gerufen wurde, und dann `body` tut."""
    script = folder / "gh.py"
    file = str(folder / "gerufen")
    text = f"import os, sys\nopen({file!r}, 'a').write(repr(sys.argv[1:]) + '\\n')\n"
    script.write_text(text + body, encoding="utf-8")
    starter = folder / "gh"
    starter.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n', encoding="utf-8")
    starter.chmod(0o755)
    return GitHub(str(starter))


def calls(folder: Path) -> list[list[str]]:
    lines = (folder / "gerufen").read_text(encoding="utf-8").splitlines()
    return [literal_eval(line) for line in lines]


def asks_for(repository: str) -> list[str]:
    return ["api", "--hostname", "github.com", f"repos/{repository}/releases"]


def only_in(repository: str) -> str:
    """Jedes andere gibt es nicht."""
    return (
        f"if sys.argv[1] == 'api' and 'repos/{repository}/releases' not in sys.argv:\n"
        "    sys.stderr.write('gh: Not Found (HTTP 404)'); sys.exit(1)\n"
        f"print({ANSWER!r})"
    )


posix = pytest.mark.skipif(os.name == "nt", reason="braucht eine Shell")

ANSWER = """[
 {"tag_name": "v0.13.0", "body": "## New\\n\\n- Ein Kran (TB-1) (#2)", "draft": false,
  "prerelease": false, "published_at": "2026-12-27T10:00:00Z", "assets": [
   {"name": "teambuero-v0.13.0.zip", "size": 7}, {"name": "teambuero-v0.13.0.zip.sha256", "size": 1}
 ]},
 {"tag_name": "v0.12.0", "body": null, "draft": false, "prerelease": false,
  "published_at": "2026-12-26T10:00:00Z", "assets": [{"name": "teambuero-v0.12.0.zip", "size": 7}]},
 {"tag_name": "probe", "body": "", "draft": false, "prerelease": false,
  "published_at": "2026-12-26T10:00:00Z", "assets": []},
 {"tag_name": "v0.14.0", "body": "", "draft": true, "prerelease": false, "published_at": null,
  "assets": []}
]"""


@posix
def test_the_releases_come_from_the_own_repository_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GH_HOST", "anderswo.example")
    shelf = fake_gh(tmp_path, f"assert 'GH_HOST' not in os.environ\nprint({ANSWER!r})")
    whole, partly = shelf.releases()
    assert calls(tmp_path) == [asks_for("Muslix/officorama")]
    assert (whole.version, whole.new, whole.archive) == (
        Version(0, 13, 0),
        ("Ein Kran",),
        Asset("teambuero-v0.13.0.zip", 7),
    )
    assert whole.published == datetime.fromisoformat("2026-12-27T10:00:00+00:00")
    # Ohne Prüfsumme gibt es nichts zu vergleichen, also auch nichts einzurichten.
    assert (partly.version, partly.archive) == (Version(0, 12, 0), None)


@posix
@pytest.mark.parametrize("renamed", [False, True])
@pytest.mark.parametrize("asked", [False, True])
def test_the_repository_is_found_under_both_names(
    tmp_path: Path, renamed: bool, asked: bool
) -> None:
    """Umbenannt wird es erst später (ADR 0085). Geladen wird von dort, wo es die Releases gab."""
    there = REPOSITORIES[0 if renamed else 1]
    shelf = fake_gh(tmp_path, only_in(there))
    if asked:
        assert len(shelf.releases()) == 2
    shelf.fetch(Version(0, 13, 0), "officorama-v0.13.0.zip", tmp_path)
    *asks, loads = calls(tmp_path)
    assert asks == [asks_for(each) for each in REPOSITORIES[: 1 if renamed else 2]]
    assert loads[:5] == ["release", "download", "v0.13.0", "--repo", f"github.com/{there}"]
    assert loads[5:9] == ["--pattern", "officorama-v0.13.0.zip", "--dir", str(tmp_path)]


@posix
def test_only_a_missing_repository_leads_to_the_name_of_before(tmp_path: Path) -> None:
    with pytest.raises(UpdateError):
        fake_gh(tmp_path, "sys.stderr.write('no such host'); sys.exit(1)").releases()
    assert calls(tmp_path) == [asks_for("Muslix/officorama")]


@posix
def test_the_new_name_of_the_archive_counts_first(tmp_path: Path) -> None:
    names = ("officorama-v0.13.0.zip", "teambuero-v0.13.0.zip")
    sizes = [(name + end, 7) for name in reversed(names) for end in ("", ".sha256")]
    assets = json.dumps([{"name": name, "size": size} for name, size in sizes])
    answer = ANSWER.replace(ANSWER[ANSWER.index("[\n   {") : ANSWER.index("]}") + 1], assets, 1)
    whole, _ = fake_gh(tmp_path, f"print({answer!r})").releases()
    assert whole.archive == Asset("officorama-v0.13.0.zip", 7)


@posix
@pytest.mark.parametrize(
    ("body", "key"),
    [
        ("sys.exit(4)", "sign_in"),
        ("sys.stderr.write('gh: Bad credentials (HTTP 401)'); sys.exit(1)", "sign_in"),
        ("sys.stderr.write('gh: Not Found (HTTP 404)'); sys.exit(1)", "no_access"),
        ("sys.stderr.write('dial tcp: no such host'); sys.exit(1)", "no_answer"),
        ("print('<html>')", "unclear"),
        ("import time; time.sleep(60)", "no_answer"),
    ],
)
def test_what_goes_wrong_is_said_in_a_sentence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, body: str, key: str
) -> None:
    monkeypatch.setattr("officorama.fassung.adapters.github.QUICK", 0.5)
    with pytest.raises(UpdateError) as caught:
        fake_gh(tmp_path, body).releases()
    assert getattr(caught.value.why, "key", None) == f"update.{key}"
    assert str(caught.value)
    assert ("Muslix/officorama" in str(caught.value)) == (key == "no_access")


def test_without_gh_the_office_says_how_to_get_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path))
    assert installed_gh() == "gh"
    with pytest.raises(UpdateError, match="winget install GitHub"):
        GitHub().releases()
