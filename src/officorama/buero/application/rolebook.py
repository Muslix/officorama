"""Hält die Rollen jedes Büros in seiner Datenbank und die Kopie in den Einstellungen gleich
(docs/adr/0074-rollen-am-board.md).

Verbindlich ist die Datenbank. Geschrieben wird immer unter der Sperre der Einstellungen, zuerst in
die Datenbank: Bricht es dazwischen ab, holt der nächste Blick die Kopie nach.
"""

import logging
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace

from officorama.board.application.guiding import Taken, Wanted
from officorama.board.application.roles import Kept, RoleList
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.roster import Roster, called, does_of
from officorama.buero.domain.bringing import with_rules
from officorama.buero.domain.offers import own_name, table_of
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Office, Offices, Teams
from officorama.buero.domain.recasting import as_roster, taken_over, with_roster, with_rows
from officorama.buero.domain.rhythm import MEETING_AFTER, MOST_BETWEEN
from officorama.buero.ports.attachments import Attachments
from officorama.buero.ports.sources import SourceError
from officorama.team.domain.team import Job, RoleTable, Team

logger = logging.getLogger(__name__)


class AlreadyFoundedError(Exception):
    """In diesem Büro gibt es schon ein Team."""


type Changed = tuple[Roster, Roster]
"""Vorher und nachher."""


class RoleBook:
    def __init__(
        self, roles: RoleList, attachments: Attachments, lost: Callable[[], bool] = lambda: False
    ) -> None:
        """`lost`: ob die Datenbank fehlt und eine Sicherung davon da ist. Dann schreibt `settle`
        keine neue, bis der Nutzer sie zurückholt oder selbst neu anfängt."""
        self._roles = roles
        self._attachments = attachments
        self._lost = lost
        self._seen: dict[str, tuple[int, Kept]] = {}
        """Je Büro, was zuletzt in der Datenbank stand, und bei welchem Stand."""
        self._rules: dict[str, Taken | None] = {}
        """Je Büro, ob seine Arbeitsregeln schon am Board stehen. Das gilt weiter, auch wenn es sich
        gerade nicht nachlesen lässt: Sonst zählten die alten Dateien kurz wieder."""

    def settle(self, offices: Offices, teams: Teams) -> Teams:
        """Übernimmt, was noch nicht in der Datenbank steht, und sagt an jedem Team, was mit seiner
        Tabelle in `ABLAUF.md` ist. Ruft immer derselbe Thread. Was nicht klappt, kommt beim
        nächsten Blick wieder dran."""
        settled = self._with_tables(offices, teams)
        return {
            office: with_rules(team, self._rules.get(office)) for office, team in settled.items()
        }

    def rules_taken(self, office: str) -> bool:
        """Ob die Arbeitsregeln dieses Büros schon am Board stehen."""
        return self._roles.look(office).rules is not None

    def _with_tables(self, offices: Offices, teams: Teams) -> dict[str, Team]:
        settled = dict(teams)
        try:
            tallies = self._roles.changes()
        except BoardError as error:
            self._seen.clear()  # Danach ist es vielleicht eine andere Datei.
            logger.info("Die Rollen ließen sich gerade nicht lesen: %s", error)
            return settled
        for office in offices:
            team = teams.get(office.id)
            try:
                kept = self._settled(office, team, tallies)
                self._rules[office.id] = kept.rules
                if team:
                    settled[office.id] = replace(team, table=_table(kept, team))
                    # Zuletzt: Lässt er sich nicht speichern, stimmt alles andere trotzdem.
                    self._keep_rhythm(office, team, kept.rules)
            except (BoardError, SourceError, UnknownOfficeError, OSError) as error:
                logger.info("Rollen ließen sich gerade nicht abgleichen: %s", error)
        return settled

    def change(
        self,
        office: str,
        change: Callable[[Office], Office],
        team: Callable[[Office], Team | None] = lambda _: None,
        taken: Collection[str] = (),
    ) -> Changed:
        """`team`: wessen Tabelle noch zählt, wenn das Büro keine Rollen übernommen hat. `taken`:
        Diese Rollen hat gerade jemand, sie gehören dann dazu. Was `team` oder `change` wirft, kommt
        hier heraus, und dann bleibt alles, wie es war."""
        done: list[Changed] = []

        def both(place: Office) -> Office:
            roster = self._roles.look(office).roster
            now = with_roster(place, roster) if roster else taken_over(place, team(place), taken)
            new = change(now)
            after = as_roster(new.roles)
            self._roles.keep(office, after)
            done.append((as_roster(now.roles), after))
            return new

        self._attachments.change(office, both)
        return done[0]

    def found(
        self, office: str, change: Callable[[Office], Office], rules: Sequence[Wanted]
    ) -> None:
        """Ein neues Team mit seinen ersten Arbeitsregeln. Hat das Büro schon eines, bleibt alles,
        wie es war, und `AlreadyFoundedError` kommt heraus."""

        begun: list[Roster] = []

        def both(place: Office) -> Office:
            new = change(place)
            roster = as_roster(new.roles)
            if place.roles.adopted or not self._roles.begin(office, roster, rules):
                raise AlreadyFoundedError
            begun.append(roster)
            return new

        try:
            self._attachments.change(office, both)
        except OSError:
            if not begun:
                raise
            # In der Datenbank stehen sie. Die Kopie in den Einstellungen holt der nächste Blick
            # nach.
            logger.warning("Das Team steht, die Einstellungen ließen sich nicht speichern.")

    def take(self, office: str, team: Team) -> Changed:
        """„Übernehmen“: was in der Tabelle inzwischen anders steht."""
        done: list[Changed] = []

        def both(place: Office) -> Office:
            kept = self._roles.look(office)
            now = with_roster(place, kept.roster) if kept.roster else taken_over(place, team)
            new = with_rows(now, _news(kept, team))
            after = as_roster(new.roles)
            self._roles.adopt(office, lambda _: after, _rows(team), _left_out(team))
            done.append((as_roster(now.roles), after))
            return new

        self._attachments.change(office, both)
        return done[0]

    def _settled(self, office: Office, team: Team | None, tallies: Mapping[str, int]) -> Kept:
        kept = self._look(office.id, tallies)
        if kept.roster:
            if with_roster(office, kept.roster) != office:
                self._attachments.change(office.id, self._as_kept)
        elif _is_ready(office, team, kept) and not self._lost():
            self._attachments.change(office.id, lambda place: self._adopted(place, team))
            kept = self._roles.look(office.id)
        return kept

    def _keep_rhythm(self, office: Office, team: Team, rules: Taken | None) -> None:
        """Nach wie vielen Aufgaben ein Meeting fällig ist, stand früher in `ABLAUF.md`. Einmal
        kommt es in die Einstellungen, danach gilt nur noch, was dort steht. Sind die Regeln
        übernommen, zählt aus der Datei auch die Zahl nicht mehr."""
        due = rules.due if rules else team.due
        if office.meeting_after is not None or due is None or due == MEETING_AFTER:
            return
        after = max(1, min(due, MOST_BETWEEN))
        self._attachments.change(
            office.id,
            lambda now: now if now.meeting_after is not None else replace(now, meeting_after=after),
        )

    def _look(self, office: str, tallies: Mapping[str, int]) -> Kept:
        tally = tallies.get(office, 0)
        seen = self._seen.get(office)
        if seen is None or seen[0] != tally:
            seen = self._seen[office] = (tally, self._roles.look(office))
        return seen[1]

    def _as_kept(self, place: Office) -> Office:
        return with_roster(place, self._roles.look(place.id).roster)

    def _adopted(self, place: Office, team: Team | None) -> Office:
        new = taken_over(place, team)
        roster = self._roles.adopt(
            place.id, lambda now: now or as_roster(new.roles), _rows(team), _left_out(team)
        )
        return with_roster(new, roster)


def _is_ready(office: Office, team: Team | None, kept: Kept) -> bool:
    """Ob feststeht, welche Rollen das Büro hat. Nach einer kaputten Tabelle gölten sonst für immer
    die vorgeschlagenen. Wer die Arbeitsregeln schon holte, hat ein Team, auch ohne Tabelle."""
    if office.roles.adopted:
        return bool(office.roles.own)  # Ein anderer PC, oder die Datenbank ging verloren.
    if not office.found or team is None or team.unclear:
        return False
    return bool(table_of(team) or office.roles.own or kept.rules)


def _table(kept: Kept, team: Team) -> RoleTable | None:
    if not kept.roster or not team.jobs:
        return None
    last, news = kept.adoption, _news(kept, team)
    if last is None:
        return RoleTable(None, news=news)
    return RoleTable(last.at, last.names, last.left_out, news)


def _news(kept: Kept, team: Team) -> tuple[Job, ...]:
    """Was dort anders steht als zuletzt übernommen und im Büro nicht schon so gilt. Fehlt dort eine
    Rolle, heißt das nichts: Weg fällt hier keine."""
    before = set(kept.adoption.table) if kept.adoption else set[tuple[str, str]]()
    rows = [
        Job(called(kept.roster, job.role), job.does)
        for job in table_of(team)
        if (job.role, job.does) not in before
    ]
    here = {each.name for each in kept.roster}
    return tuple(
        job
        for job in rows
        if job.role not in here or job.does not in ("", does_of(kept.roster, job.role))
    )


def _rows(team: Team | None) -> tuple[tuple[str, str], ...]:
    return tuple((job.role, job.does) for job in table_of(team))


def _left_out(team: Team | None) -> tuple[str, ...]:
    return tuple(job.role for job in team.jobs if own_name(job.role) is None) if team else ()
