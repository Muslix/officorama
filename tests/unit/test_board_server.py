"""Das Board aus Sicht einer Sitzung: über den echten Server, als eigener Prozess."""

import re
import shutil
import sqlite3
from collections.abc import Generator
from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path

import pytest

import officorama
from officorama.board.adapters.board_file import NAME
from officorama.board.domain.actors import USER
from officorama.board.domain.card import Column
from officorama.board.domain.history import What
from officorama.board.domain.rules import Decision
from tests.unit.boards import ART, GAME, LEAD, SECOND_GAME, Desk
from tests.unit.session import RefusedToolError, at_work, known

NASTY = "Tür „Süd“ ist 5\" zu schmal & %PATH% bleibt $HOME\n\n- `rm -rf` \\ <b>ß</b> 🚢\n\tEnde's"


@pytest.fixture
def desk(tmp_path: Path) -> Desk:
    known(tmp_path, (LEAD, GAME, ART))
    return Desk(tmp_path)


@contextmanager
def refused(words: str) -> Generator[None]:
    with pytest.raises(RefusedToolError, match=re.escape(words)):
        yield


def test_a_card_goes_from_an_idea_to_done_and_every_tool_plays_its_part(
    desk: Desk, tmp_path: Path
) -> None:
    with (
        at_work(tmp_path, LEAD.id) as lead,
        at_work(tmp_path, GAME.id) as game,
        at_work(tmp_path, ART.id) as art,
    ):
        assert "noch hängt nichts daran" in game.welcome()
        assert game.use("aufgaben").startswith("Am Board hängt noch nichts.")
        assert game.use("vorschlagen", titel="Kran", fertig_wenn="Er dreht sich.") == (
            "Karte 1 liegt unter „Ideen“."
        )
        assert "Das Board gilt statt AUFGABEN.md" in game.welcome()
        desk.clock.now = datetime.now(UTC)
        desk.board.decide("hafen", 1, Decision.DO, "", USER)
        assert lead.use("ordnen", nummer=1, prioritaet="hoch") == ("Karte 1: Als Nächstes, hoch.")
        assert "Noch nicht verteilt: 1" in lead.use("aufgaben")
        assert lead.use("ordnen", nummer=1, fuer="Spiel") == (
            "Karte 1: Als Nächstes, hoch, für Spiel."
        )
        assert "Als Nächstes:\n1 Kran (hoch)" in game.use("aufgaben")
        assert game.use("nehmen", nummer=1).startswith("Karte 1 ist deine: Kran. Nenne „Karte 1“")
        assert "In Arbeit:\n1 Kran (hoch)" in game.use("aufgaben")
        assert game.use("melden", nummer=1, text="Der Arm steht.") == "Steht jetzt an Karte 1."
        assert "Beurteilen muss sie jemand anderes." in game.use(
            "abgeben", nummer=1, geprueft="Probiert", ohne="Kein Code"
        )
        assert "Zu prüfen, nicht von dir gebaut:\n1 Kran" in art.use("aufgaben")
        assert "liegt unter „Als Nächstes“" in art.use(
            "pruefen", nummer=1, gut=False, grund="Er quietscht."
        )
        whole = game.use("karte", nummer=1)
        for words in ("Fertig, wenn: Er dreht sich.", "Der Arm steht.", "Er quietscht."):
            assert words in whole
        game.use("nehmen", nummer=1)
        game.use("abgeben", nummer=1, bemerkung="Geölt.", geprueft="Probiert", ohne="Kein Code")
        assert art.use("pruefen", nummer=1, gut=True) == "Karte 1 ist fertig."
        assert lead.use("anlegen", titel="Tor", spalte="als_naechstes", fuer="Grafik") == (
            "Karte 2 liegt unter „Als Nächstes“."
        )
        assert "Tor (für Grafik)" in game.use("aufgaben", spalte="als_naechstes")
    card = desk.card(1)
    assert (card.column, card.builders, card.reopened) == (Column.DONE, (GAME,), 1)
    assert desk.history(1)[0] is What.CREATED


def test_a_question_waits_for_the_user_and_the_answer_is_there_at_the_next_start(
    desk: Desk, tmp_path: Path
) -> None:
    desk.clock.now = datetime.now(UTC)
    with at_work(tmp_path, GAME.id) as game:
        said = game.use(
            "fragen", frage="Bei Sturm offen?", antworten=["Ja", "Nein"], empfehlung="Ja"
        )
        assert said.startswith("Frage 1 liegt beim Nutzer. Arbeite weiter")
        assert "Noch ohne Antwort des Nutzers: 1" in game.use("aufgaben")
        desk.answer(1, "Nur bis Windstärke 8")
        # Beim ersten Mal ganz, wie die Nachricht aus dem Büro, danach kurz.
        whole = "„Bei Sturm offen?“\nSeine Antwort, in eigenen Worten: Nur bis Windstärke 8"
        assert whole in game.use("aufgaben")
        assert "„Bei Sturm offen?“: Nur bis Windstärke 8" in game.use("aufgaben")
    with at_work(tmp_path, GAME.id) as again:
        assert "„Bei Sturm offen?“: Nur bis Windstärke 8" in again.use("einstieg")
        assert again.use("melden", uebergabe=True, text="Alles gefragt.").endswith("der vorigen.")
        assert "Antwort: Nur bis Windstärke 8" in again.use("karte", nummer=1)


def test_the_role_decides_what_a_session_may_do(desk: Desk, tmp_path: Path) -> None:
    desk.add("Kran")
    question = desk.ask(actor=GAME)
    with at_work(tmp_path, ART.id) as art, at_work(tmp_path, LEAD.id) as lead:
        ours, theirs = ({tool["name"] for tool in each.tools()} for each in (art, lead))
        assert theirs - ours == {"anlegen", "ordnen", "regel_vorschlagen", "regel_entscheiden"}
        assert ours - theirs == {"vorschlagen"}
        # Auch wer sie trotzdem aufruft, kommt nicht weiter.
        with refused("Leitung"):
            art.use("ordnen", nummer=1, prioritaet="dringend")
        with refused("Leitung"):
            art.use("ordnen", nummer=1, fuer="Grafik")
        with refused("Leitung"):
            art.use("anlegen", titel="Tor", spalte="als_naechstes")
        with refused("Spiel"):
            art.use("nehmen", nummer=1)
        # Fragen beantwortet nur der Nutzer, und kein Werkzeug hilft dabei.
        for name in ("antworten", "beantworten", "ausblenden", "loeschen", "zurueckziehen"):
            with refused(f"Das Werkzeug „{name}“ gibt es nicht."):
                lead.use(name, nummer=question, antwort="Ja")
        with refused("Eine Angabe „antwort“ gibt es bei diesem Werkzeug nicht."):
            lead.use(
                "fragen", frage="Offen?", antworten=["Ja", "Nein"], empfehlung="Ja", antwort="Ja"
            )
    assert desk.history(1) == [What.CREATED]
    assert desk.board.question("hafen", question).answer is None


def test_a_new_role_counts_at_once(desk: Desk, tmp_path: Path) -> None:
    desk.add("Kran")
    with at_work(tmp_path, ART.id) as art:
        with refused("Spiel"):
            art.use("nehmen", nummer=1)
        known(tmp_path, (replace(ART, role="Spiel"),))
        assert art.use("nehmen", nummer=1).startswith("Karte 1 ist deine: Kran. Nenne „Karte 1“")


def test_a_session_acts_only_as_itself_and_only_in_its_office(desk: Desk, tmp_path: Path) -> None:
    other = Desk(tmp_path, "verein")
    other.add("Vereinsheim streichen")
    desk.add("Kran")
    with at_work(tmp_path, GAME.id) as game:
        assert "Vereinsheim" not in game.use("aufgaben", spalte="als_naechstes")
        for extra in ({"buero": "verein"}, {"person": USER.id}, {"wer": LEAD.id}):
            with refused(f"Eine Angabe „{next(iter(extra))}“ gibt es bei diesem Werkzeug nicht."):
                game.use("nehmen", nummer=1, **extra)
        game.use("nehmen", nummer=1)
    assert desk.card(1).holder == GAME
    assert other.card(1).holder is None


def test_who_comes_too_late_reads_who_has_it(desk: Desk, tmp_path: Path) -> None:
    known(tmp_path, (GAME, SECOND_GAME))
    desk.add("Kran")
    with at_work(tmp_path, GAME.id) as game, at_work(tmp_path, SECOND_GAME.id) as second:
        game.use("nehmen", nummer=1)
        with refused(GAME.name):
            second.use("nehmen", nummer=1)
        with refused("„nummer“ fehlt"):
            second.use("nehmen")
        with refused("9"):
            second.use("nehmen", nummer=9)
    assert desk.card(1).holder == GAME


def test_while_the_file_is_locked_the_session_reads_on_and_learns_why(
    desk: Desk, tmp_path: Path
) -> None:
    desk.add("Kran")
    with (
        at_work(tmp_path, GAME.id) as game,
        closing(sqlite3.connect(tmp_path / NAME, autocommit=True)) as other,
    ):
        other.execute("BEGIN IMMEDIATE")
        with refused("gerade gesperrt. Arbeite ohne das Board weiter und versuch es später"):
            game.use("nehmen", nummer=1)
        assert "1 Kran" in game.use("aufgaben")
        other.execute("ROLLBACK")
        assert game.use("nehmen", nummer=1).startswith("Karte 1 ist deine: Kran. Nenne „Karte 1“")


def test_a_broken_file_does_not_keep_a_session_from_starting(tmp_path: Path) -> None:
    (tmp_path / NAME).write_bytes(b"Das war einmal ein Board. " * 400)
    with at_work(tmp_path, GAME.id) as game:
        assert "gerade nicht zu lesen" in game.welcome()
        assert game.tools()
        with refused("ist beschädigt"):
            game.use("aufgaben")


def test_every_kind_of_text_arrives_as_it_was_written(desk: Desk, tmp_path: Path) -> None:
    title = NASTY.splitlines()[0]
    with at_work(tmp_path, LEAD.id) as lead:
        lead.use("anlegen", titel=title, beschreibung=NASTY, dateien=["Süd/Tür 1.gd"])
        lead.use("melden", nummer=1, text=NASTY)
        lead.use("fragen", frage=title, antworten=['„Ja“ "sofort"', "Nö"], empfehlung="Nö", karte=1)
        whole = lead.use("karte", nummer=1)
        assert whole.count(NASTY) == 2
        assert f"Karte 1: {title}" in whole
        assert "Dateien: Süd/Tür 1.gd" in whole
        assert '„Ja“ "sofort" / Nö' in lead.use("karte", nummer=2)
    detail = desk.detail(1)
    assert (detail.card.texts.title, detail.card.texts.description) == (title, NASTY)
    assert NASTY in [entry.text for entry in detail.entries]


@pytest.fixture
def program(tmp_path: Path) -> Path:
    """Das Programm, wie es beim Nutzer liegt: Ein Update tauscht es unter dem Server aus."""
    here, there = Path(officorama.__file__).parent, tmp_path / "programm" / "src" / "officorama"
    for part in ("board", "git", "mediathek", "shared"):
        shutil.copytree(here / part, there / part, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(here / "__init__.py", there)
    return there / "board" / "adapters"


def test_an_update_that_changes_the_file_takes_nothing_from_a_running_session(
    desk: Desk, program: Path, tmp_path: Path
) -> None:
    with (
        at_work(tmp_path, LEAD.id, server=program / "mcp_server.py") as lead,
        at_work(tmp_path, GAME.id, server=program / "mcp_server.py") as game,
        at_work(tmp_path, ART.id, server=program / "mcp_server.py") as art,
    ):
        lead.use("anlegen", titel="Kran", spalte="als_naechstes", fuer="Spiel")
        game.use("nehmen", nummer=1)
        game.use("melden", nummer=1, text="Der Arm steht.")
        before = desk.detail(1)

        update(program / "board_file.py")
        # Das neue Büro öffnet die Datei als Erstes, die Sitzungen laufen noch von vorher.
        with at_work(tmp_path, GAME.id, server=program / "mcp_server.py") as newer:
            newer.use("aufgaben")
        assert "colour" in columns(tmp_path)

        assert "1 Kran" in game.use("aufgaben")
        assert "Der Arm steht." in game.use("karte", nummer=1)
        game.use("melden", nummer=1, text="Das Seil auch.")
        game.use("abgeben", nummer=1, geprueft="Probiert", ohne="Kein Code")
        art.use("pruefen", nummer=1, gut=True)
        art.use("vorschlagen", titel="Möwe")
        lead.use("anlegen", titel="Tor", spalte="als_naechstes")
        lead.use("ordnen", nummer=3, fuer="Grafik")
        art.use("nehmen", nummer=3)
        game.use("fragen", frage="Offen?", antworten=["Ja", "Nein"], empfehlung="Ja")
        assert "Karte 1: Kran" in game.use("karte", nummer=1)
    with closing(sqlite3.connect(tmp_path / NAME)) as file:
        cards = file.execute(
            "SELECT number, title, stage, colour FROM card ORDER BY number"
        ).fetchall()
        texts = [text for (text,) in file.execute("SELECT text FROM entry WHERE number = 1")]
        assert file.execute("SELECT count(*) FROM question").fetchone() == (1,)
    assert cards == [
        (1, "Kran", "fertig", "rot"),
        (2, "Möwe", "ideen", "rot"),
        (3, "Tor", "in_arbeit", "rot"),
    ]
    assert [entry.text for entry in before.entries] == texts[: len(before.entries)]
    assert "Das Seil auch." in texts


def update(board_file: Path) -> None:
    """Eine neue Fassung mit einer Spalte mehr. Die alte kann diese Datei danach nicht lesen."""
    code = board_file.read_text(encoding="utf-8")
    step = "ALTER TABLE card ADD COLUMN colour TEXT NOT NULL DEFAULT 'rot';"
    end = '\n)\n"""Der Aufbau, Schritt für Schritt.'
    values = ", ".join("?" * 25)
    for old, new in [
        (end, f'\n    "{step}",{end}'),
        (f'" VALUES ({values})"', f"\" VALUES ({values}, 'rot')\""),
    ]:
        assert code.count(old) == 1
        code = code.replace(old, new)
    board_file.write_text(code, encoding="utf-8")


def columns(folder: Path) -> list[str]:
    with closing(sqlite3.connect(folder / NAME)) as file:
        return [row[1] for row in file.execute("PRAGMA table_info(card)")]


def test_without_the_program_the_session_goes_on_and_the_board_comes_back(
    desk: Desk, program: Path, tmp_path: Path
) -> None:
    """So ist es einen Augenblick lang mitten in einem Update."""
    desk.add("Kran")
    with at_work(tmp_path, GAME.id, server=program / "mcp_server.py") as game:
        assert "1 Kran" in game.use("aufgaben")
        away = program.rename(program.with_name("weg"))
        with refused("Das Board antwortet gerade nicht. Arbeite ohne es weiter"):
            game.use("aufgaben")
        away.rename(program)
        assert "1 Kran" in game.use("aufgaben")


def test_what_is_no_question_gets_no_answer(desk: Desk, tmp_path: Path) -> None:
    desk.add("Kran")
    with at_work(tmp_path, GAME.id) as game:
        game.send("")
        game.send('{"jsonrpc": "2.0", "method": "notifications/initialized"}')
        assert game.ask("ping") == {}
        game.send("Hallo?")
        assert game.receive()["error"]["code"] == -32700
        game.send('{"jsonrpc": "2.0", "id": "a", "method": "resources/list"}')
        answer = game.receive()
        assert (answer["id"], answer["error"]["code"]) == ("a", -32601)
