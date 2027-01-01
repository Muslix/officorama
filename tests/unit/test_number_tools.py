"""Was der Prüfer mit seinen Werkzeugen über Zahlen und Änderungen liest und einträgt."""

import json
from pathlib import Path

import pytest

from officorama.board.adapters.mcp import offered
from officorama.board.application.examining import CASES, NumberDesk, value_in_words
from officorama.board.domain.actors import USER, Actor
from officorama.board.domain.measuring import Figures, Measure
from officorama.board.domain.reforms import Filed
from officorama.shared.language import Language, catalogues
from tests.unit.boards import GAME, LEAD
from tests.unit.session import known
from tests.unit.test_board_tools import Talk
from tests.unit.workshop import EXAMINER, OFFICE, Workshop, at

NAMES = {"zahlen", "aenderung", "fall"}


@pytest.fixture
def shop(tmp_path: Path) -> Workshop:
    return Workshop(tmp_path)


class Examiner(Talk):
    def __init__(self, folder: Path, actor: Actor = EXAMINER) -> None:
        super().__init__(folder, actor)
        known(folder, (LEAD, GAME, EXAMINER))

    def refusal(self, tool: str, **arguments: object) -> str:
        text, is_refusal = self.call(tool, arguments)
        assert is_refusal, text
        return text


@pytest.fixture
def talk(tmp_path: Path) -> Examiner:
    return Examiner(tmp_path)


def test_only_the_examiner_carries_these_tools(tmp_path: Path, talk: Examiner) -> None:
    """Jede Sitzung trägt ihre Werkzeuge die ganze Zeit mit, und bei der Leitung ist kein Platz
    mehr (ADR 0033, 0053). Zeichen sind wie dort nur ein Ersatz für Tokens."""

    def names(talk: Talk) -> set[str]:
        tools = talk.send({"id": 1, "method": "tools/list"})["result"]["tools"]
        assert all("for" not in tool for tool in tools)
        return {tool["name"] for tool in tools}

    assert names(talk) >= NAMES
    for actor in (GAME, LEAD):
        assert not names(Examiner(tmp_path, actor)) & NAMES
    listed = json.dumps(
        offered(leads=False, examines=True, chairs=True), ensure_ascii=False, separators=(",", ":")
    )
    assert len(listed) <= 7335


def test_the_examiner_reads_what_finished_cards_took(shop: Workshop, talk: Examiner) -> None:
    assert talk.reads("zahlen").startswith("Noch keine fertige Karte")
    shop.finish(10, 100, reopened=2, held=0)
    number = shop.finish(200, 230, held=None)
    shop.numbers.record(OFFICE, number, Figures(at(230), None, 4, 1_250_000, 40_000))
    lines = talk.reads("zahlen").splitlines()
    assert "- wieder offen: 1,0 (gezählt: 2)" in [
        line.replace("wieder offen: 1 ", "wieder offen: 1,0 ") for line in lines
    ]
    assert "- Dauer: 1 Std. 30 Min. (gezählt: 1)" in lines
    assert "- gelesene Tokens bis zur ersten Arbeit: 40.000 (gezählt: 1)" in lines
    assert lines[-2].startswith(f"{number} Kran: ")
    assert "Dauer" not in lines[-2], "was niemand weiß, steht nicht als 0 da"
    assert "Verbrauch 1.250.000" in lines[-2]


@pytest.mark.parametrize(
    ("language", "mean"), [(Language.GERMAN, "0,5"), (Language.ENGLISH, "0.5")]
)
def test_a_fraction_is_written_as_the_language_writes_it(
    shop: Workshop, language: Language, mean: str
) -> None:
    shop.finish(10, 60, reopened=1)
    shop.finish(100, 150)
    say = catalogues().say
    desk = NumberDesk(shop.board, OFFICE, EXAMINER, lambda wanted: say(wanted, language))
    assert mean in desk.look()


@pytest.mark.parametrize(
    ("seconds", "german", "english"),
    [
        (0, "0 Std. 0 Min.", "0 h 0 min"),
        (20, "unter 1 Min.", "under 1 min"),
        (59, "unter 1 Min.", "under 1 min"),
        (60, "0 Std. 1 Min.", "0 h 1 min"),
        (239, "0 Std. 3 Min.", "0 h 3 min"),
        (5399, "1 Std. 29 Min.", "1 h 29 min"),
    ],
)
def test_a_time_is_rounded_down_as_on_the_page(seconds: int, german: str, english: str) -> None:
    said = value_in_words(seconds, Measure.DURATION)
    say = catalogues().say
    assert (say(said, Language.GERMAN), say(said, Language.ENGLISH)) == (german, english)


def test_nothing_measured_says_so(shop: Workshop, talk: Examiner) -> None:
    number = shop.create(0)
    shop.board.hide_card(OFFICE, number, USER)
    shop.finish(10, 20, held=None)
    assert "- Nachrichten: nicht messbar (gezählt: 0)" in talk.reads("zahlen").splitlines()


def test_a_change_from_the_first_word_to_the_verdict(shop: Workshop, talk: Examiner) -> None:
    shop.create(0)
    given = {
        "was": "Immer derselbe Spielstand.",
        "gemessen_an": "Versuche",
        "je": "Probe",
        "ab_faellen": 2,
        "vorher": [{"fall": "Montag", "wert": "4,5"}, {"fall": "Dienstag", "wert": 5}],
        "seit": "2026-12-28T10:00:00+01:00",
        "hinweis": "Anderes Modell.",
    }
    assert "Änderung 1 steht da" in talk.reads("aenderung", **given)
    assert "schon da" in talk.refusal("aenderung", **given)
    for fall, wert in (("Mittwoch", 2), ("Sturm", 30)):
        said = talk.reads("fall", aenderung=1, fall=fall, wert=wert)
    assert "Urteil: nicht geholfen" in said
    said = talk.reads("fall", aenderung=1, nummer=4, zaehlt_nicht="Godot stürzte ab.")
    assert "Urteil: nicht messbar" in said, "jetzt sind es zu wenige"
    assert "Nachher: 2 (1), mit allen Fällen 16 (2)" in said.replace("gezählt: ", "")
    assert "zählt nicht: Godot stürzte ab." in said
    assert "zählt nicht" not in talk.reads("fall", aenderung=1, nummer=4, zaehlt_nicht="")
    talk.reads("fall", aenderung=1, nummer=4, zaehlt_nicht="Godot stürzte ab.")
    talk.reads("fall", aenderung=1, fall="Freitag", wert=3)
    talk.reads("aenderung", nummer=1, hinweis="Neue Rolle.")
    lines = talk.reads("zahlen", aenderung=1).splitlines()
    assert lines[0] == "Änderung 1: Immer derselbe Spielstand. Urteil: geholfen"
    assert lines[1].startswith("Gemessen an: Versuche, je Probe, seit ")
    assert [line for line in lines if line.startswith("Hinweis: ")] == [
        "Hinweis: Anderes Modell.",
        "Hinweis: Neue Rolle.",
    ]
    assert "Änderung 1:" in talk.reads("zahlen")
    assert "Änderung 9 gibt es nicht" in talk.refusal("zahlen", aenderung=9)


def test_without_a_number_of_cases_five_are_enough(shop: Workshop, talk: Examiner) -> None:
    shop.finish(10, 20)
    talk.reads("aenderung", was="Kürzer.", gemessen_an="dauer")
    assert shop.judged(1).reform.enough == 5


def test_a_change_the_board_counts_itself(shop: Workshop, talk: Examiner) -> None:
    given = {"was": "Kürzer.", "gemessen_an": "dauer", "ab_faellen": 5}
    shop.create(0)
    assert "keinen Wert davor" in talk.refusal("aenderung", **given)
    for turn in range(CASES // 2 + 1):
        shop.finish(20 * turn - 2000, 20 * turn - 1985)
        shop.finish(20 * turn + 10, 20 * turn + 25)
    talk.reads("aenderung", **given, besser="mehr", seit="2026-12-28T12:00:00+00:00")
    said = talk.reads("zahlen", aenderung=1)
    assert "Gemessen an: Dauer, je Karte" in said
    assert sum(line.startswith("- Fall ") for line in said.splitlines()) == CASES
    assert said.splitlines()[-1].startswith("…"), "und wie viele fehlen"


def test_a_row_from_the_file_is_told_word_for_word(shop: Workshop, talk: Examiner) -> None:
    shop.create(0)
    rows = (Filed(1, "Erst fragen.", "doppelte Suchen", "3", "0", "wirkt"), Filed(2, "Kurz."))
    shop.numbers.take_over(OFFICE, rows, ())
    first = talk.reads("zahlen", aenderung=1)
    assert "Vorher: 3. Nachher: 0. Urteil dort: wirkt" in first
    assert "Vorher: –. Nachher: –. Urteil dort: –" in talk.reads("zahlen", aenderung=2)


@pytest.mark.parametrize(
    "wrong",
    [
        {"wert": True},
        {"wert": "viel"},
        {"wert": [1]},
    ],
)
def test_a_value_must_be_a_number(shop: Workshop, talk: Examiner, wrong: dict[str, object]) -> None:
    shop.create(0)
    talk.reads(
        "aenderung",
        was="Neu.",
        gemessen_an="Versuche",
        je="Probe",
        ab_faellen=2,
        vorher=[{"fall": "Montag", "wert": 4}],
    )
    assert "wert" in talk.refusal("fall", aenderung=1, fall="Dienstag", **wrong)


@pytest.mark.parametrize(
    "before", ["Montag: 4", ["Montag: 4"], [{"fall": "Montag"}], [{"fall": 1, "wert": 1}]]
)
def test_cases_before_must_name_what_and_how_much(
    shop: Workshop, talk: Examiner, before: object
) -> None:
    shop.create(0)
    said = talk.refusal(
        "aenderung", was="Neu.", gemessen_an="Versuche", je="Probe", ab_faellen=2, vorher=before
    )
    assert "vorher" in said


def test_who_calls_without_the_role_is_refused(shop: Workshop, tmp_path: Path) -> None:
    """Die Liste zeigt sie nicht, aber aufrufen lässt sich alles."""
    shop.create(0)
    game = Examiner(tmp_path, GAME)
    given = {"was": "Neu.", "gemessen_an": "Versuche", "je": "Probe", "ab_faellen": 2}
    assert "Prüfer" in game.refusal("aenderung", **given, vorher=[{"fall": "Montag", "wert": 4}])
