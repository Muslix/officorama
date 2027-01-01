"""Zurückblättern im Verlauf: ein Tag, die Suche und was seitdem dazukam."""

from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from officorama.verlauf.adapters.history_file import HistoryFile
from officorama.verlauf.application.looking_back import FOUND, LookingBack
from officorama.verlauf.application.recorder import Recorder
from officorama.verlauf.domain.days import Findings, News, matching, recorded, within
from officorama.verlauf.domain.period import Period
from officorama.verlauf.domain.recording import (
    MACHINE,
    WHOLE,
    Footprint,
    Load,
    LoadRow,
    Look,
    Mark,
    MarkKind,
    Present,
    Said,
    Stretch,
    beginning,
)

BEGIN = datetime.fromisoformat("2026-12-28T10:00:00+01:00")
DAY = Period(BEGIN - timedelta(hours=10), BEGIN + timedelta(hours=14))
MINUTE = timedelta(minutes=1)
GAME, CLUB = "E:\\Spiel", "E:\\Verein"


def at(minute: float) -> datetime:
    return BEGIN + minute * MINUTE


def stretch(begin: float, end: float, condition: str = "arbeitet") -> Stretch:
    return Stretch("p1", condition, at(begin), at(end))


def look(minute: float, *people: Present) -> Look:
    return Look(at(minute), people, (LoadRow(MACHINE, WHOLE, Load(1, 1, 1)),))


def commit(minute: float, text: str, project: str = GAME) -> Mark:
    return Mark(at(minute), project, MarkKind.COMMIT, text, "p1", text)


@pytest.fixture
def history(tmp_path: Path) -> HistoryFile:
    """10:00 bis 10:03 arbeitet Spiel, dann ist das Büro bis 11:00 zu, danach ist niemand da."""
    file = HistoryFile(tmp_path)
    game = Present("p1", GAME, "Spiel", "arbeitet")
    club = Present("p2", CLUB, "Fotos", "frei")
    recorder = Recorder(file)
    said = Said(at(0), GAME, "p1", "p2", "Der Kran steht")
    recorder.see(look(0, game, club), [said], [commit(1, "Kran gebaut")])
    for step in range(1, 19):
        recorder.see(look(step / 6, game, club))
    done = Mark(at(3), CLUB, MarkKind.DONE, "1", None, "Der Kran im Bild")
    recorder.see(look(3, game, club), (), [done, commit(-3, "Kran, Titel des Vereins", CLUB)])
    recorder.flush()
    recorder = Recorder(file)
    for step in range(13):
        recorder.see(look(60 + step / 6))
    recorder.flush()
    return file


def test_a_day_with_a_gap(history: HistoryFile) -> None:
    day = LookingBack(history).day([CLUB, GAME], DAY)
    assert [each.project for each in day.projects] == [CLUB, GAME]
    club, game = day.projects
    assert [(each.begin, each.end) for each in game.stretches] == [(at(0), at(3))]
    assert [each.text for each in (*game.said, *game.marks)] == ["Der Kran steht", "Kran gebaut"]
    assert [each.person for each in club.stretches] == ["p2"]
    # Auch als niemand da war, lief das Büro. Gemessen wird auf die Minute genau.
    assert day.recorded == (Period(at(0), at(4)), Period(at(60), at(63)))
    assert (day.first, day.names) == (at(0), {"p1": "Spiel", "p2": "Fotos"})


def test_a_day_without_data(history: HistoryFile, tmp_path: Path) -> None:
    before = Period(DAY.begin - timedelta(days=1), DAY.begin)
    day = LookingBack(history).day([GAME], before)
    assert (day.recorded, day.first) == ((), at(0))
    assert (day.projects[0].stretches, day.projects[0].said, day.projects[0].marks) == ((), (), ())
    nothing = LookingBack(HistoryFile(tmp_path / "neu")).day([GAME], DAY)
    assert (nothing.recorded, nothing.first, nothing.names) == ((), None, {})


def test_the_search_finds_messages_and_commits_of_these_offices(history: HistoryFile) -> None:
    back = LookingBack(history)
    # Eine fertige Aufgabe ist weder Nachricht noch Commit.
    found = back.search([GAME, CLUB], "KRAN", at(62))
    assert [each.text for each in found.found] == [
        "Kran gebaut",
        "Der Kran steht",
        "Kran, Titel des Vereins",
    ]
    assert (found.more, found.names["p1"]) == (False, "Spiel")
    assert [each.text for each in back.search([GAME], "kran steht", at(62)).found] == [
        "Der Kran steht"
    ]
    assert back.search([GAME], "Boot", at(62)).found == ()


def test_the_commits_somebody_wants(history: HistoryFile) -> None:
    found = LookingBack(history).commits([GAME, CLUB], lambda title: "Kran" in title, at(62))
    assert found.found
    assert all(isinstance(each, Mark) and each.kind is MarkKind.COMMIT for each in found.found)
    assert (found.more, found.names["p1"]) == (False, "Spiel")
    assert LookingBack(history).commits([GAME], lambda _: False, at(62)).found == ()


def test_more_hits_than_fit(history: HistoryFile) -> None:
    many = [commit(number, f"Kran {number}") for number in range(FOUND + 1)]
    found = matching(many, "kran", FOUND, {})
    assert (len(found.found), found.more) == (FOUND, True)
    assert found.found[0].text == f"Kran {FOUND}"
    assert not matching(many[1:], "kran", FOUND, {}).more
    assert LookingBack(history).search([GAME], "  ", at(62)) == Findings()


def test_news_since(history: HistoryFile) -> None:
    back = LookingBack(history)
    found = back.news([GAME, CLUB], at(2), at(62))
    assert [mark.text for mark in found.marks] == ["Der Kran im Bild"]
    assert found.names == history.names() != {}
    assert [mark.text for mark in back.news([GAME, CLUB], at(0), at(3)).marks] == [
        "Kran gebaut",
        "Der Kran im Bild",
    ]
    assert back.news([GAME, CLUB], at(62), at(62)) == News()


def test_a_message_is_found_by_its_identifier(history: HistoryFile) -> None:
    back = LookingBack(history)
    [said] = back.day([GAME], DAY).projects[0].said
    assert back.message([CLUB, GAME], said.id) == said
    assert back.message([CLUB], said.id) is None  # Dieses Büro ist geschlossen.
    other = replace(said, text="Etwas anderes")
    for unknown in (other.id, "", "abc", f"9{said.id}", f"{'9' * 17}-{'0' * 16}", "../x"):
        assert back.message([GAME], unknown) is None


def test_whether_something_of_a_message_is_missing() -> None:
    def kept(text: str) -> Said:
        return Said(at(0), GAME, "p1", "p2", beginning(text))

    assert not kept("Kurz,\n\naber mit Absatz").cut
    long = "Der Kran steht. " * 20
    assert kept(long).cut
    assert kept(long).is_beginning_of(long)
    assert not kept(long).is_beginning_of(f"Doch: {long}")
    # Ein halbes Emoji lässt sich nicht speichern und wird trotzdem wiedererkannt.
    assert kept("\ud83d Halb").is_beginning_of("\ud83d Halb")


def test_what_crosses_midnight_is_cut() -> None:
    period = Period(at(0), at(60))
    cut = within([stretch(-10, 5), stretch(50, 70), stretch(-9, 0), stretch(20, 20)], period)
    assert cut == (stretch(0, 5), stretch(50, 60))


def test_a_restart_is_no_gap() -> None:
    period = Period(at(0), at(60))
    spans = recorded([stretch(0, 5), stretch(7, 9), stretch(1, 2)], [at(11.5), at(59.5)], period)
    assert spans == (Period(at(0), at(9)), Period(at(11.5), at(12.5)), Period(at(59.5), at(60)))


def test_what_each_person_needed_is_the_mean_over_time(tmp_path: Path) -> None:
    file = HistoryFile(tmp_path)
    recorder = Recorder(file)
    people = (
        Present("p1", GAME, "Spiel", "arbeitet"),
        Present("p2", CLUB, "Fotos", "frei"),
        Present("p3", GAME, "Ohne Last", "frei"),
    )
    for step in range(13):  # Zwei Minuten, in der zweiten braucht das Spiel doppelt so viel.
        ram = 400 if step < 6 else 800
        rows = (
            LoadRow(MACHINE, WHOLE, Load(1, 9000, 1)),
            LoadRow("p1", WHOLE, Load(1, ram, 1)),
            LoadRow("p1", "godot", Load(1, 100, 1)),
            LoadRow("p2", WHOLE, Load(1, 50, 1)),
        )
        recorder.see(Look(at(step / 6), people, rows))
    recorder.flush()
    looking = LookingBack(file)
    [found] = looking.footprints(GAME, at(0), at(2))
    assert found.person == "p1"
    assert found.ram_mb == pytest.approx(600, abs=40)
    assert found.seconds == pytest.approx(120, abs=11)
    assert looking.footprints(CLUB, at(0), at(2)) == [Footprint("p2", found.seconds, 50)]
    assert looking.footprints(GAME, at(5), at(9)) == []
