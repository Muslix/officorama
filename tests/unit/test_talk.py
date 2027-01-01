"""Das Gespräch aus dem Protokoll, gespielt mit `tests/claude.py`: Soll ist docs/spec.md, 2, 5."""

from collections.abc import Callable
from datetime import timedelta
from functools import partial
from pathlib import Path
from typing import BinaryIO

import pytest

from officorama.buero.adapters.session_talks import SessionTalks
from officorama.buero.domain.readings import Person
from officorama.sitzungen.adapters import transcript_talk
from officorama.sitzungen.adapters.transcript_talk import BITE, TranscriptTalk
from officorama.sitzungen.application import talking
from officorama.sitzungen.application.talking import ENOUGH, Talking
from officorama.sitzungen.domain.talk import TalkPage
from officorama.steuerung.domain.enclosures import with_enclosures
from officorama.steuerung.domain.post import introduction
from tests.claude import BEGIN, FakeClaude, FakeSession, line
from tests.unit.language import said as in_german
from tests.unit.offices import person

SIGN = "0123456789abcdef"
WORKTREE = "E:\\Beispiel\\Mein Spiel\\.claude\\worktrees\\tor"


class Reader:
    """Liest wie die Seite und merkt sich, wie viele Bytes das kostet."""

    def __init__(self, claude: FakeClaude) -> None:
        self.sessions = ["s-1"]
        self.read = 0
        self._talks = SessionTalks(
            partial(Talking, TranscriptTalk(claude.projects, self._open)), claude.clock
        )

    def _open(self, path: Path) -> BinaryIO:
        file = path.open("rb", buffering=0)
        original: Callable[[int], bytes] = file.read

        def counted(size: int = -1) -> bytes:
            data = original(size)
            self.read += len(data)
            return data

        file.read = counted  # type: ignore[method-assign]
        return file  # pyright: ignore[reportReturnType]

    def _person(self) -> Person:
        return person("p1", sessions=tuple(self.sessions))

    def latest(self) -> TalkPage:
        return self._talks.latest(self._person())

    def before(self, place: str | None) -> TalkPage:
        assert place is not None
        return self._talks.before(self._person(), place)

    def after(self, place: str) -> TalkPage:
        return self._talks.after(self._person(), place)


@pytest.fixture
def claude(tmp_path: Path) -> FakeClaude:
    return FakeClaude(tmp_path)


@pytest.fixture
def spiel(claude: FakeClaude) -> FakeSession:
    return claude.session("s-1", "Spiel")


@pytest.fixture
def reader(claude: FakeClaude) -> Reader:
    return Reader(claude)


def said(page: TalkPage) -> list[tuple[str, str]]:
    return [(part.kind.value, in_german(part.text) or str(part.count or "")) for part in page.parts]


def test_the_talk_shows_both_sides_and_only_counts_what_is_between(
    claude: FakeClaude, spiel: FakeSession, reader: Reader
) -> None:
    helper = spiel.helper("h-1")
    claude.script = [
        (0, lambda: spiel.user("Bau ein Tor")),
        (10, lambda: spiel.says("Ich sehe es mir an.")),
        (20, lambda: spiel.starts("a", "Read", file_path="tor.gd")),
        (25, lambda: spiel.ends("a")),
        (30, lambda: spiel.starts("b", "Agent", prompt="Such mit")),
        (40, lambda: helper.says("Das liest nur die Session.")),
        (200, lambda: spiel.ends("b")),
        (210, lambda: spiel.says("Das Tor steht.")),
        (211, lambda: spiel.finishes()),
    ]
    claude.play(until=300)
    page = reader.latest()
    assert said(page) == [
        ("du", "Bau ein Tor"),
        ("sitzung", "Ich sehe es mir an."),
        ("schritte", "2"),
        ("sitzung", "Das Tor steht."),
    ]
    steps = page.parts[2]
    assert (steps.at, steps.until) == (
        BEGIN + timedelta(seconds=20),
        BEGIN + timedelta(seconds=200),
    )
    assert (page.older, page.afresh) == (None, False)


def test_an_answer_in_several_pieces_is_there_whole_and_in_order(
    spiel: FakeSession, reader: Reader
) -> None:
    first, use, last = (
        {
            "type": "text",
            "text": "Erst das Fundament.\n\n| Teil | Maß |\n| --- | --- |\n| Tor | 3 |",
        },
        {"type": "tool_use", "id": "a", "name": "Read", "input": {"file_path": "tor.gd"}},
        {"type": "text", "text": "Dann das Tor."},
    )
    spiel.answers({"type": "thinking", "thinking": "…"}, first, use, last)
    kinds = [kind for kind, _ in said(reader.latest())]
    assert kinds == ["sitzung", "schritte", "sitzung"]
    assert reader.latest().parts[0].text == first["text"]


def test_markup_in_a_text_arrives_as_it_was_written(spiel: FakeSession, reader: Reader) -> None:
    text = '<script>alert(1)</script> <img src=x onerror="alert(2)"> **fett**'
    spiel.user(text)
    spiel.says(text)
    assert said(reader.latest()) == [("du", text), ("sitzung", text)]


def test_what_the_user_wrote_keeps_every_character_wherever_he_wrote_it(
    spiel: FakeSession, reader: Reader
) -> None:
    text = "**Bitte**:\n- E:\\Projekte\\Mein Spiel\n- *.gd, __init__.py\n\n\n#34 zuerst"
    spiel.user(text)
    spiel.told(f"[Büro {SIGN}] {text}")
    assert said(reader.latest()) == [("du", text), ("du", text)]


def test_other_sessions_stay_out_of_the_talk(
    claude: FakeClaude, spiel: FakeSession, reader: Reader
) -> None:
    spiel.hears(claude.session("s-9", "Grafik"), "Das Bild ist fertig")
    spiel.sends("m", "Grafik", "Danke")
    spiel.says("Grafik ist fertig.")
    assert said(reader.latest()) == [("schritte", "1"), ("sitzung", "Grafik ist fertig.")]


def test_what_the_user_wrote_in_the_office_is_his_without_the_password(
    spiel: FakeSession, reader: Reader
) -> None:
    picture = with_enclosures("Sieh mal", ["C:\\Büro\\anhang\\1700000000000-ab12.png"])
    spiel.told(f"[Büro {SIGN}] Zuerst das Tor\n\n[Büro {SIGN}] Dann\n\ndie Tür")
    spiel.woken(f"[Büro {SIGN}] {picture}")
    spiel.told("Ein anderer Hook hat auch etwas zu sagen.")
    spiel.woken("Ein Befehl im Hintergrund ist fertig.")
    spiel.says(f"Du schriebst mit [Büro {SIGN}] davor.")
    page = reader.latest()
    assert said(page) == [
        ("du", "Zuerst das Tor"),
        ("du", "Dann\n\ndie Tür"),
        ("du", "Sieh mal"),
        ("sitzung", "Du schriebst mit [Büro] davor."),
    ]
    assert [part.count for part in page.parts] == [0, 0, 1, 0]
    assert len({part.id for part in page.parts}) == 4


def test_the_introduction_of_the_office_is_no_message(spiel: FakeSession, reader: Reader) -> None:
    """Ein fortgesetztes Gespräch erfährt das neue Kennwort über einen Hook (ADR 0003)."""
    spiel.told(introduction(SIGN))
    spiel.told(f"[Büro {SIGN}] Weiter mit dem Tor")
    assert said(reader.latest()) == [("du", "Weiter mit dem Tor")]


def test_an_answer_cut_off_by_escape_keeps_what_was_said(
    spiel: FakeSession, reader: Reader
) -> None:
    spiel.user("Erklär das Tor")
    spiel.says("Das Tor besteht aus")
    spiel.interrupted()
    spiel.user("Kürzer bitte")
    assert [kind for kind, _ in said(reader.latest())] == ["du", "sitzung", "abgebrochen", "du"]


def test_questions_and_failures_are_part_of_the_talk(spiel: FakeSession, reader: Reader) -> None:
    spiel.starts("f", "AskUserQuestion", questions=[{"question": "Rot oder weiß?"}])
    spiel.ends("f", "Rot")
    spiel.api_error("API Error: 529 Overloaded")
    assert said(reader.latest()) == [
        ("frage", "Rot oder weiß?"),
        ("fehler", "API Error: 529 Overloaded"),
    ]


def test_a_question_stands_there_whole_with_all_that_belong_to_it(
    spiel: FakeSession, reader: Reader
) -> None:
    long = "Soll der Leuchtturm rot werden?\n\n" + "Er steht weit draußen. " * 20 + "Was meinst du?"
    spiel.starts("f", "AskUserQuestion", questions=[{"question": long}, {"question": "Wie hoch?"}])
    spiel.starts("g", "AskUserQuestion", questions=[])
    assert said(reader.latest()) == [
        ("frage", f"{long}\n\nWie hoch?"),
        ("frage", "Hat eine Frage"),
    ]


def test_new_things_come_after_the_place_of_the_last_page(
    spiel: FakeSession, reader: Reader
) -> None:
    spiel.user("Bau ein Tor")
    page = reader.latest()
    assert reader.after(page.newer).parts == ()
    half = line(spiel.row("assistant", message={"id": "m", "content": "Fertig."}))
    spiel.write(half[:40])
    waiting = reader.after(page.newer)
    assert (waiting.parts, waiting.newer, waiting.afresh) == ((), page.newer, False)
    assert said(reader.latest()) == [("du", "Bau ein Tor")]
    spiel.write(half[40:])
    news = reader.after(page.newer)
    assert (said(news), news.afresh) == ([("sitzung", "Fertig.")], False)
    assert reader.after(news.newer).parts == ()
    assert reader.latest().parts == (*page.parts, *news.parts)


def test_a_long_transcript_is_read_piece_by_piece(spiel: FakeSession, reader: Reader) -> None:
    filler = "x" * 200_000
    for number in range(100):
        spiel.user(f"Frage {number}")
        spiel.starts(f"t-{number}", "Bash", command="dir")
        spiel.ends(f"t-{number}", filler)
        spiel.says(f"Antwort {number}")
    size = spiel.path.stat().st_size
    assert size > 20_000_000
    page = reader.latest()
    texts = [part.text for part in page.parts if part.text]
    assert texts[-1] == "Antwort 99"
    assert len(texts) >= ENOUGH
    assert reader.read < size / 4
    pages = [page]
    while pages[0].older:
        pages.insert(0, reader.before(pages[0].older))
    whole = [part for page in pages for part in page.parts]
    expected = [text for n in range(100) for text in (f"Frage {n}", f"Antwort {n}")]
    assert [part.text for part in whole if part.text] == expected
    assert sum(part.count for part in whole) == 100
    assert len({part.id for part in whole}) == len(whole)


@pytest.mark.parametrize("size", [600_000, 1_000_000, 2_500_000])
def test_no_request_reads_more_than_eight_megabytes(
    spiel: FakeSession, reader: Reader, size: int
) -> None:
    """Bildschirmfotos stehen als Ergebnis im Protokoll, je eine Zeile über `BITE`."""
    picture = "x" * size
    for number in range(30_000_000 // size):
        spiel.says(f"Bild {number}")
        spiel.starts(f"t-{number}", "Read", file_path="hafen.png")
        spiel.ends(f"t-{number}", picture)
    limit = 8 * 1024 * 1024
    page = reader.latest()
    texts = [part.text for part in page.parts if part.text]
    assert texts, "eine Seite, für die so viel gelesen wird, zeigt auch etwas"
    while page.older:
        assert reader.read <= limit
        reader.read = 0
        page = reader.before(page.older)
        texts = [part.text for part in page.parts if part.text] + texts
    assert reader.read <= limit
    assert texts == [f"Bild {number}" for number in range(30_000_000 // size)]


@pytest.mark.parametrize("bite", [150, 400, 1000, BITE])
def test_it_does_not_matter_where_a_piece_begins(
    spiel: FakeSession, reader: Reader, monkeypatch: pytest.MonkeyPatch, bite: int
) -> None:
    for number in range(20):
        spiel.user(f"Frage {number}")
        spiel.says("Antwort " * (number % 5 + 1))
    monkeypatch.setattr(transcript_talk, "BITE", bite)
    monkeypatch.setattr(talking, "MOST", 2000)
    page = reader.latest()
    parts = list(page.parts)
    while page.older:
        page = reader.before(page.older)
        parts = [*page.parts, *parts]
    assert [part.text for part in parts if part.kind.value == "du"] == [
        f"Frage {number}" for number in range(20)
    ]
    assert len(parts) == 40


def test_a_row_too_large_for_us_is_skipped(
    spiel: FakeSession, reader: Reader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transcript_talk, "BITE", 500)
    monkeypatch.setattr(transcript_talk, "LARGEST_BITE", 1000)
    monkeypatch.setattr(talking, "MOST", 1000)
    spiel.user("Davor")
    place = reader.latest().newer
    spiel.says("x" * 5000)
    spiel.user("Danach")
    newest = page = reader.latest()
    parts = said(page)
    while page.older:
        reader.read = 0
        page = reader.before(page.older)
        assert reader.read <= 1000
        parts = said(page) + parts
    assert parts == [("du", "Davor"), ("du", "Danach")]
    # Von vorn gelesen, käme man an dieser Zeile nie vorbei.
    stuck = reader.after(place)
    assert (stuck.parts, stuck.afresh) == ((), False)
    again = reader.after(stuck.newer)
    assert (again.parts, again.afresh) == (newest.parts, True)


def test_a_page_ends_even_if_nobody_said_anything_for_long(
    spiel: FakeSession, reader: Reader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(transcript_talk, "BITE", 1000)
    monkeypatch.setattr(talking, "MOST", 16_000)
    spiel.user("Räum auf")
    for number in range(100):
        spiel.starts(f"t-{number}", "Bash", command="dir")
        spiel.ends(f"t-{number}")
    page = reader.latest()
    [steps] = page.parts
    assert 0 < steps.count < 100
    assert page.older is not None
    pages = [page]
    while pages[0].older:
        pages.insert(0, reader.before(pages[0].older))
    assert pages[0].parts[0].text == "Räum auf"
    assert sum(part.count for page in pages for part in page.parts) == 100


def test_after_clear_the_old_talk_stands_above_the_new_one(
    claude: FakeClaude, spiel: FakeSession, reader: Reader
) -> None:
    spiel.user("Bau ein Tor")
    spiel.says("Steht.")
    place = reader.latest().newer
    spiel.clears("s-2")
    reader.sessions = ["s-weg", "s-1", "s-2"]
    page = reader.after(place)
    assert page.afresh
    assert said(page) == [("du", "Bau ein Tor"), ("sitzung", "Steht."), ("neubeginn", "")]
    spiel.user("Jetzt eine Tür")
    news = reader.after(page.newer)
    assert (said(news), news.afresh) == ([("du", "Jetzt eine Tür")], False)
    assert reader.latest().parts == (*page.parts, *news.parts)
    assert page.parts[-1].at is None


def test_a_full_page_of_the_new_talk_does_not_hide_the_old_one(
    spiel: FakeSession, reader: Reader
) -> None:
    spiel.user("Ganz früher")
    spiel.clears("s-2")
    reader.sessions = ["s-1", "s-2"]
    for number in range(ENOUGH):
        spiel.user(f"Frage {number}")
    page = reader.latest()
    assert page.parts[0].kind.value == "neubeginn"
    assert said(reader.before(page.older)) == [("du", "Ganz früher")]


def test_a_resumed_session_goes_on_where_it_was(spiel: FakeSession, reader: Reader) -> None:
    spiel.user("Bau ein Tor")
    spiel.quits()
    place = reader.latest().newer
    spiel.resumes()
    spiel.moves_to(WORKTREE)
    spiel.user("Weiter")
    assert said(reader.after(place)) == [("du", "Weiter")]
    assert said(reader.latest()) == [("du", "Bau ein Tor"), ("du", "Weiter")]


def test_without_a_transcript_there_is_nothing_to_read_yet(
    spiel: FakeSession, reader: Reader
) -> None:
    page = reader.latest()
    assert (page.parts, page.older) == ((), None)
    assert reader.after(page.newer).afresh is False
    spiel.user("Hallo")
    assert said(reader.after(page.newer)) == [("du", "Hallo")]


@pytest.mark.parametrize(
    "place", ["", "s-1", "s-1:", "s-1:-3", "s-1:1e3", "../../x:0", "s-9:0", "s-1:3", "s-1:99999"]
)
def test_a_place_that_no_longer_fits_begins_anew(
    spiel: FakeSession, reader: Reader, place: str
) -> None:
    spiel.user("Hallo")
    page = reader.after(place)
    assert (said(page), page.afresh) == ([("du", "Hallo")], True)


def test_above_an_unknown_place_there_is_nothing(spiel: FakeSession, reader: Reader) -> None:
    spiel.user("Hallo")
    page = reader.before("s-9:120")
    assert (page.parts, page.older) == ((), None)


def test_a_deleted_transcript_leaves_nothing_behind(spiel: FakeSession, reader: Reader) -> None:
    spiel.user("Hallo")
    place = reader.latest().newer
    spiel.path.unlink()
    page = reader.after(place)
    assert (page.parts, page.afresh, page.newer) == ((), True, "s-1:0")
