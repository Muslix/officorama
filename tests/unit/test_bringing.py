"""Die Arbeitsregeln ziehen aus den Dateien des Teams aufs Board (docs/spec.md, Abschnitt 3.13), mit
echten Dateien und einer echten `board.db`. Danach zählt keine davon mehr, und im Projekt ändert das
Büro nichts."""

import asyncio
import json
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import BoardFile
from officorama.board.application.guiding import STEP, Rulebook, Taken, Wanted
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.backups import Occasion
from officorama.board.domain.guidelines import MOST, Guideline, Listed, Standing
from officorama.board.domain.history import DUE, OFFICE, SEEN, Entry, What
from officorama.board.domain.refusals import BoardError, Reason, RefusedError
from officorama.buero.application.bringing import Bringing, RulesPreview
from officorama.buero.domain.alarms import outlived_rule_files
from officorama.buero.domain.bringing import offered, outlived_rules
from officorama.buero.domain.offices import NoFolderError, UnknownOfficeError
from officorama.shared.language import sentence
from officorama.shared.office import office_id
from officorama.team.adapters.project_files import ProjectFiles
from officorama.team.application.rule_files import RuleFiles
from officorama.team.application.sheet import SheetUnreadableError
from officorama.team.domain.old_handovers import OldHandover
from officorama.team.domain.rule_files import (
    LEAD_FILE,
    PROCEDURE_FILE,
    TASK_FILE,
    RuleFile,
    passages,
)
from officorama.team.domain.team import OldRules, Team
from tests.unit.boards import NOON
from tests.unit.language import said
from tests.unit.test_rolebook import TABLE, Town

LEAD = Actor("p-leitung", "Leitung", "Leitung")
RULES = f"""{TABLE}
## Arbeiten

- Nie direkt auf `main` pushen.
- Höchstens vier Sitzungen arbeiten zugleich.

### Nur für Spiel

- Kräne nie im Sturm bauen.

## Rückblick

Nach vier fertigen Aufgaben gibt es einen Rückblick.
"""
PUSH, STORM = "Nie direkt auf `main` pushen.", "Kräne nie im Sturm bauen."
BOTH = [(PUSH, ()), (STORM, ("Spiel",))]


class Mover:
    def __init__(self, folder: Path) -> None:
        self.town = Town(folder)
        self.changes = 0
        self.bringing = Bringing(
            self.town.board,
            RuleFiles(lambda each: ProjectFiles(Path(each), lambda path: path.open("rb"))),
            offices=self.town.offices.current,
            teams=lambda: self.town.source.read().value,
            changed=self._changed,
        )

    def _changed(self) -> None:
        self.changes += 1

    def write(self, text: str, name: str = PROCEDURE_FILE, folder: str | None = None) -> None:
        file = Path(folder or self.town.harbour) / "docs" / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(text, encoding="utf-8", newline="\n")

    def look(self, folder: str | None = None) -> RulesPreview:
        self.town.look(folder)
        return asyncio.run(self.bringing.preview(office_id(folder or self.town.harbour)))

    def take(
        self,
        found: RulesPreview | None = None,
        wanted: Iterable[Wanted] | None = None,
        folder: str | None = None,
    ) -> int:
        """Ohne `wanted` so, wie die Vorschau es vorschlägt."""
        found = found or self.look(folder)
        ticked = [Wanted(e.passage.text, e.roles) for e in found.passages if e.ticked]
        rules = ticked if wanted is None else list(wanted)
        office = office_id(folder or self.town.harbour)
        return asyncio.run(self.bringing.take(office, found.checksum, rules))

    def rules(self, folder: str | None = None) -> list[tuple[str, tuple[str, ...]]]:
        found = self.town.board.guidelines.look(office_id(folder or self.town.harbour))
        return [(each.text, each.roles) for each in found.listed]

    def team(self) -> Team:
        self.town.now += timedelta(minutes=2)  # Nach manchen Dateien sieht es nur selten.
        team = self.town.look()
        assert team
        return team

    def letter(self) -> str | None:
        """Was „Für dich“ der Leitung vorschlägt."""
        found = outlived_rules(self.town.id, self.team())
        alerts = list(outlived_rule_files([found] if found else [], NOON))
        return said(alerts[0].suggestion or "") if alerts else None


@pytest.fixture
def mover(tmp_path: Path) -> Mover:
    mover = Mover(tmp_path)
    mover.write(RULES)
    return mover


def project(mover: Mover) -> dict[str, bytes]:
    files = Path(mover.town.harbour).rglob("*")
    return {str(path): path.read_bytes() for path in files if path.is_file()}


def test_what_is_ticked_becomes_a_rule_and_the_project_stays_as_it_is(mover: Mover) -> None:
    before = project(mover)
    assert mover.team().rules.waiting
    assert mover.take() == 2
    assert mover.rules() == BOTH
    team = mover.team()
    assert (team.rules.waiting, team.table) == ((), None)
    assert mover.town.office().roles.adopted
    assert team.rules.taken
    assert project(mover) == before
    assert mover.changes == 1


def test_the_reason_stands_beside_what_is_not_ticked(mover: Mover) -> None:
    rest = [each for each in mover.look().passages if not each.ticked]
    assert [str(each.passage.handled) for each in rest] == [*["rollen"] * 3, "zugleich", "meeting"]


def test_the_user_may_take_all_of_it_and_change_words_and_roles(mover: Mover) -> None:
    wanted = [Wanted("Nach acht Aufgaben reden.", ("Leitung",)), Wanted(PUSH, ("Spiel",))]
    assert mover.take(wanted=wanted) == 2
    assert mover.rules() == [("Nach acht Aufgaben reden.", ("Leitung",)), (PUSH, ("Spiel",))]


def test_taken_twice_nothing_is_there_twice(mover: Mover) -> None:
    mover.take()
    again = mover.look()
    assert not any(each.ticked for each in again.passages)
    assert [each.passage.text for each in again.passages if each.there is not None] == [PUSH, STORM]
    assert all(each.seen for each in again.passages)
    # Auch wer dasselbe noch einmal schickt, etwa aus einem zweiten Fenster.
    assert mover.take(again, [Wanted(PUSH), Wanted(f"  {PUSH.upper()} ")]) == 0
    assert mover.rules() == BOTH


@pytest.mark.parametrize(
    ("board", "there"),
    [
        ([("Spiel",)], ("Spiel",)),
        ([("Spiel",), ("Ton", "Spiel")], ("Spiel", "Ton")),
        ([("Spiel",), ()], ()),
        ([], None),
    ],
)
def test_it_says_for_whom_the_same_is_already_on_the_board(
    board: list[tuple[str, ...]], there: tuple[str, ...] | None
) -> None:
    """Dort kann es mehrmals stehen, als eigene Regel und aus einem Meeting."""
    own = Guideline(1, "k1", PUSH, USER, NOON)
    book = Rulebook(tuple(Listed(PUSH.upper(), roles, own) for roles in board))
    [push] = offered([RuleFile(PROCEDURE_FILE, PUSH)], book, None, ["Spiel", "Ton"])
    assert (push.there, push.ticked) == (there, there is None)


def test_without_a_yes_nothing_happened(mover: Mover) -> None:
    mover.look()
    assert mover.rules() == []
    assert mover.team().rules.taken is None
    assert mover.letter() is None


def test_all_or_none(mover: Mover) -> None:
    """Die letzte ist zu lang: Auch die erste kommt nicht, und die Datei zählt weiter."""
    with pytest.raises(RefusedError):
        mover.take(wanted=[Wanted(PUSH), Wanted("x" * 1001)])
    assert mover.rules() == []
    assert mover.team().rules.taken is None


def test_there_is_an_end_to_how_many(mover: Mover) -> None:
    mover.town.board.guidelines.add(mover.town.id, "Schon da.", (), USER)
    found = mover.look()
    assert found.room == MOST - 1
    with pytest.raises(RefusedError) as refused:
        mover.take(found, [Wanted(f"Regel {number}.") for number in range(MOST)])
    assert refused.value.reason is Reason.TOO_MANY
    assert mover.rules() == [("Schon da.", ())]


def test_what_the_user_did_not_see_is_not_taken(mover: Mover) -> None:
    seen = mover.look()
    mover.write(f"{RULES}\n- Neu.\n")
    with pytest.raises(RefusedError) as refused:
        mover.take(seen)
    assert refused.value.reason is Reason.RULES_CHANGED
    assert mover.rules() == []


def test_what_comes_into_the_file_later_is_offered_alone(mover: Mover) -> None:
    mover.take()
    mover.write(RULES.replace("## Rückblick", "- Kräne sind gelb.\n\n## Rückblick"))
    assert mover.team().rules.waiting == ("docs/team/ABLAUF.md",)
    assert mover.letter() is None  # Erst muss es der Nutzer gesehen haben.
    found = mover.look()
    assert [each.passage.text for each in found.passages if each.ticked] == ["Kräne sind gelb."]
    assert mover.take(found) == 1
    assert mover.team().rules.waiting == ()
    assert [text for text, _ in mover.rules()] == [PUSH, STORM, "Kräne sind gelb."]


def test_what_was_seen_once_stays_seen(mover: Mover) -> None:
    """Fehlt es eine Weile in der Datei und kommt zurück, ist es nicht neu."""
    mover.take()
    mover.write("# Ablauf\n\n- Neu.\n")
    mover.take()
    mover.write(RULES)
    assert mover.team().rules.waiting == ()


def test_without_the_file_it_is_still_a_team_with_its_rhythm(mover: Mover) -> None:
    mover.take()
    Path(mover.town.harbour, "docs", PROCEDURE_FILE).unlink()
    team = mover.team()
    assert (team.due, mover.town.office().due) == (None, 4)
    assert mover.town.names() == ["Leitung", "Spiel", "Putzkraft"]
    assert mover.letter() is None
    with pytest.raises(RefusedError) as refused:
        mover.look()
    assert refused.value.reason is Reason.NO_RULES
    mover.town.restart()
    mover.team()
    assert (mover.town.office().roles.adopted, mover.town.office().due) == (True, 4)


def test_the_rhythm_survives_a_second_time_without_the_file(mover: Mover) -> None:
    mover.take()
    Path(mover.town.harbour, "docs", PROCEDURE_FILE).unlink()
    mover.write("- Erst fragen.\n", LEAD_FILE)
    assert mover.take() == 1
    assert mover.rules()[-1] == ("Erst fragen.", ("Leitung",))
    mover.team()
    assert mover.town.office().due == 4


def test_a_team_without_the_file_that_said_no_number_keeps_the_usual_one(mover: Mover) -> None:
    Path(mover.town.harbour, "docs", PROCEDURE_FILE).unlink()
    mover.write("- Erst fragen.\n", LEAD_FILE)
    mover.take()
    mover.team()
    assert (mover.town.office().meeting_after, mover.town.office().due) == (None, 5)


def test_a_number_written_after_the_rules_moved_changes_nothing(mover: Mover) -> None:
    """Danach zählt aus der Datei nichts mehr, auch nicht, wie oft ein Meeting fällig ist."""
    mover.write("# Ablauf\n\n- Neu.\n")
    mover.take()
    mover.write(RULES)
    assert mover.team().due == 4
    assert (mover.town.office().meeting_after, mover.town.office().due) == (None, 5)


def taken_by_an_older_version(mover: Mover) -> None:
    """Rollen und Regeln stehen am Board. Die Zahl steht nur im Verlauf, in den Einstellungen gab es
    sie noch nicht."""
    mover.write(TABLE)
    mover.team()
    with BoardFile(mover.town.own).changing(mover.town.id) as sheet:
        before = {SEEN: "[]", DUE: "4"}
        sheet.add(Entry(OFFICE, mover.town.clock(), USER, What.RULES_TAKEN, before=before))
    assert mover.town.office().meeting_after is None


HEAD = """# Aufgaben

**Gilt weiter, für alle:** Nie nachts.

## Regeln

- Klein.

## Offene Absprachen

- Kran: Montag.

## In Arbeit

- Kran
"""
NIGHT = "**Gilt weiter, für alle:** Nie nachts."


def took_before_the_head_was_read(mover: Mover) -> None:
    """Er übernahm mit einer Fassung, die den Kopf von `AUFGABEN.md` still ausließ."""
    mover.write("# Übergabe: Leitung\n\n## So prüft die Leitung\n\n- Oft.\n", LEAD_FILE)
    mover.write(HEAD, TASK_FILE)
    found = mover.look()
    seen = [each.passage.key for each in found.passages if each.passage.text != NIGHT]
    assert len(seen) == len(found.passages) - 1
    with BoardFile(mover.town.own).changing(mover.town.id) as sheet:
        before = {SEEN: json.dumps(seen), DUE: "4"}
        sheet.add(Entry(OFFICE, mover.town.clock(), USER, What.RULES_TAKEN, before=before))


def test_who_took_the_rules_before_the_update_is_offered_nothing_new(mover: Mover) -> None:
    took_before_the_head_was_read(mover)
    before = project(mover)
    team = mover.team()
    assert team.rules.taken
    assert team.rules.waiting == ()
    assert not any(each.ticked for each in mover.look().passages)
    assert project(mover) == before


def test_once_something_new_comes_the_missed_ones_are_shown_too(mover: Mover) -> None:
    took_before_the_head_was_read(mover)
    mover.write(f"{RULES}\n## Bilder\n\n- Bunt.\n")
    assert mover.team().rules.waiting == ("docs/team/ABLAUF.md",)
    found = mover.look()
    assert [each.passage.text for each in found.passages if each.ticked] == ["Bunt."]
    assert [each.passage.text for each in found.passages if each.missed] == [NIGHT]
    mover.take(found)
    assert mover.team().rules.waiting == ()
    # Jetzt hat er sie gesehen, und was danach in den Kopf kommt, ist neu.
    assert not any(each.missed for each in mover.look().passages)
    mover.write(HEAD.replace("## Regeln", "**Für alle:** Nie allein.\n\n## Regeln"), TASK_FILE)
    assert mover.team().rules.waiting == ("docs/team/AUFGABEN.md",)


def test_the_lead_removes_no_rule_the_user_never_saw(mover: Mover) -> None:
    took_before_the_head_was_read(mover)
    for name in (PROCEDURE_FILE, LEAD_FILE):
        Path(mover.town.harbour, "docs", name).unlink()
    mover.write(f"{HEAD.partition('## Regeln')[0]}## In Arbeit\n\n- Kran\n", TASK_FILE)
    assert mover.letter() is None


@pytest.mark.parametrize("gone", [(), (PROCEDURE_FILE, LEAD_FILE)])
def test_the_lead_leaves_what_the_user_never_saw(mover: Mover, gone: tuple[str, ...]) -> None:
    """Daneben steht ein Abschnitt mit Regeln, die er sah: Nur der soll weg."""
    took_before_the_head_was_read(mover)
    for name in gone:
        Path(mover.town.harbour, "docs", name).unlink()
    keep = "Was in docs/team/AUFGABEN.md ganz oben steht, vor dem ersten Abschnitt, lässt du stehen"
    letter = mover.letter()
    assert letter
    assert keep in letter
    assert "frag mich zuerst" in letter

    # Sobald er auch das gesehen hat, darf es mit weg.
    mover.write("- Neu.\n", LEAD_FILE)
    mover.take()
    letter = mover.letter()
    assert letter
    assert keep not in letter
    assert "die Regeln und Absprachen in docs/team/AUFGABEN.md" in letter


def test_a_first_look_offers_what_the_head_of_the_tasks_says(mover: Mover) -> None:
    mover.write(HEAD, TASK_FILE)
    found = mover.look()
    ticked = [(each.passage.text, each.roles) for each in found.passages if each.ticked]
    assert ticked == [*BOTH, (NIGHT, ()), ("Klein.", ())]
    assert found.beside
    assert (found.beside.head, found.beside.sections) == (False, ("In Arbeit",))


def test_seen_counts_even_if_an_older_version_noted_it_last(mover: Mover) -> None:
    files = [RuleFile(TASK_FILE, HEAD)]
    seen = frozenset(each.key for each in passages(files, 1000))
    shown = offered(files, Rulebook(), Taken(NOON, seen), [])
    assert not any(each.missed for each in shown)
    assert all(each.seen for each in shown)


@pytest.mark.parametrize("text", [None, TABLE, RULES.replace("Nach vier", "Nach sieben")])
def test_an_office_that_took_its_rules_before_the_update_keeps_its_rhythm(
    mover: Mover, text: str | None
) -> None:
    """Gleich, ob die Datei noch da ist und was sie inzwischen sagt."""
    taken_by_an_older_version(mover)
    if text is None:
        Path(mover.town.harbour, "docs", PROCEDURE_FILE).unlink()
    else:
        mover.write(text)
    for _ in range(2):
        mover.town.restart()
        assert mover.team().rules.taken
        assert (mover.town.office().meeting_after, mover.town.office().due) == (4, 4)


def test_what_he_chose_himself_stays_after_the_update(mover: Mover) -> None:
    taken_by_an_older_version(mover)
    mover.town.attachments.change(mover.town.id, lambda now: replace(now, meeting_after=9))
    for _ in range(2):
        mover.town.restart()
        mover.team()
        assert mover.town.office().meeting_after == 9


def test_rules_stay_taken_while_the_settings_cannot_be_written(
    mover: Mover, monkeypatch: pytest.MonkeyPatch
) -> None:
    taken_by_an_older_version(mover)
    mover.write(RULES)

    def full(*_: object) -> None:
        raise OSError("Die Platte ist voll.")

    mover.town.restart()
    with monkeypatch.context() as patch:
        patch.setattr("officorama.buero.adapters.own_files._write", full)
        team = mover.team()
        assert team.rules.taken
        assert team.table is None
        assert mover.town.office().meeting_after is None
    mover.team()
    assert mover.town.office().meeting_after == 4


def test_two_offices_know_nothing_of_each_other(mover: Mover) -> None:
    club = mover.town.club
    mover.write("- Im Verein duzen wir uns.\n", folder=club)
    mover.take()
    assert mover.rules(club) == []
    other = mover.town.look(club)
    assert other
    assert (other.rules.taken, len(other.rules.waiting)) == (None, 1)
    assert mover.take(folder=club) == 1
    assert mover.rules() == BOTH


def test_at_once_from_two_windows_each_rule_comes_once(mover: Mover) -> None:
    found = mover.look()
    with ThreadPoolExecutor(2) as pool:
        counts = [each.result() for each in [pool.submit(mover.take, found) for _ in range(2)]]
    assert sorted(counts) == [0, 2]
    assert mover.rules() == BOTH


def test_what_the_lead_suggested_already_is_agreed_to(mover: Mover) -> None:
    guidelines = mover.town.board.guidelines
    guidelines.add(mover.town.id, PUSH, ("Spiel",), LEAD)
    assert mover.take() == 2
    [first, _] = guidelines.look(mover.town.id).guidelines
    assert (first.text, first.roles, first.standing) == (PUSH, (), Standing.VALID)
    story = guidelines.history(mover.town.id, 1)
    assert [each.before[STEP] for each in story] == ["vorgeschlagen", "bestaetigt"]


def test_a_backup_from_before_does_not_bring_the_file_back(mover: Mover) -> None:
    mover.look()
    mover.town.board.guidelines.add(mover.town.id, "Von vorher.", (), USER)
    before = mover.town.keeping.save(Occasion.DAILY).name
    mover.take()
    mover.town.restores(before)
    assert mover.team().rules.taken
    assert len(mover.rules()) == 3


def test_after_a_loss_the_backup_knows_the_files_are_over(mover: Mover) -> None:
    mover.take()
    kept = mover.town.keeping.save(Occasion.DAILY).name
    mover.town.loses_the_database()
    mover.town.restart()
    mover.look()
    mover.town.restores(kept)
    assert mover.rules() == BOTH
    assert mover.team().rules.waiting == ()


def test_who_starts_after_the_file_is_gone_reads_the_rules(mover: Mover) -> None:
    mover.take()
    Path(mover.town.harbour, "docs", PROCEDURE_FILE).unlink()
    book = mover.town.board.guidelines.look(mover.town.id)
    assert [each.text for each in book.for_(Actor("p", "Kran", "Spiel"))] == [PUSH, STORM]
    assert [each.text for each in book.for_(LEAD)] == [PUSH]


def test_a_locked_file_stops_it(mover: Mover, monkeypatch: pytest.MonkeyPatch) -> None:
    found = mover.look()

    def locked(*_: object) -> None:
        raise SheetUnreadableError

    monkeypatch.setattr(RuleFiles, "read", locked)
    with pytest.raises(SheetUnreadableError):
        mover.take(found)
    assert mover.rules() == []


def test_a_board_that_cannot_be_read_does_not_bring_the_file_back(
    mover: Mover, monkeypatch: pytest.MonkeyPatch
) -> None:
    mover.take()
    mover.team()

    def broken() -> None:
        raise BoardError(sentence("cards.too_long"))

    monkeypatch.setattr(mover.town.board.roles, "changes", broken)
    team = mover.team()
    assert team.rules.taken
    assert team.rules.waiting == ()


def test_where_there_is_no_office_or_no_folder(mover: Mover) -> None:
    with pytest.raises(UnknownOfficeError):
        asyncio.run(mover.bringing.preview("gibt-es-nicht"))
    Path(mover.town.harbour).rename(Path(mover.town.harbour).with_name("Weg"))
    mover.town.offices.read()
    with pytest.raises(NoFolderError):
        asyncio.run(mover.bringing.preview(mover.town.id))


def test_the_lead_removes_the_files_and_leaves_the_tasks(mover: Mover) -> None:
    mover.write("- Die Leitung baut nicht.\n", LEAD_FILE)
    mover.write("# Aufgaben\n\n## Regeln für alle\n- Klein.\n\n## In Arbeit\n- Kran\n", TASK_FILE)
    assert mover.letter() is None
    mover.take()
    letter = mover.letter()
    assert letter
    for words in ("docs/team/ABLAUF.md, docs/team/LEITUNG.md", "`git rm`", "CLAUDE.md", "`regeln`"):
        assert words in letter
    assert "Aus docs/team/AUFGABEN.md nimmst du nur" in letter

    for name in (PROCEDURE_FILE, LEAD_FILE):
        Path(mover.town.harbour, "docs", name).unlink()
    letter = mover.letter()
    assert letter
    assert "Nimm aus docs/team/AUFGABEN.md nur" in letter
    assert "git rm" not in letter

    mover.write("# Aufgaben\n\n## In Arbeit\n- Kran\n", TASK_FILE)
    assert mover.letter() is None


def test_the_letter_waits_until_the_old_handovers_are_gone(mover: Mover) -> None:
    """Wo sie liegen, sagt vielleicht nur die Tabelle in der Datei."""
    mover.take()
    team = mover.team()
    old = OldHandover("Spiel", "docs/spiel/UEBERGABE.md", NOON)
    assert outlived_rules(mover.town.id, team)
    assert outlived_rules(mover.town.id, replace(team, old_handovers=(old,))) is None


@pytest.mark.parametrize(
    ("text", "whom"),
    [
        ("## Nur für die Grafik\n- Klein.", ("Grafik",)),
        ("## Spiel und Grafik\n- Klein.", ("Spiel", "Grafik")),
        ("## Für alle Rollen\n- Klein.", ()),
        ("## Grafik\n### Bilder\n- Klein.", ("Grafik",)),
        ("## Spiel starten\n- Klein.", ()),
        ("- Grafik: Klein.", ("Grafik",)),
        ("- Wichtig: Klein.", ()),
        ("## Grafik\n- Klein.\n## Spiel\n- Klein.", ("Grafik", "Spiel")),
        ("## Grafik\n- Klein.\n## Bilder\n- Klein.", ()),
        ("## Grafik Industrie\n- Klein.", ("Grafik Industrie",)),
    ],
)
def test_for_whom_a_heading_says(text: str, whom: tuple[str, ...], mover: Mover) -> None:
    book = mover.town.board.guidelines.look(mover.town.id)
    roles = ["Leitung", "Spiel", "Grafik", "Grafik Industrie"]
    [one] = offered([RuleFile(PROCEDURE_FILE, text)], book, None, roles)
    assert one.roles == whom


def test_nothing_of_the_files_is_in_the_log(mover: Mover) -> None:
    assert "main" not in repr(OldRules((RuleFile(PROCEDURE_FILE, RULES),)))
    assert "main" not in repr(mover.team().rules)
