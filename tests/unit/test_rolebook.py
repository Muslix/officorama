"""Die Rollen ziehen aus `ABLAUF.md` in die Datenbank (docs/adr/0074-rollen-am-board.md), mit echten
Dateien. Keine geht dabei verloren, und niemand verliert, was für ihn da ist."""

import json
import logging
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.backup_folders import BackupFolders
from officorama.board.adapters.board_file import NAME, STEPS, BoardFile
from officorama.board.adapters.mcp_call import desk_of
from officorama.board.application.board import Arrangement, Board
from officorama.board.application.counting import Counting
from officorama.board.application.readable import as_markdown
from officorama.board.application.safekeeping import Safekeeping
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.backups import Health, Occasion
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.history import OFFICE, What
from officorama.board.domain.insight import Kind
from officorama.board.domain.knowledge import InsightDraft
from officorama.board.domain.roster import BoardRole
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.buero.adapters.attached_offices import AttachedOffices
from officorama.buero.adapters.demo_board import DemoBoard
from officorama.buero.adapters.folders import Folders
from officorama.buero.adapters.office_folders import OfficeFolders
from officorama.buero.adapters.own_files import AlertsFile, Settings
from officorama.buero.adapters.project_teams import ProjectTeams
from officorama.buero.adapters.watched_alerts import WatchedAlerts
from officorama.buero.application.announcing import Announcing
from officorama.buero.application.lookout import Lookout
from officorama.buero.application.rolebook import RoleBook
from officorama.buero.domain.crew import Added, Change, OfficeRoles
from officorama.buero.domain.models import OfficeModels
from officorama.buero.domain.offers import crew_of, duty
from officorama.buero.domain.offices import UnknownOfficeError
from officorama.buero.domain.readings import Addressee, Office, handed_in
from officorama.buero.domain.recasting import (
    as_roster,
    names_in,
    rosters_of,
    with_change,
    with_role,
)
from officorama.buero.domain.role_news import words_for
from officorama.buero.domain.taking_along import FromBefore, from_before
from officorama.shared.language import Language
from officorama.shared.office import office_id
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.post import NotSteerableError
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.application.following import SELDOM, TeamFollower
from officorama.team.domain.team import Job, RoleTable, Team
from tests.unit.boards import NOON
from tests.unit.language import german, said
from tests.unit.offices import person
from tests.unit.proposing import proposing
from tests.unit.test_dispatching import World

HEAD = "# Ablauf\n\n| Rolle | Aufgabe |\n| --- | --- |\n"
TABLE = f"{HEAD}| Leitung | verteilt |\n| Spiel | baut |\n| Putzkraft | räumt weg |\n"
CREW = ["Leitung", "Spiel", "Putzkraft"]
SENTENCE = "# Ablauf\n\nDie Rollen stehen in Officorama.\n"
SONNET = ModelChoice("sonnet", "medium")
GAME = Actor("p-spiel", "Kran", "Spiel")


class Town:
    """Zwei Büros auf der Platte und das Programm, das sich neu starten lässt."""

    def __init__(self, folder: Path) -> None:
        self.own = folder / "eigenes"
        self.now = NOON
        self.harbour, self.club = (self._project(folder / name) for name in ("Hafen", "Verein"))
        self.restart()

    def _project(self, folder: Path) -> str:
        folder.mkdir()
        OfficeFolders(
            Settings(self.own), Folders(), proposing(), lambda: (), None, lambda _: Language.GERMAN
        ).open(str(folder))
        return str(folder)

    def clock(self) -> datetime:
        self.now += timedelta(seconds=1)
        return self.now

    def restart(self) -> None:
        settings, folders = Settings(self.own), Folders()
        proposed = proposing()
        self.offices = AttachedOffices(settings, folders, proposed)
        self.attachments = OfficeFolders(
            settings, folders, proposed, lambda: (), None, lambda _: Language.GERMAN
        )
        self.board = Board(BoardFile(self.own), self.clock)
        self.keeping = Safekeeping(
            BoardFile(self.own),
            BackupFolders(self.own, lambda: None, lambda _: True, self.clock, 0.05),
            self.clock,
            rosters=lambda: rosters_of(self.offices.current()),
        )
        self.book = RoleBook(self.board.roles, self.attachments, self.keeping.lost)

        def follow(folder: Path) -> TeamFollower:
            return TeamFollower(
                ProjectFiles(folder, lambda path: path.open("rb")),
                self.clock,
                crew=lambda: names_in(self.offices.current(), office_id(str(folder))),
            )

        self.source = ProjectTeams(follow, self.offices.current, self.book.settle, lambda _: None)

    def write(self, text: str | bytes, folder: str | None = None) -> None:
        """Danach ist es Zeit, wieder nachzusehen."""
        self.now += SELDOM
        file = Path(folder or self.harbour) / "docs" / "team" / "ABLAUF.md"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(text if isinstance(text, bytes) else text.encode())

    def look(self, folder: str | None = None) -> Team | None:
        self.offices.read()
        return self.source.read().value.get(office_id(folder or self.harbour))

    def office(self, folder: str | None = None) -> Office:
        wanted = office_id(folder or self.harbour)
        return next(each for each in self.offices.current() if each.id == wanted)

    def table(self) -> RoleTable | None:
        team = self.look()
        return team.table if team else None

    def choose(self, roles: OfficeRoles, **more: Any) -> None:
        """So stand es vor dem Update in den Einstellungen."""
        self.attachments.change(self.id, lambda office: replace(office, roles=roles, **more))

    @property
    def id(self) -> str:
        return office_id(self.harbour)

    def names(self, folder: str | None = None) -> list[str]:
        return [each.name for each in self.kept(folder)]

    def kept(self, folder: str | None = None) -> tuple[BoardRole, ...]:
        return self.board.roles.look(office_id(folder or self.harbour)).roster

    def renames(self, role: str, name: str) -> None:
        self.book.change(self.id, lambda place: with_change(place, role, Job(name, "baut")))

    def loses_the_database(self) -> None:
        for file in self.own.glob(f"{NAME}*"):
            file.unlink()

    def restores(self, backup: str) -> None:
        """Ansehen und bestätigen."""
        change = self.keeping.preview(self.id, backup).change
        self.keeping.restore(self.id, backup, change)

    def notes(self) -> list[What]:
        with BoardFile(self.own).reading(self.id) as sheet:
            return [each.what for each in sheet.entries(OFFICE)]


@pytest.fixture
def town(tmp_path: Path) -> Town:
    return Town(tmp_path)


def test_the_table_moves_once_and_does_not_count_any_more(town: Town) -> None:
    town.write(TABLE)
    team = town.look()
    assert team
    assert town.names() == ["Leitung", "Spiel", "Putzkraft"]
    assert town.kept()[2] == BoardRole("Putzkraft", "räumt weg")
    assert team.table
    assert (team.table.adopted, team.table.news) == (("Leitung", "Spiel", "Putzkraft"), ())
    before = town.notes()
    assert before.count(What.ROLES_ADOPTED) == 1
    # Auch nach einem Neustart kein zweites Mal.
    for _ in range(2):
        town.restart()
        town.look()
    assert town.notes() == before
    # Nimmt jemand dort eine Rolle heraus, bleibt sie im Büro.
    town.write(f"{HEAD}| Leitung | verteilt |\n")
    assert town.table() == team.table
    # Ersetzt die Leitung die Tabelle, ist nichts mehr zu tun, und das Team bleibt.
    town.write(SENTENCE)
    team = town.look()
    assert team
    assert team.table is None
    assert [(role.name, role.folder) for role in team.roles][2] == ("Putzkraft", "putzkraft")
    assert [row.role for row in crew_of(town.office(), team).rows] == town.names()


def test_what_he_still_wished_for_comes_along(town: Town) -> None:
    town.write(TABLE)
    card = town.board.create(
        town.id, Draft(Texts("Kran"), Column.NEXT, meant_for=Meant("Spiel")), USER
    )
    town.choose(
        OfficeRoles(
            added=(Added("Ton", "macht Klänge"),),
            changed=(Change("Spiel", "Bau", "baut Kräne", "baut"),),
            hidden=("Putzkraft",),
        ),
        models=OfficeModels(roles={"Spiel": SONNET, "Bau": SONNET}),
    )
    town.look()
    assert town.kept() == (
        BoardRole("Leitung", "verteilt"),
        BoardRole("Bau", "baut Kräne", ("Spiel",)),
        BoardRole("Putzkraft", "räumt weg"),
        BoardRole("Ton", "macht Klänge"),
    )
    office = town.office()
    assert (office.roles.adopted, office.roles.added) == (True, ())
    assert (office.roles.hidden, office.models.roles) == (("Putzkraft",), {"Bau": SONNET})
    assert town.board.card(town.id, card).card.meant_for == Meant("Bau")


@pytest.mark.parametrize("text", [b"\xff\xfe\xff", b"# Ablauf\n\nohne Tabelle", HEAD.encode()])
def test_a_broken_table_waits_and_nothing_is_lost(town: Town, text: bytes) -> None:
    town.choose(OfficeRoles(added=(Added("Ton", "macht Klänge"),)))
    town.write(text)
    town.look()
    assert (town.names(), town.office().roles.adopted) == ([], False)
    assert town.office().roles.added == (Added("Ton", "macht Klänge"),)
    town.write(TABLE)
    town.look()
    assert town.names() == ["Leitung", "Spiel", "Putzkraft", "Ton"]


def test_names_that_cannot_be_a_role_are_said(town: Town) -> None:
    town.write(f"{TABLE}| Ton & Licht | leuchtet |\n")
    table = town.table()
    assert table
    assert (town.names(), table.left_out) == (["Leitung", "Spiel", "Putzkraft"], ("Ton & Licht",))
    assert table.news == ()


def test_without_the_file_the_own_list_moves_and_the_built_in_ones_do_not(town: Town) -> None:
    town.look()
    assert (town.names(), town.notes()) == ([], [])
    town.choose(OfficeRoles(own=(Job("Leitung", "führt"), Job("Ton", ""))))
    town.look()
    assert town.names() == ["Leitung", "Ton"]
    assert list(names_in(town.offices.current(), town.id)) == ["Leitung", "Ton"]
    assert names_in(town.offices.current(), "nirgends") == {}


def test_two_offices_with_the_same_names_keep_their_own(town: Town) -> None:
    town.write(TABLE)
    town.write(TABLE, town.club)
    town.look()
    cards = [
        town.board.create(office_id(each), Draft(Texts("Kran"), meant_for=Meant("Spiel")), USER)
        for each in (town.harbour, town.club)
    ]
    town.renames("Spiel", "Bau")
    town.look()
    assert (town.names()[1], town.names(town.club)[1]) == ("Bau", "Spiel")
    meant = [
        town.board.card(office_id(each), card).card.meant_for
        for each, card in zip((town.harbour, town.club), cards, strict=True)
    ]
    assert meant == [Meant("Bau"), Meant("Spiel")]


def test_while_somebody_works_everything_of_theirs_follows_a_new_name(town: Town) -> None:
    town.write(TABLE)
    town.look()
    town.own.joinpath("personen.json").write_text(
        json.dumps(
            [
                {"id": GAME.id, "name": GAME.name, "chosen_role": "Spiel"},
                {"id": "p-leitung", "name": "Plan", "chosen_role": "Leitung"},
            ]
        ),
        encoding="utf-8",
    )
    board, office = town.board, town.id
    card = board.create(office, Draft(Texts("Kran"), Column.NEXT, meant_for=Meant("Spiel")), USER)
    board.take(office, card, GAME)
    board.hand_over(office, card, "Der Kran steht halb.", GAME)
    note = board.knowledge.note(
        office, InsightDraft(Kind.TECHNIQUE, "Erst drehen", roles=("Spiel",)), GAME
    )
    asked = board.ask(office, QuestionDraft("Rot?", ("Ja", "Nein"), "Ja", meant_for="Spiel"), GAME)
    town.renames("Spiel", "Bau")

    contents = board.look(office).contents
    holder = contents.cards[card].holder
    assert holder
    assert (contents.cards[card].meant_for, holder.role) == (Meant("Bau"), "Bau")
    assert contents.insights[note].roles == ("Bau",)
    assert contents.questions[asked].meant_for == "Bau"
    assert [each.who.role for each in board.handovers(office)] == ["Bau"]
    # In `personen.json` steht noch der alte Name: Sie ist trotzdem die neue Rolle.
    desk = desk_of(str(town.own), office, GAME.id)
    begun = desk.begin()
    assert "Du bist Bau. Deine Aufgabe: baut" in begin(begun)
    assert "Leitung (verteilt)" in begun
    # Wer noch den alten Namen nennt, meint die Rolle von heute.
    lead = desk_of(str(town.own), office, "p-leitung")
    lead.create(Draft(Texts("Fähre"), meant_for=Meant("Spiel")))
    ferry = max(board.look(office).contents.cards)
    assert board.card(office, ferry).card.meant_for == Meant("Bau")
    lead.arrange(ferry, Arrangement(role="Spiel"))
    assert board.card(office, ferry).card.meant_for == Meant("Bau")


def begin(text: str) -> str:
    return " ".join(text.split())


def test_a_session_whose_board_cannot_be_read_keeps_her_role(town: Town) -> None:
    town.own.joinpath("personen.json").write_text(
        json.dumps([{"id": GAME.id, "name": GAME.name, "chosen_role": "Leitung"}]), encoding="utf-8"
    )
    (town.own / NAME).write_bytes(b"Das war einmal ein Board. " * 400)
    assert desk_of(str(town.own), town.id, GAME.id).leads


@pytest.mark.parametrize("wished", [False, True])
@pytest.mark.parametrize("table", [TABLE, SENTENCE])
def test_an_old_file_still_belongs_to_a_role_with_a_new_name(
    town: Town, tmp_path: Path, wished: bool, table: str
) -> None:
    """Sonst hieße es, niemand habe die Rolle, und die Dateien räumte nie jemand weg."""
    old = Path(town.harbour) / "docs" / "spiel" / "UEBERGABE.md"
    old.parent.mkdir(parents=True)
    old.write_text("Der Greifer hält.", encoding="utf-8")
    town.write(TABLE)
    if wished:  # So stand es vor dem Update da, und die Übernahme macht es gültig.
        town.choose(OfficeRoles(changed=(Change("Spiel", "Bau", "baut"),)))
        town.look()
    else:
        town.look()
        town.renames("Spiel", "Bau")
    town.write(table)
    kran = person(GAME.id, office=town.id, role="Bau")

    def before() -> FromBefore:
        team = town.look()
        assert team
        handed = handed_in(Counting(BoardFile(town.own)).tallies())
        return from_before({town.id: team}, handed, (kran,))

    alerts = WatchedAlerts(
        Lookout(AlertsFile(tmp_path), town.clock),
        lambda: (kran,),
        lambda: None,
        lambda: None,
        town.offices.current,
        dict,
        before=before,
    )
    town.board.create(town.id, Draft(Texts("Kran")), USER)
    [offer] = alerts.read().value
    assert (offer.person, offer.addressee) == (kran.id, Addressee.PERSON)
    assert "Bau" in said(offer.text)
    assert "docs/spiel/UEBERGABE.md" in said(offer.text)
    # Steht seine Übergabe am Board, bekommt die Leitung den Hinweis zum Wegräumen.
    town.board.hand_over(town.id, None, "Der Greifer hält.", replace(GAME, role="Bau"))
    [clear] = alerts.read().value
    assert (clear.person, clear.addressee) == (None, Addressee.LEAD)
    old.unlink()
    town.now += SELDOM
    assert before() == FromBefore()


def test_a_session_in_a_new_role_reads_its_task_from_the_board(town: Town) -> None:
    town.write(TABLE)
    town.look()
    town.own.joinpath("personen.json").write_text(
        json.dumps([{"id": "p-ton", "name": "Fuge", "chosen_role": "Ton"}]), encoding="utf-8"
    )
    town.book.change(town.id, lambda place: with_role(place, Job("Ton", "macht Klänge")))
    begun = desk_of(str(town.own), town.id, "p-ton").begin()
    assert "Du bist Ton. Deine Aufgabe: macht Klänge" in begin(begun)


def test_an_old_backup_brings_no_old_name_back_and_loses_no_role(town: Town) -> None:
    town.write(TABLE)
    town.look()
    card = town.board.create(town.id, Draft(Texts("Kran"), meant_for=Meant("Spiel")), USER)
    before = town.keeping.save(Occasion.DAILY).name
    town.renames("Spiel", "Bau")
    town.book.change(town.id, lambda place: with_role(place, Job("Ton", "macht Klänge")))
    town.restores(before)
    town.look()
    assert town.names() == ["Leitung", "Bau", "Putzkraft", "Ton"]
    assert town.board.card(town.id, card).card.meant_for == Meant("Bau")


def test_a_backup_brings_roles_back_that_are_gone(town: Town) -> None:
    town.write(TABLE)
    town.look()
    before = town.keeping.save(Occasion.DAILY).name
    town.loses_the_database()
    town.attachments.change(town.id, lambda office: replace(office, roles=OfficeRoles()))
    town.board.create(town.id, Draft(Texts("Neu")), USER)
    assert town.names() == []
    town.restores(before)
    assert town.names() == ["Leitung", "Spiel", "Putzkraft"]
    assert town.notes().count(What.ROLE_ADDED) == 3


def test_the_same_table_twice_is_noted_once(town: Town) -> None:
    roster = (BoardRole("Leitung", "verteilt"),)
    for _ in range(2):
        town.board.roles.adopt(town.id, lambda _: roster, (("Leitung", "verteilt"),))
    assert town.notes().count(What.ROLES_ADOPTED) == 1


def test_only_what_is_for_the_role_gets_a_line_in_its_history(town: Town) -> None:
    town.write(TABLE)
    town.look()
    mine = Meant(GAME.name, GAME.id)
    card = town.board.create(town.id, Draft(Texts("Kran"), Column.NEXT, meant_for=mine), USER)
    town.board.take(town.id, card, GAME)
    note = town.board.knowledge.note(town.id, InsightDraft(Kind.TECHNIQUE, "Erst drehen"), GAME)
    town.renames("Spiel", "Bau")
    contents = town.board.look(town.id).contents
    holder = contents.cards[card].holder
    assert holder
    assert (holder.role, contents.insights[note].by.role) == ("Bau", "Bau")
    with BoardFile(town.own).reading(town.id) as sheet:
        said = [each.what for number in (card, note) for each in sheet.entries(number)]
    assert What.ASSIGNED not in said


def test_the_readable_copy_lists_the_roles(town: Town) -> None:
    town.write(TABLE)
    town.look()
    town.renames("Spiel", "Bau")
    text = as_markdown(BoardFile(town.own), town.id, "Hafen", german)
    lines = text.split("## Rollen\n\n")[1].splitlines()
    assert "**Leitung**: verteilt" in lines[0]
    assert "**Bau**: baut (früher Spiel)" in text


def test_in_the_demo_a_handover_follows_a_new_name_too() -> None:
    board = Board(DemoBoard(), lambda: NOON)
    board.roles.keep("hafen", BEFORE)
    board.hand_over("hafen", None, "Der Kran steht halb.", GAME)
    board.comment("hafen", board.create("hafen", Draft(Texts("Kran")), GAME), "Gut", GAME)
    board.roles.keep("hafen", (LEAD_ROLE, BoardRole("Bau", "baut", ("Spiel",))))
    assert [each.who.role for each in board.handovers("hafen")] == ["Bau"]


def test_without_a_backup_the_roles_come_back_from_the_settings(town: Town) -> None:
    """Ein neuer PC mit den Einstellungen vom alten."""
    town.write(TABLE)
    town.look()
    town.renames("Spiel", "Bau")
    town.write(SENTENCE)
    town.look()
    kept = town.kept()
    town.loses_the_database()
    town.restart()
    town.look()
    assert town.kept() == kept


def test_a_lost_database_stays_lost_while_there_is_a_backup(town: Town) -> None:
    """Sonst sähe der Nutzer ein leeres Board, und niemand sagte ihm, dass es eine gibt."""
    town.write(TABLE)
    town.look()
    card = town.board.create(town.id, Draft(Texts("Kran"), meant_for=Meant("Spiel")), USER)
    before = town.keeping.save(Occasion.DAILY).name
    town.loses_the_database()
    for _ in range(2):
        team = town.look()
        assert team
        assert team.table is None
        assert town.keeping.vault.health() is Health.MISSING
        problem = town.keeping.attend().problem
        assert problem
        assert "Sicherung davon ist da" in german(problem)
        town.restart()
    # Wer welche Rolle hat, weiß es weiter, und alles kommt auf einmal zurück.
    assert [row.role for row in crew_of(town.office(), None).rows] == CREW
    assert town.keeping.preview(town.id, before).everything
    town.restores(before)
    town.look()
    assert town.board.card(town.id, card).card.meant_for == Meant("Spiel")
    assert town.names() == CREW


def test_whoever_starts_anew_has_the_roles_of_today(town: Town) -> None:
    town.write(TABLE)
    town.look()
    before = town.keeping.save(Occasion.DAILY).name
    town.renames("Spiel", "Bau")
    town.loses_the_database()
    town.board.create(town.id, Draft(Texts("Neu")), USER)
    # Noch vor dem nächsten Blick: Am Board stehen die Rollen von heute nicht, in der Kopie schon.
    assert town.names() == []
    town.restores(before)
    assert town.names() == ["Leitung", "Bau", "Putzkraft"]
    town.look()
    assert [job.role for job in town.office().roles.own] == ["Leitung", "Bau", "Putzkraft"]


@pytest.mark.parametrize("damaged", [True, False])
def test_what_changed_since_the_backup_survives_a_broken_database(
    town: Town, damaged: bool
) -> None:
    town.write(TABLE)
    town.write(TABLE, town.club)
    town.look()
    card = town.board.create(town.id, Draft(Texts("Kran"), meant_for=Meant("Spiel")), USER)
    note = town.board.knowledge.note(town.id, InsightDraft(Kind.TECHNIQUE, "Erst drehen"), GAME)
    town.board.hand_over(town.id, None, "Der Kran steht halb.", GAME)
    before = town.keeping.save(Occasion.DAILY).name
    town.renames("Spiel", "Bau")
    town.book.change(town.id, lambda place: with_role(place, Job("Ton", "macht Klänge")))
    town.attachments.change(town.id, lambda office: replace(office, models=_models("Bau")))
    today = town.kept()
    town.look()
    town.loses_the_database()
    if damaged:
        (town.own / NAME).write_bytes(b"Das war einmal ein Board. " * 400)
        town.look()
    town.restores(before)
    for _ in range(2):
        town.look()
        assert town.kept() == today
        assert as_roster(town.office().roles) == today
        assert town.office().models == _models("Bau")
        assert town.names(town.club) == CREW
        town.restart()
    assert town.board.card(town.id, card).card.meant_for == Meant("Bau")
    assert town.board.look(town.id).contents.insights[note].by.role == "Bau"
    assert [each.who.role for each in town.board.handovers(town.id)] == ["Bau"]
    assert [each.name for each in town.own.iterdir() if each.is_dir()] == ["sicherungen"]


def test_a_role_only_the_backup_knows_comes_back_with_the_whole_file(town: Town) -> None:
    town.write(TABLE)
    town.look()
    before = town.keeping.save(Occasion.DAILY).name
    town.loses_the_database()
    town.choose(replace(town.office().roles, own=town.office().roles.own[:2]))
    town.restores(before)
    town.look()
    assert town.names() == CREW
    assert [job.role for job in town.office().roles.own] == CREW


def test_what_only_the_database_knows_comes_into_the_settings(town: Town) -> None:
    """Das Programm endete zwischen den beiden, oder jemand holte alte Einstellungen zurück."""
    town.write(TABLE)
    town.look()
    town.choose(replace(town.office().roles, hidden=("Spiel",)), models=_models())
    before = town.kept()
    town.board.roles.keep(
        town.id, (before[0], BoardRole("Bau", "baut", ("Spiel",)), before[2], BoardRole("Ton"))
    )
    town.look()
    office = town.office()
    assert [job.role for job in office.roles.own] == ["Leitung", "Bau", "Putzkraft", "Ton"]
    assert (office.roles.hidden, office.models.roles) == (("Bau",), {"Bau": SONNET})


def _models(role: str = "Spiel") -> OfficeModels:
    return OfficeModels(roles={role: SONNET})


def test_what_cannot_be_saved_is_tried_again(
    town: Town, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    town.write(TABLE)

    def full(*_: object) -> None:
        raise OSError("Die Platte ist voll.")

    with monkeypatch.context() as patch, caplog.at_level(logging.INFO):
        patch.setattr("officorama.buero.adapters.own_files._write", full)
        town.look()
        assert "Die Platte ist voll." in caplog.text
    # Bis dahin gilt, was in der Datei steht.
    team = town.look()
    assert duty(town.offices.current(), {town.id: team} if team else {}, town.id, "Spiel") == "baut"
    assert town.office().roles.adopted
    assert town.notes().count(What.ROLES_ADOPTED) == 1


def test_one_office_that_fails_does_not_hold_up_the_others(
    town: Town, monkeypatch: pytest.MonkeyPatch
) -> None:
    town.write(TABLE)
    town.write(TABLE, town.club)
    change = town.attachments.change

    def not_the_harbour(office: str, how: Callable[[Office], Office]) -> None:
        if office == town.id:
            raise UnknownOfficeError
        change(office, how)

    monkeypatch.setattr(town.attachments, "change", not_the_harbour)
    team = town.look(town.club)
    assert team
    assert team.table
    assert (town.names(), town.names(town.club)) == ([], CREW)


def test_another_table_is_offered_and_taken_over(town: Town) -> None:
    town.write(TABLE)
    town.look()
    town.renames("Spiel", "Bau")
    rows = "| Spiel | baut Kräne |\n| Putzkraft | räumt weg |\n| Ton | macht Klänge |\n"
    town.write(f"{HEAD}{rows}| Licht |  |\n")
    team = town.look()
    assert team
    assert team.table
    news = (Job("Bau", "baut Kräne"), Job("Ton", "macht Klänge"), Job("Licht", ""))
    assert team.table.news == news
    before, after = town.book.take(town.id, team)
    assert [each.name for each in after[len(before) :]] == ["Ton", "Licht"]
    assert town.names() == ["Leitung", "Bau", "Putzkraft", "Ton", "Licht"]
    assert town.kept()[1] == BoardRole("Bau", "baut Kräne", ("Spiel",))
    table = town.table()
    assert table
    assert (table.news, table.adopted) == ((), tuple(town.names()))


def test_a_table_in_a_team_that_never_had_one_is_offered_too(town: Town) -> None:
    town.board.roles.keep(town.id, (BoardRole("Leitung", "verteilt"), BoardRole("Spiel", "baut")))
    town.write(TABLE)
    assert town.table() == RoleTable(None, news=(Job("Putzkraft", "räumt weg"),))
    town.write(f"{HEAD}| Leitung | verteilt |\n")
    assert town.table() == RoleTable(None)


def test_taking_over_what_was_not_settled_yet_begins_with_the_table(town: Town) -> None:
    town.write(TABLE)
    jobs = (Job("Leitung", "verteilt"), Job("Ton", "klingt"))
    town.book.take(town.id, Team(jobs=jobs))
    assert town.names() == ["Leitung", "Ton"]


def test_an_office_that_was_closed_meanwhile_is_left_alone(town: Town) -> None:
    town.write(TABLE)
    team = town.look()
    offices = town.offices.current()
    town.attachments.close(town.id)
    town.restart()
    stale = tuple(replace(each, roles=OfficeRoles()) for each in offices)
    town.book.settle(stale, {town.id: team} if team else {})
    with pytest.raises(UnknownOfficeError):
        town.renames("Spiel", "Bau")
    assert town.names()[1] == "Spiel"


def test_an_older_program_leaves_the_new_file_alone(town: Town) -> None:
    town.write(TABLE)
    town.look()
    [step] = [at for at, each in enumerate(STEPS) if "CREATE TABLE role" in each]
    older = Board(BoardFile(town.own, STEPS[:step]), town.clock)
    with pytest.raises(Exception, match="file_newer"):
        older.look(town.id)
    with closing(sqlite3.connect(town.own / NAME)) as file:
        assert file.execute("SELECT count(*) FROM role").fetchone() == (3,)


# --- Wer es erfährt --------------------------------------------------------------------------


LEAD_ROLE, GAME_ROLE = BoardRole("Leitung", "verteilt"), BoardRole("Spiel", "baut")
BEFORE = (LEAD_ROLE, GAME_ROLE)


@pytest.fixture
def world(tmp_path: Path) -> World:
    """Spiel (`a`), Leitung (`l`) und jemand ohne Rolle (`x`)."""
    world = World(tmp_path)
    own = tuple(Job(each.name, each.does) for each in BEFORE)
    world.office = replace(world.office, roles=OfficeRoles(own=own, adopted=True))
    world.comes("l", "Leitung")
    world.comes("x", None)
    return world


def heard(world: World, who: str) -> list[str]:
    letters = world.letters(who)
    assert all(each.quiet for each in letters)
    return [each.text for each in letters]


def test_a_new_role_is_said_to_everybody_quietly(world: World) -> None:
    after = (*BEFORE, BoardRole("Ton", "macht Klänge"), BoardRole("Licht"))
    Announcing(world.commands, world.readings).tell("hafen", BEFORE, after)
    said = "Neu im Team ist die Rolle „Ton“: macht Klänge\nNeu im Team ist die Rolle „Licht“."
    assert [heard(world, who) for who in ("a", "l", "x")] == [[said]] * 3


def test_a_new_name_is_said_to_everybody_and_a_new_task_only_to_whom_it_concerns(
    world: World,
) -> None:
    announcing = Announcing(world.commands, world.readings)
    named = (LEAD_ROLE, BoardRole("Bau", "baut Kräne", ("Spiel",)))
    announcing.tell("hafen", BEFORE, named)
    [mine] = heard(world, "a")
    assert mine.startswith("Deine Rolle „Spiel“ heißt jetzt „Bau“.")
    assert mine.endswith("Deine Aufgabe hat der Nutzer geändert: baut Kräne")
    assert heard(world, "l")[0].startswith("Die Rolle „Spiel“ heißt jetzt „Bau“.")
    announcing.tell("hafen", BEFORE, (LEAD_ROLE, BoardRole("Spiel", "baut Schiffe")))
    assert (len(heard(world, "a")), len(heard(world, "l"))) == (2, 1)
    # Nur ein neuer Name sagt nichts von einer neuen Aufgabe.
    only = words_for(
        "Bau", BEFORE, (LEAD_ROLE, BoardRole("Bau", "baut", ("Spiel",))), Language.GERMAN
    )
    assert "Aufgabe" not in only
    # Wer mit ihr schon da ist, braucht nicht zu hören, dass es sie gibt.
    announcing.tell("hafen", (LEAD_ROLE,), BEFORE)
    assert (len(heard(world, "a")), len(heard(world, "l"))) == (2, 2)


def test_it_speaks_the_language_of_the_office_and_never_of_another(world: World) -> None:
    world.office = replace(world.office, language=Language.ENGLISH)
    announcing = Announcing(world.commands, world.readings)
    announcing.tell("verein", (), BEFORE)
    assert heard(world, "l") == []
    announcing.tell("hafen", BEFORE, (*BEFORE, BoardRole("Sound", "makes noise")))
    assert heard(world, "l") == ["There is a new role on the team, “Sound”: makes noise"]


def test_who_cannot_be_reached_does_not_stop_the_others(
    world: World, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    hint: Callable[[str, str], str] = world.commands.hint

    def flaky(person: str, words: str) -> str:
        if person == "a":
            raise NotSteerableError
        return hint(person, words)

    monkeypatch.setattr(world.commands, "hint", flaky)
    world.set("x", mailbox=None)
    with caplog.at_level(logging.INFO):
        after = (*BEFORE, BoardRole("Ton", "macht Klänge"))
        Announcing(world.commands, world.readings).tell("hafen", BEFORE, after)
    assert len(heard(world, "l")) == 1
    assert "ging nicht hinaus" in caplog.text
