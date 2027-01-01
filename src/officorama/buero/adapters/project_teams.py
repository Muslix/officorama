"""Die Quelle „Team“ am echten PC: gleicht die Rollen jedes Büros ab und sieht nach, was in
seinen Dateien von früher noch steht."""

from collections.abc import Callable
from pathlib import Path

from officorama.buero.domain.readings import Offices, Teams
from officorama.buero.ports.sources import Reading
from officorama.shared.language import Sentence, sentence, together
from officorama.team.application.following import TeamFollower
from officorama.team.domain.team import Team


class ProjectTeams:
    name = "Team"
    interval = 2.0

    def __init__(
        self,
        follow: Callable[[Path], TeamFollower],
        offices: Callable[[], Offices],
        settle: Callable[[Offices, Teams], Teams],
        arrange: Callable[[Teams], None],
    ) -> None:
        self._follow = follow
        self._offices = offices
        self._settle = settle
        """Bringt die Rollen in die Datenbank und sagt an jedem Team, was mit seiner Tabelle ist."""
        self._arrange = arrange
        """Damit die Tische stehen, noch bevor jemand kommt."""
        self._followers: dict[str, TeamFollower] = {}
        """Je Ordner. Ein geschlossenes und wieder eröffnetes Büro beginnt von vorn."""
        self._teams: Teams = {}

    def teams(self) -> Teams:
        """Für die anderen Quellen: was zuletzt in den Dateien stand."""
        return self._teams

    def read(self) -> Reading[Teams]:
        offices = self._offices()
        self._followers = {
            office.folder: self._followers.get(office.folder) or self._follow(Path(office.folder))
            for office in offices
        }
        found: dict[str, Team] = {}
        unreadable: list[str] = []
        unread: list[Sentence] = []
        for office in offices:
            if not office.found:
                continue  # Dass der Ordner fehlt, sagt schon die Quelle „Büros“.
            look = self._followers[office.folder].look()
            found[office.id] = look.team
            unreadable += [f"docs/{name} ({office.name})" for name in look.unreadable]
            unread += [
                sentence("source.table_of", title=title, office=office.name)
                for title in look.unread
            ]
        self._teams = teams = self._settle(offices, found)
        self._arrange(teams)
        hints: list[Sentence] = []
        if unreadable:
            hints.append(sentence("source.unreadable", files=", ".join(unreadable)))
        if tables := together(unread, "source.comma"):
            hints.append(sentence("source.tables", tables=tables))
        return Reading(teams, hint=together(hints))
