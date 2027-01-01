"""Aufträge des Nutzers: Was aus ihnen wird, liest das Board an ihren Karten ab
(docs/adr/0082-auftraege.md)."""

import sqlite3
from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME, STEPS
from officorama.board.application.board import Arrangement
from officorama.board.application.briefing import ROWS
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.card import Column, Texts, Verdict
from officorama.board.domain.commission import Progress, Stage
from officorama.board.domain.history import What
from officorama.board.domain.recurring import Every, Schedule, Wanted
from officorama.board.domain.refusals import Reason
from officorama.board.domain.rules import Decision, Draft, QuestionDraft
from officorama.board.domain.wording import LONGEST_NOTE
from tests.unit.boards import ART, GAME, LEAD, Desk, refused
from tests.unit.language import german
from tests.unit.session import known
from tests.unit.test_board_tools import Talk
from tests.unit.test_safekeeping import Office as SafeOffice

WISHES = "Der Hafen bei Nacht:\n- Laternen\n- Leuchtturm"


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    return Desk(tmp_path)


@pytest.fixture
def talk(desk: Desk, tmp_path: Path) -> Talk:
    assert desk
    return Talk(tmp_path, LEAD)


def write(desk: Desk, text: str = WISHES) -> int:
    return desk.board.commissions.write("hafen", text, USER)


def look(desk: Desk, number: int = 1) -> Progress:
    return desk.board.commissions.look("hafen", number)


def split(
    desk: Desk, commission: int = 1, title: str = "Laternen", column: Column = Column.NEXT
) -> int:
    draft = Draft(Texts(title), column, commission=commission)
    return desk.board.create("hafen", draft, LEAD)


def done_splitting(desk: Desk, commission: int = 1, text: str = "Alles Karten") -> None:
    desk.board.commissions.split("hafen", commission, text, LEAD)


def finish(desk: Desk, number: int) -> None:
    for step in (Column.RUNNING, Column.CHECKING, Column.DONE):
        desk.board.move("hafen", number, step, USER)


# Wie weit er ist


def test_its_cards_tell_how_far_it_is(desk: Desk) -> None:
    assert (write(desk, f"  {WISHES}\n"), write(desk, "Noch etwas")) == (1, 2)
    assert (look(desk).stage, look(desk).commission.text) == (Stage.NEW, WISHES)
    one, other = split(desk), split(desk, title="Leuchtturm")
    desk.add("Gehört nicht dazu")
    finish(desk, one)
    progress = look(desk)
    assert (progress.stage, progress.done, len(progress.cards)) == (Stage.RUNNING, 1, 2)
    finish(desk, other)
    done_splitting(desk)
    assert (look(desk).stage, look(desk).done) == (Stage.DONE, 2)
    desk.board.reopen("hafen", other, USER, "Zu dunkel")
    assert look(desk).stage is Stage.RUNNING
    assert look(desk, 2).stage is Stage.NEW


def test_when_all_its_cards_are_gone_nobody_splits_it_again(desk: Desk) -> None:
    write(desk)
    desk.board.hide_card("hafen", split(desk), USER)
    assert (look(desk).stage, look(desk).cards) == (Stage.RUNNING, ())
    done_splitting(desk)
    assert look(desk).stage is Stage.DONE


def test_done_cards_do_not_make_it_done_before_every_wish_has_one(desk: Desk) -> None:
    """Hörte die Leitung nach der ersten Karte auf, fehlten sonst die übrigen Wünsche."""
    write(desk)
    finish(desk, split(desk))
    assert (look(desk).stage, look(desk).done) == (Stage.RUNNING, 1)
    done_splitting(desk)
    assert look(desk).stage is Stage.DONE
    split(desk, title="Doch noch einer")
    assert look(desk).stage is Stage.RUNNING


def test_who_loses_a_card_is_open_again_and_the_lead_hears_of_it(desk: Desk, talk: Talk) -> None:
    """Sonst stünde er ohne Karte da, gälte als aufgeteilt, und niemand sähe noch einmal hin."""
    write(desk)
    write(desk, "Noch etwas")
    split(desk)
    done_splitting(desk)
    said = talk.reads("ordnen", nummer=1, auftrag=2)
    assert "Auftrag 1 hat damit eine Karte weniger und ist wieder offen." in said
    assert (look(desk).stage, look(desk).commission.split) == (Stage.NEW, None)
    for tool in ("aufgaben", "einstieg"):
        assert "Auftrag 1 hat noch keine Karten" in talk.reads(tool)
    # Noch einmal dasselbe nimmt niemandem etwas weg.
    done_splitting(desk, 2)
    assert "wieder offen" not in talk.reads("ordnen", nummer=1, auftrag=2)
    assert look(desk, 2).commission.split is not None


def test_only_who_was_split_and_is_in_sight_is_open_again(desk: Desk, talk: Talk) -> None:
    write(desk)
    write(desk, "Noch etwas")
    split(desk)
    # Nie ganz aufgeteilt, also steht er ohnehin noch bei der Leitung.
    assert "wieder offen" not in talk.reads("ordnen", nummer=1, auftrag=2)
    finish(desk, 1)
    done_splitting(desk, 2)
    desk.board.commissions.hide("hafen", 2, USER)
    # Abgelegt: Dort könnte sie nichts mehr aufteilen.
    assert "wieder offen" not in talk.reads("ordnen", nummer=1, auftrag=1)


def test_the_answer_names_no_card_when_the_user_hid_them_all(desk: Desk, talk: Talk) -> None:
    write(desk)
    desk.board.hide_card("hafen", split(desk), USER)
    said = talk.reads("melden", aufgeteilt=1, text="Laternen sind Karte 1")
    assert said == "Auftrag 1 ist aufgeteilt, seine Karten: 0"


def test_what_the_user_does_not_want_from_it_stays_away(desk: Desk, talk: Talk) -> None:
    """Sonst legte die nächste Leitung es für denselben Wunsch gleich wieder an."""
    write(desk)
    gulls = split(desk, title="Möwen", column=Column.IDEAS)
    fog = split(desk, title="Nebel")
    assert "nicht noch einmal" not in talk.reads("aufgaben", auftrag=1)
    desk.board.decide("hafen", gulls, Decision.NO, "", USER)
    desk.board.hide_card("hafen", fog, USER)
    for title in ("Möwen", "möwen!"):
        with refused(Reason.DECLINED):
            split(desk, title=title)
    whole = talk.reads("aufgaben", auftrag=1).splitlines()
    at = whole.index("Das will der Nutzer daraus nicht, leg es nicht noch einmal an:")
    assert whole[at + 1 : at + 3] == [f"{gulls} Möwen", f"{fog} Nebel"]


def test_what_was_declined_once_may_come_when_the_user_asks_for_it_later(desk: Desk) -> None:
    declined = desk.add("Möwen", Column.IDEAS)
    desk.board.decide("hafen", declined, Decision.NO, "", USER)
    write(desk)
    with refused(Reason.DECLINED):
        desk.board.create("hafen", Draft(Texts("Möwen")), LEAD)
    assert desk.card(split(desk, title="Möwen")).column is Column.NEXT
    # Eine offene Idee bekommt trotzdem keinen Zwilling: Die gibt er am Auftrag frei.
    desk.add("Nebel", Column.IDEAS)
    with refused(Reason.TWIN):
        split(desk, title="Nebel")


def test_one_card_less_is_enough_to_look_again(desk: Desk) -> None:
    write(desk)
    write(desk, "Noch etwas")
    crane = split(desk)
    finish(desk, split(desk, title="Leuchtturm"))
    done_splitting(desk)
    desk.board.arrange("hafen", crane, Arrangement(commission=2), LEAD)
    assert (look(desk).stage, look(desk).done) == (Stage.RUNNING, 1)


def test_an_older_idea_waits_for_the_user_too_but_not_what_the_lead_put_off(desk: Desk) -> None:
    write(desk)
    later, new, by_lead = (
        desk.add("Möwen", Column.IDEAS),
        split(desk, column=Column.IDEAS),
        desk.add(),
    )
    desk.board.move("hafen", by_lead, Column.IDEAS, LEAD, reason="Erst der Kran.")
    for number in (later, by_lead):
        desk.board.arrange("hafen", number, Arrangement(commission=1), LEAD)
    assert desk.card(later).verdict is Verdict.LATER
    assert look(desk).waiting == (later, new)
    desk.board.move("hafen", later, Column.NEXT, USER)
    assert look(desk).waiting == (new,)


def test_only_the_lead_reports_it_split_and_only_with_cards(desk: Desk) -> None:
    write(desk)
    with refused(Reason.COMMISSION_WITHOUT_CARDS, "1"):
        done_splitting(desk)
    split(desk)
    with refused(Reason.ONLY_LEAD):
        desk.board.commissions.split("hafen", 1, "Alles", GAME)
    with refused(Reason.MISSING, "Die Meldung"):
        done_splitting(desk, text=" ")
    assert look(desk).commission.split is None


def test_what_waits_for_the_user_are_questions_and_new_ideas(desk: Desk) -> None:
    write(desk)
    lantern, tower = split(desk), split(desk, title="Leuchtturm")
    idea = split(desk, title="Möwen", column=Column.IDEAS)
    about, needed, answered, hidden, elsewhere = (
        desk.ask(card) for card in (lantern, None, lantern, lantern, None)
    )
    desk.board.arrange("hafen", tower, Arrangement(needs=(needed,)), LEAD)
    desk.answer(answered)
    desk.board.hide_question("hafen", hidden, USER)
    assert look(desk).waiting == (about, needed, idea)
    assert elsewhere not in look(desk).waiting
    # Was fertig ist, wartet auf nichts mehr.
    desk.answer(needed)
    desk.answer(about)
    desk.board.hide_card("hafen", idea, USER)
    assert look(desk).waiting == ()


# Wer was darf


def test_only_the_user_commissions_and_puts_away(desk: Desk) -> None:
    for actor in (LEAD, GAME):
        with refused(Reason.ONLY_USER_COMMISSIONS):
            desk.board.commissions.write("hafen", WISHES, actor)
    write(desk)
    with refused(Reason.ONLY_USER_COMMISSIONS):
        desk.board.commissions.hide("hafen", 1, LEAD)
    with refused(Reason.NO_COMMISSION, "9"):
        desk.board.commissions.hide("hafen", 9, USER)
    with refused(Reason.NO_COMMISSION, "9"):
        look(desk, 9)


@pytest.mark.parametrize(
    ("text", "reason"), [(" \n", Reason.MISSING), ("x" * (LONGEST_NOTE + 1), Reason.TOO_LONG)]
)
def test_an_empty_or_endless_one_is_refused(desk: Desk, text: str, reason: Reason) -> None:
    with refused(reason, "Der Auftrag"):
        write(desk, text)


def test_cards_belong_only_to_one_that_is_there_and_only_the_lead_says_so(desk: Desk) -> None:
    write(desk)
    write(desk, "Weg damit")
    desk.board.commissions.hide("hafen", 2, USER)
    for number, reason in ((2, Reason.COMMISSION_HIDDEN), (9, Reason.NO_COMMISSION)):
        with refused(reason, str(number)):
            split(desk, number)
    with refused(Reason.ONLY_LEAD):
        desk.board.create("hafen", Draft(Texts("Kran"), commission=1), GAME)
    crane = desk.add()
    with refused(Reason.ONLY_LEAD):
        desk.board.arrange("hafen", crane, Arrangement(commission=1), ART)
    for _ in range(2):
        desk.board.arrange("hafen", crane, Arrangement(commission=1), LEAD)
    assert desk.card(crane).commission == 1
    assert desk.history(crane) == [What.CREATED, What.COMMISSIONED]


def test_putting_it_away_leaves_its_cards_and_can_be_undone(desk: Desk) -> None:
    write(desk)
    finish(desk, split(desk))
    done_splitting(desk)
    crane = desk.card(1)
    hide = desk.board.commissions.hide
    assert [hide("hafen", 1, USER), hide("hafen", 1, USER)] == [True, False]
    assert (look(desk).commission.hidden, desk.card(crane.number)) == (True, crane)
    assert hide("hafen", 1, USER, hidden=False)
    assert not look(desk).commission.hidden


def test_what_is_running_is_not_put_away(desk: Desk) -> None:
    """Sonst verschwände er bei der Leitung mitten im Aufteilen."""
    write(desk)
    crane = split(desk)
    with refused(Reason.COMMISSION_RUNS):
        desk.board.commissions.hide("hafen", 1, USER)
    finish(desk, crane)
    with refused(Reason.COMMISSION_RUNS):  # Die Karte ist fertig, aufgeteilt ist er nicht.
        desk.board.commissions.hide("hafen", 1, USER)
    done_splitting(desk)
    assert desk.board.commissions.hide("hafen", 1, USER)


# Was die Leitung liest


def test_the_next_lead_hears_of_it_until_it_is_split(desk: Desk, talk: Talk) -> None:
    write(desk)
    said = talk.reads("anlegen", titel="Laternen", auftrag=1)
    assert said.endswith("Dann `melden` mit `aufgeteilt: 1`.")
    finish(desk, 1)
    # Die alte Leitung ist weg, die neue weiß von nichts.
    talk.actor = Actor("p-neu", "Leitung 2", "Leitung")
    known(desk.folder, (LEAD, talk.actor))
    begun = "Auftrag 1 ist noch nicht ganz aufgeteilt, bisher Karten: 1."
    for tool in ("aufgaben", "einstieg"):
        assert begun in talk.reads(tool)
    whole = talk.reads("aufgaben", auftrag=1)
    assert "- Leuchtturm" in whole
    assert "Fertig: 1 Laternen" in whole
    assert "`aufgeteilt: 1`" in whole
    talk.reads("anlegen", titel="Leuchtturm", auftrag=1)
    assert "Karten: 1, 2" in talk.reads("melden", aufgeteilt=1, text="Laternen 1, Leuchtturm 2")
    for tool in ("aufgaben", "einstieg"):
        assert "Auftrag 1" not in talk.reads(tool)
    assert "`aufgeteilt" not in talk.reads("aufgaben", auftrag=1)
    assert "`aufgeteilt" not in talk.reads("anlegen", titel="Bojen", auftrag=1)
    assert look(desk).commission.split == "Laternen 1, Leuchtturm 2"


def test_the_lead_sees_new_ones_even_on_an_empty_board(desk: Desk, talk: Talk) -> None:
    write(desk)
    line = "Auftrag 1 hat noch keine Karten: „Der Hafen bei Nacht:“"
    # Auch am leeren Board, sonst stünde dort, es gebe noch nichts.
    for tool in ("aufgaben", "einstieg"):
        assert line in talk.reads(tool)
        assert "noch nichts" not in talk.reads(tool)
    talk.actor = GAME
    assert "Auftrag" not in talk.reads("aufgaben") + talk.reads("einstieg")
    talk.actor = LEAD
    assert "Karte 1 " in talk.reads("anlegen", titel="Laternen", auftrag=1)
    assert desk.card(1).column is Column.NEXT
    desk.board.hide_card("hafen", 1, USER)
    assert "bisher Karten: 0" in talk.reads("aufgaben")
    for tool in ("aufgaben", "einstieg"):
        assert line not in talk.reads(tool)


def test_while_the_lead_has_a_card_new_ones_are_still_there(desk: Desk, talk: Talk) -> None:
    write(desk)
    desk.board.take("hafen", desk.add(), LEAD)
    assert "Auftrag 1 hat noch keine Karten" in talk.reads("einstieg")


def test_many_new_ones_stay_short(desk: Desk, talk: Talk) -> None:
    for _ in range(ROWS + 2):
        write(desk)
    said = talk.reads("einstieg")
    assert said.count("hat noch keine Karten") == ROWS
    assert "… und 2 weitere Aufträge zum Aufteilen" in said


def test_one_is_read_whole_with_what_came_of_it(desk: Desk, talk: Talk) -> None:
    write(desk)
    said = talk.reads("aufgaben", auftrag=1)
    assert said.startswith(f"Auftrag 1 des Nutzers:\n{WISHES}\nNoch nicht ganz aufgeteilt.")
    assert "`auftrag: 1`" in said
    assert "Daraus wurde" not in said
    talk.actor = GAME
    assert talk.reads("aufgaben", auftrag=1).endswith("- Leuchtturm")
    talk.actor = LEAD
    crane = desk.add()
    talk.reads("ordnen", nummer=crane, auftrag=1)
    done_splitting(desk)
    assert talk.reads("aufgaben", auftrag=1).splitlines()[-2:] == [
        "Daraus wurde:",
        "Als Nächstes: 1 Kran (für Spiel)",
    ]
    assert "Aus Auftrag 1 des Nutzers" in talk.reads("karte", nummer=crane)
    finish(desk, crane)
    desk.board.commissions.hide("hafen", 1, USER)
    assert "zurückgezogen oder abgelegt" in talk.reads("aufgaben", auftrag=1)
    text, is_refusal = talk.call("anlegen", {"titel": "Tor", "auftrag": 1})
    assert is_refusal
    assert "Auftrag 1" in text


def test_what_is_unsure_can_still_be_an_idea(desk: Desk, talk: Talk) -> None:
    write(desk)
    talk.reads("anlegen", titel="Möwen", auftrag=1, spalte="ideen")
    assert look(desk).waiting == (1,)


# Kopie und Sicherung


def test_the_copy_shows_them_with_their_state(desk: Desk) -> None:
    assert "Aufträge" not in desk.board.as_markdown("hafen", "Hafen", german)
    for text in (WISHES, "Noch etwas", "Weg damit", "Alles anders"):
        write(desk, text)
    finish(desk, split(desk))
    split(desk, title="Leuchtturm")
    done_splitting(desk)
    desk.board.hide_card("hafen", split(desk, 4), USER)
    desk.board.commissions.hide("hafen", 3, USER)
    found = desk.board.as_markdown("hafen", "Hafen", german)
    part = found.partition("## Aufträge des Nutzers\n")[2].partition("\n## ")[0]
    assert (
        part
        == """
### Auftrag 1, 2026-12-28

- Fertig: 1 von 2
- Karten: 1, 2

> Der Hafen bei Nacht:
> - Laternen
> - Leuchtturm

### Auftrag 2, 2026-12-28

- Noch keine Karten

> Noch etwas

### Auftrag 4, 2026-12-28

- Fertig: 0 von 0
- Noch nicht ganz aufgeteilt

> Alles anders
"""
    )


def test_what_is_on_the_board_stays_when_going_back(tmp_path: Path) -> None:
    office = SafeOffice(tmp_path)
    desk = office.desk
    write(desk)
    crane = desk.add()
    office.attend()
    [backup] = office.keeping.kept()
    desk.board.arrange("hafen", crane, Arrangement(commission=1), LEAD)
    finish(desk, crane)
    done_splitting(desk)
    desk.board.commissions.hide("hafen", 1, USER)
    write(desk, "Danach")
    desk.board.edit("hafen", crane, lambda _: Texts("Anders"), desk.card(crane).version, USER)
    assert office.keeping.preview("hafen", backup.name).back.commissions == ()
    office.restore(backup.name)
    assert (desk.card(crane).texts.title, desk.card(crane).commission) == ("Kran", 1)
    assert look(desk).commission.hidden
    assert look(desk, 2).commission.text == "Danach"


def test_going_back_opens_it_again_where_a_card_goes(tmp_path: Path) -> None:
    office = SafeOffice(tmp_path)
    write(office.desk)
    office.attend()
    [backup] = office.keeping.kept()
    split(office.desk)
    done_splitting(office.desk)
    office.restore(backup.name)
    assert look(office.desk).cards == ()
    assert look(office.desk).commission.split is None
    assert look(office.desk).stage is Stage.RUNNING
    # Ausgeblendet hat sie die Sicherung und nicht er: Die Leitung darf sie wieder anlegen.
    assert office.desk.board.commissions.unwanted("hafen", 1) == ()


def test_after_a_loss_a_card_with_a_taken_number_still_belongs(tmp_path: Path) -> None:
    office = SafeOffice(tmp_path)
    write(office.desk)
    split(office.desk)
    done_splitting(office.desk)
    office.attend()
    [backup] = office.keeping.kept()
    for file in office.home.glob("board.db*"):
        file.unlink()
    office.desk.add("Neu angefangen")
    office.restore(backup.name)
    assert [card.texts.title for card in look(office.desk).cards] == ["Laternen"]
    assert look(office.desk).commission.split == "Alles Karten"


def test_after_a_loss_each_card_is_back_at_its_own_and_who_loses_one_is_open_again(
    tmp_path: Path,
) -> None:
    office = SafeOffice(tmp_path)
    write(office.desk)
    split(office.desk)
    done_splitting(office.desk)
    office.attend()
    [backup] = office.keeping.kept()
    for file in office.home.glob("board.db*"):
        file.unlink()
    write(office.desk, "Neu angefangen")
    split(office.desk, title="Kran")
    done_splitting(office.desk)
    office.restore(backup.name)
    assert look(office.desk).commission.text == "Neu angefangen"
    returned = look(office.desk, 2)
    assert (returned.commission.text, returned.commission.split) == (WISHES, "Alles Karten")
    assert [card.texts.title for card in returned.cards] == ["Laternen"]
    assert (look(office.desk).cards, look(office.desk).commission.split) == ((), None)


def test_after_a_loss_they_come_back_with_a_free_number(tmp_path: Path) -> None:
    office = SafeOffice(tmp_path)
    write(office.desk)
    write(office.desk, "Noch etwas")
    split(office.desk)
    split(office.desk, 2, "Kai")
    done_splitting(office.desk)
    office.attend()
    [backup] = office.keeping.kept()
    for file in office.home.glob("board.db*"):
        file.unlink()
    write(office.desk, "Inzwischen kam etwas Neues")
    assert office.keeping.preview("hafen", backup.name).back.added >= 2
    office.restore(backup.name)
    texts = {each.commission.number: each.commission.text for each in every(office.desk)}
    assert texts == {1: "Inzwischen kam etwas Neues", 2: "Noch etwas", 3: WISHES}
    assert look(office.desk, 3).commission.split == "Alles Karten"
    assert look(office.desk, 2).commission.split is None
    assert {card.texts.title for card in look(office.desk, 3).cards} == {"Laternen"}
    assert {card.texts.title for card in look(office.desk, 2).cards} == {"Kai"}
    assert office.keeping.preview("hafen", backup.name).back.commissions == ()


def every(desk: Desk) -> tuple[Progress, ...]:
    return desk.board.everything("hafen").commissions


def test_a_question_of_the_lead_hangs_on_its_card(desk: Desk) -> None:
    write(desk)
    card = split(desk)
    draft = QuestionDraft("Wie hell?", ("Hell", "Dunkel"), "Hell", card=card)
    number = desk.board.ask("hafen", draft, LEAD)
    assert look(desk).waiting == (number,)


def test_without_a_role_nobody_leads(desk: Desk) -> None:
    write(desk)
    with refused(Reason.ONLY_LEAD):
        desk.board.create("hafen", Draft(Texts("Kran"), commission=1), replace(GAME, role=None))


def test_the_lead_is_whoever_has_the_role(desk: Desk) -> None:
    write(desk)
    fresh = Actor("p-neu", "Leitung 2", "Leitung")
    assert desk.board.create("hafen", Draft(Texts("Kran"), commission=1), fresh) == 1


def as_it_was(now: Path, then: Path, steps: int) -> None:
    """Dasselbe Board im Aufbau von früher, mit allem, wofür es dort schon Platz gab."""
    then.parent.mkdir()
    with closing(sqlite3.connect(then, autocommit=True)) as file:
        file.executescript("".join(STEPS[:steps]) + f"PRAGMA user_version = {steps};")
        file.execute("ATTACH ? AS today", (str(now),))
        tables = file.execute(
            "SELECT name FROM main.sqlite_master WHERE type = 'table' AND name NOT LIKE 'sqlite_%'"
        ).fetchall()
        for (table,) in tables:
            columns = file.execute("SELECT name FROM pragma_table_info(?, 'main')", (table,))
            names = ", ".join(name for (name,) in columns)
            copied = f"INSERT INTO main.{table} ({names}) SELECT {names} FROM today.{table}"  # noqa: S608
            file.execute(copied)  # Nur Namen aus `STEPS`.


@pytest.mark.parametrize("steps", [11, 13, 14])
def test_an_older_file_gets_room_for_them_and_its_backup_comes_back(
    tmp_path: Path, steps: int
) -> None:
    """0.19.0 kennt 11 Schritte. Der Umstieg legt selbst eine Sicherung im alten Aufbau an."""
    before = Desk(tmp_path / "alt")
    crane, asked = before.add("Kran"), before.ask(1)
    office = SafeOffice(tmp_path)
    as_it_was(tmp_path / "alt" / NAME, office.home / NAME, steps)
    desk = office.desk
    assert desk.card(crane) == before.card(crane)
    [backup] = office.keeping.kept()
    with closing(sqlite3.connect(office.own / f"board-{backup.name}.db")) as file:
        assert file.execute("PRAGMA user_version").fetchone() == (steps,)
    write(desk)
    lanterns = split(desk)
    done_splitting(desk)
    desk.board.arrange("hafen", crane, Arrangement(commission=1), LEAD)
    desk.board.recurring.add("hafen", Wanted("Nachsehen", Schedule(Every.DAY)))
    desk.board.edit("hafen", crane, lambda _: Texts("Anders"), desk.card(crane).version, USER)
    office.restore(backup.name)
    # Karte und Frage von damals, und was seitdem dazukam, bleibt.
    assert (desk.card(crane).texts.title, desk.card(crane).commission) == ("Kran", 1)
    assert asked in desk.board.look("hafen").contents.questions
    assert [card.number for card in look(desk).cards] == [crane]
    assert (desk.card(lanterns).hidden, look(desk).commission.split) == (True, None)
    assert len(desk.board.recurring.look("hafen")) == 1
    with closing(sqlite3.connect(office.home / NAME)) as file:
        assert file.execute("PRAGMA integrity_check").fetchall() == [("ok",)]
        assert file.execute("PRAGMA user_version").fetchone() == (len(STEPS),)
