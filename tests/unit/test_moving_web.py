"""Aufs Board holen über echtes HTTP, mit echter `board.db`, echter Sicherung und einem Projekt,
in das nur die Sitzung schreibt."""

import json
import time
from collections.abc import Callable, Generator
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from officorama.board.adapters.board_file import NAME
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.knowledge import Knowledge
from officorama.board.domain.actors import USER
from officorama.board.domain.backups import Occasion
from officorama.board.domain.card import Column, Priority, Texts
from officorama.board.domain.history import OFFICE, Entry, What
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.rules import Draft
from officorama.buero.adapters.demo import SCRIPT, demo
from officorama.buero.adapters.demo_script import load_script, without_board
from officorama.buero.adapters.demo_sheet import SHEET, DemoSheets
from officorama.buero.adapters.office_boards import OfficeBoards
from officorama.buero.application.building import Building, Pace
from officorama.buero.domain.readings import Office
from officorama.buero.domain.returning import REFERENCE, as_reference
from officorama.shared.language import Language, sentence
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.adapters.project_ground import ProjectGround
from officorama.team.application.following import TeamFollower
from officorama.team.application.founding import Founder
from officorama.team.application.sheet import TaskSheets
from officorama.team.domain.inventory import take_stock
from officorama.team.domain.team import Team
from tests.unit.boards import GAME, Clock, Desk, moved_out
from tests.unit.language import german
from tests.unit.offices import NOON, FakeWorld, person
from tests.unit.test_app import running
from tests.unit.test_board_web import Site
from tests.unit.test_founding import Kept
from tests.unit.test_moving import SAMPLES, given_out, sample
from tests.unit.test_safety_web import Pc
from tests.unit.test_wire import differences, example

PREVIEW = "/api/bueros/<id>/umzug/vorschau"
COLUMNS = ("ideen", "als_naechstes", "in_arbeit", "pruefen", "fertig")


class Harbour(Pc):
    """Ein PC, auf dem ein Projekt mit Team liegt."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.file = self.project / "docs" / "team" / "AUFGABEN.md"
        self.file.parent.mkdir(parents=True)
        self.file.write_text(sample("gewachsen"), encoding="utf-8", newline="\n")
        self.world = FakeWorld()
        self.world.people.answer = tuple(
            person(f"p-{role.casefold()}", self.id, name=f"{role} (Hafen)", role=role)
            for role in ("Leitung", "Grafik", "Industrie", "Performance")
        )
        self.boards = OfficeBoards(Counting(self.store), lambda: NOON)
        self.boards.interval = 0.01

    def files(self) -> dict[str, bytes]:
        """Das ganze Projekt, Byte für Byte."""
        found = (path for path in self.project.rglob("*") if path.is_file())
        return {str(path.relative_to(self.project)): path.read_bytes() for path in found}

    def told(self, number: int) -> str:
        return self.desk.card(number).texts.description

    def teams(self) -> dict[str, Team]:
        files = ProjectFiles(self.project, lambda path: path.open("rb"))
        team = TeamFollower(files, now=lambda: NOON).look().team
        return {self.id: team} if team else {}

    @contextmanager
    def opened(self) -> Generator[Site]:
        self.world.teams.answer = self.teams()
        sources = replace(
            self.world.sources(),
            offices=self.offices,
            boards=self.boards,
            board=Board(self.store, Clock()),
            sheets=TaskSheets(lambda each: ProjectFiles(Path(each), lambda path: path.open("rb"))),
            safety=self.source,
            guard=self.guard,
            language=self.language,
        )
        with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
            yield Site(client, self.id)

    def write(self, text: str) -> None:
        """Das tut die Leitung, nie das Büro."""
        self.file.write_text(text, encoding="utf-8", newline="\n")
        self.world.teams.answer = self.teams()


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path)


def until(site: Site, right: Callable[[Any], bool]) -> Any:
    """Der Stand des Büros, sobald er so ist."""
    end = time.monotonic() + 5
    while True:
        offices = site.client.get("/api/stand").json()["bueros"]
        state = next(each for each in offices if each["id"] == site.office)
        if right(state):
            return state
        assert time.monotonic() < end, state
        time.sleep(0.005)


def look(site: Site, **wishes: object) -> Any:
    answer = site.post("umzug/vorschau", wishes)
    assert answer.status_code == 200, answer.text
    return answer.json()


def accept(site: Site, preview: Any, **wishes: object) -> tuple[int, Any]:
    seen = {key: preview[key] for key in ("pruefsumme", "aenderung")}
    answer = site.post("umzug", seen | wishes)
    return answer.status_code, answer.json()


def moves(harbour: Harbour) -> int:
    """Wie viele Sicherungen vor einem Umstellen entstanden."""
    return sum(each.occasion is Occasion.MOVE for each in harbour.guard.keeping.kept())


def refused(answer: Any) -> tuple[int, str]:
    return answer.status_code, answer.json()["detail"]


def test_from_the_file_to_the_board(harbour: Harbour) -> None:
    before = harbour.files()
    with harbour.opened() as site:
        # Bis der Nutzer sie holt, ist das Board leer, und in der Datei steht, was es nicht hat.
        state = until(site, lambda state: state["board"] and state["board"]["nur_in_datei"])
        assert (state["board"]["nur_in_datei"], state["board"]["umgestellt"]) == (12, False)
        assert [state["board"][each] for each in COLUMNS] == [0] * len(COLUMNS)
        assert state["team"] is None  # Alte Dateien allein sind noch keines.
        assert state["board"]["aenderung"] == 0

        preview = look(site)
        assert list(differences(example(PREVIEW, "POST"), preview)) == []
        assert (len(preview["karten"]), len(preview["fragen"])) == (10, 2)
        assert preview["gezaehlt"] == "Fertige Aufgaben seit dem letzten Rückblick: **2**"
        assert [each["art"] for each in preview["wissen"]] == ["entscheidung", "entscheidung"]
        # Bis hierher ist nichts geschehen, auch keine leere Datenbank entstanden.
        assert not (harbour.home / NAME).exists()

        lamp = next(each for each in preview["karten"] if each["bisher"] == "5a")
        rule = next(each for each in preview["bleibt"] if "Nie zwei Leute" in each["text"])
        wishes = {
            "karten": {lamp["kennung"]: {"spalte": "als_naechstes", "braucht": "2"}},
            "absaetze": {rule["id"]: lamp["kennung"]},
        }
        changed = look(site, **wishes)
        assert changed["pruefsumme"] == preview["pruefsumme"]
        status, prepared = accept(site, changed, **wishes)
        assert (status, prepared["nachricht"]) == (200, german(sentence("to_session.there")))
        assert REFERENCE in prepared["datei"]
        assert "Nie zwei Leute" not in prepared["datei"]
        assert "Schiffe hupen nur mittags" in prepared["datei"]
        assert prepared.pop("hinweis") is None
        assert site.get("umzug/nachricht") == prepared

        # Das Wissen kommt einen Augenblick nach den Aufgaben.
        state = until(site, lambda state: state["board"]["noch_in_dateien"] == 0)
        assert (state["board"]["nur_in_datei"], state["board"]["umgestellt"]) == (0, True)
        cards = {card["bisher"] or card["nummer"]: card for card in site.get("board")["karten"]}
        assert len(cards) == 10
        assert cards["5a"]["spalte"] == "als_naechstes"
        kinds = [each["art"] for each in site.get("board")["wissen"]]
        assert kinds == ["entscheidung", "entscheidung"]
        # Ohne Board gab es noch nichts zu sichern.
        assert moves(harbour) == 0
        assert harbour.files() == before  # Ins Projekt schreibt das Büro nie.


def test_a_project_without_files_has_a_board(harbour: Harbour) -> None:
    harbour.file.unlink()
    with harbour.opened() as site:
        board = until(site, lambda state: state["board"])["board"]
        assert (board["aenderung"], board["nur_in_datei"], board["umgestellt"]) == (0, 0, False)
        assert site.post("karten", {"titel": "Kran"}).status_code == 201
        until(site, lambda state: state["board"]["aenderung"])
        assert [each["titel"] for each in site.get("board")["karten"]] == ["Kran"]


def test_until_the_lead_replaces_it_the_old_file_is_still_there(harbour: Harbour) -> None:
    with harbour.opened() as site:
        prepared = accept(site, look(site))[1]
        board = until(site, lambda state: state["board"]["umgestellt"])["board"]
        assert board["datei_noch_alt"] is True
        harbour.write(prepared["datei"])
        board = until(site, lambda state: not state["board"]["datei_noch_alt"])["board"]
        assert board["nur_in_datei"] == 0


def test_what_came_to_the_board_since_the_preview_stays_beside_it(harbour: Harbour) -> None:
    with harbour.opened() as site:
        old = look(site)
        kran = harbour.desk.add("Kran")
        harbour.desk.board.hand_over(harbour.id, None, "Fertig: der Greifer.", GAME)
        assert accept(site, old)[0] == 409
        assert accept(site, look(site))[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        titles = [each["titel"] for each in site.get("board")["karten"]]
        assert len(titles) == len(set(titles)) == 11
        assert {each["titel"] for each in old["karten"]} | {"Kran"} == set(titles)
        assert len(site.get("board")["fragen"]) == 2
        assert harbour.desk.history(kran) == [What.CREATED]
        [handed] = harbour.desk.board.handovers(harbour.id)
        assert handed.text == "Fertig: der Greifer."


def test_only_the_notes_go_into_the_knowledge_where_there_are_no_tasks(harbour: Harbour) -> None:
    harbour.file.unlink()
    notes = SAMPLES / "ordentlich" / "docs" / "team" / "BRETT.md"
    harbour.file.with_name("BRETT.md").write_bytes(notes.read_bytes())
    before = harbour.files()
    with harbour.opened() as site:
        preview = look(site)
        assert (preview["karten"], preview["fragen"], preview["bleibt"]) == ([], [], [])
        assert [(each["art"], each["titel"]) for each in preview["wissen"]] == [
            ("technik", "Schiffe erst drehen, dann anlegen"),
            ("technik", "Kleine Teile zusammenfassen: a | b"),
        ]
        # An der Datei muss niemand etwas ändern.
        assert accept(site, preview) == (
            200,
            {"nachricht": None, "datei": None, "hinweis": None},
        )
        until(site, lambda state: state["board"]["noch_in_dateien"] == 0)
        assert accept(site, preview)[0] == 409
        assert len(site.get("board")["wissen"]) == 2
        assert site.get("board")["karten"] == []
    assert harbour.files() == before


def fails(*_: object) -> None:
    raise BoardError(sentence("cards.file_unusable", file=NAME, problem="disk I/O error"))


def test_the_tasks_are_there_even_if_the_knowledge_fails(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    with harbour.opened() as site:
        preview = look(site)
        with monkeypatch.context() as broken:
            broken.setattr(Knowledge, "take_over", fails)
            status, answer = accept(site, preview)
        assert (status, answer["nachricht"]) == (200, german(sentence("to_session.there")))
        assert answer["hinweis"].startswith(
            "Die Aufgaben hängen am Board, nur das Wissen kam nicht mit: board.db "
        )
        assert answer["hinweis"].endswith(". Am schwarzen Brett kannst du es nachholen.")
        # Der Stand sagt es gleich, und das schwarze Brett bietet das Wissen weiter an.
        board = until(site, lambda state: state["board"]["umgestellt"])["board"]
        assert (board["nur_in_datei"], board["noch_in_dateien"]) == (0, 2)
        assert len(site.get("board")["karten"]) == 10
        assert site.get("board")["wissen"] == []


def test_if_only_the_knowledge_was_to_come_and_fails_nothing_happened(
    harbour: Harbour, monkeypatch: pytest.MonkeyPatch
) -> None:
    harbour.file.unlink()
    notes = SAMPLES / "ordentlich" / "docs" / "team" / "BRETT.md"
    harbour.file.with_name("BRETT.md").write_bytes(notes.read_bytes())
    with harbour.opened() as site:
        preview = look(site)
        with monkeypatch.context() as broken:
            broken.setattr(Knowledge, "take_over", fails)
            assert accept(site, preview)[0] == 503
        assert accept(site, preview)[0] == 200


LONG = "Sehr lange Erklärung. " * 40


def test_a_note_that_is_too_long_is_named(harbour: Harbour) -> None:
    """Sonst täte der Knopf scheinbar nichts."""
    harbour.file.unlink()
    head = "| Datum | Von | Technik | Beleg | Für wen |\n| --- | --- | --- | --- | --- |\n"
    note = f"| 28.12.2026 | Grafik | Nebel {LONG} | | |\n"
    board = harbour.file.with_name("BRETT.md")
    board.write_text(head + note, encoding="utf-8", newline="\n")
    with harbour.opened() as site:
        status, answer = accept(site, look(site))
        assert (status, answer["nachricht"]) == (200, None)
        named = "Zu lang fürs Wissen und darum nur in der Datei: „Nebel Sehr lange"
        assert answer["hinweis"].startswith(named)
        assert site.get("board")["wissen"] == []
        # Was passt, kommt trotzdem mit.
        board.write_text(
            f"{head}{note}| 28.12.2026 | Grafik | Erst drehen | | |\n",
            encoding="utf-8",
            newline="\n",
        )
        harbour.world.teams.answer = harbour.teams()
        until(site, lambda state: state["board"]["noch_in_dateien"] == 2)
        assert accept(site, look(site))[1]["hinweis"].startswith(named)
        assert [each["titel"] for each in site.get("board")["wissen"]] == ["Erst drehen"]
        rows = "".join(note.replace("Nebel", f"Nebel {number}") for number in range(5))
        board.write_text(head + rows, encoding="utf-8", newline="\n")
        harbour.world.teams.answer = harbour.teams()
        until(site, lambda state: state["board"]["noch_in_dateien"] == 5)
        hint = accept(site, look(site))[1]["hinweis"]
        assert hint.count("„") == 3
        assert hint.endswith("“ und 2 weitere.")


def test_with_the_tasks_a_note_that_is_too_long_is_named_too(harbour: Harbour) -> None:
    head = "| Datum | Von | Technik | Beleg | Für wen |\n| --- | --- | --- | --- | --- |\n"
    harbour.file.with_name("BRETT.md").write_text(
        f"{head}| 28.12.2026 | Grafik | Nebel {LONG} | | |\n", encoding="utf-8", newline="\n"
    )
    with harbour.opened() as site:
        status, answer = accept(site, look(site))
        assert (status, answer["nachricht"]) == (200, german(sentence("to_session.there")))
        assert "„Nebel Sehr lange" in answer["hinweis"]
        assert len(site.get("board")["wissen"]) == 2


def test_what_an_older_version_laid_aside_comes_back_with_the_file(harbour: Harbour) -> None:
    """Damals ging es auch zurück zur Datei. Solche Büros werden nicht von selbst umgestellt."""
    with harbour.opened() as site:
        prepared = accept(site, look(site))[1]
        until(site, lambda state: state["board"]["umgestellt"])
        first = {each["nummer"]: each["titel"] for each in site.get("board")["karten"]}
        lamp = next(number for number, title in first.items() if "Laterne" in title)
        harbour.desk.board.comment(harbour.id, lamp, "Dreht zu schnell", USER)
        contents = harbour.desk.board.look(harbour.id).contents
        given = given_out(contents, prepared["datei"])
        moved_out(harbour.home, harbour.id)
        row = next(line for line in given.splitlines() if "| 7 |" in line)
        crane = 7
        harbour.write(given.replace(f"{row}\n", ""))

        # Nichts davon ist zu sehen, und nichts geht an jemanden.
        # Board und Datei liest das Büro nicht im selben Moment.
        settled = {"umgestellt": False, "nur_in_datei": 11}
        board = until(site, lambda state: state["board"].items() >= settled.items())["board"]
        assert [board[each] for each in COLUMNS] == [0] * len(COLUMNS)
        assert Counting(harbour.store).tallies()[harbour.id].dispatch.ready == ()
        # Was seitdem dazukam, bleibt, auch wenn es sich vor die alten Karten drängt.
        draft = Draft(Texts("Neu"), Column.NEXT, Priority.URGENT)
        new = harbour.desk.board.create(harbour.id, draft, USER)

        again = look(site)
        assert not any(each["neu"] for each in (*again["karten"], *again["fragen"]))
        assert [each["nummer"] for each in again["faellt_weg"]] == [crane]
        assert accept(site, again)[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        after = {
            each["nummer"]: each["titel"]
            for each in site.get("board")["karten"]
            if not each["ausgeblendet"]
        }
        assert after == {at: title for at, title in first.items() if at != crane} | {new: "Neu"}
        assert "Dreht zu schnell" in [each.text for each in harbour.desk.detail(lamp).entries]
        assert harbour.desk.card(crane).hidden
        assert moves(harbour) == 1


def test_one_office_takes_over_and_the_other_stays_as_it_is(harbour: Harbour) -> None:
    other = Desk(harbour.home, "anderswo")
    other.add("Kran")
    moved_out(harbour.home, "anderswo")
    other.add("Kai")
    before = (other.board.look("anderswo"), other.board.before_move("anderswo"))
    with harbour.opened() as site:
        assert accept(site, look(site))[0] == 200
    after = (other.board.look("anderswo"), other.board.before_move("anderswo"))
    assert after == before


def test_what_the_user_did_not_see_does_not_happen(harbour: Harbour) -> None:
    with harbour.opened() as site:
        old = look(site)
        harbour.write(harbour.file.read_text(encoding="utf-8") + "\nNoch eine Regel.\n")
        status, answer = accept(site, old)
        assert (status, answer["detail"]) == (
            409,
            "In AUFGABEN.md hat sich eben noch etwas geändert. "
            "Sieh dir die Vorschau noch einmal an.",
        )
        assert harbour.store.changes() == {}
        new = look(site)
        assert accept(site, new)[0] == 200
        assert accept(site, new)[1]["detail"] == "Was in AUFGABEN.md stand, hängt schon am Board."
        assert moves(harbour) == 0


def test_a_card_that_came_meanwhile_stops_the_move(harbour: Harbour) -> None:
    with harbour.opened() as site:
        old = look(site)
        harbour.desk.add("Kran")
        status, answer = accept(site, old)
        assert (status, moves(harbour)) == (409, 0)
        assert "geändert" in answer["detail"]
        assert len(site.get("board")["karten"]) == 1


def test_what_cannot_be_moved_says_why(harbour: Harbour) -> None:
    with harbour.opened() as site:
        never = site.client.get(f"/api/bueros/{site.office}/umzug/nachricht")
        assert refused(never)[0] == 409
        assert (
            site.post("umzug/vorschau", {"karten": {"k0": {"spalte": "oben"}}}).status_code == 422
        )
        until(site, lambda state: state["board"] and state["board"]["nur_in_datei"])
        text = harbour.file.read_bytes()
        harbour.file.unlink()
        harbour.world.teams.answer = harbour.teams()
        until(site, lambda state: state["board"]["nur_in_datei"] == 0)
        assert refused(site.post("umzug/vorschau", {})) == (
            409,
            "In AUFGABEN.md und BRETT.md steht nichts, was noch aufs Board gehört.",
        )
        harbour.file.mkdir()  # So lässt sie sich nicht lesen.
        assert refused(site.post("umzug/vorschau", {})) == (
            503,
            "docs/team/AUFGABEN.md lässt sich gerade nicht lesen.",
        )
        harbour.file.rmdir()
        harbour.file.write_bytes(text)
        site.office = "gibt-es-nicht"
        assert site.post("umzug/vorschau", {}).status_code == 404


def test_without_its_folder_nothing_moves(harbour: Harbour) -> None:
    with harbour.opened() as site:
        harbour.project.rename(harbour.project.with_name("Verschoben"))
        end = time.monotonic() + 5
        while (answer := site.post("umzug/vorschau", {})).status_code != 409 or (
            "AUFGABEN.md" in answer.json()["detail"]
        ):
            assert time.monotonic() < end
            time.sleep(0.005)


def restored(site: Site, name: str, *, empties: bool, beside: bool = False) -> None:
    """`beside`: Am Board hing damals schon etwas neben der Datei."""
    preview = site.get(f"sicherungen/{name}")
    assert preview["datei_gilt"] is (empties or beside)
    assert preview["danach_leer"] is empties
    body = {"aenderung": preview["aenderung"]}
    assert site.post(f"sicherungen/{name}/wiederherstellen", body).status_code == 204


def kept(site: Site) -> dict[str, str]:
    """Je Anlass die neueste."""
    every = site.get("sicherungen")["sicherungen"]
    return {each["anlass"]: each["name"] for each in sorted(every, key=lambda each: each["name"])}


def test_with_a_backup_from_before_the_move_the_file_can_be_taken_again(harbour: Harbour) -> None:
    # Ein anderes Büro hat schon ein Board, dieses noch nicht.
    Board(harbour.store, Clock()).create("anderswo", Draft(Texts("Kran"), Column.NEXT), USER)
    harbour.guard.keeping.save(Occasion.DAILY)
    with harbour.opened() as site:
        first = look(site)
        numbers = [each["nummer"] for each in first["karten"]]
        assert accept(site, first)[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        assert kept(site).keys() == {"taeglich", "umstellen"}
        restored(site, kept(site)["umstellen"], empties=True)
        board = until(site, lambda state: not state["board"]["umgestellt"])["board"]
        assert [board[each] for each in COLUMNS] == [0] * len(COLUMNS)
        assert board["nur_in_datei"] == 12

        # Holt der Nutzer sie noch einmal, sind es dieselben Karten unter denselben Nummern.
        again = look(site)
        assert [each["nummer"] for each in again["karten"]] == numbers
        assert not any(each["neu"] for each in (*again["karten"], *again["fragen"]))
        assert again["faellt_weg"] == []

        # Die Sicherung von eben war am Board: Mit ihr hängt dort wieder alles.
        restored(site, kept(site)["wiederherstellen"], empties=False)
        until(site, lambda state: state["board"]["umgestellt"])
        shown = [each for each in site.get("board")["karten"] if not each["ausgeblendet"]]
        assert sorted(each["nummer"] for each in shown) == sorted(numbers)


def test_with_a_backup_from_when_the_file_counted_it_can_be_taken_again(harbour: Harbour) -> None:
    with harbour.opened() as site:
        accept(site, look(site))
        moved_out(harbour.home, harbour.id)
        harbour.guard.keeping.save(Occasion.DAILY)
        until(site, lambda state: not state["board"]["umgestellt"])
        first = look(site)
        assert accept(site, first)[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        restored(site, kept(site)["taeglich"], empties=True)
        board = until(site, lambda state: not state["board"]["umgestellt"])["board"]
        assert [board[each] for each in COLUMNS] == [0] * len(COLUMNS)
        again = look(site)
        assert [each["nummer"] for each in again["karten"]] == [
            each["nummer"] for each in first["karten"]
        ]
        assert accept(site, again)[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])


def in_sight(site: Site) -> dict[int, str]:
    board = site.get("board")
    return {
        each["nummer"]: each.get("titel") or each["frage"]
        for each in (*board["karten"], *board["fragen"])
        if not each["ausgeblendet"]
    }


def test_what_hung_beside_the_file_back_then_is_there_again(harbour: Harbour) -> None:
    """Ein Büro kehrte in einer älteren Version zur Datei zurück, seitdem kam Neues ans Board."""
    desk = harbour.desk
    with harbour.opened() as site:
        accept(site, look(site))
        old = in_sight(site)
        moved_out(harbour.home, harbour.id)
        until(site, lambda state: not state["board"]["umgestellt"])
        crane, pier, fog = desk.add("Kran"), desk.add("Mole"), desk.ask()
        desk.board.take(harbour.id, crane, GAME)
        before = in_sight(site)
        assert before.keys() == {crane, pier, fog}

        assert accept(site, look(site))[0] == 200
        assert in_sight(site).keys() == old.keys() | before.keys()
        # Eine ändert sich seitdem, die anderen bleiben, wie sie waren.
        desk.board.edit(harbour.id, pier, lambda _: Texts("Lange Mole"), 1, USER)
        restored(site, kept(site)["umstellen"], empties=False, beside=True)
        assert in_sight(site) == before
        assert desk.history(pier).count(What.RESTORED) == 1
        assert What.RESTORED not in desk.history(crane)  # An ihr änderte sich nichts.
        assert What.SHOWN in desk.history(crane)
        # Wer daran arbeitet, kann weiter melden.
        desk.board.comment(harbour.id, crane, "Dreht", GAME)
        state = until(site, lambda state: not state["board"]["umgestellt"])
        assert state["board"]["nur_in_datei"] == 12

        # Holt der Nutzer die Datei noch einmal, bleibt es daneben.
        again = look(site)
        assert again["faellt_weg"] == []
        assert accept(site, again)[0] == 200
        assert in_sight(site) == old | before


def test_a_backup_from_a_board_that_began_with_a_card_brings_that_board_back(
    harbour: Harbour,
) -> None:
    """Damals hing dort nur diese Karte, und in der Datei stand noch alles: Beides ist wieder so."""
    harbour.desk.add("Kran")
    harbour.guard.keeping.save(Occasion.DAILY)
    with harbour.opened() as site:
        assert accept(site, look(site))[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        restored(site, kept(site)["taeglich"], empties=False)
        board = until(site, lambda state: not state["board"]["umgestellt"])["board"]
        assert (board["als_naechstes"], board["in_arbeit"], board["ideen"]) == (1, 0, 0)
        assert board["nur_in_datei"] == 12
        # Darum lässt sich die Datei auch noch einmal holen.
        assert accept(site, look(site))[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        # Auch nach einer älteren Version, in der zuletzt wieder die Datei galt.
        moved_out(harbour.home, harbour.id)
        until(site, lambda state: not state["board"]["umgestellt"])
        restored(site, kept(site)["taeglich"], empties=False)
        board = until(site, lambda state: state["board"]["als_naechstes"])["board"]
        assert (board["umgestellt"], board["als_naechstes"]) == (False, 1)


def test_a_board_that_began_with_a_card_still_takes_the_file(harbour: Harbour) -> None:
    harbour.desk.add("Kran")
    with harbour.opened() as site:
        board = until(site, lambda state: state["board"])["board"]
        assert board["umgestellt"] is False
        assert board["nur_in_datei"] == 12  # Zehn Aufgaben und Ideen, zwei Fragen.
        assert accept(site, look(site))[0] == 200
        board = until(site, lambda state: state["board"]["umgestellt"])["board"]
        assert board["nur_in_datei"] == 0
        assert sum(board[each] for each in ("als_naechstes", "in_arbeit", "fertig", "ideen")) == 11


def test_a_new_team_that_wrote_a_file_can_still_bring_it(harbour: Harbour) -> None:
    """In einer älteren Version begann es am Board, ohne dass es eine Datei gab."""
    with harbour.store.changing(harbour.id) as sheet:
        sheet.add(Entry(OFFICE, NOON, USER, What.MOVED_IN))
    with harbour.opened() as site:
        until(site, lambda state: state["board"] and state["board"]["nur_in_datei"] == 12)
        assert accept(site, look(site))[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        assert accept(site, {"pruefsumme": "", "aenderung": 0})[0] == 409


def test_a_file_an_older_version_gave_out_is_known(harbour: Harbour) -> None:
    """Sie liegt noch da, obwohl das Board gilt: Die Leitung soll sie noch ersetzen."""
    with harbour.opened() as site:
        prepared = accept(site, look(site))[1]
        contents = harbour.desk.board.look(harbour.id).contents
        given = given_out(contents, prepared["datei"])
        harbour.write(given)
        board = until(site, lambda state: state["board"]["umgestellt"])["board"]
        assert board["datei_noch_alt"] is True
        harbour.write(prepared["datei"])
        until(site, lambda state: not state["board"]["datei_noch_alt"])


def test_an_idea_left_in_the_file_is_not_the_old_file(harbour: Harbour) -> None:
    """„Bleibt in der Datei“ gilt auch für Ideen: Am Board steht sie dann nirgends."""
    harbour.write("# Aufgaben\n\n## Ideen des Nutzers\n\n- Möwen kreisen.\n- Nebel zieht auf.\n")
    with harbour.opened() as site:
        gulls = next(each for each in look(site)["karten"] if "Möwen" in each["titel"])
        wishes = {"absaetze": {gulls["absaetze"][0]["id"]: "datei"}}
        prepared = accept(site, look(site, **wishes), **wishes)[1]
        assert prepared["datei"].count("Möwen kreisen.") == 1
        assert "Nebel" not in prepared["datei"]
        assert [each["titel"] for each in site.get("board")["karten"]] == ["Nebel zieht auf"]
        harbour.write(prepared["datei"])
        until(site, lambda state: not state["board"]["datei_noch_alt"])


def test_a_passage_taken_off_a_task_stays_in_the_file(harbour: Harbour) -> None:
    with harbour.opened() as site:
        lamp = next(each for each in look(site)["karten"] if each["bisher"] == "5a")
        passage = next(each for each in lamp["absaetze"] if "acht Sekunden" in each["text"])
        wishes = {"absaetze": {passage["id"]: "datei"}}
        prepared = accept(site, look(site, **wishes), **wishes)[1]
        assert prepared["datei"].count("acht Sekunden") == 1
        cards = site.get("board")["karten"]
        assert not any("acht Sekunden" in harbour.told(each["nummer"]) for each in cards)


def test_a_row_that_stood_there_twice_stays_once(harbour: Harbour) -> None:
    """Eine kommt an die Karte, die andere bleibt in der Datei."""
    row = "| 1 | Kran | Grafik | | |\n"
    harbour.write(
        "# Aufgaben\n\n## Als Nächstes\n\n| Nr | Aufgabe | Wer | Fertig, wenn | Braucht |\n"
        f"| --- | --- | --- | --- | --- |\n{row}{row}\n## In Arbeit\n\n"
        "| Wer | Läuft | Danach |\n| --- | --- | --- |\n| Tester | 1 | |\n"
    )
    with harbour.opened() as site:
        prepared = accept(site, look(site))[1]
        assert prepared["datei"].count(row) == 1
        harbour.write(prepared["datei"])
        until(site, lambda state: not state["board"]["datei_noch_alt"])


def test_what_somebody_still_writes_into_the_file_changes_nothing(harbour: Harbour) -> None:
    """Nach dem Übernehmen vergleicht das Büro nicht mehr, was in der Datei dazukommt."""
    with harbour.opened() as site:
        prepared = accept(site, look(site))[1]
        harbour.write(prepared["datei"])
        # Das Wissen kommt nach den Aufgaben ans Board. Dazwischen liest das Büro vielleicht schon.
        change = harbour.store.changes()[site.office]
        moved = until(
            site,
            lambda state: (
                state["board"]["aenderung"] == change and not state["board"]["datei_noch_alt"]
            ),
        )
        assert moved["board"]["umgestellt"] is True
        row = "| Nr | Aufgabe | Wer |\n| --- | --- | --- |\n| 99 | Möwen zählen | Grafik |\n"
        harbour.write(prepared["datei"] + f"\n## Als Nächstes\n\n{row}")
        time.sleep(0.05)
        after = until(site, lambda state: state["board"])
        assert after["board"] == moved["board"]
        assert "Möwen zählen" not in json.dumps(site.get("board"), ensure_ascii=False)


def test_a_new_team_writes_only_its_roles_to_its_board(tmp_path: Path) -> None:
    """Das Board ist sowieso da. Eine alte Datei bietet das Büro zum Übernehmen an."""
    for name, old in (("neu", None), ("alt", "# Aufgaben\n")):
        folder = tmp_path / name
        folder.mkdir()
        harbour = Harbour(folder)
        harbour.file.unlink()
        if old is None:
            harbour.file.parent.rmdir()
        else:
            harbour.file.write_text(old, encoding="utf-8")
        harbour.world.offices.answer = (Office("hafen", "Hafen", str(harbour.project)),)
        harbour.world.teams.answer = {"hafen": Team()}
        sources = replace(
            harbour.world.sources(),
            founder=Founder(lambda each: ProjectGround(Path(each))),
            attachments=Kept(harbour.world),
            boards=harbour.boards,
            board=Board(harbour.store, Clock()),
            sheets=TaskSheets(lambda each: ProjectFiles(Path(each), lambda path: path.open("rb"))),
            guard=harbour.guard,
        )
        with running(Building(sources, lambda: NOON, Pace(publish=0.01))) as (client, _, _):
            site = Site(client)
            answer = site.post("team", {"rollen": [{"name": "Leitung", "aufgabe": "verteilt"}]})
            assert answer.status_code == 204, answer.text
            until(site, lambda state: state["board"] and state["board"]["aenderung"] == 1)
        with harbour.store.reading("hafen") as sheet:
            assert [entry.what for entry in sheet.entries(OFFICE)] == [What.ROLE_ADDED]


# --- Vorführung ----------------------------------------------------------------------------------


@pytest.mark.parametrize("language", list(Language))
def test_the_file_of_the_demo_tells_the_same_day(language: Language) -> None:
    script = load_script(SCRIPT, language)
    office = next(each for each in script.offices if each.id == "mondhafen")
    assert office.board
    [sheet, again] = [
        DemoSheets(each, lambda: NOON, language).read(office.folder)
        for each in (without_board(script), script)
    ]
    assert sheet
    assert again
    stock = take_stock(sheet.text, NOON)
    ideas = [each for each in stock.listed if each.idea]
    listed = {each.task.title for each in stock.listed if not each.idea}
    assert listed
    assert listed <= {card.title for card in office.board.cards}
    assert {each.question.text for each in stock.asked} == {
        each.text for each in office.board.questions if not each.since
    }
    assert len(ideas) == 2
    assert again.text == as_reference((), language)
    assert DemoSheets(script, lambda: NOON).read("D:\\Gibt es nicht") is None


def test_the_demo_moves_without_touching_the_disk() -> None:
    before = SHEET.read_bytes()
    sources, now = demo(standing_at=70, with_board=False)
    with running(Building(sources, now, Pace(publish=0.01))) as (client, _, _):
        site = Site(client, "mondhafen")
        preview = look(site)
        assert preview["karten"]
        assert accept(site, preview)[0] == 200
        until(site, lambda state: state["board"]["umgestellt"])
        assert REFERENCE in site.get("umzug/nachricht")["datei"]
    assert SHEET.read_bytes() == before
