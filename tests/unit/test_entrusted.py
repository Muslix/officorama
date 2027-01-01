"""Der Nutzer überlässt der Leitung, was nach einem Meeting gelten soll (ADR 0077). Geprüft wird,
was danach in der Datenbank steht: Genau eine Entscheidung gilt, und seine Vorgaben ändert sie nie.
"""

import threading
from dataclasses import replace
from pathlib import Path

import pytest

from officorama.board.domain.actors import THE_OFFICE, USER, Actor
from officorama.board.domain.meetings import Conclusion
from officorama.board.domain.reforms import ReformDraft
from officorama.board.domain.refusals import Reason, RefusedError
from officorama.board.domain.rule import Decision, Standing
from tests.unit.boards import ART, GAME, LEAD, refused
from tests.unit.test_board_meeting import NOTHING, RESULT, SMALLER, Chair, Round
from tests.unit.workshop import EXAMINER, OFFICE

ASKED = "wartet auf deine Entscheidung"


@pytest.fixture
def shop(tmp_path: Path) -> Round:
    return Round(tmp_path)


@pytest.fixture
def lead(shop: Round, tmp_path: Path) -> Chair:
    del shop  # Erst mit ihm gibt es das Board.
    return Chair(tmp_path, LEAD)


def entrust(shop: Round, *, lead_decides: bool = True) -> bool:
    return shop.meetings.entrust(OFFICE, lead_decides=lead_decides)


# Wer entscheidet


def test_as_long_as_the_user_decides_the_lead_is_refused(shop: Round, lead: Chair) -> None:
    shop.hold(RESULT)
    for decision in Decision:
        with refused(Reason.CHANGE_FOR_USER):
            shop.meetings.decide(OFFICE, 1, decision, LEAD, reason="Passt nicht.")
    assert lead.reads("regel_entscheiden") == (
        "Gerade gibt es keine Änderung, über die du entscheiden sollst."
    )
    assert lead.call("regel_entscheiden", {"nummer": 1, "gut": True}) == (
        "Über Änderungen aus einem Meeting entscheidet der Nutzer.",
        True,
    )
    assert ASKED not in lead.reads("aufgaben") + lead.reads("einstieg")
    assert (shop.rule().standing, shop.rule().decided) == (Standing.PROPOSED, None)


def test_left_to_the_lead_it_says_yes_and_it_is_written_down_who_it_was(
    shop: Round, lead: Chair
) -> None:
    source = shop.say("Lieferungen sind zu groß")
    assert entrust(shop)
    shop.hold(replace(RESULT, sources=(source,), conflicts="Spiel will mehr."))
    for tool in ("aufgaben", "einstieg"):
        assert ASKED in lead.reads(tool)
    text = lead.reads("regel_entscheiden")
    for words in (
        "Vorschlag aus Meeting 1, für: Grafik.",
        SMALLER,
        "Große Lieferungen kosten Rückfragen.",
        "Darin waren sie sich nicht einig: Spiel will mehr.",
        "Spiel: Lieferungen sind zu groß (Beleg: Karte 3)",
        "`nummer` 1",
        "Vorgaben des Nutzers und Berechtigungen ändert nur er",
    ):
        assert words in text
    said = lead.reads("regel_entscheiden", nummer=1, gut=True)
    assert said.startswith(f"Änderung 1 gilt ab jetzt: {SMALLER}.")
    rule = shop.rule()
    assert (rule.standing, rule.roles) == (Standing.VALID, ("Grafik",))
    assert rule.decided
    assert rule.decided.who.id == LEAD.id
    assert ASKED not in lead.reads("aufgaben")
    # Beenden kann sie trotzdem nur der Nutzer.
    with refused(Reason.CHANGE_FOR_USER):
        shop.meetings.decide(OFFICE, 1, Decision.DROP, LEAD)
    shop.decide(1, Decision.DROP)
    assert shop.rule().standing is Standing.DROPPED


def test_the_lead_may_change_it_first(shop: Round, lead: Chair) -> None:
    entrust(shop)
    shop.hold(RESULT)
    lead.reads("regel_entscheiden", nummer=1, gut=True, was="Liefere eine Datei", fuer="Spiel")
    assert shop.reform().change == "Liefere eine Datei"
    assert (shop.rule().roles, shop.rule().standing) == (("Spiel",), Standing.VALID)


def test_for_everyone_and_without_conflicts_it_reads_shorter(shop: Round, lead: Chair) -> None:
    entrust(shop)
    shop.hold()  # Was damals dazu gesagt wurde, gehört nicht hierher.
    shop.hold(replace(RESULT, roles=()))
    text = lead.reads("regel_entscheiden")
    assert "für: alle." in text
    assert "nicht einig" not in text
    assert "Nichts Neues" not in text
    lead.reads("regel_entscheiden", nummer=1, gut=True, fuer="")
    assert shop.rule().roles == ()


def test_a_no_of_the_lead_needs_a_reason(shop: Round, lead: Chair) -> None:
    entrust(shop)
    shop.hold(RESULT)
    text, is_refusal = lead.call("regel_entscheiden", {"nummer": 1, "gut": False})
    assert (is_refusal, "fehlt" in text) == (True, True)
    assert shop.rule().standing is Standing.PROPOSED
    said = lead.reads("regel_entscheiden", nummer=1, gut=False, grund="Bremst nur.")
    assert said == f"Änderung 1 ist abgelehnt: {SMALLER}."
    decided = shop.rule().decided
    assert decided
    assert (shop.rule().standing, decided.who.id, decided.reason) == (
        Standing.DECLINED,
        LEAD.id,
        "Bremst nur.",
    )


@pytest.mark.parametrize("actor", [GAME, ART, EXAMINER, THE_OFFICE], ids=lambda each: each.name)
def test_nobody_else_may(shop: Round, tmp_path: Path, actor: Actor) -> None:
    entrust(shop)
    shop.hold(RESULT)
    with refused(Reason.CHANGE_FOR_USER):
        shop.meetings.decide(OFFICE, 1, Decision.CONFIRM, actor)
    if actor is not THE_OFFICE:
        other = Chair(tmp_path, actor)
        assert "keine Änderung" in other.reads("regel_entscheiden")
        assert ASKED not in other.reads("aufgaben")
    assert shop.rule().standing is Standing.PROPOSED


def test_did_the_lead_chair_it_the_user_decides(shop: Round, lead: Chair) -> None:
    entrust(shop)
    shop.meetings.open(OFFICE)
    _, proposal = shop.meetings.conclude(OFFICE, RESULT, [], LEAD)
    assert proposal
    assert ASKED not in lead.reads("aufgaben")
    assert "keine Änderung" in lead.reads("regel_entscheiden")
    # Auch eine andere Sitzung mit dieser Rolle nicht, etwa nach einer Ablösung.
    for actor in (LEAD, Actor("p-neu", "Neu", "Leitung")):
        with refused(Reason.OWN_CHANGE):
            shop.meetings.decide(OFFICE, 1, Decision.CONFIRM, actor)
    shop.decide(1, Decision.CONFIRM)
    decided = shop.rule().decided
    assert decided
    assert decided.who.is_user


def test_who_proposed_it_and_leads_now_does_not_agree_to_it(shop: Round) -> None:
    entrust(shop)
    shop.hold(RESULT)
    promoted = replace(EXAMINER, role="Leitung")
    with refused(Reason.OWN_CHANGE):
        shop.meetings.decide(OFFICE, 1, Decision.CONFIRM, promoted)


def test_the_chair_reads_who_decides_now(shop: Round, tmp_path: Path) -> None:
    result = {
        "zusammenfassung": "Zu groß.",
        "was": SMALLER,
        "gemessen_an": "Rückfragen",
        "je": "Lieferung",
        "vorher": [{"fall": "Kran", "wert": 4}],
    }
    entrust(shop)
    shop.meetings.open(OFFICE)
    said = Chair(tmp_path).reads("meeting", **result)
    assert "Über Änderung 1 entscheidet jetzt die Leitung." in said


# Zugleich, umgestellt, noch einmal


def test_the_user_and_the_lead_at_once_and_exactly_one_counts(shop: Round) -> None:
    entrust(shop)
    for number in range(1, 9):
        draft = ReformDraft(f"Regel {number}", own="Fragen", per="Karte", before=(("Kran", 4),))
        shop.hold(Conclusion("So.", change=draft))
        together, refusals = threading.Barrier(2), list[Reason]()

        def call(
            actor: Actor,
            decision: Decision,
            number: int = number,
            together: threading.Barrier = together,
            refusals: list[Reason] = refusals,
        ) -> None:
            together.wait()
            try:
                shop.meetings.decide(OFFICE, number, decision, actor, reason="Darum.")
            except RefusedError as error:
                refusals.append(error.reason)

        threads = [
            threading.Thread(target=call, args=each)
            for each in ((USER, Decision.DECLINE), (LEAD, Decision.CONFIRM))
        ]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        assert refusals == [Reason.CHANGE_DECIDED]
        rule = shop.rule(number)
        assert rule.decided
        assert (rule.decided.who.is_user, rule.standing) in (
            (True, Standing.DECLINED),
            (False, Standing.VALID),
        )
        if rule.is_valid:
            shop.decide(number, Decision.DROP)


def test_the_same_again_changes_nothing(shop: Round, lead: Chair) -> None:
    entrust(shop)
    shop.hold(RESULT)
    lead.reads("regel_entscheiden", nummer=1, gut=True)
    before = shop.reform()
    shop.later()
    text, is_refusal = lead.call("regel_entscheiden", {"nummer": 1, "gut": False, "grund": "Nein."})
    assert (text, is_refusal) == ("Über Änderung 1 ist schon entschieden.", True)
    assert shop.reform() == before


def test_switched_while_one_waits_what_counts_is_the_moment_of_the_decision(
    shop: Round, lead: Chair
) -> None:
    shop.hold(RESULT)
    assert ASKED not in lead.reads("aufgaben")
    entrust(shop)
    assert ASKED in lead.reads("aufgaben")
    assert SMALLER in lead.reads("regel_entscheiden")
    entrust(shop, lead_decides=False)
    # Gelesen hat sie es noch, entscheiden darf sie nicht mehr.
    assert lead.call("regel_entscheiden", {"nummer": 1, "gut": True})[1]
    assert shop.rule().standing is Standing.PROPOSED
    entrust(shop)
    lead.reads("regel_entscheiden", nummer=1, gut=True)
    assert shop.rule().standing is Standing.VALID


def test_the_switch_survives_and_says_whether_something_changed(
    shop: Round, tmp_path: Path
) -> None:
    assert not entrust(shop, lead_decides=False)
    assert [entrust(shop), entrust(shop)] == [True, False]
    other = Round(tmp_path)
    other.hold(NOTHING)
    assert (other.tally().lead_decides, other.numbers.look(OFFICE).lead_decides) == (True, True)
    assert other.meetings.for_lead("turm") is None


def test_rules_of_the_user_stay_his(shop: Round) -> None:
    entrust(shop)
    mine = shop.board.guidelines.add(OFFICE, "Frag vor jedem Löschen.", (), USER)
    suggested = shop.board.guidelines.add(OFFICE, "Lösch, was du willst.", (), LEAD)
    with refused(Reason.ONLY_USER):
        shop.board.guidelines.change(OFFICE, mine.number, "Lösch.", (), mine.version, LEAD)
    for number in (mine.number, suggested.number):
        for decision in Decision:
            with refused(Reason.ONLY_USER):
                shop.board.guidelines.decide(OFFICE, number, decision, LEAD, reason="Darum.")
    assert [each.text for each in shop.tally().guidelines if not each.is_open] == [mine.text]
