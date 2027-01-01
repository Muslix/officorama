"""Meetings am Board (docs/adr/0077-meeting-mit-moderator.md): Aus vielen Beiträgen wird höchstens
eine Änderung, und ob sie half, sagt das Board. Geprüft wird, was danach in der Datenbank steht."""

import threading
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.adapters.board_file import NAME
from officorama.board.application.counting import Counting
from officorama.board.application.meeting import Meetings
from officorama.board.application.tools import ToolDesk
from officorama.board.domain.actors import USER, Actor, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.measuring import Measure
from officorama.board.domain.meetings import Conclusion, Meeting, Said, Stage, running
from officorama.board.domain.observations import Observation, ObservationDraft, Outcome, Way
from officorama.board.domain.reforms import Filed, Reform, ReformDraft, Side, Verdict
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.regained import Findings, regained
from officorama.board.domain.roster import BoardRole
from officorama.board.domain.rule import Decision, Rule, Standing
from officorama.board.domain.rules import Draft
from officorama.board.domain.tally import Tally
from officorama.board.domain.wording import LONGEST_HANDOVER, LONGEST_TITLE
from tests.unit.boards import ART, GAME, LEAD, SECOND_GAME, refused, rename
from tests.unit.language import german
from tests.unit.session import known
from tests.unit.test_board_tools import Talk
from tests.unit.test_safekeeping import Office
from tests.unit.workshop import EXAMINER, OFFICE, Workshop, at

SMALLER = "Liefere höchstens zwei Dateien auf einmal"
CHANGE = ReformDraft(
    SMALLER, own="Rückfragen", per="Lieferung", enough=2, before=(("Kran", 4), ("Mole", 6))
)
RESULT = Conclusion("Große Lieferungen kosten Rückfragen.", change=CHANGE, roles=("Grafik",))
NOTHING = Conclusion("Nichts Neues.")


class Round(Workshop):
    """Meetings, jedes eine Stunde nach dem letzten."""

    @property
    def meetings(self) -> Meetings:
        return self.board.meetings

    def later(self, minutes: float = 60) -> None:
        self.now = max(self.now, at(0)) + (at(minutes) - at(0))

    def say(self, text: str, actor: Actor = GAME) -> int:
        draft = ObservationDraft(Way.WORKFLOW, text, "Karte 3")
        [noticed] = self.board.observing.notice(OFFICE, [draft], actor)
        assert noticed.number
        return noticed.number

    def hold(
        self, wanted: Conclusion = NOTHING, *closing: tuple[int, str]
    ) -> tuple[Meeting, Reform | None]:
        self.later()
        self.meetings.open(OFFICE)
        self.later(5)
        return self.meetings.conclude(OFFICE, wanted, closing, EXAMINER)

    def agree(self, wanted: Conclusion = RESULT) -> Reform:
        """Ein Meeting schlägt sie vor, und der Nutzer sagt ja."""
        _, proposal = self.hold(wanted)
        assert proposal
        self.later(1)
        return self.decide(proposal.number, Decision.CONFIRM)

    def decide(self, number: int, decision: Decision, **more: str) -> Reform:
        return self.meetings.decide(OFFICE, number, decision, USER, **more)

    def deliver(self, *values: float) -> None:
        """So viele Rückfragen kosteten die Lieferungen seitdem."""
        for value in values:
            self.later(1)
            count = len(self.reform().occasions)
            self.numbers.add_case(OFFICE, 1, f"Lieferung {count}", value, EXAMINER)

    def reform(self, number: int = 1) -> Reform:
        return self.judged(number).reform

    def rule(self, number: int = 1) -> Rule:
        rule = self.reform(number).rule
        assert rule
        return rule

    def observation(self, number: int) -> Observation:
        return self.board.observing.every(OFFICE)[number - 1]

    def store_reforms(self) -> list[Reform]:
        """Die älteste zuerst."""
        return [each.reform for each in reversed(self.numbers.look(OFFICE).reforms)]

    def tally(self) -> Tally:
        return Counting(self.store).tallies()[OFFICE]


@pytest.fixture
def shop(tmp_path: Path) -> Round:
    return Round(tmp_path)


# Der Ablauf


def test_without_contributions_and_numbers_nothing_changes(shop: Round) -> None:
    held, proposal = shop.hold()
    assert (held.number, held.stage, held.moderator, proposal) == (1, Stage.HELD, EXAMINER, None)
    assert (held.said, held.looks, shop.numbers.look(OFFICE).reforms) == ((), (), ())
    assert shop.tally().held_meeting == held
    assert shop.tally().running_meeting is None


def test_without_a_value_before_there_is_no_change_and_the_meeting_goes_on(shop: Round) -> None:
    shop.meetings.open(OFFICE)
    without = replace(RESULT, change=replace(CHANGE, before=()))
    with refused(Reason.NOTHING_BEFORE):
        shop.meetings.conclude(OFFICE, without, [], EXAMINER)
    assert running(shop.meetings.every(OFFICE)), "nichts davon ist geschehen"
    shop.meetings.conclude(OFFICE, NOTHING, [], EXAMINER)


def test_contradictions_are_named_and_each_role_says_its_part(shop: Round) -> None:
    more = shop.say("Mehr Karten auf einmal verteilen")
    fewer = shop.say("Nur eine Karte auf einmal verteilen", ART)
    shop.board.hand_over(OFFICE, None, "Bis morgen.", LEAD)
    held, _ = shop.hold(replace(NOTHING, conflicts="Spiel will mehr, Grafik weniger."))
    assert held.conflicts == "Spiel will mehr, Grafik weniger."
    assert held.said == (
        Said("Leitung", None),
        Said("Spiel", "Mehr Karten auf einmal verteilen."),
        Said("Grafik", "Nur eine Karte auf einmal verteilen."),
    )
    # Beide bleiben vorgemerkt, aber beim nächsten Mal sind sie nichts Neues mehr.
    assert {shop.observation(each).outcome for each in (more, fewer)} == {Outcome.KEPT}
    assert shop.hold()[0].said == ()


def test_what_is_settled_is_closed_with_a_reason(shop: Round) -> None:
    number = shop.say("Die Tür klemmt")
    shop.hold(NOTHING, (number, "Sie ist geölt."))
    closed = shop.observation(number).closed
    assert closed
    assert (closed.who, closed.reason) == (EXAMINER, "Sie ist geölt.")
    for unknown in (number, 7):
        shop.later()
        shop.meetings.open(OFFICE)
        with refused(Reason.NO_OBSERVATION):
            shop.meetings.conclude(OFFICE, NOTHING, [(unknown, "Noch einmal")], EXAMINER)
        shop.meetings.abandon(OFFICE, shop.meetings.agenda(OFFICE).meeting.number)


def test_a_meeting_that_breaks_off_leaves_nothing_behind(shop: Round) -> None:
    number = shop.say("Lieferungen sind zu groß")
    meeting = shop.meetings.open(OFFICE)
    shop.meetings.abandon(OFFICE, meeting.number)
    with refused(Reason.NO_MEETING):
        shop.meetings.conclude(OFFICE, RESULT, [], EXAMINER)
    with refused(Reason.NO_MEETING):
        shop.meetings.agenda(OFFICE)
    assert shop.meetings.every(OFFICE)[0].stage is Stage.BROKEN
    assert shop.numbers.look(OFFICE).reforms == ()
    assert shop.observation(number).outcome is Outcome.KEPT
    # Die nächste Runde hat ihre eigene Nummer, und was gehalten ist, bricht niemand mehr ab.
    held, _ = shop.hold()
    shop.meetings.abandon(OFFICE, held.number)
    assert [each.stage for each in shop.meetings.every(OFFICE)] == [Stage.BROKEN, Stage.HELD]


def test_never_two_at_once(shop: Round) -> None:
    together, refusals = threading.Barrier(4), list[Reason]()

    def call() -> None:
        together.wait()
        try:
            shop.meetings.open(OFFICE, after=6)
        except RefusedError as error:
            refusals.append(error.reason)

    threads = [threading.Thread(target=call) for _ in range(4)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert refusals == [Reason.MEETING_RUNS] * 3
    # Sie zählen dort weiter, wo `RUECKBLICK.md` aufhörte.
    assert [each.number for each in shop.meetings.every(OFFICE)] == [7]


def test_only_who_measures_may_hold_it(shop: Round) -> None:
    shop.meetings.open(OFFICE)
    with refused(Reason.ONLY_EXAMINER):
        shop.meetings.conclude(OFFICE, NOTHING, [], GAME)
    shop.meetings.conclude(OFFICE, NOTHING, [], LEAD)


# Höchstens eine Änderung, und der Nutzer entscheidet


def test_a_change_counts_only_after_the_user_agreed(shop: Round) -> None:
    source = shop.say("Lieferungen sind zu groß")
    held, proposal = shop.hold(replace(RESULT, sources=(source,)))
    assert proposal
    assert held.reform == proposal.number == 1
    assert shop.rule().standing is Standing.PROPOSED
    assert not shop.rule().is_for(ART)
    waiting = shop.tally().proposal
    assert waiting
    assert waiting.before.counted.mean == 5
    assert shop.observation(source).outcome is Outcome.KEPT

    shop.decide(1, Decision.CONFIRM)
    assert shop.rule().standing is Standing.VALID
    assert [shop.rule().is_for(each) for each in (ART, GAME)] == [True, False]
    assert shop.observation(source).outcome is Outcome.DECIDED
    assert shop.tally().proposal is None
    with refused(Reason.CHANGE_DECIDED):
        shop.decide(1, Decision.CONFIRM)
    with refused(Reason.OBSERVATION_CLOSED):
        shop.board.observing.close(OFFICE, source, "Doch nicht", USER)
    # Meldet es wieder jemand, hilft die Regel wohl nicht: Das ist ein neuer Beitrag.
    assert shop.say("Lieferungen sind zu groß") == source + 1


def test_the_user_may_change_it(shop: Round) -> None:
    shop.hold(RESULT)
    text = "Liefere eine Datei auf einmal"
    shop.meetings.decide(
        OFFICE, 1, Decision.CONFIRM, USER, change=text, roles=("Spiel", "Grafik", "Spiel")
    )
    assert (shop.reform().change, shop.rule().roles) == (text, ("Spiel", "Grafik"))


def test_declined_it_never_counts_and_the_contributions_stay(shop: Round) -> None:
    source = shop.say("Lieferungen sind zu groß")
    shop.hold(replace(RESULT, sources=(source,)))
    shop.decide(1, Decision.DECLINE, reason="Zu streng.")
    decided = shop.rule().decided
    assert decided
    assert (shop.rule().standing, decided.reason) == (Standing.DECLINED, "Zu streng.")
    assert shop.observation(source).outcome is Outcome.KEPT
    for decision in Decision:
        with refused(Reason.CHANGE_DECIDED):
            shop.decide(1, decision)
    # Danach ist wieder Platz für eine andere.
    other = replace(RESULT, change=replace(CHANGE, change="Liefere nur mit Bild"))
    assert shop.hold(other)[1]


def test_unless_he_leaves_it_to_the_lead_only_the_user_decides(shop: Round) -> None:
    shop.hold(RESULT)
    for actor in (LEAD, EXAMINER):
        with refused(Reason.CHANGE_FOR_USER):
            shop.meetings.decide(OFFICE, 1, Decision.CONFIRM, actor)
    with refused(Reason.CHANGE_DECIDED):
        shop.decide(1, Decision.DROP)
    with refused(Reason.NO_CHANGE):
        shop.decide(9, Decision.CONFIRM)


def test_while_one_waits_there_is_no_second(shop: Round) -> None:
    shop.hold(RESULT)
    other = replace(RESULT, change=replace(CHANGE, change="Liefere nur mit Bild"))
    with refused(Reason.CHANGE_WAITS):
        shop.hold(other)


def test_what_someone_changed_on_the_side_was_this_rounds_change(shop: Round) -> None:
    shop.hold()
    shop.later(1)
    shop.numbers.propose(OFFICE, replace(CHANGE, change="Nur noch mit Bild"), LEAD)
    with refused(Reason.ONE_CHANGE, "Änderung 1"):
        shop.hold(RESULT)
    shop.meetings.conclude(OFFICE, NOTHING, [], EXAMINER)
    # In der nächsten Runde ist wieder eine frei. Und sie ist keine Regel, die jemand verteilt.
    assert shop.hold(RESULT)[1]
    with refused(Reason.NO_CHANGE):
        shop.decide(1, Decision.DROP)


def test_it_names_only_open_contributions_and_stays_one_sentence(shop: Round) -> None:
    shop.meetings.open(OFFICE)
    with refused(Reason.NO_OBSERVATION):
        shop.meetings.conclude(OFFICE, replace(RESULT, sources=(3,)), [], EXAMINER)
    long = replace(RESULT, change=replace(CHANGE, change="Wort " * 50))
    with refused(Reason.TOO_LONG):
        shop.meetings.conclude(OFFICE, long, [], EXAMINER)


# Ob sie half


def test_twice_proven_it_is_firm(shop: Round) -> None:
    shop.agree()
    shop.meetings.reach(OFFICE, 1, [ART])
    shop.deliver(1, 2)
    with refused(Reason.MISSING, "Urteil"):
        shop.hold()
    look = replace(NOTHING, verdict="Weniger Rückfragen.")
    held, _ = shop.meetings.conclude(OFFICE, look, [], EXAMINER)
    assert [(each.number, each.verdict) for each in held.looks] == [(1, Verdict.HELPED)]
    assert (shop.rule().helped, shop.rule().standing) == (1, Standing.VALID)
    # Dieselben Fälle beweisen es nicht noch einmal.
    shop.hold(look)
    assert shop.rule().helped == 1
    shop.deliver(1, 1)
    shop.hold(look)
    assert (shop.rule().helped, shop.rule().standing) == (2, Standing.FIRM)
    # Danach fragt niemand mehr nach ihr, aber sie gilt.
    assert shop.hold()[0].looks == ()
    assert shop.rule().is_for(ART)
    shop.decide(1, Decision.DROP)
    assert shop.rule().standing is Standing.DROPPED


def test_what_did_not_help_goes_and_who_knew_it_hears_so(shop: Round) -> None:
    shop.agree()
    shop.meetings.reach(OFFICE, 1, [ART])
    shop.deliver(6, 5)
    shop.hold(replace(NOTHING, verdict="Es kostet genauso viel."))
    assert (shop.rule().standing, shop.rule().owed) == (Standing.DROPPED, (ART,))
    assert not shop.rule().is_for(ART)
    shop.meetings.told_off(OFFICE, 1, ART.id)
    shop.meetings.told_off(OFFICE, 1, ART.id)
    assert shop.rule().owed == ()


def test_what_cannot_be_measured_yet_goes_on(shop: Round) -> None:
    shop.agree()
    shop.meetings.reach(OFFICE, 1, [ART])
    shop.deliver(1)
    held, _ = shop.hold(replace(NOTHING, verdict="Zu früh."))
    assert held.looks[0].verdict is Verdict.UNMEASURABLE
    assert (shop.rule().helped, shop.rule().standing) == (0, Standing.VALID)


def test_it_is_measured_only_while_someone_knows_it(shop: Round) -> None:
    """Vorher kann sie nichts bewirkt haben, und nachher auch nicht mehr."""
    shop.finish(0, 60)
    shop.now = at(70)
    by_card = replace(RESULT, change=replace(CHANGE, measure=Measure.DURATION))
    shop.meetings.open(OFFICE)
    shop.meetings.conclude(OFFICE, by_card, [], EXAMINER)
    shop.decide(1, Decision.CONFIRM)
    shop.finish(100, 160)
    assert [case.side for case in shop.judged(1).cases] == [Side.BEFORE], "noch kennt sie niemand"
    shop.now = at(200)
    shop.meetings.reach(OFFICE, 1, [ART])
    since = shop.reform().since
    shop.finish(220, 240)
    assert [each.side for each in shop.judged(1).cases] == [Side.BEFORE, Side.BEFORE, Side.AFTER]
    shop.now = at(250)
    shop.meetings.reach(OFFICE, 1, [ART])
    assert (shop.reform().since, len(shop.rule().reached)) == (since, 1), "nie zweimal"
    shop.decide(1, Decision.DROP)
    shop.finish(300, 310)
    assert len(shop.judged(1).cases) == 3


# Wer sie bekommt


def test_it_stands_in_the_briefing_of_whom_it_is_for(shop: Round, tmp_path: Path) -> None:
    shop.create(0)
    shop.agree()
    for actor, knows in ((ART, True), (GAME, False)):
        assert (SMALLER in Talk(tmp_path, actor).reads("einstieg")) is knows
    assert [(each.role, each.who.id) for each in shop.rule().reached] == [("Grafik", ART.id)]
    shop.decide(1, Decision.DROP)
    assert [each.id for each in shop.rule().owed] == [ART.id]
    assert SMALLER not in Talk(tmp_path, ART).reads("einstieg")
    assert shop.rule().owed == (), "sein neuer Einstieg sagt es schon nicht mehr"


def test_who_reads_it_just_as_it_goes_still_hears_that_it_is_over(shop: Round) -> None:
    shop.agree()
    shop.decide(1, Decision.DROP)
    for _ in range(2):
        shop.meetings.reach(OFFICE, 1, [ART])
    assert [each.id for each in shop.rule().owed] == [ART.id]
    assert shop.rule().reached == ()


def test_a_change_without_a_meeting_is_nobodys_rule(shop: Round) -> None:
    shop.numbers.propose(OFFICE, CHANGE, LEAD)
    with refused(Reason.NO_CHANGE):
        shop.meetings.reach(OFFICE, 1, [ART])


def test_for_everyone_it_stands_even_at_an_empty_board(shop: Round, tmp_path: Path) -> None:
    shop.agree(replace(RESULT, roles=("alle",)))
    assert "So arbeiten wir hier:\n- " + SMALLER in Talk(tmp_path, GAME).reads("einstieg")
    assert [each.role for each in shop.rule().reached] == [""]


def test_a_renamed_role_keeps_its_rules(shop: Round) -> None:
    shop.say("Zu groß", ART)
    shop.agree()
    shop.meetings.reach(OFFICE, 1, [ART])
    shop.numbers.propose(OFFICE, replace(CHANGE, change="Nur noch mit Bild"), LEAD)
    shop.hold(replace(NOTHING, verdict="Zu früh."))
    rename(shop.board, OFFICE, "Grafik", "Bilder")
    assert (shop.rule().roles, shop.rule().reached[0].role) == (("Bilder",), "Bilder")
    assert shop.meetings.every(OFFICE)[0].said == (Said("Bilder", "Zu groß."),)


# Das Werkzeug


class Chair(Talk):
    def __init__(self, folder: Path, actor: Actor = EXAMINER) -> None:
        super().__init__(folder, actor)
        known(folder, (LEAD, GAME, ART, EXAMINER))


def test_the_examiner_reads_everything_at_once_and_records_the_result(
    shop: Round, tmp_path: Path
) -> None:
    chair = Chair(tmp_path)
    assert chair.call("meeting") == ("Gerade ist kein Meeting.", True)
    number = shop.say("Lieferungen sind zu groß")
    shop.say("Die Lieferungen sind viel zu groß", ART)
    shop.board.observing.notice(OFFICE, [ObservationDraft(Way.WORKFLOW, "Mehr Bilder")], USER)
    shop.meetings.open(OFFICE)
    text = chair.reads("meeting")
    assert "Noch keine fertige Karte" in text
    assert "Keine Änderung läuft zur Probe." in text
    assert "Spiel: Lieferungen sind zu groß (Beleg: Karte 3)" in text
    assert "Grafik: Die Lieferungen sind viel zu groß (Beleg: Karte 3)" in text
    assert "Nutzer: Mehr Bilder\n" in text
    result = {
        "zusammenfassung": "Zu groß.",
        "was": SMALLER,
        "fuer": "Grafik, Spiel",
        "gemessen_an": "Rückfragen",
        "je": "Lieferung",
        "vorher": [{"fall": "Kran", "wert": 4}],
        "ab_faellen": 2,
        "beitraege": [number],
        "schliessen": [{"nummer": 2, "grund": "Es gibt genug."}],
    }
    assert "Änderung 1 liegt jetzt beim Nutzer." in chair.reads("meeting", **result)
    assert shop.rule() == Rule(1, roles=("Grafik", "Spiel"), sources=(number,))
    assert shop.observation(2).outcome is Outcome.CLOSED


@pytest.mark.parametrize(
    ("rounds", "values", "words"),
    [
        (1, (1,), "Änderung 1 läuft weiter: nicht messbar."),
        (1, (6, 6), "Änderung 1 hat nicht geholfen und gilt nicht mehr."),
        (2, (1, 1), "Änderung 1 hat sich zweimal bewährt"),
    ],
)
def test_it_answers_what_became_of_the_last_change(
    shop: Round, tmp_path: Path, rounds: int, values: tuple[float, ...], words: str
) -> None:
    shop.agree()
    shop.meetings.reach(OFFICE, 1, [ART])
    chair, said = Chair(tmp_path), ""
    for _ in range(rounds):
        shop.deliver(*values)
        shop.later()
        shop.meetings.open(OFFICE)
        text = chair.reads("meeting")
        assert "Zur Probe läuft, mit allen Fällen:" in text
        assert "niemand etwas zum Ablauf gemeldet" in text
        said = chair.reads("meeting", zusammenfassung="Nichts Neues.", urteil="Siehe Fälle.")
    assert words in said


def test_many_contributions_say_that_older_ones_are_missing(shop: Round, tmp_path: Path) -> None:
    for number in range(41):
        shop.say(f"Sache {number}")
    shop.meetings.open(OFFICE)
    text = Chair(tmp_path).reads("meeting")
    assert "1 ältere fehlen hier" in text
    assert "Sache 0 " not in text


def test_only_who_chairs_carries_the_tool(shop: Round, tmp_path: Path) -> None:
    def carries(actor: Actor) -> bool:
        tools = Chair(tmp_path, actor).send({"id": 1, "method": "tools/list"})["result"]["tools"]
        return "meeting" in {tool["name"] for tool in tools}

    assert [carries(each) for each in (EXAMINER, LEAD, GAME)] == [True, False, False]
    shop.board.roles.keep(OFFICE, (BoardRole("Leitung"), BoardRole("Spiel")))
    assert [carries(each) for each in (EXAMINER, LEAD, GAME)] == [True, True, False]
    shop.board.roles.keep(OFFICE, (BoardRole("Leitung"), BoardRole("Spiel"), BoardRole("Prüfer")))
    assert not carries(LEAD)
    (tmp_path / "board.db").write_bytes(b"kaputt" * 200)
    assert not carries(LEAD)


def test_whoever_read_it_once_is_not_told_again(shop: Round) -> None:
    shop.create(0, column=Column.NEXT)
    shop.agree(replace(RESULT, roles=("Spiel",)))
    assert [each.id for each in shop.board.guidelines.look(OFFICE).for_(GAME)] == ["m1"]
    for actor in (GAME, GAME, SECOND_GAME):
        shop.meetings.begun_by(OFFICE, actor, {1})
    assert [each.who for each in shop.rule().reached] == [GAME, SECOND_GAME]


def test_only_what_the_entry_really_says_counts_as_read(shop: Round) -> None:
    """Die Regeln haben darin eigenen Platz. Was nicht hineinpasst, bringt der Briefkasten."""
    many = range(1, 36)
    for each in many:
        change = replace(CHANGE, change=f"{each} {'x' * 190}")
        shop.agree(replace(RESULT, change=change, roles=(), verdict="Noch nicht." * (each > 1)))
    # Eine von Hand eingetragene Änderung ist keine Regel und kommt nicht vor.
    shop.numbers.propose(OFFICE, replace(CHANGE, change="Nur noch mit Bild"), LEAD)
    first = "Der Kran dreht sich. " * 200
    texts = Texts("K" * LONGEST_TITLE, first, first, ("game/kran.gd",))
    draft = Draft(texts, Column.NEXT, meant_for=Meant("Spiel", GAME.id))
    number = shop.board.create(OFFICE, draft, USER)
    shop.board.take(OFFICE, number, GAME)
    shop.board.hand_over(OFFICE, number, "ü" * LONGEST_HANDOVER, GAME)
    desk = ToolDesk(shop.board, OFFICE, GAME, german, lambda: shop.now, "Baut. " * 40)

    def told_and_known() -> tuple[list[bool], list[bool]]:
        text = desk.unasked()
        rules = [shop.reform(each) for each in many]
        known = [any(one.who == GAME for one in each.rule.reached) for each in rules if each.rule]
        return [each.change in text for each in rules], known

    told, known = told_and_known()
    assert told == known
    assert any(told), "die ersten stehen immer da"
    assert not all(told), "sonst prüft der Test nichts"

    # Der Briefkasten holt es nach. Nach `/clear` steht es wieder nicht da: Dann noch einmal.
    for each in many:
        shop.meetings.reach(OFFICE, each, [GAME])
    begun = [shop.reform(each).since for each in many]
    shop.later()
    desk.begin()
    assert all(shop.rule(each).reached for each in many), "im Gespräch selbst vergisst es keiner"
    told, known = told_and_known()
    assert told == known
    for each in many:
        shop.meetings.reach(OFFICE, each, [GAME])
    assert [shop.reform(each).since for each in many] == begun, "gemessen wird weiter ab damals"


# Nach einem Verlust


def lose(office: Office) -> None:
    """`board.db` ist weg, wie auf einem neuen PC."""
    for path in office.home.glob(f"{NAME}*"):
        path.unlink()


def everything(shop: Round) -> object:
    observations = shop.board.observing.every(OFFICE)
    return shop.meetings.every(OFFICE), shop.store_reforms(), observations


def test_after_a_loss_meetings_and_rules_come_back_once(tmp_path: Path) -> None:
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.say("Zu groß", ART)
    shop.agree(replace(RESULT, sources=(1,)))
    shop.meetings.open(OFFICE)
    office.attend()
    [name] = office.names()
    # Gegangen ist nichts, nur weiter: Dieselbe Regel kommt nicht ein zweites Mal.
    shop.later(1)
    shop.meetings.reach(OFFICE, 1, [ART])
    assert office.keeping.preview(OFFICE, name).back.reforms == ()

    lose(office)
    shop.numbers.propose(OFFICE, replace(CHANGE, change="Nur noch mit Bild"), LEAD)
    office.restore(name)
    office.restore(name)
    assert [each.stage for each in shop.meetings.every(OFFICE)] == [Stage.HELD]
    assert [each.change for each in shop.store_reforms()] == ["Nur noch mit Bild", SMALLER]
    # Unter ihrer alten Nummer steht jetzt eine andere. Alles von damals zeigt auf die neue.
    assert shop.meetings.every(OFFICE)[0].reform == 2
    assert (shop.observation(1).outcome, shop.observation(1).reform) == (Outcome.DECIDED, 2)


def test_a_new_meeting_after_a_loss_does_not_swallow_the_old_rule(tmp_path: Path) -> None:
    """Das neue Board zählt wieder von vorn: Meeting 1, Änderung 1 und Beitrag 1 gibt es zweimal."""
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.say("Zu groß", ART)
    shop.agree(replace(RESULT, sources=(1,)))
    shop.hold(replace(NOTHING, verdict="Noch nicht zu messen."))
    office.attend()
    [name] = office.names()

    lose(office)
    shop.later()
    shop.say("Kein Bild dabei")
    picture = replace(CHANGE, change="Nur noch mit Bild")
    shop.hold(replace(RESULT, change=picture, sources=(1,)))
    # Eine Regel, zwei Meetings und ein Beitrag: Auch das sagt die Vorschau.
    assert office.keeping.preview(OFFICE, name).back.added == 4
    office.restore(name)
    now = everything(shop)
    assert office.keeping.preview(OFFICE, name).back.added == 0
    office.restore(name)
    assert everything(shop) == now

    new, second, old = shop.meetings.every(OFFICE)
    assert [each.number for each in (new, second, old)] == [1, 2, 3]
    assert [each.reform for each in (new, second, old)] == [1, None, 2]
    assert [each.number for each in second.looks] == [2]
    assert [each.change for each in shop.store_reforms()] == ["Nur noch mit Bild", SMALLER]
    assert (shop.rule(1).meeting, shop.rule(1).sources) == (1, (1,))
    assert (shop.rule(2).meeting, shop.rule(2).sources) == (3, (2,))
    assert [shop.observation(each).reform for each in (1, 2)] == [None, 2]
    # Das letzte bleibt das neue, auch wenn ein altes jetzt eine höhere Nummer hat.
    assert shop.tally().held_meeting == new


def test_what_stands_there_twice_keeps_both_numbers(tmp_path: Path) -> None:
    """In `PRUEFUNG.md` steht dieselbe Änderung zu zwei Rückblicken."""
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.agree()
    office.attend()
    [name] = office.names()
    lose(office)
    shop.numbers.take_over(OFFICE, [Filed(each, "Kürzer") for each in (1, 2)], ())
    office.restore(name)
    office.restore(name)
    stands = sorted(
        (each.number, each.change, each.filed and each.filed.round) for each in shop.store_reforms()
    )
    assert stands == [(1, "Kürzer", 1), (2, "Kürzer", 2), (3, SMALLER, None)]
    assert shop.meetings.every(OFFICE)[0].reform == 3


def test_even_what_looks_the_same_keeps_its_number() -> None:
    """Das Board nimmt dieselbe Änderung nicht zweimal an. Stünde sie doch da, ginge keine unter."""
    twins = [Reform(number, "Kürzer", LEAD, at(0)) for number in (1, 2)]
    old = Reform(1, SMALLER, LEAD, at(0))
    [back] = regained(Findings(reforms=[old]), Findings(reforms=twins), ()).reforms
    assert (back.number, back.change) == (3, SMALLER)


def test_a_row_from_another_review_comes_back(tmp_path: Path) -> None:
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.numbers.take_over(OFFICE, [Filed(each, "Kürzer") for each in (1, 2)], ())
    office.attend()
    [name] = office.names()
    lose(office)
    shop.numbers.take_over(OFFICE, [Filed(2, "Kürzer")], ())
    office.restore(name)
    office.restore(name)
    rounds = {each.number: each.filed and each.filed.round for each in shop.store_reforms()}
    assert rounds == {1: 2, 2: 1}


def test_a_proposal_from_a_backup_settles_its_own_contributions(tmp_path: Path) -> None:
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.say("Zu groß", ART)
    shop.hold(replace(RESULT, sources=(1,)))
    office.attend()
    [name] = office.names()
    lose(office)
    shop.later()
    shop.say("Die Tür klemmt")
    office.restore(name)
    shop.decide(1, Decision.CONFIRM)
    outcomes = {each.text: each.outcome for each in shop.board.observing.every(OFFICE)}
    assert outcomes == {"Die Tür klemmt": Outcome.KEPT, "Zu groß": Outcome.DECIDED}


def test_a_rule_from_a_later_backup_settles_what_is_there_already(tmp_path: Path) -> None:
    """Erst kommt die ältere zurück, darin war der Beitrag noch offen."""
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.say("Zu groß", ART)
    office.attend()
    [older] = office.names()
    shop.agree(replace(RESULT, sources=(1,)))
    office.later(days=1)
    office.attend()
    newer = next(each for each in office.names() if each != older)
    lose(office)
    office.keeping.restore(OFFICE, older, None)
    assert shop.observation(1).outcome is Outcome.KEPT
    office.restore(newer)
    [observation] = shop.board.observing.every(OFFICE)
    assert (observation.outcome, observation.reform) == (Outcome.DECIDED, 1)
    assert shop.rule().sources == (1,)


def test_a_role_renamed_since_the_backup_keeps_its_new_name(tmp_path: Path) -> None:
    office = Office(tmp_path)
    shop = Round(office.home)
    shop.say("Zu groß", ART)
    shop.agree()
    office.attend()
    [name] = office.names()
    lose(office)
    shop.board.roles.keep(OFFICE, (BoardRole("Bilder", earlier=("Grafik",)),))
    office.restore(name)
    assert shop.rule().roles == ("Bilder",)
    assert shop.meetings.every(OFFICE)[0].said == (Said("Bilder", "Zu groß."),)
