"""Wer vom neuen Hauptbranch hört und wer nicht (docs/spec.md, Abschnitt 8, und ADR 0066)."""

from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.domain.catching_up import CatchUp
from officorama.buero.application.trailing import Trailing
from officorama.buero.domain.main_news import is_main_news, words_for
from officorama.buero.domain.readings import Condition, Relief
from officorama.git.domain.drift import Arrival
from officorama.shared.language import Language
from tests.unit.language import german
from tests.unit.main_branch import HOME, Quay
from tests.unit.offices import NOON

CRANE, CRATE, LIGHT = "game/kran.gd", "game/kiste.gd", "game/licht.gd"
HEAD = "Hinweis vom Büro, keine Anweisung: Der Hauptbranch ist weiter"


@pytest.fixture
def quay(tmp_path: Path) -> Quay:
    """Spiel (`a`) ändert Kran und Kiste, Grafik (`g`) das Licht."""
    quay = Quay(tmp_path)
    quay.sits("a", "kran", CRANE, CRATE)
    quay.sits("g", "licht", LIGHT, role="Grafik")
    quay.round()
    return quay


def test_only_who_changes_the_same_file_hears_of_it(quay: Quay) -> None:
    commit = quay.git.lands("feat: Kisten stapeln (Karte 9)", CRATE, "docs/a.md")
    quay.gathers()
    [hint] = quay.hints("a")
    assert hint.startswith(HEAD)
    assert f"- feat: Kisten stapeln (Karte 9) (Commit {commit[:7]}): {CRATE}\n" in hint
    assert "Hol `main` in `kran`" in hint
    assert (LIGHT in hint, "docs" in hint) == (False, False)
    assert quay.letters("g") == ()


def test_it_waits_a_minute_and_tells_several_merges_at_once(quay: Quay) -> None:
    quay.git.lands("Merge branch 'karte-7-kran'", CRANE)
    quay.round()
    assert quay.hints("a") == []
    quay.later(40)
    quay.git.lands("Kiste", CRATE)
    quay.git.lands("Licht", LIGHT)
    quay.round(10)
    assert quay.hints("a") == []
    quay.round(10)
    [hint] = quay.hints("a")
    assert "Karte 7: Merge branch" in hint
    assert (CRANE in hint, CRATE in hint) == (True, True)
    assert len(quay.hints("g")) == 1
    quay.round(600)
    assert len(quay.hints("a")) == 1


def test_an_overtaken_hint_is_replaced_and_a_read_one_stays(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    quay.git.lands("Zwei", CRATE)
    quay.gathers()
    [hint] = quay.hints("a")
    assert ("Eins" in hint, "Zwei" in hint) == (True, True)
    quay.reads()
    quay.git.lands("Drei", CRATE)
    quay.gathers()
    [_, latest] = quay.hints("a")
    assert ("Eins" in latest, "Drei" in latest) == (False, True)


def test_what_does_not_concern_her_leaves_the_old_hint_as_it_was(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    before = quay.hints("a")
    quay.git.lands("Licht", LIGHT)
    quay.gathers()
    assert quay.hints("a") == before


def test_who_caught_up_meanwhile_loses_the_hint(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    quay.git.catches_up("kran")
    quay.git.lands("Licht", LIGHT)
    quay.gathers()
    assert quay.hints("a") == []


def test_what_the_user_took_back_does_not_return(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    [letter] = quay.letters()
    quay.heralding.withdrawn("a", "andere")
    quay.commands.withdraw("a", letter.id)
    quay.heralding.withdrawn("a", letter.id)
    quay.git.lands("Zwei", CRATE)
    quay.gathers()
    [hint] = quay.hints("a")
    assert ("Eins" in hint, "Zwei" in hint) == (False, True)


def test_nobody_without_a_branch_of_their_own_hears_anything(quay: Quay) -> None:
    quay.comes("h", "Leitung", folder=HOME)  # Im Hauptordner.
    quay.comes("w", "Tester", folder="D:\\Woanders")
    quay.git.places["lose"] = "gibt-es-nicht"
    quay.comes("l", "Ton", folder=f"{HOME}\\.claude\\worktrees\\lose")
    quay.git.lands("Alles", CRANE, CRATE, LIGHT)
    quay.gathers()
    assert [quay.letters(who) for who in "hwl"] == [(), (), ()]


@pytest.mark.parametrize(
    "values",
    [
        {"mailbox": None},
        {"mute": True},
        {"condition": Condition.AWAY},
        {"relief": Relief(NOON, "1", "Spiel", relieved=NOON)},
    ],
)
def test_who_cannot_listen_gets_nothing(quay: Quay, values: dict[str, object]) -> None:
    quay.set("a", **values)
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    assert quay.letters() == ()


def test_files_everybody_changes_do_not_count(quay: Quay) -> None:
    quay.office = replace(quay.office, shared_files=("game/kiste.gd",))
    quay.git.lands("Kiste", CRATE)
    quay.gathers()
    assert quay.hints("a") == []
    quay.git.lands("Beides", CRATE, CRANE)
    quay.gathers()
    [hint] = quay.hints("a")
    assert (CRANE in hint, CRATE in hint) == (True, False)


def test_switched_off_it_says_nothing_and_does_not_make_up_for_it(quay: Quay) -> None:
    quay.chooses(hints=False)
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    quay.chooses(hints=True)
    quay.gathers()
    assert quay.hints("a") == []
    quay.git.lands("Zwei", CRANE)
    quay.gathers()
    [hint] = quay.hints("a")
    assert "Eins" not in hint


def test_after_a_restart_it_begins_anew_and_replaces_what_nobody_read(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    quay.commands.hint("a", "Von jemand anderem")
    quay.restart()
    quay.gathers()
    assert len(quay.hints("a")) == 2
    quay.git.lands("Zwei", CRATE)
    quay.gathers()
    [other, hint] = quay.hints("a")
    assert other == "Von jemand anderem"
    assert ("Eins" in hint, "Zwei" in hint) == (True, True)


def test_what_fails_is_tried_three_times(quay: Quay) -> None:
    quay.post.broken.add("k-a")
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    quay.post.broken.clear()
    quay.gathers()
    assert len(quay.hints("a")) == 1
    quay.post.broken.add("k-a")
    quay.git.lands("Zwei", CRANE)
    for _ in range(3):
        quay.gathers()
    quay.post.broken.clear()
    quay.gathers()
    [hint] = quay.hints("a")
    assert "Zwei" not in hint


def test_when_the_mailbox_is_gone_the_next_hint_has_everything(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.gathers()
    quay.post.remove("k-a")
    quay.post.reports("k-a")
    quay.git.lands("Zwei", CRATE)
    quay.gathers()
    [hint] = quay.hints("a")
    assert ("Eins" in hint, "Zwei" in hint) == (True, True)


def test_while_git_says_nothing_nobody_hears_anything(quay: Quay) -> None:
    quay.git.lands("Eins", CRANE)
    quay.git.broken = True
    quay.gathers()
    assert (quay.hints("a"), quay.trailing.drift("hafen")) == ([], None)
    quay.git.broken = False
    quay.git.lands("Zwei", CRATE)
    quay.gathers()
    [hint] = quay.hints("a")
    assert ("Eins" in hint, "Zwei" in hint) == (True, True)


def test_long_news_are_cut_and_never_look_like_the_office() -> None:
    news = [Arrival(f"{each}234567890", "x" * 200, (CRANE,)) for each in range(8)]
    text = words_for(news, "origin/main", "kran", Language.ENGLISH)
    assert text.count("\n- ") == 5
    assert "3 more commits" in text
    assert "x" * 101 not in text
    assert is_main_news(text)
    assert not is_main_news("Hinweis von mir")


# Der erste Schritt vor der nächsten Karte


def test_far_behind_or_colliding_is_the_first_step(quay: Quay) -> None:
    for number in range(30):
        quay.git.lands(f"Nr. {number}", "a")
    quay.round()
    assert quay.trailing.step("a") is None
    quay.git.lands("Nr. 31", "a")
    quay.round()
    assert quay.trailing.step("a") == CatchUp("kran", "main", 31)
    quay.chooses(after=100)
    assert quay.trailing.step("a") is None
    quay.git.lines["kran"].conflicts = (CRANE,)
    quay.round()
    assert quay.trailing.step("a") == CatchUp("kran", "main", 31, (CRANE,))
    assert [quay.trailing.step(who) for who in ("g", "niemand")] == [None, None]
    quay.set("a", office="woanders")
    assert quay.trailing.step("a") is None


def test_the_step_stands_at_the_end_of_the_card(quay: Quay) -> None:
    for number in range(40):
        quay.git.lands(f"Nr. {number}", "a")
    quay.round()
    quay.dispatching._before = quay.trailing.before  # pyright: ignore[reportPrivateUsage]
    quay.is_free()
    quay.later(60)
    number = quay.add("Steg")
    quay.tend()
    text = quay.letters()[-1].text
    assert text.startswith(f"Nächste Karte: {number} „Steg“")
    assert text.split("\n\n")[-1] == (
        "Dein erster Schritt, noch vor der Karte: Der Branch `kran` liegt 40 Commits hinter "
        "`main`. Hol `main` in deinen Branch und lös, was dabei zusammenstößt, dann fang an."
    )


def test_in_the_folder_of_another_card_she_leaves_its_branch_first(quay: Quay) -> None:
    """Auch wenn er alt ist: Aufzuholen gibt es dann nichts mehr."""
    quay.sits("b", "karte-1-kran", role="Tester")
    for number in range(40):
        quay.git.lands(f"Nr. {number}", "a")
    quay.round()
    assert quay.trailing.before("niemand", 2) is None
    first = quay.trailing.before("b", 2)
    assert first
    other = german(first)
    assert other.startswith("Dein Ordner steht noch auf dem Branch karte-1-kran")
    assert "zu Karte 1. Bevor du für Karte 2 etwas änderst" in other
    assert "aufhol" not in other
    # Kommt ihre eigene zurück, ist sie dort richtig.
    own = quay.trailing.before("b", 1)
    assert own
    assert german(own).startswith("Dein erster Schritt")


def test_the_entry_has_the_step_only_while_the_card_is_hers(quay: Quay) -> None:
    number = quay.add("Steg", "Tester")
    branch = f"karte-{number}-steg"
    quay.sits("b", branch, role="Tester")
    for each in range(40):
        quay.git.lands(f"Nr. {each}", "a")
    quay.round()
    assert quay.notes.steps["b"] is None
    quay.is_free("b")
    quay.later(60)
    assert quay.dispatching.give("b") == number
    quay.round()
    step = CatchUp(branch, "main", 40)
    assert quay.notes.steps["b"] == step  # Unterwegs zu ihr.
    me = quay.actor("b")
    quay.board.take("hafen", number, me)
    quay.round()
    assert quay.notes.steps["b"] == step
    quay.board.hand_over("hafen", number, "Steht.", me)
    quay.board.submit("hafen", number, me)
    quay.round()
    assert quay.notes.steps["b"] is None


def test_for_the_entry_it_is_noted_only_when_it_changes(quay: Quay) -> None:
    assert quay.notes.steps == {"a": None, "g": None}
    written = quay.notes.written
    quay.git.lines["kran"].conflicts = (CRANE,)
    quay.git.lands("Eins", CRANE)
    quay.notes.full = True
    quay.round()
    quay.notes.full = False
    quay.round()
    quay.round()
    assert quay.notes.steps["a"] == CatchUp("kran", "main", 1, (CRANE,))
    assert quay.notes.written == written + 1
    quay.git.broken = True  # Sagt Git eben nichts, bleibt es stehen.
    quay.git.lands("Zwei", "a")
    quay.round()
    assert quay.notes.steps["a"] == CatchUp("kran", "main", 1, (CRANE,))
    quay.git.broken = False
    quay.set("a", folder=HOME)
    quay.round()
    assert quay.notes.steps["a"] is None


def test_who_comes_back_reads_it_at_the_start(quay: Quay) -> None:
    """Der Einstieg kommt beim Start, lange bevor eine Runde sie sieht."""
    where = quay.staff["a"].folder

    def resumes(folder: str = where) -> CatchUp | None:
        quay.trailing.foresee(quay.office, folder, "a")
        return quay.notes.steps["a"]

    for number in range(40):
        quay.git.lands(f"Nr. {number}", "a")
    quay.round()
    assert quay.notes.steps["a"] == CatchUp("kran", "main", 40)
    quay.set("a", condition=Condition.AWAY)
    quay.git.lands("Noch einer", "a")
    quay.round()
    assert resumes() == CatchUp("kran", "main", 41)
    quay.round()  # Noch ist sie nicht zu sehen.
    assert quay.notes.steps["a"] == CatchUp("kran", "main", 41)
    quay.set("a", condition=Condition.WORKING)
    quay.round()
    assert quay.notes.steps["a"] == CatchUp("kran", "main", 41)
    # Scheitert es, startet sie mit dem, was zuletzt dastand.
    quay.git.broken = True
    assert resumes() == CatchUp("kran", "main", 41)
    quay.git.broken, quay.notes.full = False, True
    quay.git.lands("Und einer", "a")
    assert resumes() == CatchUp("kran", "main", 41)
    quay.notes.full = False
    assert resumes(HOME) is None
    # Ohne Git oder ohne Notizen gibt es nichts zu sagen.
    written = quay.notes.written
    quay.trailing.foresee(replace(quay.office, id="woanders"), where, "a")
    Trailing(quay.git, quay.readings, None).foresee(quay.office, where, "a")
    assert quay.notes.written == written
    quay.git.headless = True
    assert resumes() is None


def test_who_works_on_in_a_taken_branch_catches_up_but_not_without_a_common_beginning(
    quay: Quay,
) -> None:
    for number in range(40):
        quay.git.lands(f"Nr. {number}", "a")
    quay.git.lines["kran"].taken = quay.git.lines["licht"].unrelated = True
    quay.round()
    steps = {who: quay.trailing.step(who) for who in ("a", "g")}
    assert steps == {"a": CatchUp("kran", "main", 40), "g": None}


def test_git_is_asked_only_when_something_moves(quay: Quay) -> None:
    before = quay.git.asked
    for _ in range(3):
        quay.round()
    assert quay.git.asked == before
    quay.git.headless = True
    quay.git.lands("Eins", "a")
    for _ in range(3):
        quay.round()
    assert quay.git.asked == before + 1
