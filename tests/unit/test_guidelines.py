"""Die Arbeitsregeln am Board (Spec 6, ADR 0078): was der Nutzer will, gilt, steht im Einstieg ganz
da und geht nicht verloren."""

import threading
from collections.abc import Sequence
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME, BoardFile
from officorama.board.application.board import Board
from officorama.board.application.counting import Counting
from officorama.board.application.guiding import STEP, TEXT, Rulebook
from officorama.board.application.principles import ROOM
from officorama.board.application.readable import as_markdown
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.backups import Occasion
from officorama.board.domain.guidelines import (
    ALL_TOGETHER,
    LETTER,
    LONGEST,
    MOST,
    NOTHING_HEARD,
    Guideline,
    Heard,
    News,
    Pace,
    after_hearing,
    news_for,
)
from officorama.board.domain.refusals import Reason
from officorama.board.domain.roster import BoardRole
from officorama.board.domain.rule import Decision, Standing
from officorama.buero.adapters.demo_board import DemoBoard
from tests.unit.boards import ART, GAME, LEAD, NOON, SECOND_GAME, Desk, refused, rename
from tests.unit.language import german
from tests.unit.test_board_meeting import RESULT, SMALLER, Round
from tests.unit.test_board_tools import Talk
from tests.unit.test_safekeeping import Office
from tests.unit.workshop import OFFICE

BRANCH = "Jede Karte bekommt einen eigenen Branch."
LOOK = "Erst in der Mediathek nachsehen."
NEW = Actor("p-neu", "Neu", "Spiel")


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


@pytest.fixture
def shop(tmp_path: Path) -> Round:
    return Round(tmp_path)


@pytest.fixture
def office(tmp_path: Path) -> Office:
    return Office(tmp_path)


def add(desk: Desk, text: str = BRANCH, *roles: str, actor: Actor = USER) -> int:
    return desk.board.guidelines.add(desk.office, text, roles, actor).number


def look(desk: Desk) -> Rulebook:
    return desk.board.guidelines.look(desk.office)


def texts(desk: Desk, actor: Actor | None = None) -> list[str]:
    book = look(desk)
    return [each.text for each in (book.for_(actor) if actor else book.listed)]


def one(desk: Desk, number: int = 1) -> Guideline:
    return next(each for each in look(desk).guidelines if each.number == number)


def heard(folder: Path, actor: Actor = GAME, office: str = "hafen") -> Heard:
    return Counting(BoardFile(folder)).tallies()[office].heard.get(actor.id, NOTHING_HEARD)


def steps(desk: Desk, number: int = 1) -> list[str]:
    return [each.before[STEP] for each in desk.board.guidelines.history(desk.office, number)]


# Für wen


def test_a_rule_for_everyone_and_one_for_a_role(desk: Desk, tmp_path: Path) -> None:
    add(desk)
    add(desk, LOOK, "Grafik")
    entry = {who.id: Talk(tmp_path, who).reads("einstieg") for who in (GAME, ART, LEAD)}
    assert f"So arbeiten wir hier:\n- {BRANCH}" in entry[GAME.id]
    assert f"So arbeiten wir hier:\n- {BRANCH}\n- {LOOK}" in entry[ART.id]
    assert LOOK not in entry[GAME.id] + entry[LEAD.id]
    assert heard(tmp_path).known == {1: 1}
    assert heard(tmp_path, ART).known == {1: 1, 2: 1}


def test_a_renamed_role_keeps_its_rules_and_hears_nothing_twice(desk: Desk, tmp_path: Path) -> None:
    add(desk, LOOK, "Grafik")
    Talk(tmp_path, ART).reads("einstieg")
    rename(desk.board, "hafen", "Grafik", "Bilder")
    painter = replace(ART, role="Bilder")
    assert texts(desk, painter) == [LOOK]
    assert one(desk).roles == ("Bilder",)
    assert not news_for(painter, look(desk).guidelines, heard(tmp_path, ART))
    assert steps(desk) == ["angelegt", "rolle_umbenannt"]
    rename(desk.board, "hafen", "Spiel", "Kräne")
    assert steps(desk) == ["angelegt", "rolle_umbenannt"], "eine andere geht sie nichts an"


def test_two_offices_have_their_own(desk: Desk, tmp_path: Path) -> None:
    club = Desk(tmp_path, "verein")
    add(desk)
    add(club, LOOK)
    assert (texts(desk), texts(club)) == ([BRANCH], [LOOK])
    club.board.guidelines.decide("verein", 1, Decision.DROP, USER)
    assert (texts(desk), texts(club)) == ([BRANCH], [])


# Ändern, ordnen, abschaffen


def test_the_user_changes_orders_and_ends_them(desk: Desk) -> None:
    first, second = add(desk), add(desk, LOOK)
    guidelines = desk.board.guidelines
    guidelines.change("hafen", first, f"{BRANCH} Immer.", ["Spiel"], 1, USER)
    guidelines.order("hafen", ["r2", "r1", "r9", "r2"], USER)
    assert texts(desk) == [LOOK, f"{BRANCH} Immer."]
    guidelines.order("hafen", ["r2", "r1"], USER)
    guidelines.order("hafen", ["r1"], USER)  # Die andere sah er noch nicht.
    assert texts(desk) == [f"{BRANCH} Immer.", LOOK]
    guidelines.decide("hafen", second, Decision.DROP, USER, reason="Macht jeder von selbst.")
    assert texts(desk) == [f"{BRANCH} Immer."]
    ended = one(desk, second)
    assert (ended.standing, ended.decided and ended.decided.reason) == (
        Standing.DROPPED,
        "Macht jeder von selbst.",
    )
    assert steps(desk) == ["angelegt", "geaendert"]
    [_, change] = guidelines.history("hafen", first)
    assert change.before[TEXT] == BRANCH
    assert steps(desk, second) == ["angelegt", "abgeschafft"]


def test_unchanged_leaves_no_trace(desk: Desk) -> None:
    add(desk, BRANCH, "Spiel")
    desk.board.guidelines.change("hafen", 1, f"  {BRANCH} ", ["Spiel"], 1, USER)
    desk.board.guidelines.order("hafen", ["r1"], USER)
    assert (one(desk).version, steps(desk)) == (1, ["angelegt"])


def test_of_two_changes_at_once_the_second_is_told(desk: Desk, tmp_path: Path) -> None:
    """Etwa in zwei Fenstern. Keine geht still verloren."""
    add(desk)
    begun, outcomes = threading.Barrier(2), list[str]()

    def change(text: str) -> None:
        board = Board(BoardFile(tmp_path), desk.clock)
        begun.wait()
        with refused(Reason.GUIDELINE_STALE):
            board.guidelines.change("hafen", 1, text, [], 1, USER)
            outcomes.append(text)
            board.guidelines.change("hafen", 1, "Noch anders.", [], 1, USER)

    threads = [threading.Thread(target=change, args=(text,)) for text in ("Eins.", "Zwei.")]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert texts(desk) == outcomes
    assert (len(outcomes), one(desk).version) == (1, 2)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("  ", Reason.MISSING),
        ("x" * (LONGEST + 1), Reason.TOO_LONG),
        (f"{BRANCH.upper()}  ", Reason.GUIDELINE_KNOWN),
    ],
)
def test_what_is_no_rule_is_refused(desk: Desk, text: str, reason: Reason) -> None:
    add(desk)
    with refused(reason):
        add(desk, text)
    add(desk, LOOK)
    with refused(reason):
        desk.board.guidelines.change("hafen", 2, text, [], 1, USER)


def test_there_is_an_end_to_how_many_and_how_long(desk: Desk) -> None:
    for number in range(ALL_TOGETHER // LONGEST):
        add(desk, f"{number:03} {'x' * (LONGEST - 4)}")
    with refused(Reason.GUIDELINES_FULL):
        add(desk)
    desk.board.guidelines.change("hafen", 1, "Kurz.", [], 1, USER)  # Kürzer geht immer.
    add(desk)
    with refused(Reason.GUIDELINES_FULL):
        desk.board.guidelines.change("hafen", 1, "y" * LONGEST, [], 2, USER)
    for number in range(MOST - len(look(desk).guidelines)):
        add(desk, f"{number}")
    with refused(Reason.TOO_MANY):
        add(desk, "Eine noch.")


def test_what_is_over_cannot_be_changed_and_what_never_was_is_unknown(desk: Desk) -> None:
    add(desk)
    desk.board.guidelines.decide("hafen", 1, Decision.DROP, USER)
    with refused(Reason.GUIDELINE_DECIDED):
        desk.board.guidelines.change("hafen", 1, LOOK, [], 2, USER)
    with refused(Reason.GUIDELINE_DECIDED):
        desk.board.guidelines.decide("hafen", 1, Decision.DROP, USER)
    with refused(Reason.NO_GUIDELINE):
        desk.board.guidelines.history("hafen", 7)
    add(desk)  # Dieselbe gilt wieder, als neue.
    assert texts(desk) == [BRANCH]


# Wer darf was


def test_only_the_user_makes_it_a_rule(desk: Desk, tmp_path: Path) -> None:
    add(desk, LOOK)
    lead = Talk(tmp_path, LEAD)
    said = lead.reads("regel_vorschlagen", text=BRANCH, fuer="Spiel")
    assert "Sie gilt erst, wenn der Nutzer zustimmt" in said
    assert BRANCH not in Talk(tmp_path).reads("regeln")
    guidelines = desk.board.guidelines
    with refused(Reason.ONLY_USER):
        guidelines.decide("hafen", 2, Decision.CONFIRM, LEAD)
    with refused(Reason.ONLY_USER):
        guidelines.change("hafen", 1, BRANCH, [], 1, LEAD)
    with refused(Reason.ONLY_USER):
        guidelines.order("hafen", ["r1"], LEAD)
    with refused(Reason.ONLY_LEAD):
        add(desk, "Von mir.", actor=GAME)
    with refused(Reason.GUIDELINE_DECIDED):
        guidelines.change("hafen", 2, "Anders.", [], 1, USER)
    guidelines.decide("hafen", 2, Decision.CONFIRM, USER, text="Eigener Branch.", roles=["Grafik"])
    assert (texts(desk, ART), texts(desk, GAME)) == ([LOOK, "Eigener Branch."], [LOOK])
    assert sorted(steps(desk, 2)) == ["bestaetigt", "vorgeschlagen"]


def test_a_refused_proposal_never_applies(desk: Desk) -> None:
    add(desk, actor=LEAD)
    assert Counting(BoardFile(desk.folder)).tallies()["hafen"].guidelines[0].is_open
    desk.board.guidelines.decide("hafen", 1, Decision.DECLINE, USER, reason="Zu streng.")
    assert texts(desk) == []
    assert one(desk).standing is Standing.DECLINED
    [_, declined] = desk.board.guidelines.history("hafen", 1)
    assert declined.before["grund"] == "Zu streng."


# Neben denen aus Meetings


def test_one_list_for_both_kinds(shop: Round, tmp_path: Path) -> None:
    guidelines = shop.board.guidelines
    guidelines.add(OFFICE, BRANCH, [], USER)
    shop.agree()
    shop.agree(replace(RESULT, change=replace(RESULT.change, change="Zweite"), verdict="Hm."))  # pyright: ignore[reportArgumentType]
    guidelines.add(OFFICE, LOOK, [], USER)
    assert [each.id for each in guidelines.look(OFFICE).listed] == ["r1", "r2", "m1", "m2"]
    guidelines.order(OFFICE, ["m1", "r1", "r2", "m2"], USER)
    assert [each.id for each in guidelines.look(OFFICE).for_(ART)] == ["m1", "r1", "r2", "m2"]
    entry = Talk(tmp_path, ART).reads("einstieg")
    assert f"- {SMALLER}\n- {BRANCH}\n- {LOOK}\n- Zweite" in entry
    assert [each.who for each in shop.rule().reached] == [ART], "gemessen wird weiter"
    guidelines.add(OFFICE, "Zuletzt.", [], USER)
    assert [each.id for each in guidelines.look(OFFICE).listed][-2:] == ["m2", "r3"]


def test_the_same_rule_is_never_there_twice(shop: Round) -> None:
    shop.agree()
    with refused(Reason.GUIDELINE_KNOWN):
        shop.board.guidelines.add(OFFICE, f"{SMALLER}.", [], USER)
    _, proposal = shop.hold(
        replace(RESULT, change=replace(RESULT.change, change=BRANCH), verdict="Hm.")  # pyright: ignore[reportArgumentType]
    )
    assert proposal
    shop.board.guidelines.add(OFFICE, BRANCH, [], USER)
    with refused(Reason.GUIDELINE_KNOWN):
        shop.decide(proposal.number, Decision.CONFIRM)


def test_two_meetings_never_make_the_same_rule(shop: Round) -> None:
    shop.agree()
    _, proposal = shop.hold(
        replace(RESULT, change=replace(RESULT.change, change="Zweite"), verdict="Hm.")  # pyright: ignore[reportArgumentType]
    )
    assert proposal
    with refused(Reason.GUIDELINE_KNOWN):
        shop.decide(proposal.number, Decision.CONFIRM, change=f"{SMALLER}.")
    shop.decide(proposal.number, Decision.DECLINE)
    assert [each.id for each in shop.board.guidelines.look(OFFICE).listed] == ["m1"]


def test_an_earlier_name_of_a_role_means_the_one_of_today(shop: Round) -> None:
    """Der Nutzer hatte das Formular schon offen, als die Rolle anders hieß."""
    guidelines = shop.board.guidelines
    shop.board.roles.keep(OFFICE, (BoardRole("Zeichnung", earlier=("Grafik",)), BoardRole("Spiel")))
    guidelines.add(OFFICE, BRANCH, ["grafik", "Zeichnung"], USER)
    guidelines.add(OFFICE, "Wird anders.", [], USER)
    guidelines.change(OFFICE, 2, LOOK, ["Grafik", "Spiel"], 1, USER)
    guidelines.add(OFFICE, "Vorschlag.", ["Spiel"], LEAD)
    guidelines.decide(OFFICE, 3, Decision.CONFIRM, USER, roles=["Grafik"])
    _, proposal = shop.hold(RESULT)
    assert proposal
    shop.meetings.decide(OFFICE, proposal.number, Decision.CONFIRM, USER, roles=["Grafik"])
    assert [each.roles for each in guidelines.look(OFFICE).listed] == [
        ("Zeichnung",),
        ("Zeichnung", "Spiel"),
        ("Zeichnung",),
        ("Zeichnung",),
    ]


# Im Einstieg und danach


def many(desk: Desk, count: int = 12) -> Sequence[str]:
    all_ = [f"Regel {number:02}. {'x' * 900}" for number in range(count)]
    for text in all_:
        add(desk, text)
    return all_


def test_more_than_fit_are_named_and_never_cut(desk: Desk, tmp_path: Path) -> None:
    desk.add()
    all_ = many(desk)
    talk = Talk(tmp_path)
    entry = talk.reads("einstieg")
    inside = [text for text in all_ if text in entry]
    assert 0 < len(inside) < len(all_)
    assert inside == list(all_[: len(inside)])
    assert f"{len(all_) - len(inside)} weitere Regeln passten nicht hierher" in entry
    assert entry.count("Regel ") == len(inside), "keine steht halb da"
    assert len(entry) < 9_500, "mehr reicht Claude Code nicht weiter"
    assert len(heard(tmp_path).known) == len(inside)
    whole = talk.reads("regeln")
    assert all(text in whole for text in all_)
    assert len(heard(tmp_path).known) == len(all_)


def test_an_emoji_counts_as_two(desk: Desk, tmp_path: Path) -> None:
    for number in range(7):
        add(desk, f"{number} {'🏗' * 900}")
    entry = Talk(tmp_path).reads("einstieg")
    assert entry.count("🏗" * 900) == 3
    assert len(entry.encode("utf-16-le")) // 2 < ROOM + 3_000


def test_what_is_left_comes_in_letters_of_bearable_length(desk: Desk) -> None:
    many(desk, 20)
    known, told = NOTHING_HEARD, 0
    while news := news_for(GAME, look(desk).guidelines, known):
        assert sum(len(each.text) for each in news.fresh) <= LETTER
        told += len(news.fresh)
        assert told + news.later == 20
        known = after_hearing(known, news)
    assert told == 20


def test_an_emoji_counts_as_two_in_a_letter_too(desk: Desk) -> None:
    for number in range(6):
        add(desk, f"{number} {'🏗' * 900}")
    news = news_for(GAME, look(desk).guidelines, NOTHING_HEARD)
    assert (len(news.fresh), news.later) == (3, 3)


def test_who_begins_afresh_knows_only_what_stands_there(desk: Desk, tmp_path: Path) -> None:
    many(desk)
    talk = Talk(tmp_path)
    talk.reads("regeln")
    assert len(heard(tmp_path).known) == 12
    desk.board.guidelines.begun_by("hafen", GAME, look(desk).for_(GAME)[:2], None, afresh=True)
    assert heard(tmp_path).known == {1: 1, 2: 1}


def test_without_any_rule_nothing_is_written(desk: Desk, tmp_path: Path) -> None:
    desk.add()
    talk = Talk(tmp_path)
    assert "So arbeiten wir hier" not in talk.reads("einstieg")
    assert talk.reads("regeln") == "Für dich gilt hier keine eigene Arbeitsregel."
    assert Counting(BoardFile(tmp_path)).tallies()["hafen"].heard == {}


def test_an_empty_board_still_names_them(desk: Desk, tmp_path: Path) -> None:
    add(desk)
    assert BRANCH in Talk(tmp_path).reads("einstieg")


# Die Zahl „zugleich“


def test_only_the_lead_reads_how_many_work_at_once(desk: Desk, tmp_path: Path) -> None:
    desk.add()
    assert desk.board.guidelines.set_pace("hafen", Pace(on=True, at_once=3))
    assert not desk.board.guidelines.set_pace("hafen", Pace(on=True, at_once=3))
    lead = Talk(tmp_path, LEAD)
    for tool in ("einstieg", "regeln"):
        assert "Zugleich arbeiten höchstens 3 Sitzungen" in lead.reads(tool)
        assert "Zugleich arbeite" not in Talk(tmp_path).reads(tool)
    assert heard(tmp_path, LEAD).pace == Pace(on=True, at_once=3)
    desk.board.guidelines.set_pace("hafen", Pace(on=False, at_once=1))
    told = lead.reads("einstieg")
    assert "Zugleich arbeitet höchstens eine Sitzung" in told
    assert "„Nächste Aufgabe von selbst“ ist aus" in told


def test_spared_and_then_changed_is_news_again(desk: Desk, tmp_path: Path) -> None:
    add(desk)
    news = news_for(GAME, look(desk).guidelines, NOTHING_HEARD)
    desk.board.guidelines.spare("hafen", GAME, news)
    assert not news_for(GAME, look(desk).guidelines, heard(tmp_path))
    desk.board.guidelines.change("hafen", 1, "Anders.", [], 1, USER)
    assert news_for(GAME, look(desk).guidelines, heard(tmp_path)).fresh


def test_who_knows_something_else_by_now_hears_it_again(desk: Desk, tmp_path: Path) -> None:
    add(desk)
    news = news_for(GAME, look(desk).guidelines, NOTHING_HEARD)
    guidelines = desk.board.guidelines
    guidelines.begun_by("hafen", GAME, look(desk).listed, None)
    assert not guidelines.heard("hafen", GAME, replace(news, fresh=()), NOTHING_HEARD)
    assert guidelines.heard("hafen", GAME, News(over=(one(desk),)), heard(tmp_path))
    assert heard(tmp_path).known == {}


# Sichern und zurückholen


def fill(office: Office) -> str:
    add(office.desk)
    add(office.desk, LOOK, "Grafik")
    office.desk.add("Kran")
    office.keeping.attend()
    return office.names()[0]


def test_an_older_backup_changes_no_rule_of_today(office: Office) -> None:
    """Auch keine, die der Nutzer seither änderte oder abschaffte."""
    old = fill(office)
    guidelines = office.desk.board.guidelines
    guidelines.change("hafen", 1, "Heute so.", [], 1, USER)
    guidelines.decide("hafen", 2, Decision.DROP, USER)
    add(office.desk, "Seither neu.")
    office.desk.add("Tor")
    office.later(days=1)
    office.restore(old)
    assert texts(office.desk) == ["Heute so.", "Seither neu."]
    assert one(office.desk, 2).standing is Standing.DROPPED


@pytest.mark.parametrize("damaged", [True, False])
def test_after_a_loss_all_come_back_and_everybody_hears_them(office: Office, damaged: bool) -> None:
    add(office.desk, "Von der Leitung.", actor=LEAD)
    old = fill(office)
    desk = office.desk
    desk.board.guidelines.begun_by("hafen", GAME, look(desk).listed, None)
    office.later(days=1)
    office.keeping.attend()
    before, history = look(desk), desk.board.guidelines.history("hafen", 2)
    newest = office.names()[0]
    if damaged:
        office.damage()
    else:
        for path in office.home.glob(f"{NAME}*"):
            path.unlink()
    office.restore(newest)
    assert look(desk) == before
    assert desk.board.guidelines.history("hafen", 2) == history
    assert heard(office.home) == NOTHING_HEARD
    office.later(minutes=1)
    office.restore(old)
    assert look(desk) == before, "keine gilt doppelt"


def lose(office: Office) -> str:
    """Eine Sicherung, und danach ist `board.db` weg."""
    office.keeping.attend()
    [name] = office.names()
    for path in office.home.glob(f"{NAME}*"):
        path.unlink()
    office.later(days=1)
    return name


def test_a_rule_from_a_meeting_beside_its_own_suggestion_applies_once(tmp_path: Path) -> None:
    """Die Leitung schlug sie am neuen Board vor, bevor die Sicherung zurückkam."""
    office = Office(tmp_path)
    Round(office.home).agree()
    old = lose(office)
    after = Round(office.home)
    guidelines = after.board.guidelines
    guidelines.add(OFFICE, SMALLER, [], LEAD)
    office.restore(old, OFFICE)
    assert [each.id for each in guidelines.look(OFFICE).listed] == ["m1"]
    for text, roles in (("", None), (f"{SMALLER}.", None), ("", ["Spiel"])):
        with refused(Reason.GUIDELINE_KNOWN):
            guidelines.decide(OFFICE, 1, Decision.CONFIRM, USER, text=text, roles=roles)
    guidelines.decide(OFFICE, 1, Decision.DECLINE, USER)
    assert [each.id for each in guidelines.look(OFFICE).listed] == ["m1"]


def test_a_rule_comes_back_even_if_it_is_suggested_again(office: Office) -> None:
    fill(office)
    old = lose(office)
    office.desk.clock.now += timedelta(hours=1)
    add(office.desk, LOOK, actor=LEAD)
    office.restore(old)
    guidelines, desk = office.desk.board.guidelines, office.desk
    assert texts(desk) == [BRANCH, LOOK]
    assert [(each.number, each.text) for each in look(desk).guidelines if each.is_open] == [
        (1, LOOK)
    ]
    [back] = [each for each in look(desk).guidelines if each.text == LOOK and not each.is_open]
    with refused(Reason.GUIDELINE_KNOWN):
        guidelines.decide("hafen", 1, Decision.CONFIRM, USER)
    guidelines.change("hafen", back.number, LOOK, ["Spiel"], back.version, USER)
    guidelines.decide("hafen", 1, Decision.DECLINE, USER)
    assert texts(desk) == [BRANCH, LOOK], "abgelehnt ist nur der Vorschlag"
    assert one(desk, back.number).roles == ("Spiel",)
    before = look(desk)
    office.later(minutes=1)
    office.restore(old)
    assert look(desk) == before


def test_what_the_user_agreed_to_comes_back_over_an_older_backup(office: Office) -> None:
    """Erst kam die Sicherung zurück, in der sie noch wartete, dann die neuere, in der sie gilt."""
    add(office.desk, actor=LEAD)
    office.keeping.attend()
    [older] = office.names()
    office.desk.board.guidelines.decide("hafen", 1, Decision.CONFIRM, USER)
    office.later(days=1)
    office.keeping.attend()
    newer = office.names()[0]
    office.damage()
    office.restore(older)
    assert texts(office.desk) == []
    office.later(minutes=1)
    office.restore(newer)
    assert texts(office.desk) == [BRANCH]
    book = look(office.desk)
    office.later(minutes=1)
    office.restore(newer)
    assert look(office.desk) == book


def test_they_move_to_a_new_pc_with_the_backup(office: Office, tmp_path: Path) -> None:
    office.chosen = str(office.drive)
    fill(office)
    there = tmp_path / "neu"
    there.mkdir()
    new = Office(there)
    new.now = office.now + timedelta(days=1)
    new.desk.add("Dort schon angefangen")
    new.chosen = office.chosen
    new.restore(new.names()[0])
    assert texts(new.desk) == texts(office.desk) == [BRANCH, LOOK]
    assert one(new.desk, 2).roles == ("Grafik",)


def test_begun_anew_the_old_ones_come_behind_the_new(office: Office) -> None:
    """`board.db` ist weg, und der Nutzer hat schon neue Regeln angelegt."""
    add(office.desk, "Längst vorbei.")
    add(office.desk, "Und noch eine.")
    office.desk.board.guidelines.decide("hafen", 1, Decision.DROP, USER)
    office.desk.board.guidelines.decide("hafen", 2, Decision.DROP, USER)
    old = fill(office)
    for path in office.home.glob(f"{NAME}*"):
        path.unlink()
    office.later(hours=1)
    office.desk.clock.now += timedelta(hours=1)
    add(office.desk, "Neu.")
    add(office.desk, LOOK)
    office.restore(old)
    book = look(office.desk)
    assert [(each.id, each.text) for each in book.listed] == [
        ("r1", "Neu."),
        ("r2", LOOK),
        ("r3", BRANCH),
    ]
    assert steps(office.desk, 3) == ["angelegt", "zurueckgeholt"]
    assert {each.text for each in book.guidelines if each.standing is Standing.DROPPED} == {
        "Längst vorbei.",
        "Und noch eine.",
    }
    office.later(minutes=1)
    office.restore(old)
    assert look(office.desk) == book, "beim nächsten Mal fehlt nichts mehr"


@pytest.mark.parametrize("again", ["von Hand", "aus einem Meeting"])
def test_a_rule_from_a_meeting_comes_back_ended_if_it_is_there_already(
    tmp_path: Path, again: str
) -> None:
    """`board.db` ist weg, und die Regel aus dem Meeting gilt inzwischen wieder."""
    office = Office(tmp_path)
    before = Round(office.home)
    before.agree()
    before.agree(replace(RESULT, change=replace(RESULT.change, change="Zweite"), verdict="Hm."))  # pyright: ignore[reportArgumentType]
    before.meetings.reach(OFFICE, 1, [ART])
    office.keeping.attend()
    [old] = office.names()
    for path in office.home.glob(f"{NAME}*"):
        path.unlink()
    after = Round(office.home)
    after.later(600)
    if again == "von Hand":
        after.board.guidelines.add(OFFICE, f"{SMALLER} ", [], USER)
    else:
        after.agree()
    office.later(days=1)
    office.restore(old, OFFICE)

    book = after.board.guidelines.look(OFFICE)
    assert sorted(each.text for each in book.listed) == sorted([SMALLER, "Zweite"])
    [ended] = [
        each
        for each in after.store_reforms()
        if each.change == SMALLER and each.rule and not each.rule.is_valid
    ]
    assert ended.rule
    assert ended.rule.standing is Standing.DROPPED
    assert ended.rule.decided
    assert ended.rule.decided.at == office.now
    assert ended.rule.reached, "wer sie kannte, bleibt stehen"
    assert ended.rule.owed == (), "sie gilt ja, also hört niemand, dass sie nicht mehr gilt"
    office.later(minutes=1)
    office.restore(old, OFFICE)
    assert after.board.guidelines.look(OFFICE) == book, "auch beim zweiten Mal"


@pytest.mark.parametrize("demo", [True, False])
def test_forgetting_who_knows_what_leaves_the_rules(tmp_path: Path, demo: bool) -> None:
    store = DemoBoard() if demo else BoardFile(tmp_path)
    board = Board(store, lambda: NOON)
    board.guidelines.add("hafen", BRANCH, [], USER)
    board.guidelines.begun_by("hafen", GAME, board.guidelines.look("hafen").listed, None)
    with store.changing("hafen") as sheet:
        assert sheet.heard()
        sheet.forget_heard()
        assert (sheet.heard(), len(sheet.guidelines())) == ({}, 1)


# Die lesbare Kopie


def copied(shop: Round) -> str:
    return as_markdown(shop.store, OFFICE, "Hafen", german)


def test_they_are_in_the_readable_copy(shop: Round) -> None:
    guidelines = shop.board.guidelines
    guidelines.add(OFFICE, BRANCH, [], USER)
    shop.agree()
    guidelines.add(OFFICE, "Immer grün.", ["Spiel"], LEAD)
    told = copied(shop)
    begun = told.index("## Arbeitsregeln")
    part = told[begun : told.find("\n## ", begun + 1)]
    for words in (BRANCH, "Vom Nutzer, seit 2026", SMALLER, "Aus einem Meeting, seit 2026"):
        assert words in part
    assert "gilt noch nicht" in part


def test_a_backup_is_taken_of_rules_alone(office: Office) -> None:
    add(office.desk)
    assert office.keeping.save(Occasion.DAILY)


def test_a_second_of_the_same_role_reads_the_same(desk: Desk) -> None:
    add(desk, LOOK, "Spiel")
    assert texts(desk, SECOND_GAME) == texts(desk, NEW) == [LOOK]
