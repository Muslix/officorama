"""Die Team-Dateien eines Projekts über mehrere Runden, mit erfundenen Dateien auf der Platte."""

import os
from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.team.adapters.project_files import LARGEST, ProjectFiles
from officorama.team.application.following import SELDOM, TeamFollower
from officorama.team.domain.old_handovers import TEMPLATES, OldHandover
from officorama.team.domain.tasks import TaskList, read_tasks
from officorama.team.domain.team import (
    Check,
    Former,
    Job,
    Leftover,
    Note,
    OldRules,
    Plan,
    Question,
    Role,
    Round,
    Stage,
    Task,
    Team,
)
from officorama.team.ports.project import UnreadableError

SAMPLES = Path(__file__).parents[1] / "team_files"
MORNING = datetime(2026, 12, 28, 9, tzinfo=UTC)

SHEET = TaskList(
    questions=(
        Question(
            number="F1",
            text="Soll der Hafen bei Sturm offen bleiben?",
            recommendation="Ja, aber die Kräne stehen",
            found_in="docs/hafen/WETTER.md",
            since=MORNING,
        ),
    ),
    tasks=(
        Task(
            "17",
            "Nebel über dem Wasser",
            "Grafik",
            "man die Einfahrt noch erkennt",
            "13",
            Stage.NEXT,
        ),
        Task(
            "12",
            "Der Kran hält die Kiste",
            "Spiel",
            "50 Kisten ohne Verlust verladen sind",
            "",
            Stage.RUNNING,
            reopened=1,
        ),
        Task(
            "13",
            "Leuchtturm für die Einfahrt",
            "Grafik",
            "er bei Tag und Nacht steht",
            "",
            Stage.RUNNING,
        ),
        Task("8", "Schiffe legen am richtigen Kai an", "Spiel", "", "", Stage.DONE),
        Task("9", "Container in vier Farben", "Grafik", "", "", Stage.DONE),
    ),
)
"""Was in `AUFGABEN.md` steht."""

HARBOUR = Team(
    leftover=Leftover(
        notes=(
            Note(
                "21.12.2026",
                "Spiel",
                "Schiffe erst drehen, dann anlegen",
                "docs/spiel/ANLEGEN.md",
                "Industrie",
            ),
            Note(
                "23.12.2026",
                "Grafik",
                "Kleine Teile zusammenfassen: a | b",
                "Hafen lädt doppelt so schnell",
                "alle",
            ),
        ),
    ),
    former=Former(
        rounds=(
            Round(
                1,
                MORNING.astimezone().replace(day=23, hour=0),
                "Jede Aufgabe hatte einen klaren Schluss.",
                "Zwei Leute haben denselben Fehler gesucht.",
                "Wer einen Fehler sucht, sagt es vorher der Leitung.",
            ),
            Round(
                2,
                MORNING,
                "Der Zettel hat drei Leuten geholfen. Der Hafen lädt schnell.",
                "Der Kran galt zu früh als fertig.",
                "Fertig ist erst, was nach dem Laden noch geht.",
            ),
        ),
        checks=(
            Check(
                1,
                "Wer einen Fehler sucht, sagt es vorher der Leitung.",
                "doppelte Suchen",
                "3",
                "0",
                "wirkt",
            ),
            Check(
                2,
                "Fertig ist erst, was nach dem Laden noch geht.",
                "wieder offene Aufgaben",
                "2",
                "",
                "",
            ),
        ),
    ),
    due=3,
    roles=(
        Role("Leitung", "leitung"),
        Role("Spiel", "spiel"),
        Role("Grafik", "grafik"),
        Role("Tester", "tester"),
        Role("Prüfer", "pruefer"),
    ),
    jobs=(
        Job("Leitung", "verteilt die Aufgaben"),
        Job("Spiel", "baut das Spiel"),
        Job("Grafik", "baut die Modelle"),
        Job("Tester", "prüft alles"),
        Job("Prüfer", "misst, ob Änderungen wirken"),
    ),
)
"""Das steht in beiden Fassungen."""


class Disk:
    """Ein Projekt auf der Platte, dessen Uhr der Test stellt."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.now = MORNING
        self.opened: list[str] = []
        self.follower = TeamFollower(
            ProjectFiles(folder, self.open_file),
            lambda: self.now,
        )

    def open_file(self, path: Path) -> BinaryIO:
        self.opened.append(path.relative_to(self.folder / "docs").as_posix())
        return path.open("rb")

    def write(self, name: str, content: str | bytes) -> None:
        path = self.folder / "docs" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        self.now += timedelta(minutes=1)
        os.utime(path, (self.now.timestamp(), self.now.timestamp()))

    def copy(self, sample: str, encoded: Callable[[str], bytes] = str.encode) -> None:
        source = SAMPLES / sample / "docs"
        for path in sorted(source.rglob("*.md")):
            self.now = MORNING - timedelta(minutes=1)
            name = path.relative_to(source).as_posix()
            self.write(name, encoded(path.read_text(encoding="utf-8")))

    def edit(self, name: str, old: str, new: str) -> None:
        text = (self.folder / "docs" / name).read_text(encoding="utf-8")
        assert old in text
        self.write(name, text.replace(old, new))


@pytest.fixture
def disk(tmp_path: Path) -> Disk:
    return Disk(tmp_path)


def from_windows(text: str) -> bytes:
    return text.replace("\n", "\r\n").encode("utf-8-sig")


def from_powershell(text: str) -> bytes:
    return text.replace("\n", "\r\n").encode("utf-16")


def without_sheet(team: Team | None) -> Team:
    """Der ganze Text der Dateien steht auch darin, hier zählt, was daraus gelesen ist. Die alten
    Übergaben haben eigene Tests."""
    assert team
    left = replace(team.leftover, sheet="")
    return replace(team, leftover=left, old_handovers=(), rules=OldRules())


def read(team: Team | None) -> TaskList:
    """Was die Übernahme in `AUFGABEN.md` findet."""
    assert team
    return read_tasks(team.leftover.sheet, MORNING)


@pytest.mark.parametrize("encoded", [str.encode, from_windows, from_powershell])
@pytest.mark.parametrize("sample", ["ordentlich", "unordentlich"])
def test_tidy_and_messy_files_say_the_same(
    disk: Disk, sample: str, encoded: Callable[[str], bytes]
) -> None:
    disk.copy(sample, encoded)
    look = disk.follower.look()
    assert look.team
    # In der unordentlichen hat der Prüfer keinen Ordner, dafür will ein Fremder aus `docs` hinaus.
    assert look.team.roles[:4] == HARBOUR.roles[:4]
    assert [job.role for job in look.team.jobs[:5]] == [role.name for role in HARBOUR.roles]
    checks = tuple(sorted(look.team.former.checks, key=lambda check: check.round or 0))
    first, last = look.team.former.rounds
    # In der unordentlichen steht bei der ersten nur die Änderung.
    assert (first.good, first.bad) == ("", "") or sample == "ordentlich"
    known = HARBOUR.former.rounds[0]
    first = replace(first, good=known.good, bad=known.bad)
    former = replace(look.team.former, rounds=(first, last), checks=checks)
    team = replace(look.team, roles=HARBOUR.roles, jobs=HARBOUR.jobs, former=former)
    decided = ("Dürfen Schiffe hupen? nur mittags",) if sample == "unordentlich" else ()
    left = replace(HARBOUR.leftover, decisions=decided)
    assert without_sheet(team) == replace(HARBOUR, leftover=left)
    assert (look.unreadable, look.unread) == ((), ())
    assert replace(read(team), decisions=()) == SHEET


def test_the_lead_may_write_who_does_what_instead_of_moving_the_tasks(disk: Disk) -> None:
    disk.copy("verteilt")
    look = disk.follower.look()
    assert look.unread == ()
    left = read(look.team)
    assert [(task.number, task.who) for task in left.tasks if task.stage is Stage.RUNNING] == [
        ("1", "Grafik"),
        ("2", "Performance"),
        ("6", "Tester"),
    ]
    # Jede steht genau einmal da, der Rest bleibt, wo er war.
    numbers = [(task.number, task.stage) for task in left.tasks]
    assert [number for number, stage in numbers if stage is Stage.NEXT] == ["1b", "3", "13"]
    assert [number for number, stage in numbers if stage is Stage.DONE] == ["4"]
    assert left.plans == (
        Plan("Grafik", "1", "Leuchtturm für die Einfahrt", "1b, Leuchtturm: nur die Laterne"),
        Plan("Performance", "2", "Keine Ruckler mehr bei Nacht", "5a auf nacht"),
        Plan(
            "Tester",
            "6",
            "Speichern und Laden mit fahrenden Kränen",
            "13; frisch Fertiges geht vor",
        ),
        Plan(
            "Industrie",
            "",
            "Pause, weil höchstens vier gleichzeitig arbeiten",
            "Mängel aus 6 oder die Messreihe zu 3, danach 11",
        ),
    )


def test_a_filled_table_nobody_understands_is_named(disk: Disk) -> None:
    disk.write("team/AUFGABEN.md", "## In Arbeit\n|Person|Gerade|\n|---|---|\n|Grafik|Turm|\n")
    look = disk.follower.look()
    assert (look.unreadable, look.unread) == ((), ("In Arbeit",))
    disk.write("team/AUFGABEN.md", "## In Arbeit\n|Wer|Läuft|\n|---|---|\n|Grafik|Turm malen|\n")
    assert disk.follower.look().unread == ()


def test_a_project_without_team_files_has_nothing_to_take_over(disk: Disk) -> None:
    assert disk.follower.look().team == Team()
    disk.write("spiel/UEBERGABE.md", "## Rückblick\nHallo")
    disk.write("team/NOTIZEN.md", "Hallo")
    look = disk.follower.look()
    assert (look.team, look.unreadable) == (Team(), ())


def test_one_file_is_enough(disk: Disk) -> None:
    disk.write("team/BRETT.md", "|Technik|\n|---|\n|Drehen|")
    team = disk.follower.look().team
    assert team == Team(leftover=Leftover(notes=(Note("", "", "Drehen", "", ""),)))
    (disk.folder / "docs/team/BRETT.md").unlink()
    disk.now += SELDOM
    assert disk.follower.look().team == Team()


def test_only_changed_files_are_opened_again(disk: Disk) -> None:
    disk.copy("ordentlich")
    disk.follower.look()
    assert len(disk.opened) == len(set(disk.opened)) == 8
    disk.opened.clear()
    assert without_sheet(disk.follower.look().team) == HARBOUR
    assert disk.opened == []
    disk.edit("team/BRETT.md", "Kleine Teile", "Große Teile")
    look = disk.follower.look()
    assert disk.opened == ["team/BRETT.md"]
    assert look.team
    assert look.team.leftover.notes[1].technique == "Große Teile zusammenfassen: a | b"


def test_a_verdict_written_later_is_read_too(disk: Disk) -> None:
    disk.copy("ordentlich")
    disk.follower.look()
    disk.edit("team/PRUEFUNG.md", "| 2 | | |", "| 2 | 2 | nicht messbar |")
    team = without_sheet(disk.follower.look().team)
    assert (team.former.checks[1].after, team.former.checks[1].verdict) == ("2", "nicht messbar")
    assert team.former.rounds == HARBOUR.former.rounds


NOT_TEXT = b"## In Arbeit\n\xff\xfa\n"


@pytest.mark.parametrize("broken", [NOT_TEXT, b"#" * (LARGEST + 1)])
def test_an_unreadable_file_keeps_its_last_content(disk: Disk, broken: bytes) -> None:
    disk.copy("ordentlich")
    disk.follower.look()
    disk.write("team/AUFGABEN.md", broken)
    for _ in range(2):  # auch beim zweiten Mal noch, obwohl sich nichts geändert hat
        look = disk.follower.look()
        assert read(look.team) == SHEET, "auch die Fragen kennen wir noch"
        assert look.unreadable == ("team/AUFGABEN.md",)
    disk.write("team/AUFGABEN.md", "Leer.")
    look = disk.follower.look()
    assert look.team
    assert (look.team.leftover.sheet, look.unreadable) == ("Leer.", ())


def test_what_still_belongs_on_the_board_is_looked_for_once_a_minute(disk: Disk) -> None:
    """Es gilt nicht, bis der Nutzer es holt: Alle zwei Sekunden nachzusehen, wäre umsonst."""
    disk.copy("ordentlich")
    before = disk.follower.look().team
    path = disk.folder / "docs/team/AUFGABEN.md"
    path.write_text("Fast leer.", encoding="utf-8")
    (disk.folder / "docs/team/BRETT.md").write_bytes(NOT_TEXT)
    disk.now += SELDOM - timedelta(seconds=1)
    look = disk.follower.look()
    assert (look.team, look.unreadable) == (before, ())
    disk.now += timedelta(seconds=1)
    for _ in range(2):  # Dazwischen bleibt es dabei, auch die Datei, die sich nicht lesen lässt.
        look = disk.follower.look()
        assert look.team
        assert look.team.leftover.sheet == "Fast leer."
        assert look.team.leftover.notes == HARBOUR.leftover.notes
        assert look.unreadable == ("team/BRETT.md",)


def test_from_a_file_unreadable_from_the_start_nothing_is_known(disk: Disk) -> None:
    (disk.folder / "docs/team/AUFGABEN.md").mkdir(parents=True)
    look = disk.follower.look()
    assert look.unreadable == ("team/AUFGABEN.md",)
    assert look.team == Team()


def test_a_file_where_a_folder_should_be_means_there_is_nothing(tmp_path: Path) -> None:
    (tmp_path / "docs").write_text("kein Ordner", encoding="utf-8")
    assert ProjectFiles(tmp_path, lambda path: path.open("rb")).page("team/BRETT.md") is None


def test_a_table_that_cannot_be_read_is_unclear_and_keeps_its_last_rows(disk: Disk) -> None:
    disk.write("team/ABLAUF.md", ROLES)
    before = disk.follower.look().team
    disk.write("team/ABLAUF.md", NOT_TEXT)
    team = disk.follower.look().team
    assert (before.unclear, team.unclear, team.jobs) == (False, True, before.jobs)


def test_with_other_roles_it_looks_again_at_once(disk: Disk) -> None:
    crew: dict[str, tuple[str, ...]] = {}
    follower = TeamFollower(
        ProjectFiles(disk.folder, disk.open_file), lambda: disk.now, lambda: dict(crew)
    )
    disk.write("klang/UEBERGABE.md", "Zu laut.")
    assert follower.look().team.old_handovers == ()
    crew["Ton"] = ("Klang",)
    [old] = follower.look().team.old_handovers
    assert (old.role, old.file) == ("Ton", "docs/klang/UEBERGABE.md")


def test_a_locked_file_is_unreadable_until_it_is_free(disk: Disk) -> None:
    disk.write("team/BRETT.md", "|Technik|\n|---|\n|Drehen|")

    def locked(_path: Path) -> BinaryIO:
        raise PermissionError

    files = ProjectFiles(disk.folder, locked)
    with pytest.raises(UnreadableError, match="PermissionError"):
        files.page("team/BRETT.md")
    assert disk.follower.look().team


ROLES = "|Rolle|Ordner|\n|---|---|\n|Ton|docs/ton|\n|Spiel|docs/spiel|"


def old_ones(disk: Disk) -> tuple[OldHandover, ...]:
    team = disk.follower.look().team
    assert team
    return team.old_handovers


def test_old_handovers_are_only_found_and_never_count(disk: Disk) -> None:
    disk.copy("ordentlich")
    names = ("Spiel", "Grafik", "Tester")
    assert old_ones(disk) == tuple(
        OldHandover(name, f"docs/{name.casefold()}/UEBERGABE.md", MORNING) for name in names
    )


@pytest.mark.parametrize("template", TEMPLATES)
def test_an_old_file_nobody_wrote_into_has_nothing_to_bring_along(
    disk: Disk, template: str
) -> None:
    disk.write("team/ABLAUF.md", ROLES)
    disk.write("ton/UEBERGABE.md", template)
    disk.write("spiel/UEBERGABE.md", template.replace("\n", " Spiel\n", 1) + "\nDer Greifer hält.")
    ton, spiel = old_ones(disk)
    assert (ton.written, spiel.written) == (None, disk.now)
    disk.write("ton/UEBERGABE.md", "# Übergabe Ton\n\n")
    assert old_ones(disk)[0].written is None


def test_two_roles_may_have_shared_a_folder(disk: Disk) -> None:
    disk.write("team/ABLAUF.md", "|Rolle|Ordner|\n|---|---|\n|Spiel|docs/a|\n|Grafik|docs/a|")
    disk.write("a/UEBERGABE.md", "Der Greifer hält.")
    assert [(old.role, old.file) for old in old_ones(disk)] == [
        ("Spiel", "docs/a/UEBERGABE.md"),
        ("Grafik", "docs/a/UEBERGABE.md"),
    ]


def test_an_old_handover_is_found_beside_a_folder_that_is_gone(disk: Disk) -> None:
    disk.write("team/ABLAUF.md", "|Rolle|Ordner|\n|---|---|\n|Ton|docs/klang|")
    disk.write("ton/UEBERGABE.md", "Zu laut.")
    assert [old.file for old in old_ones(disk)] == ["docs/ton/UEBERGABE.md"]
    # Je Rolle eine: zuerst die, die in der Tabelle steht.
    disk.write("klang/UEBERGABE.md", "Zu leise.")
    assert [old.file for old in old_ones(disk)] == ["docs/klang/UEBERGABE.md"]


def test_a_role_with_a_new_name_keeps_every_place_of_its_old_ones(disk: Disk) -> None:
    disk.write("team/ABLAUF.md", "|Rolle|Ordner|\n|---|---|\n|TON|docs/klang|\n|Licht|docs/lampe|")
    disk.follower = TeamFollower(
        ProjectFiles(disk.folder, disk.open_file),
        lambda: disk.now,
        crew=lambda: {"Musik": ("Lärm", "Ton"), "Licht": ()},
    )
    for folder in ("laerm", "ton", "musik", "klang"):
        disk.write(f"{folder}/UEBERGABE.md", "Zu laut.")
    disk.write("lampe/UEBERGABE.md", "Zu hell.")
    found: list[tuple[str, str]] = []
    for folder in ("klang", "ton", "musik", "laerm"):
        found += [(old.role, old.file) for old in old_ones(disk) if old.role != "Licht"]
        (disk.folder / "docs" / folder / "UEBERGABE.md").unlink()
        disk.now += SELDOM
    # Zuerst, was die Tabelle nennt, dann der Ordner von heute und die von früher.
    assert found == [
        ("Musik", f"docs/{folder}/UEBERGABE.md") for folder in ("klang", "ton", "musik", "laerm")
    ]
    assert [(old.role, old.file) for old in old_ones(disk)] == [
        ("Licht", "docs/lampe/UEBERGABE.md")
    ]


def test_an_old_file_that_cannot_be_read_is_named(disk: Disk) -> None:
    disk.write("team/ABLAUF.md", ROLES)
    disk.write("spiel/UEBERGABE.md", NOT_TEXT)
    look = disk.follower.look()
    assert look.team
    # Vielleicht steht noch etwas darin: Dann soll sie niemand wegräumen.
    assert (look.unreadable, look.team.old_handovers) == (("spiel/UEBERGABE.md",), ())


def test_a_table_of_roles_without_a_column_for_the_handover(disk: Disk) -> None:
    disk.write("team/ABLAUF.md", "|Rolle|Aufgabe|\n|---|---|\n|Ton|macht Klänge|\n|Spiel||")
    team = disk.follower.look().team
    assert team
    assert team.roles == (Role("Ton", "ton"), Role("Spiel", "spiel"))
    assert team.jobs == (Job("Ton", "macht Klänge"), Job("Spiel", ""))
    assert team.old_handovers == ()
    # Liegt trotzdem noch eine da, geht auch sie nicht verloren.
    disk.write("ton/UEBERGABE.md", "Zu laut.")
    assert [old.file for old in old_ones(disk)] == ["docs/ton/UEBERGABE.md"]
