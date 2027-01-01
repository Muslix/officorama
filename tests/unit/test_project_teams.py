"""Die Quelle „Team“ für mehrere Büros, allein und im laufenden Gebäude."""

import asyncio
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama import __main__ as command_line
from officorama.buero.adapters.project_teams import ProjectTeams
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Office, Offices, People, Teams
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.application.following import SELDOM, TeamFollower
from officorama.team.domain.team import Team
from tests.unit.language import said
from tests.unit.offices import NOON, FakeWorld, person

TASKS = """
## Fragen an den Nutzer
| Nr. | Frage |
| --- | --- |
| 1 | Bei Sturm offen? |

## In Arbeit
| Nr. | Aufgabe | Wer |
| --- | --- | --- |
| 3 | Kran | Spiel |

## Fertig
| Nr. | Aufgabe | Wer |
| --- | --- | --- |
"""


class Town:
    """Drei Büros: eines mit Team, eines ohne, eines auf einem Laufwerk, das fehlt."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.offices: Offices = (
            Office("hafen", "Hafen", str(folder / "Hafen")),
            Office("verein", "Verein", str(folder / "Verein")),
            Office("weg", "Weg", str(folder / "Weg"), found=False),
        )
        self.people: People = (
            person("fremd", "verein", role="Spiel"),
            person("p1", "hafen", role="Spiel"),
        )
        self.now = NOON
        self.arranged: list[Teams] = []
        self.source = ProjectTeams(
            lambda path: TeamFollower(ProjectFiles(path, command_line.open_file), lambda: self.now),
            offices=lambda: self.offices,
            settle=lambda _, teams: teams,
            arrange=self.arranged.append,
        )

    def write(self, text: str | bytes, office: str = "Hafen", name: str = "AUFGABEN.md") -> None:
        path = self.folder / office / "docs" / "team" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text if isinstance(text, bytes) else text.encode())


@pytest.fixture
def town(tmp_path: Path) -> Town:
    town = Town(tmp_path)
    (tmp_path / "Verein").mkdir()
    town.write(TASKS)
    town.write(TASKS, office="Weg")
    return town


def test_every_office_that_is_there_is_looked_at(town: Town) -> None:
    reading = town.source.read()
    assert set(reading.value) == {"hafen", "verein"}
    assert reading.value["verein"] == Team()
    assert (reading.events, reading.hint) == ((), None)
    assert town.arranged == [reading.value]  # Danach richten sich die Tische.


def test_an_unreadable_file_is_named_with_its_office(town: Town) -> None:
    town.write(b"\xff", name="BRETT.md")
    town.write(b"\xff", office="Verein", name="BRETT.md")
    reading = town.source.read()
    assert said(reading.hint) == (
        "nicht lesbar: docs/team/BRETT.md (Hafen), docs/team/BRETT.md (Verein)"
    )
    assert reading.value["hafen"].leftover.sheet == TASKS


def test_a_table_nobody_understands_is_named_with_its_office(town: Town) -> None:
    text = "## In Arbeit\n|Person|Gerade|\n|---|---|\n|Spiel|Kran|"
    town.write(text)
    hint = "Tabelle in AUFGABEN.md nicht verstanden: „In Arbeit“ in Hafen"
    assert said(town.source.read().hint) == hint
    town.now += SELDOM
    town.write(b"\xff", name="BRETT.md")
    assert said(town.source.read().hint) == f"nicht lesbar: docs/team/BRETT.md (Hafen); {hint}"


def test_nothing_is_ever_written(town: Town) -> None:
    def files() -> dict[Path, tuple[int, bytes]]:
        found = [path for path in town.folder.rglob("*") if path.is_file()]
        return {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in found}

    before = files()
    town.source.read()
    assert files() == before


def test_the_building_shows_the_rest_when_a_file_is_unreadable(town: Town) -> None:
    world = FakeWorld()
    world.offices.answer, world.people.answer = town.offices, town.people
    sources = world.sources()
    town.source.interval = 0.001
    town.write(b"\xff", name="BRETT.md")

    async def look() -> None:
        building = Building(
            replace(sources, teams=town.source),
            lambda: NOON + timedelta(days=9),
            Pace(publish=0.005, first_reading=5),
        )
        async with asyncio.timeout(20), building.open():
            state = building.state()
            [status] = [source for source in state.sources if source.name == "Team"]
            assert (status.ok, said(status.hint)) == (
                False,
                "nicht lesbar: docs/team/BRETT.md (Hafen)",
            )
            assert not state.closing.ready
            harbour, club, _ = state.offices
            assert harbour.team
            assert club.team
            assert (harbour.founded, club.founded) == (
                False,
                False,
            )  # Die Rollen stehen noch nirgends.

    asyncio.run(look())
