"""Was eine Sitzung beim Abgeben aus der Hand gibt, gefragt an echten kleinen Repos (ADR 0075)."""

import subprocess
import sys
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from subprocess import CalledProcessError

import pytest

from officorama.board.adapters import session_git
from officorama.board.adapters.folder_file import FolderFiles
from officorama.board.adapters.session_git import SessionGit
from officorama.board.domain.evidence import Around, Lack, Seen, lacks_in
from officorama.board.domain.handing_in import UNANSWERED, HandedIn
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.shared import git_command
from officorama.shared.git import run_git
from tests.unit.repo import BEGIN, Repo, lose_repository
from tests.unit.test_git_branches import Harbour

BEFORE = HandedIn(Tip("c0"), Whereabouts(Reach.THERE))
ALONE = Around()


@pytest.fixture
def harbour(tmp_path: Path) -> Harbour:
    return Harbour(tmp_path / "Hafen")


@pytest.fixture
def crane(harbour: Harbour) -> Repo:
    """Der Worktree der Sitzung, auf dem Branch `kran`."""
    return harbour.worktree("kran", "-b", "kran")


def at(minute: float) -> datetime:
    return BEGIN + timedelta(minutes=minute)


def sleepy(*_: object) -> list[str]:
    return [sys.executable, "-c", "import time; time.sleep(9)"]


def commit_of(place: Repo, name: str) -> str:
    return run_git(place.folder, "rev-parse", name, patience=10).decode().strip()


def handed_in(place: SessionGit, since: float, *, again: bool = False) -> HandedIn | None:
    """`again`: Von der Karte gab es schon etwas."""
    return place.seen(at(since), at(since), BEFORE if again else None).handed


def tip(place: Repo, since: float, *, again: bool = False) -> Tip | None:
    handed = handed_in(SessionGit(place.folder), since, again=again)
    assert handed != UNANSWERED
    return handed.tip if handed else None


def test_her_own_commits_since_she_took_the_card(crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    assert tip(crane, 6) is None
    crane.commit("kran.gd", "2", 10)
    crane.commit("kran.gd", "3", 11)
    assert tip(crane, 6) == Tip(crane.head(), "kran")
    assert tip(crane, -10) == Tip(crane.head(), "kran")


def test_what_others_did_is_not_hers(harbour: Harbour, crane: Repo) -> None:
    """Ein Prüfer holt den Branch, ein anderer Worktree committet: Beides ist nicht von ihr."""
    checker = harbour.worktree("pruefen", "--detach")
    crane.commit("kran.gd", "1", 5)
    checker.git("switch", "--quiet", "--detach", "kran", minute=6)
    checker.git("reset", "--quiet", "--hard", "main", minute=7)
    assert tip(checker, 1) is None
    checker.commit("probe.gd", "1", 8)
    assert tip(checker, 1) == Tip(checker.head())


def test_the_newest_main_brings_nothing_of_her_own(harbour: Harbour, crane: Repo) -> None:
    harbour.commit("kai.gd", "Neu\n", 3)
    crane.commit("kran.gd", "1", 1)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=5)
    assert tip(crane, 4) is None
    # Kam die Karte wegen eines Konflikts zurück, ist genau das ihre Arbeit.
    assert tip(crane, 4, again=True) == Tip(crane.head(), "kran")


def test_a_rebase_makes_no_commit_of_her_own(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 1)
    harbour.commit("kai.gd", "Neu\n", 3)
    crane.git("rebase", "--quiet", "main", minute=5)
    assert tip(crane, 4) is None
    assert tip(crane, 4, again=True) == Tip(crane.head(), "kran")


def test_her_commit_stays_hers_after_a_rebase(harbour: Harbour, crane: Repo) -> None:
    """Das Reflog nennt die alte Kennung, und die liegt danach nirgends mehr."""
    crane.commit("kran.gd", "1", 5)
    before = crane.head()
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("rebase", "--quiet", "main", minute=7)
    assert crane.head() != before
    assert tip(crane, 4) == Tip(crane.head(), "kran")
    crane.commit("kran.gd", "2", 8)
    crane.git("switch", "--quiet", "--detach", "main", minute=9)
    assert tip(crane, 4) == Tip(commit_of(harbour, "kran"), "kran")


@pytest.mark.parametrize("address", [str, Path.as_uri])
def test_a_pull_with_rebase_and_then_another_branch(
    harbour: Harbour, crane: Repo, address: Callable[[Path], str]
) -> None:
    """Im Reflog steht der Befehl, und darin die Adresse. Die hat manchmal einen Doppelpunkt."""
    crane.commit("kran.gd", "1", 5)
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("pull", "--quiet", "--rebase", address(harbour.folder), "main", minute=7)
    built = crane.head()
    crane.git("switch", "--quiet", "--detach", "main", minute=8)
    assert tip(crane, 4) == Tip(built, "kran")


def test_what_she_does_elsewhere_afterwards_is_not_the_card(harbour: Harbour, crane: Repo) -> None:
    harbour.branch("licht", ("licht.gd", "1"))
    crane.commit("kran.gd", "1", 5)
    built = crane.head()
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("switch", "--quiet", "licht", minute=7)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=8)
    assert tip(crane, 4) == Tip(built, "kran")


def test_a_conflict_with_main_is_no_commit_of_her_own(harbour: Harbour, crane: Repo) -> None:
    """Git schreibt dann `commit (merge)`, bei einem glatten Merge nicht."""
    crane.commit("kai.gd", "Meins\n", 1)
    harbour.commit("kai.gd", "Deins\n", 3)
    with pytest.raises(CalledProcessError):
        crane.git("merge", "--quiet", "main", minute=5)
    crane.commit("kai.gd", "Beides\n", 6)
    assert tip(crane, 4) is None
    assert tip(crane, 4, again=True) == Tip(crane.head(), "kran")


def test_pushed_and_only_there(harbour: Harbour, crane: Repo) -> None:
    """Der Pull Request ist offen, den Branch hier hat sie schon gelöscht."""
    harbour.with_remote()
    crane.git("remote", "set-head", "origin", "main")
    crane.commit("kran.gd", "1", 5)
    built = crane.head()
    crane.git("push", "--quiet", "origin", "kran")
    crane.git("switch", "--quiet", "--detach", "main", minute=6)
    crane.git("branch", "--quiet", "-D", "kran")
    assert tip(crane, 4) == Tip(built, "kran")


def test_her_work_stays_on_its_branch_when_she_moves_on(crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    built = crane.head()
    crane.git("switch", "--quiet", "--detach", "main", minute=6)
    assert tip(crane, 1) == Tip(built, "kran")
    crane.git("branch", "--quiet", "-D", "kran")
    assert tip(crane, 1) is None


def test_without_a_commit_there_is_nothing(tmp_path: Path) -> None:
    empty = Repo(tmp_path / "leer")
    assert tip(empty, 0) is None
    (tmp_path / "ohne").mkdir()
    assert handed_in(SessionGit(tmp_path / "ohne"), 0) is None


def test_the_first_folder_with_work_counts(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    place = SessionGit(harbour.folder, crane.folder)
    assert handed_in(place, 1) == HandedIn(Tip(crane.head(), "kran"))


def test_the_shared_main_folder_says_nothing_about_her(harbour: Harbour, crane: Repo) -> None:
    """Dort begann sie, seitdem baut sie im Worktree. Was im Hauptordner geschah, war jemand
    anderes: einmal ein Merge der Leitung, einmal ein Commit des Testers."""
    harbour.branch("licht", ("licht.gd", "1"))
    crane.commit("kran.gd", "1", 5)
    place = SessionGit(crane.folder, harbour.folder)
    harbour.git("merge", "--quiet", "--no-ff", "--no-edit", "licht", minute=7)
    assert handed_in(place, 6, again=True) is None
    harbour.git("switch", "--quiet", "-c", "test", minute=8)
    harbour.commit("probe.gd", "1", 9)
    assert handed_in(place, 6) is None
    # Hat das Büro nichts anderes vermerkt, baut sie dort.
    built = Tip(harbour.head(), "test")
    assert handed_in(SessionGit(harbour.folder), 6) == HandedIn(built)


def test_silent_git_says_so(crane: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    def said() -> HandedIn | None:
        return handed_in(SessionGit(crane.folder), 0)

    with monkeypatch.context() as patch:
        patch.setattr(git_command, "_COMMAND", ("git-gibt-es-nicht",))
        assert said() == UNANSWERED
    for limit in ("PATIENCE", "TOGETHER"):
        with monkeypatch.context() as patch:
            patch.setattr(session_git, limit, 0.05)
            patch.setattr(session_git, "git_command", sleepy)
            assert said() == UNANSWERED
    lose_repository(crane.folder)
    assert said() == UNANSWERED


def test_where_somebody_builds_is_noted(tmp_path: Path) -> None:
    notes = FolderFiles(tmp_path / "eigenes")
    assert notes.of("p-spiel") is None
    folder = tmp_path / "Süd kran"
    folder.mkdir()
    notes.note("p-spiel", str(folder))
    assert notes.of("p-spiel") == folder
    folder.rmdir()
    assert notes.of("p-spiel") is None
    notes.note("p-spiel", "kran")
    assert notes.of("p-spiel") is None


def looked(
    folder: Path, since: float = 1, *, first: float | None = None, around: Around | None = ALONE
) -> Seen:
    began = at(since if first is None else first)
    return SessionGit(folder, around=around).seen(at(since), began, None)


def test_what_belongs_to_the_card(harbour: Harbour, crane: Repo) -> None:
    """Ihre Commits und die Dateien darin, nicht die der vorigen Karte auf demselben Branch."""
    crane.commit("mole.gd", "1", 2)
    crane.commit("kran.gd", "1", 5)
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=7)
    crane.commit("kran.gd", "2", 8)
    crane.commit("Süd kran.gd", "1", 9)
    seen = looked(crane.folder, 4)
    assert [each.title for each in seen.made] == ["Süd kran.gd 9", "kran.gd 8", "kran.gd 5"]
    assert (seen.made[0].commit, seen.commits, seen.files) == (crane.head(), 3, 2)
    assert (seen.silent, seen.unpushed, seen.uncommitted) == (False, False, ())
    # Kam die Karte zurück, zählt weiter alles, seit sie sie zum ersten Mal nahm.
    assert looked(crane.folder, 9, first=1).commits == 4


def test_only_the_newest_are_named(crane: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(session_git, "MOST_MADE", 1)
    crane.commit("kran.gd", "1", 5)
    crane.commit("kran.gd", "2", 6)
    seen = looked(crane.folder)
    assert ([each.title for each in seen.made], seen.commits, seen.files) == (["kran.gd 6"], 2, 1)


def test_directly_on_main_only_her_own_count(harbour: Harbour) -> None:
    harbour.branch("licht", ("licht.gd", "1"))
    harbour.commit("steg.gd", "1", 5)
    harbour.git("merge", "--quiet", "--no-ff", "--no-edit", "licht", minute=6)
    seen = looked(harbour.folder, 0.5)
    assert ([each.title for each in seen.made], seen.files) == (["steg.gd 5"], 1)


def test_what_is_only_in_the_main_branch_here_is_not_hers(harbour: Harbour, crane: Repo) -> None:
    """Zusammengeführt wird hier, gepusht selten: `origin/main` liegt weit zurück."""
    harbour.with_remote()
    harbour.commit("kai.gd", "Neu\n", 5)
    harbour.commit("steg.gd", "1", 6)
    crane.git("merge", "--quiet", "--no-ff", "--no-edit", "main", minute=7)
    crane.commit("kran.gd", "1", 8)
    seen = looked(crane.folder, 4)
    assert ([each.title for each in seen.made], seen.commits, seen.files) == (["kran.gd 8"], 1, 1)


@pytest.mark.parametrize("way", ["--no-ff", "--ff"])
def test_the_work_of_helpers_comes_in_by_merge(harbour: Harbour, crane: Repo, way: str) -> None:
    """Ein eigener Commit ist nicht dabei, trotzdem fehlt keiner. Gepusht sein muss es."""
    harbour.with_remote()
    helper = harbour.worktree("helfer", "-b", "helfer")
    helper.commit("kran.gd", "1", 5)
    crane.git("merge", "--quiet", way, "--no-edit", "helfer", minute=6)
    seen = looked(crane.folder, 4)
    assert (seen.handed, seen.merged, seen.commits, seen.files) == (None, True, 1, 1)
    assert lacks_in(seen, "Probiert", None) == (Lack.PUSH,)
    crane.git("push", "--quiet", "origin", "kran")
    assert lacks_in(looked(crane.folder, 4), "Probiert", None) == ()


@pytest.mark.parametrize("main_came_in", [False, True])
def test_handed_in_again_without_a_commit_shows_the_earlier_ones(
    harbour: Harbour, crane: Repo, main_came_in: bool
) -> None:
    """Der Prüfer fragte nur etwas. Die Commits sind noch ihre, auch wenn sie davor den Hauptbranch
    hereinholte."""
    crane.commit("kran.gd", "1", 5)
    if main_came_in:
        harbour.commit("kai.gd", "Neu\n", 6)
        crane.git("merge", "--quiet", "--no-edit", "main", minute=7)
    before = HandedIn(Tip(crane.head(), "kran"))
    seen = SessionGit(crane.folder, around=ALONE).seen(at(10), at(4), before)
    assert [each.title for each in seen.made] == ["kran.gd 5"]
    assert (seen.handed, seen.merged, seen.commits, seen.files) == (None, False, 1, 1)
    assert lacks_in(seen, "Erklärt", before) == ()


def test_what_helpers_bring_in_the_second_round_is_unclear(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    before = HandedIn(Tip(crane.head(), "kran"))
    harbour.git("worktree", "add", "--quiet", "-b", "helfer", str(harbour.folder / "h"), "kran")
    helper = object.__new__(Repo)
    helper.folder = harbour.folder / "h"
    helper.commit("licht.gd", "1", 11)
    crane.git("merge", "--quiet", "--ff", "helfer", minute=12)
    seen = SessionGit(crane.folder, around=ALONE).seen(at(10), at(4), before)
    assert (seen.handed, seen.merged, seen.commits, seen.files) == (None, True, 2, 2)


def test_what_helpers_brought_stays_unclear_in_the_second_round(
    harbour: Harbour, crane: Repo
) -> None:
    """Einen Stand gibt es dann nicht, und trotzdem fehlt beim zweiten Mal kein Commit."""
    harbour.worktree("helfer", "-b", "helfer").commit("kran.gd", "1", 5)
    crane.git("merge", "--quiet", "--no-edit", "helfer", minute=6)
    seen = looked(crane.folder, 10, first=4)
    assert (seen.merged, seen.commits, lacks_in(seen, "Erklärt", None)) == (True, 1, ())


def test_her_own_commit_never_counts_as_brought_in(harbour: Harbour, crane: Repo) -> None:
    """Beim ersten Abgeben schwieg Git, darum gibt es von damals keinen Stand."""
    crane.commit("kran.gd", "1", 5)
    harbour.commit("kai.gd", "Neu\n", 6)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=7)
    assert not looked(crane.folder, 10, first=4).merged


def test_the_settings_of_the_user_change_nothing(crane: Repo) -> None:
    for name, value in (("log.showSignature", "true"), ("status.showUntrackedFiles", "no")):
        crane.git("config", name, value)
    crane.git("config", "diff.renames", "true")
    crane.commit("kran.gd", "1\n2\n3\n", 5)
    crane.git("mv", "kran.gd", "drehkran.gd")
    crane.git("commit", "--quiet", "-m", "Umbenannt", minute=6)
    signed = _signed(crane, "Unterschrieben")
    crane.git("reset", "--quiet", "--hard", signed, minute=7)
    (crane.folder / "neu.gd").write_text("1", encoding="utf-8")
    seen = looked(crane.folder)
    assert [each.title for each in seen.made] == ["Unterschrieben", "Umbenannt", "kran.gd 5"]
    assert (seen.files, seen.uncommitted) == (2, ("neu.gd",))


def _signed(place: Repo, title: str) -> str:
    """Ein Commit mit einer Unterschrift, die niemand prüfen kann. Git sagt dazu trotzdem etwas."""
    raw = run_git(place.folder, "cat-file", "commit", "HEAD", patience=10).decode()
    head, _, _ = raw.partition("\n\n")
    lines = [line for line in head.split("\n") if not line.startswith("parent ")]
    lines.insert(1, f"parent {place.head()}")
    mark = "gpgsig -----BEGIN PGP SIGNATURE-----\n \n abcd\n -----END PGP SIGNATURE-----"
    content = "\n".join([*lines, mark, "", title, ""]).encode()
    made = subprocess.run(
        ["git", "-C", str(place.folder), "hash-object", "-t", "commit", "-w", "--stdin"],
        input=content,
        check=True,
        capture_output=True,
    )
    return made.stdout.decode().strip()


def test_only_the_main_branch_came_in_and_that_is_no_work(harbour: Harbour, crane: Repo) -> None:
    harbour.commit("kai.gd", "Neu\n", 5)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=6)
    seen = looked(crane.folder, 4)
    assert (seen.merged, lacks_in(seen, "Probiert", None)) == (False, (Lack.COMMIT,))


def test_handed_in_with_only_a_merge_has_no_commits_of_her_own(
    harbour: Harbour, crane: Repo
) -> None:
    crane.commit("kran.gd", "1", 1)
    harbour.commit("kai.gd", "Neu\n", 3)
    crane.git("merge", "--quiet", "--no-edit", "main", minute=5)
    seen = SessionGit(crane.folder).seen(at(4), at(4), BEFORE)
    assert (seen.handed, seen.commits) == (HandedIn(Tip(crane.head(), "kran")), 0)


def test_whether_it_is_pushed(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    assert not looked(crane.folder).unpushed, "ohne Gegenstelle gibt es nichts zu pushen"
    harbour.with_remote()
    assert looked(crane.folder).unpushed
    crane.git("push", "--quiet", "origin", "kran")
    assert not looked(crane.folder).unpushed
    crane.commit("kran.gd", "2", 6)
    assert looked(crane.folder).unpushed


def test_without_something_new_the_earlier_state_has_to_be_pushed(
    harbour: Harbour, crane: Repo
) -> None:
    harbour.with_remote()
    crane.commit("kran.gd", "1", 5)
    crane.git("switch", "--quiet", "--detach", "main", minute=6)
    built = Tip(commit_of(harbour, "kran"), "kran")
    place = SessionGit(crane.folder)
    assert place.seen(at(7), at(1), HandedIn(built)).unpushed
    # Ist er schon im Hauptbranch, fragt niemand mehr nach dem Branch.
    arrived = HandedIn(built, Whereabouts(Reach.THERE))
    assert not place.seen(at(7), at(1), arrived).unpushed


def test_what_is_not_committed(harbour: Harbour, crane: Repo) -> None:
    crane.commit("kran.gd", "1", 5)
    (crane.folder / "kran.gd").write_text("2", encoding="utf-8")
    (crane.folder / "Süd licht.gd").write_text("1", encoding="utf-8")
    seen = looked(crane.folder)
    assert (seen.uncommitted, seen.shared) == (("kran.gd", "Süd licht.gd"), False)
    seen = looked(crane.folder, around=Around(shared=True))
    assert (seen.uncommitted, seen.shared) == ((), True)
    # Im Hauptordner arbeiten oft mehrere, auch wenn das Büro es gerade nicht weiß.
    (harbour.folder / "kai.gd").write_text("Halb", encoding="utf-8")
    seen = looked(harbour.folder)
    assert (seen.uncommitted, seen.shared) == ((), True)


def test_after_moving_both_folders_are_looked_at(harbour: Harbour, crane: Repo) -> None:
    """Ihr Commit liegt, wo sie begann, und jetzt baut sie woanders."""
    light = harbour.worktree("licht", "-b", "licht")
    crane.commit("kran.gd", "1", 5)

    def moved(around: Around = ALONE, folder: Path = light.folder) -> Seen:
        return SessionGit(folder, crane.folder, around).seen(at(1), at(1), None)

    assert (moved().commits, moved().uncommitted, moved().shared) == (1, (), False)
    (light.folder / "licht.gd").write_text("1", encoding="utf-8")
    assert (moved().uncommitted, moved().shared) == (("licht.gd",), False)
    (crane.folder / "kran.gd").write_text("2", encoding="utf-8")
    assert moved().uncommitted == ("licht.gd", "kran.gd")
    # Wer mit ihr im neuen Ordner arbeitet, sagt nichts über den alten.
    seen = moved(Around(shared=True))
    assert (seen.uncommitted, seen.shared) == (("kran.gd",), True)
    # Der neue muss kein Repo sein.
    seen = moved(folder=harbour.folder.parent)
    assert (seen.commits, seen.uncommitted, seen.silent) == (1, ("kran.gd",), False)


def test_a_title_can_be_missing_or_hold_anything(crane: Repo) -> None:
    crane.git("commit", "--quiet", "--allow-empty", "-m", "Kran\u2028dreht\x85sich", minute=5)
    crane.git("commit", "--quiet", "--allow-empty", "--allow-empty-message", "-m", "", minute=6)
    seen = looked(crane.folder)
    assert [each.title for each in seen.made] == ["", "Kran\u2028dreht\x85sich"]
    assert (seen.handed, seen.silent) == (HandedIn(Tip(crane.head(), "kran")), False)
    crane.git("branch", "--quiet", "-m", "kran\u2028neu", minute=6)
    crane.git("switch", "--quiet", "--detach", "main", minute=7)
    assert tip(crane, 1) == Tip(commit_of(crane, "kran\u2028neu"), "kran\u2028neu")


def test_what_the_office_knows_goes_along(crane: Repo) -> None:
    assert looked(crane.folder, around=None).commands is None
    assert looked(crane.folder, around=Around(("godot",))).commands == ("godot",)


def test_without_a_repository_nothing_is_silent(tmp_path: Path) -> None:
    seen = looked(tmp_path)
    assert (seen.handed, seen.silent, lacks_in(seen, "Gelesen", None)) == (
        None,
        False,
        (Lack.COMMIT,),
    )


def test_nobody_knows_when_she_took_it(harbour: Harbour, crane: Repo) -> None:
    harbour.with_remote()
    crane.commit("kran.gd", "1", 5)
    seen = SessionGit(crane.folder, around=ALONE).seen(None, None, None)
    assert (seen.handed, seen.commits, seen.silent) == (None, 0, True)


def test_git_falls_silent_halfway(crane: Repo, monkeypatch: pytest.MonkeyPatch) -> None:
    """Was es schon sagte, gilt; nach dem Rest fragt niemand die Sitzung."""
    crane.commit("kran.gd", "1", 5)
    (crane.folder / "kran.gd").write_text("2", encoding="utf-8")

    def command(folder: Path, arguments: tuple[str, ...]) -> list[str]:
        return sleepy() if arguments[0] == "status" else git_command.git_command(folder, arguments)

    monkeypatch.setattr(session_git, "PATIENCE", 1)
    monkeypatch.setattr(session_git, "git_command", command)
    seen = looked(crane.folder)
    assert (seen.commits, seen.uncommitted, seen.silent) == (1, (), True)
    assert lacks_in(seen, "Probiert", None) == ()


def test_what_the_office_sees_around_her_is_noted(tmp_path: Path) -> None:
    notes = FolderFiles(tmp_path / "eigenes")
    assert notes.around("p-spiel", BEGIN) is None
    around = Around(("Läuft über Nacht",), shared=True)
    notes.note_around("p-spiel", around, BEGIN)
    assert notes.around("p-spiel", at(2)) == around
    # Danach ist das Büro zu: Der Befehl kann längst fertig sein.
    assert notes.around("p-spiel", at(2.1)) is None
    assert notes.around("p-licht", BEGIN) is None


@pytest.mark.parametrize(
    "broken",
    [
        "{",
        "[]",
        '{"zeit": "gestern", "befehle": [], "geteilt": false}',
        '{"zeit": "2026-12-28T10:00:00", "befehle": [], "geteilt": false}',
        '{"zeit": "2026-12-28T10:00:00+01:00", "befehle": 3, "geteilt": false}',
    ],
)
def test_a_broken_note_says_nothing(tmp_path: Path, broken: str) -> None:
    (tmp_path / "p-spiel.umfeld.json").write_text(broken, encoding="utf-8")
    assert FolderFiles(tmp_path).around("p-spiel", BEGIN) is None
