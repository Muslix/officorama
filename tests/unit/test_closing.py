"""Die Feierabend-Ampel: grün nur, wenn wir es wissen, und jeder Grund ist ein ganzer Satz."""

from dataclasses import replace
from datetime import datetime, timedelta

import pytest

from officorama.board.domain.actors import Actor
from officorama.board.domain.handing_over import Handed
from officorama.buero.domain.closing import UNKNOWN_CLOSING, closing, in_doubt
from officorama.buero.domain.readings import (
    Checkout,
    Checkouts,
    Closing,
    Condition,
    Load,
    NamedLoad,
    Obstacle,
    Office,
    Person,
    Program,
    Usage,
)
from officorama.git.domain.repository import Commit, Repository, Worktree
from officorama.last.domain.processes import ENDED, unknown
from officorama.shared.language import Language, catalogues, sentence
from officorama.team.domain.team import Role, Team
from tests.unit.language import german
from tests.unit.offices import NOON, person

HARBOUR = Office("hafen", "Hafen", "D:\\Hafen")
CLUB = Office("verein", "Verein", "D:\\Verein")
MAIN = Worktree("D:/Hafen", main=True)
CRANE = Worktree("D:/Hafen/.claude/worktrees/kran")
ROLES = (Role("Spiel", "spiel"), Role("Grafik", "grafik"))
FREE = Condition.FREE
GAME = person("spiel", name="Kräne", role="Spiel", condition=FREE, folder=CRANE.folder)
ART = person("grafik", name="Bilder", role="Grafik", condition=FREE, folder="D:\\Hafen")


def commit(minute: int, *docs: str) -> Commit:
    return Commit(str(minute), NOON - timedelta(minutes=minute), "Commit", docs)


def handed(minute: int) -> tuple[Handed, ...]:
    """Spiel hat vor so vielen Minuten am Board übergeben."""
    return (Handed(Actor("spiel", "Kräne", "Spiel"), NOON - timedelta(minutes=minute)),)


def light(
    *people: Person,
    worktrees: tuple[Worktree, ...] = (MAIN, CRANE),
    commits: tuple[Commit, ...] = (),
    asked: datetime = NOON,
    usage: Usage | None = None,
    makers: dict[str, tuple[str, ...]] | None = None,
    copied: tuple[str, ...] = (),
    handed: tuple[Handed, ...] = (),
) -> list[tuple[str | None, str | None, str]]:
    checkout = Checkout(Repository(asked, worktrees, commits), makers or {})
    found = closing(
        (HARBOUR,),
        people or (GAME, ART),
        usage or Usage(),
        {"hafen": Team(roles=ROLES)},
        {"hafen": checkout},
        copied,
        handed={"hafen": handed},
    )
    assert found.ready is (not found.obstacles)
    return [(row.office, row.person, german(row.reason)) for row in found.obstacles]


def test_the_pc_can_go_off_when_everything_is_saved() -> None:
    gone = replace(ART, condition=Condition.AWAY)
    assert (
        light(GAME, gone, commits=(commit(1, "spiel/KRAN.md"), commit(2)), handed=handed(1)) == []
    )


@pytest.mark.parametrize(
    ("condition", "approval", "reason"),
    [
        (Condition.WORKING, False, "Kräne arbeitet noch."),
        (Condition.WAITING_FOR_USER, False, "Kräne wartet auf deine Antwort."),
        (Condition.WAITING_FOR_USER, True, "Kräne wartet auf deine Freigabe."),
        (Condition.ON_HOLD, False, "Kräne steht auf Hold."),
    ],
)
def test_somebody_who_is_not_done(condition: Condition, approval: bool, reason: str) -> None:
    game = replace(GAME, condition=condition, needs_approval=approval)
    assert light(game, ART) == [("hafen", "spiel", reason)]


def test_unsaved_work_names_who_and_where() -> None:
    worktrees = (
        # Zwei Dateien der Grafik, eine der Leitung und eine ohne Rolle.
        replace(MAIN, changed=4, docs=("grafik/A.md", "grafik/B.md", "AUFGABEN.md"), unpushed=1),
        replace(CRANE, changed=1, unpushed=3),
        Worktree("D:/Hafen/.claude/worktrees/alt", unpushed=1),
    )
    assert light(worktrees=worktrees) == [
        ("hafen", "grafik", "Bilder hat im Hauptordner 2 Änderungen noch nicht committet."),
        ("hafen", None, "Das Team hat im Hauptordner 2 Änderungen noch nicht committet."),
        ("hafen", None, "Das Team hat im Hauptordner einen Commit noch nicht gepusht."),
        ("hafen", "spiel", "Kräne hat im Worktree kran eine Änderung noch nicht committet."),
        ("hafen", "spiel", "Kräne hat im Worktree kran 3 Commits noch nicht gepusht."),
        ("hafen", None, "Das Team hat im Worktree alt einen Commit noch nicht gepusht."),
    ]


def test_a_handover_older_than_the_last_commit_of_the_role() -> None:
    old = handed(9)
    late = [("hafen", "spiel", "Kräne hat seit dem letzten Commit keine Übergabe geschrieben.")]
    assert light(commits=(commit(2, "spiel/KRAN.md"), commit(3, "spiel/A.md")), handed=old) == late
    assert light(commits=(commit(2, "spiel/KRAN.md"),)) == late
    assert light(commits=(commit(2),), makers={"2": ("spiel",)}) == late
    # Der Commit einer anderen Rolle macht die Übergabe nicht alt.
    assert light(commits=(commit(1, "AUFGABEN.md"),), handed=old) == []
    # Eine Datei, die so heißt wie die alten Übergaben, ist eine Änderung wie jede andere.
    assert light(commits=(commit(1, "spiel/UEBERGABE.md"),), handed=old) == late


def test_whoever_takes_over_a_commit_owes_a_handover_too() -> None:
    original = commit(3)
    copy = replace(original, id="kopie")
    makers = {"kopie": ("grafik",), original.id: ("spiel",)}
    assert light(commits=(copy, original), makers=makers, handed=handed(2)) == [
        ("hafen", "grafik", "Bilder hat seit dem letzten Commit keine Übergabe geschrieben.")
    ]


def test_a_handover_is_missing_even_when_nobody_with_that_role_is_here() -> None:
    assert light(GAME, commits=(commit(2, "grafik/KRAN.md"),)) == [
        ("hafen", None, "Grafik hat seit dem letzten Commit keine Übergabe geschrieben.")
    ]


def test_whoever_finished_after_the_last_look_at_git_is_checked_again() -> None:
    a_moment_ago = NOON - timedelta(seconds=5)
    game = replace(GAME, since=NOON)
    art = replace(ART, since=NOON - timedelta(minutes=1))
    assert light(game, art, asked=a_moment_ago) == [
        ("hafen", "spiel", "Ob Kräne alles gesichert hat, wird noch geprüft.")
    ]
    # Wer noch arbeitet, hält die Ampel schon damit auf.
    working = replace(game, condition=Condition.WORKING)
    assert light(working, art, asked=a_moment_ago) == [("hafen", "spiel", "Kräne arbeitet noch.")]


def test_godot_and_blender_of_a_session_keep_the_pc_on() -> None:
    def row(session: str | None, name: str, *programs: str) -> NamedLoad:
        load = Load(1, 1, 0, 0, tuple(Program(each, 1, 1, 1, 0) for each in programs))
        return NamedLoad(name, load, session)

    game = replace(GAME, id="p1", sessions=("alt", "neu"), condition=Condition.AWAY)
    usage = Usage(
        rows=(
            row("alt", "Unbekannte Session", "Claude", "Godot"),
            row("grafik", "Bilder", "Blender", "Node"),
            row("rezepte", "Rezepte", "Godot"),
            row(None, "Übriges", "Godot", "Blender"),  # Das hat der Nutzer selbst offen.
        )
    )
    assert light(game, ART, usage=usage) == [
        ("hafen", "p1", "Für Kräne läuft noch Godot."),
        ("hafen", "grafik", "Für Bilder läuft noch Blender."),
        (None, None, "Für Rezepte läuft noch Godot."),
    ]


def test_what_the_measurement_calls_a_session_is_said_in_both_languages() -> None:
    game = Load(1, 1, 0, 0, (Program("Godot", 1, 1, 1, 0),))
    session = "0a1b2c3d-4e5f"
    usage = Usage(
        rows=(NamedLoad(unknown(session), game, session), NamedLoad(f"Kisten{ENDED}", game, "x"))
    )
    found = closing((HARBOUR,), (), usage, {}, {}).obstacles
    said = [each.reason for each in found if each.reason.key == "closing.program"]
    assert [catalogues().say(each, Language.GERMAN) for each in said] == [
        "Für Unbekannte Session 0a1b2c3d läuft noch Godot.",
        "Für Kisten (beendet) läuft noch Godot.",
    ]
    assert [catalogues().say(each, Language.ENGLISH) for each in said] == [
        "Godot is still running for unknown session 0a1b2c3d.",
        "Godot is still running for Kisten (ended).",
    ]


def test_somebody_of_a_closed_office_has_no_place_to_point_at() -> None:
    usage = Usage(rows=(NamedLoad("Alt", Load(1, 1, 0, 0, (Program("Godot", 1, 1, 1, 0),)), "x"),))
    closed = person("x", "geschlossen")
    assert light(GAME, closed, usage=usage) == [(None, None, "Für Alt läuft noch Godot.")]


def test_it_counts_for_the_whole_pc_and_names_the_office() -> None:
    missing = replace(CLUB, id="weg", name="Alte Seite", found=False)
    working = person("start", "verein", name="Startseite")

    def reasons(checkouts: Checkouts) -> list[tuple[str | None, str]]:
        found = closing((HARBOUR, CLUB, missing), (GAME, working), Usage(), {}, checkouts)
        return [(row.office, german(row.reason)) for row in found.obstacles]

    clean = Checkout(Repository(NOON, (MAIN, CRANE)))
    away = ("weg", "Der Ordner von Alte Seite ist nicht da, dort lässt sich nichts prüfen.")
    busy = ("verein", "Startseite arbeitet noch.")
    assert reasons({"hafen": clean, "verein": None}) == [busy, away]
    assert reasons({"verein": None}) == [
        ("hafen", "Ob in Hafen alles gesichert ist, wird noch geprüft."),
        busy,
        away,
    ]


def test_an_office_without_git_has_nothing_to_save() -> None:
    assert closing((CLUB,), (), Usage(), {}, {"verein": None}).ready


def test_without_an_office_we_know_nothing() -> None:
    assert closing((), (), Usage(), {}, {}) == UNKNOWN_CLOSING
    assert not UNKNOWN_CLOSING.ready


def test_doubt_keeps_what_is_known_and_is_said_once() -> None:
    known = Obstacle("hafen", "spiel", sentence("closing.working", name="Kräne"))
    assert in_doubt(Closing((known,))).obstacles == (known, *UNKNOWN_CLOSING.obstacles)
    assert in_doubt(in_doubt(Closing())) == UNKNOWN_CLOSING


def test_the_copy_the_office_wrote_itself_holds_nobody_up() -> None:
    copy = "team/BOARD.md"
    main = replace(MAIN, changed=1, docs=(copy,))
    assert light(worktrees=(main,), copied=("hafen",)) == []
    # Nur, wenn sie wirklich von uns ist, nur im Hauptordner, und nur sie.
    assert len(light(worktrees=(main,))) == 1
    assert len(light(worktrees=(main,), copied=("verein",))) == 1
    crane = replace(CRANE, changed=1, docs=(copy,))
    assert len(light(worktrees=(MAIN, crane), copied=("hafen",))) == 1
    more = replace(MAIN, changed=3, docs=(copy, "grafik/FARBEN.md"))
    reasons = [reason for _, _, reason in light(worktrees=(more,), copied=("hafen",))]
    assert len(reasons) == 2
    assert all("1 " in reason or "eine" in reason for reason in reasons), reasons
    assert light(worktrees=(replace(MAIN, changed=1),), copied=("hafen",)) != []
