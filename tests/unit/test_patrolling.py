"""Die Wachrunde (ADR 0090): Wer hängt, wird genau einmal angestupst, und warten alle aufeinander,
weckt das Büro genau einen. Immer gilt: je Vorfall höchstens eine Nachricht, auch nach einem
Neustart, und nie eine an jemanden, der auf eine Freigabe wartet oder angehalten ist."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from officorama.board.domain.actors import THE_OFFICE, USER, Meant
from officorama.board.domain.card import Column, Texts
from officorama.board.domain.refusals import BoardError
from officorama.board.domain.rules import Draft, QuestionDraft
from officorama.buero.adapters.own_files import PatrolFile
from officorama.buero.application.patrolling import REMEMBERED, TRY_AGAIN, Patrolling
from officorama.buero.domain.alarms import limit_holds
from officorama.buero.domain.evening import Evening
from officorama.buero.domain.findings import FINDING
from officorama.buero.domain.helpers import Helper, HelperKind, Helpers
from officorama.buero.domain.patrol import AT_IT, PATIENCE, STILL, Nudge, Patrol, went_on
from officorama.buero.domain.readings import (
    Alert,
    Checkout,
    Condition,
    Limit,
    Limits,
    Pause,
    Relief,
)
from officorama.buero.domain.signals import Broken, Signals
from officorama.buero.domain.state import Notice, NoticeKind, Readings, assemble
from officorama.buero.ports.alerts import UnknownAlertError
from officorama.shared.language import Language, in_words, sentence, speaking
from officorama.sitzungen.domain.helper import Does, Stage
from officorama.sitzungen.domain.journal import Heard
from officorama.steuerung.domain.background import Terminal, Trouble
from tests.unit.offices import NOON
from tests.unit.test_dispatching import LONG_AGO
from tests.unit.test_dispatching import World as Dispatched

SAY = speaking(Language.GERMAN)
ADVICE = "Du hängst. Sieh nach."
TORN = Broken(NOON, "API Error")


class World(Dispatched):
    """Das Büro „hafen“, in dem das Anstupsen an ist, mit Spiel (`a`)."""

    def __init__(self, folder: Path) -> None:
        self.alerts: list[Alert] = []
        self.checkout: Checkout | None = None
        self.extra: dict[str, Any] = {}
        super().__init__(folder)
        self.office = replace(self.office, nudges=True)

    def restart(self) -> None:
        super().restart()
        self.file = PatrolFile(self.folder)
        self.patrolling = Patrolling(
            self.file, self.board, self.commands, self.readings, self.clock
        )

    def readings(self) -> Readings:
        patrolling = getattr(self, "patrolling", None)
        return replace(
            super().readings(),
            alerts=tuple(self.alerts),
            checkouts={"hafen": self.checkout} if self.checkout else {},
            **({"patrol": patrolling.shown() if patrolling else None} | self.extra),
        )

    def hangs(self, who: str = "a", key: str = "haengt", **values: Any) -> Alert:
        since = values.pop("since", self.now)
        alert = Alert(
            f"{key}:{who}", "hafen", who, "Hängt.", since, ADVICE, can_nudge=True, **values
        )
        self.alerts.append(alert)
        return alert

    def patrol(self, times: int = 1) -> None:
        for _ in range(times):
            self.patrolling.tend()

    def after(self, span: timedelta) -> None:
        self.later(span.total_seconds())
        self.patrol()

    def notices(self, kind: NoticeKind = NoticeKind.WARNING) -> list[Notice]:
        state = assemble(self.now, self.readings(), ())
        return [each for each in state.for_you if each.kind is kind]

    def texts(self, kind: NoticeKind = NoticeKind.WARNING) -> list[str]:
        return [in_words(each.text, SAY) for each in self.notices(kind)]

    def sent(self, who: str = "a") -> list[str]:
        return [each.text for each in self.letters(who)]

    def at_work(self, who: str = "a", title: str = "Kran") -> int:
        """Eine Karte, die `who` gerade hat."""
        draft = Draft(Texts(title), Column.NEXT, meant_for=Meant(self.staff[who].role or ""))
        number = self.board.create("hafen", draft, USER)
        self.board.take("hafen", number, self.actor(who))
        return number

    def helper(self, **values: Any) -> Helper:
        base: dict[str, Any] = {
            "id": "h",
            "kind": HelperKind.SUBAGENT,
            "office": "hafen",
            "session": "a",
            "name": "Explore",
            "title": "Sucht",
            "task": "Sucht",
            "stage": Stage.WORKING,
            "does": Does.READS,
            "sentence": "Liest",
            "since": NOON,
            "ended": None,
            "tokens": None,
            "model": "",
            "effort": None,
            "folder": "",
        }
        return Helper(**(base | values))


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


# Wer hängt


def test_who_is_stuck_is_nudged_exactly_once_and_then_the_user_hears_of_it(world: World) -> None:
    world.hangs()
    world.patrol(times=3)
    assert world.sent() == [ADVICE]
    assert world.texts() == [], "erst einmal abwarten"
    world.after(PATIENCE - timedelta(seconds=1))
    assert world.texts() == []
    world.after(timedelta(seconds=1))
    [text] = world.texts()
    assert text == (
        "Hängt. Das Büro hat um 12:00 Uhr schon eine Nachricht geschickt, "
        "geändert hat sich seitdem nichts."
    )
    world.after(timedelta(days=1))
    assert world.sent() == [ADVICE]


def test_what_helped_never_reaches_the_user(world: World) -> None:
    world.hangs()
    world.patrol()
    world.alerts.clear()
    world.after(PATIENCE)
    assert (world.texts(), world.sent()) == ([], [ADVICE])


def test_without_the_switch_the_office_writes_nobody(world: World) -> None:
    world.office = replace(world.office, nudges=False)
    world.hangs()
    world.at_work()
    world.later(600)
    world.patrol()
    assert (world.sent(), world.texts()) == ([], ["Hängt."])


@pytest.mark.parametrize("ends_before", ["nothing", "the_letter", "its_number"])
def test_after_a_restart_nobody_is_nudged_twice(world: World, ends_before: str) -> None:
    """Auch, wenn das Programm mittendrin endet: Dann sagt das Büro es gleich dem Nutzer."""
    alert = world.hangs()
    world.patrol()
    if ends_before != "nothing":
        known = world.file.load()
        nudge = replace(known.nudges[alert.id], letter="")
        world.file.save(replace(known, nudges={alert.id: nudge}))
    world.restart()
    world.patrol(times=3)
    assert world.sent() == [ADVICE]
    assert world.texts() == ([] if ends_before == "nothing" else ["Hängt."])


def test_a_session_that_breaks_again_right_away_is_the_same_case(world: World) -> None:
    world.hangs(key="riss-1")
    world.patrol()
    world.alerts.clear()
    world.later(60)
    world.hangs(key="riss-2")
    world.patrol()
    assert world.sent() == [ADVICE]
    world.after(PATIENCE - timedelta(seconds=60))
    assert len(world.texts()) == 1
    world.alerts.clear()
    world.hangs(key="riss-3")
    world.patrol()
    assert world.sent() == [ADVICE, ADVICE], "zehn Minuten später ist es ein neuer"


def test_two_cases_at_once_are_not_two_letters_in_a_row(world: World) -> None:
    world.hangs(key="kreis", since=LONG_AGO)
    world.hangs(key="haengt", since=LONG_AGO)
    world.patrol(times=2)
    assert world.sent() == [ADVICE]
    assert world.texts() == []
    world.after(PATIENCE)
    assert world.sent() == [ADVICE, ADVICE]


@pytest.mark.parametrize(
    "how",
    [
        {"condition": Condition.WAITING_FOR_USER, "needs_approval": True},
        {"condition": Condition.WAITING_FOR_USER},
        {"condition": Condition.WORKING, "needs_approval": True},
        {"pause": Pause.STOPPED, "condition": Condition.ON_HOLD},
        {"pause": Pause.STOPPING},
        {"relief": Relief(NOON, "1", "Spiel")},
        {"mute": True},
        {"mailbox": None},
        {"condition": Condition.AWAY},
        {"terminal": Terminal("t", None, NOON, Trouble.FAILED)},
    ],
)
def test_who_waits_or_is_stopped_never_hears_from_the_office(
    world: World, how: dict[str, Any]
) -> None:
    world.set("a", **how)
    world.hangs()
    world.at_work()
    world.later(600)
    world.patrol(times=3)
    assert world.sent() == []
    assert "Hängt." in world.texts(), "der Nutzer erfährt es wie ohne den Schalter"


def test_once_the_user_lets_go_on_the_nudge_goes_out(world: World) -> None:
    world.set("a", pause=Pause.STOPPED)
    world.hangs()
    world.patrol()
    assert world.sent() == []
    world.set("a", pause=None)
    world.patrol(times=2)
    assert world.sent() == [ADVICE]


@pytest.mark.parametrize("week", [True, False])
def test_while_a_limit_is_used_up_nobody_is_woken(world: World, week: bool) -> None:
    full = Limit(100, NOON + timedelta(hours=2))
    world.extra["limits"] = Limits(full if week else None, None if week else full, NOON)
    world.hangs()
    world.at_work()
    world.later(600)
    world.patrol()
    assert (world.sent(), world.texts()) == ([], ["Hängt."])
    world.later(7200)
    world.patrol(times=3)
    assert len(world.sent()) == 1, "danach eine, nicht für jeden Grund eine"


def test_who_broke_off_at_a_limit_waits_until_it_is_over(world: World) -> None:
    """Auch, wenn die Messung das Limit noch nicht kennt."""
    broken = Broken(NOON, "You've hit your session limit · resets 2pm")
    world.set("a", signals=Signals(NOON, Heard(NOON, NOON), in_turn=False, broken=broken))
    resets = NOON + timedelta(hours=2)
    world.extra["limits"] = Limits(None, Limit(97, resets), NOON - timedelta(minutes=1))
    world.hangs(key="riss")
    world.patrol()
    assert world.sent() == []
    world.now = resets
    world.patrol(times=2)
    assert world.sent() == [ADVICE]


@pytest.mark.parametrize("evening", [True, False])
def test_after_hours_nobody_is_nudged(world: World, evening: bool) -> None:
    if evening:
        world.office = replace(world.office, evening=Evening(NOON, home=False, told={}))
    else:
        world.set_dispatch(resting=NOON)
    world.hangs()
    world.at_work()
    world.later(600)
    world.patrol()
    assert (world.sent(), world.texts()) == ([], ["Hängt."])


def test_what_has_no_nudge_stays_with_the_user(world: World) -> None:
    """Zu wenig Platz auf der Festplatte ändert keine Nachricht."""
    world.alerts.append(Alert("voll", "hafen", "a", "Voll.", NOON, ADVICE))
    world.alerts.append(Alert("limit", None, None, "Limit.", NOON))
    world.patrol()
    assert (world.sent(), world.texts()) == ([], ["Voll.", "Limit."])


def test_who_cannot_be_reached_is_tried_again_a_little_later(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.hangs()

    def refuses(*_: object) -> str:
        raise PermissionError

    with monkeypatch.context() as patched:
        patched.setattr(world.commands, "write", refuses)
        world.patrol()
    assert world.texts() == ["Hängt."], "solange sagt es das Büro dem Nutzer"
    world.patrol()
    assert world.sent() == []
    world.after(TRY_AGAIN)
    assert (world.sent(), world.texts()) == ([ADVICE], [])


def test_what_cannot_be_remembered_is_not_sent(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    world.hangs()

    def full(_: Patrol) -> None:
        raise PermissionError

    with monkeypatch.context() as patched:
        patched.setattr(world.file, "save", full)
        for _ in range(2):
            with pytest.raises(PermissionError):
                world.patrol()
    assert world.sent() == []
    world.patrol()
    assert world.sent() == [ADVICE]


def test_a_nudge_the_user_takes_back_does_not_come_again(world: World) -> None:
    world.hangs()
    world.patrol()
    [letter] = world.letters()
    world.patrolling.withdrawn("a", "andere")
    world.commands.withdraw("a", letter.id)
    world.patrolling.withdrawn("a", letter.id)
    world.patrol(times=3)
    assert (world.sent(), world.texts()) == ([], ["Hängt."])


def test_as_long_as_nobody_knows_what_was_tried_every_warning_shows(world: World) -> None:
    world.hangs()
    assert world.readings().patrol is None
    assert world.texts() == ["Hängt."]


def test_old_cases_are_forgotten(world: World) -> None:
    world.hangs(key="alt")
    world.patrol()
    world.alerts.clear()
    world.later((REMEMBERED + timedelta(minutes=1)).total_seconds())
    world.hangs(key="neu")
    world.patrol()
    assert set(world.file.load().nudges) == {"neu:a"}


# Alle warten aufeinander


@pytest.fixture
def staffed(world: World) -> World:
    """Leitung (`l`), Spiel (`a`) und Grafik (`g`), alle frei."""
    world.comes("l", "Leitung")
    world.comes("g", "Grafik")
    return world


def test_who_has_the_only_card_is_woken_exactly_once(staffed: World) -> None:
    number = staffed.at_work()
    staffed.patrol(times=3)
    [text] = staffed.sent()
    assert text == (
        f"Vom Büro: Seit 11:00 Uhr arbeitet hier niemand mehr, und du hast noch etwas in Arbeit: "
        f"Karte {number} „Kran“ (zuletzt schrieb dort a, 12:00 Uhr). Lies sie mit `karte`, "
        "vielleicht steht die Antwort schon da, und mach weiter. Ist sie fertig, gib sie mit "
        "`abgeben` ab. Fehlt etwas vom Nutzer, stell die Frage am Board."
    )
    assert staffed.sent("l") == staffed.sent("g") == []
    assert staffed.texts() == []
    staffed.after(PATIENCE)
    [told] = staffed.texts()
    assert told == (
        f"Seit 12:00 Uhr arbeitet hier niemand, obwohl noch etwas in Arbeit ist: Karte {number} "
        "„Kran“. Das Büro hat um 12:00 Uhr schon eine Nachricht geschickt, geändert hat sich "
        "seitdem nichts."
    )
    [notice] = staffed.notices()
    assert (notice.person, notice.suggestion is None) == ("a", False)
    staffed.restart()
    staffed.patrol(times=2)
    assert len(staffed.sent()) == 1


def test_with_several_cards_the_lead_hears_which_and_who_wrote_last(staffed: World) -> None:
    crane, boat = staffed.at_work(), staffed.at_work("g", "Boot")
    staffed.board.comment("hafen", crane, "Die Farbe ist blau.", USER)
    staffed.board.comment("hafen", boat, "Vom Büro.", THE_OFFICE)
    staffed.later(86400)
    staffed.patrol(times=3)
    [text] = staffed.sent("l")
    assert f"Karte {crane} „Kran“ (zuletzt schrieb dort der Nutzer, 28.12. 12:00 Uhr)" in text
    assert f"Karte {boat} „Boot“ (zuletzt schrieb dort g, 28.12. 12:00 Uhr)" in text
    assert staffed.sent("a") == staffed.sent("g") == []
    staffed.after(PATIENCE)
    [told] = staffed.texts()
    assert "obwohl noch 2 Karten in Arbeit sind" in told


def test_without_a_lead_one_of_the_holders_is_woken(world: World) -> None:
    world.comes("g", "Grafik")
    world.at_work()
    world.at_work("g", "Boot")
    world.patrol(times=2)
    assert (len(world.sent("a")), len(world.sent("g"))) == (1, 0)


def test_a_short_pause_between_two_letters_is_no_standstill(staffed: World) -> None:
    staffed.at_work()
    staffed.is_free("a")
    staffed.after(STILL - timedelta(seconds=1))
    assert staffed.sent() == []
    staffed.works("g")
    staffed.after(timedelta(seconds=5))
    staffed.is_free("g")
    staffed.after(STILL - timedelta(seconds=1))
    assert staffed.sent() == []
    staffed.after(timedelta(seconds=1))
    assert len(staffed.sent()) == 1


def test_a_letter_just_delivered_is_work_to_come(staffed: World) -> None:
    staffed.at_work()
    staffed.commands.write("a", "Mach bitte weiter.")
    staffed.after(STILL - timedelta(seconds=1))
    assert staffed.sent() == ["Mach bitte weiter."]
    staffed.reads("a")
    staffed.after(STILL - timedelta(seconds=1))
    assert len(staffed.sent()) == 1


def test_a_helper_counts_as_work(staffed: World) -> None:
    staffed.at_work()
    staffed.helpers = Helpers((staffed.helper(),))
    staffed.patrol()
    assert staffed.sent() == []
    staffed.helpers = Helpers((staffed.helper(ended=NOON, stage=Stage.DONE),))
    staffed.patrol()
    assert staffed.sent() == [], "eben erst fertig"
    staffed.after(STILL)
    assert len(staffed.sent()) == 1


@pytest.mark.parametrize("condition", [Condition.WORKING, Condition.UNKNOWN])
def test_whoever_still_works_keeps_the_office_going(staffed: World, condition: Condition) -> None:
    """Eine lange Denkpause und ein laufender Befehl stehen im Stand schon als Arbeit."""
    staffed.at_work()
    staffed.set("g", condition=condition)
    staffed.patrol()
    assert staffed.sent() == []


def test_without_a_card_in_progress_everyone_may_be_free(staffed: World) -> None:
    staffed.add()
    staffed.patrol()
    assert [staffed.sent(each) for each in "alg"] == [[], [], []]


def test_a_card_that_waits_for_the_user_is_no_standstill(staffed: World) -> None:
    number = staffed.at_work()
    draft = QuestionDraft("Rot?", ("Ja", "Nein"), "Ja", card=number)
    question = staffed.board.ask("hafen", draft, staffed.actor("a"))
    staffed.patrol()
    assert staffed.sent() == []
    staffed.board.answer("hafen", question, "Ja", 1, USER)
    staffed.patrol()
    assert len(staffed.sent()) == 1


@pytest.mark.parametrize(
    "how",
    [
        {"pause": Pause.STOPPED, "condition": Condition.ON_HOLD},
        {"relief": Relief(NOON, "1", "Spiel")},
        {"condition": Condition.WAITING_FOR_USER},
        {"signals": Signals(NOON, Heard(NOON, NOON), in_turn=False, broken=TORN)},
    ],
)
def test_who_could_not_go_on_is_no_standstill(staffed: World, how: dict[str, Any]) -> None:
    staffed.at_work()
    staffed.set("a", **how)
    staffed.patrol()
    assert [staffed.sent(each) for each in "alg"] == [[], [], []]


def test_a_second_standstill_after_new_work_is_a_new_case(staffed: World) -> None:
    staffed.at_work()
    staffed.patrol()
    staffed.reads("a")
    staffed.later(1)
    staffed.works("g")
    staffed.patrol()
    staffed.after(timedelta(minutes=5))
    staffed.is_free("g")
    staffed.after(STILL)
    assert len(staffed.sent()) == 1, "ihn hat das Büro eben erst geweckt"
    staffed.after(PATIENCE)
    assert len(staffed.sent()) == 2
    staffed.after(PATIENCE)
    assert len(staffed.texts()) == 1


def test_a_short_answer_is_not_new_work(staffed: World) -> None:
    """Sonst weckte ihn das Büro nach jeder Antwort wieder, immer im Kreis."""
    staffed.at_work()
    staffed.patrol()
    staffed.reads("a")
    staffed.works("a")
    staffed.patrol()
    staffed.after(timedelta(seconds=30))
    staffed.is_free("a")
    staffed.after(PATIENCE)
    assert len(staffed.sent()) == 1
    assert len(staffed.texts()) == 1


def test_who_works_at_a_stretch_is_under_way_again(staffed: World) -> None:
    staffed.at_work()
    staffed.patrol()
    staffed.works("a")
    staffed.patrol()
    staffed.after(AT_IT)
    staffed.is_free("a")
    staffed.after(PATIENCE)
    assert len(staffed.sent()) == 2


def test_another_card_is_another_case(staffed: World) -> None:
    staffed.at_work()
    staffed.patrol()
    staffed.later(PATIENCE.total_seconds())
    staffed.at_work("g", "Boot")
    staffed.patrol(times=2)
    assert (len(staffed.sent("a")), len(staffed.sent("l"))) == (1, 1)


def test_nothing_went_on_while_everyone_stays_as_they_were(staffed: World) -> None:
    staffed.at_work()
    staffed.patrol()
    [nudge] = staffed.file.load().nudges.values()
    readings = staffed.readings()
    board = readings.at_board["hafen"]
    assert not went_on(nudge, board, readings.people, None, staffed.now)


def test_a_standstill_the_user_finds_fine_stays_away(staffed: World) -> None:
    staffed.at_work()
    staffed.patrol()
    staffed.after(PATIENCE)
    [notice] = staffed.notices()
    assert staffed.patrolling.let_go(notice.id)
    assert staffed.texts() == []
    staffed.restart()
    staffed.patrol()
    assert staffed.texts() == []
    with pytest.raises(UnknownAlertError):
        staffed.patrolling.let_go(notice.id)


def test_who_has_the_card_but_cannot_be_reached_is_said_at_once(world: World) -> None:
    world.set("a", mute=True)
    world.at_work()
    world.patrol()
    [notice] = world.notices()
    assert (notice.person, notice.suggestion) == ("a", None)
    assert world.patrolling.let_go(notice.id)
    assert world.notices() == []


def test_a_lead_who_waits_is_not_written_to(staffed: World) -> None:
    staffed.at_work()
    staffed.at_work("g", "Boot")
    staffed.set("l", condition=Condition.WAITING_FOR_USER)
    staffed.patrol()
    assert (staffed.sent("l"), staffed.texts()) == ([], [])


def test_the_board_is_read_again_before_anyone_is_woken(
    staffed: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Lässt sich die Karte gerade nicht öffnen, fehlt nur, wer zuletzt schrieb."""

    def broken(*_: object) -> None:
        raise BoardError(sentence("cards.empty_board"))

    number = staffed.at_work()
    monkeypatch.setattr(staffed.board, "card", broken)
    staffed.patrol()
    [text] = staffed.sent()
    assert f"Karte {number} „Kran“. Lies" in text


def test_who_just_got_another_nudge_is_not_woken_as_well(staffed: World) -> None:
    staffed.at_work()
    staffed.hangs(since=LONG_AGO)
    staffed.patrol()
    assert len(staffed.sent()) == 1


@pytest.mark.parametrize("notice", ["haengt:a", "frage:3"])
def test_other_notices_are_not_ours(world: World, notice: str) -> None:
    assert not world.patrolling.let_go(notice)


def test_a_finding_that_is_gone_cannot_be_fine(world: World) -> None:
    with pytest.raises(UnknownAlertError):
        world.patrolling.let_go(f"{FINDING}:liegt:abc")


def test_while_a_meeting_runs_or_a_card_is_under_way_nobody_is_woken(staffed: World) -> None:
    staffed.at_work()
    staffed.add("Boot", role="Grafik")
    staffed.tend()
    staffed.patrol()
    assert staffed.sent() == []
    assert len(staffed.sent("g")) == 1, "die Karte, die das Büro eben zustellte"


# Ein Limit, an dem ein Zug abriss

SESSION = "You've hit your session limit · resets 2pm"
WEEKLY = "You've hit your weekly limit · resets Wed 1pm"
SOON, MIDWEEK = NOON + timedelta(hours=2), NOON + timedelta(days=2)


def measured(percent: float, since: timedelta = timedelta(minutes=-1)) -> Limits:
    return Limits(Limit(percent, MIDWEEK), Limit(percent, SOON), NOON + since)


@pytest.mark.parametrize(
    ("broken", "limits", "over"),
    [
        (Broken(NOON, "API Error"), measured(97), NOON),
        (Broken(NOON, SESSION), measured(97), SOON),
        (Broken(NOON, WEEKLY), measured(97), MIDWEEK),
        (Broken(NOON, "", "rate_limit"), measured(97), SOON),
        (Broken(NOON, SESSION), None, NOON + timedelta(hours=5)),
        (Broken(NOON, WEEKLY), None, NOON + timedelta(days=7)),
        (Broken(NOON, SESSION), measured(20, timedelta(minutes=1)), NOON),
        (Broken(NOON, SESSION), measured(100, timedelta(minutes=1)), MIDWEEK),
        (Broken(NOON - timedelta(hours=9), SESSION), measured(20), NOON),
    ],
)
def test_until_when_a_limit_holds(broken: Broken, limits: Limits | None, over: datetime) -> None:
    """Im Zweifel eine volle Spanne lang: Wer zu früh weitermacht, reißt gleich noch einmal ab."""
    assert not limit_holds(broken, limits, over)
    assert limit_holds(broken, limits, over - timedelta(seconds=1)) == (over != NOON)


# Was über einen Neustart gilt


def test_what_the_patrol_did_comes_back(tmp_path: Path) -> None:
    file = PatrolFile(tmp_path)
    assert file.load() == Patrol()
    done = Patrol(
        {
            "riss:a": Nudge("hafen", "a", NOON, "n-1"),
            "stillstand:hafen:x": Nudge("hafen", "a", NOON, cards=(1, 2), over=True),
        },
        {"fund:liegt:1": NOON},
        {"fund:liegt:2": NOON},
    )
    file.save(done)
    assert PatrolFile(tmp_path).load() == done


def test_what_nobody_understands_is_put_aside(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    (tmp_path / "wachrunde.json").write_text("[5]", encoding="utf-8")
    assert PatrolFile(tmp_path).load() == Patrol()
    assert "wachrunde.defekt.json" in caplog.text
    assert (tmp_path / "wachrunde.defekt.json").read_text(encoding="utf-8") == "[5]"
