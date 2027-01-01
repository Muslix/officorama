"""Sonderfälle beim Zuordnen von Nachrichten; das Übliche prüft `test_tally.py` an Protokollen."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from hypothesis import given
from hypothesis import strategies as st

from officorama.sitzungen.domain.session import Session
from officorama.verlauf.domain.directory import Directory
from officorama.verlauf.domain.messages import Received, Sent, messages
from officorama.verlauf.domain.period import Period
from tests.claude import FakeClaude

NOON = datetime(2026, 12, 28, 12, tzinfo=UTC)


DAY = Period(NOON, NOON + timedelta(days=1))


def at(seconds: float) -> datetime:
    return NOON + timedelta(seconds=seconds)


def test_the_name_from_a_message_counts_when_the_list_knows_none() -> None:
    directory = Directory()
    directory.titled("s-1", "Baut das Tor", chosen=False)
    sent = [Sent(at(0), "s-1", "uds:x", "Fertig"), Sent(at(9), "s-1", "uds:x", "Noch etwas")]
    received = [Received(at(1), "s-2", "Spiel", "uds:a", "Fertig")]
    found = messages(sent, received, directory, DAY)
    assert [(each.sender, each.recipient) for each in found] == [
        ("Spiel", "s-2"),
        ("Spiel", "unbekannt"),
    ]


def test_an_address_someone_wrote_from_has_a_name() -> None:
    received = [Received(at(0), "s-1", "Weg", "uds:PIPE\\w", "Bin gleich weg")]
    sent = [Sent(at(5), "s-1", "uds:pipe\\W", "Zu spät")]
    found = messages(sent, received, Directory(), DAY)
    assert [(each.sender, each.recipient) for each in found] == [("Weg", "s-1"), ("s-1", "Weg")]


def test_a_message_without_a_sender() -> None:
    [found] = messages([], [Received(at(0), "s-1", "", "", "Wer war das?")], Directory(), DAY)
    assert (found.sender, found.recipient) == ("unbekannt", "s-1")


def test_two_with_the_same_name_are_nobody_in_particular() -> None:
    directory = Directory()
    for session in ("s-1", "s-2"):
        directory.titled(session, "Grafik", chosen=True)
    assert directory.meant("Grafik") is None
    assert directory.recipient("Grafik") == "Grafik"


def test_the_list_of_sessions_knows_names_best(tmp_path: Path) -> None:
    claude = FakeClaude(tmp_path)
    claude.session("s-1", "Spiel")
    claude.session("abcdefgh-1", "")
    [nameless, spiel] = claude.running()
    directory = Directory([nameless, spiel, replace(spiel, id="s-2", name="Ohne", address=None)])
    assert directory.name("s-2") == "Ohne"
    directory.titled("s-1", "Alter Titel", chosen=True)
    directory.titled("abcdefgh-1", "Vom Nutzer benannt", chosen=True)
    assert directory.name("s-1") == "Spiel"
    assert directory.name("abcdefgh-1") == "Vom Nutzer benannt"
    assert directory.name("ijklmnop-1") == "ijklmnop"


def received(second: float, session: str, sender: str, text: str) -> Received:
    return Received(at(second), session, sender, f"uds:{sender}", text)


def test_the_same_word_from_a_neighbour_is_another_message() -> None:
    """„Danke“ ging an den Nachbarn und kam von ihm: Das sind zwei Nachrichten."""
    sent = [Sent(at(0), "s-1", "Nachbar", "Danke"), Sent(at(1), "s-1", "uds:nachbar", "Danke")]
    arrived = [received(5, "s-2", "Nachbar", "Danke")]
    found = messages(sent, arrived, Directory(), DAY)
    assert [(each.sender, each.recipient) for each in found] == [
        ("s-1", "Nachbar"),
        ("s-1", "Nachbar"),
        ("Nachbar", "s-2"),
    ]


def test_two_sessions_say_the_same() -> None:
    """Wer es war, sagt der Name, den die übrigen Nachrichten verraten; sonst zählt die Zeit."""
    sent = [
        Sent(at(0), "s-1", "Tester", "Das Tor ist fertig"),
        Sent(at(10), "s-1", "Tester", "Ok"),
        Sent(at(20), "s-2", "Tester", "Ok"),
    ]
    arrived = [
        received(1, "s-3", "Spiel", "Das Tor ist fertig"),
        received(30, "s-3", "Grafik", "Ok"),
        received(31, "s-3", "Spiel", "Ok"),
    ]
    found = messages(sent, arrived, Directory(), DAY)
    assert [(each.sender, each.text) for each in found] == [
        ("Spiel", "Das Tor ist fertig"),
        ("Spiel", "Ok"),
        ("s-2", "Ok"),
    ]


def test_a_message_that_arrives_before_its_line_is_written() -> None:
    sent = [Sent(at(2), "s-1", "Grafik", "Fertig")]
    assert len(messages(sent, [received(1, "s-2", "Spiel", "Fertig")], Directory(), DAY)) == 1
    early = received(-10, "s-2", "Spiel", "Fertig")
    assert len(messages(sent, [early], Directory(), Period(at(-60), at(60)))) == 2


def test_the_same_word_days_later_needs_a_name() -> None:
    sent = [Sent(at(0), "s-1", "Weg", "Ok"), Sent(at(0), "s-2", "Weg", "Ok")]
    week = Period(NOON, NOON + timedelta(days=7))
    for days, expected in ((0.9, 2), (1.1, 3)):
        late = received(days * 24 * 3600, "s-3", "Spiel", "Ok")
        assert len(messages(sent, [late], Directory(), week)) == expected


def test_a_message_without_text_is_not_the_one_before() -> None:
    sent = [Sent(at(0), "s-1", "Grafik", "Fertig")]
    assert len(messages(sent, [received(1, "s-2", "Nachbar", " ")], Directory(), DAY)) == 2


NAMES = ["Spiel", "Grafik", "Nachbar"]
SESSIONS = ["s-1", "s-2", "s-3"]
TEXTS = ["Ok", "Danke", "Das Tor ist fertig", "Spiel sagt: Ok"]
SECONDS = st.integers(0, 3 * 24 * 3600)
SENT = st.builds(
    Sent,
    SECONDS.map(at),
    st.sampled_from(SESSIONS),
    st.sampled_from([*NAMES, *(f"uds:{name}" for name in NAMES), "*"]),
    st.sampled_from(TEXTS),
)
RECEIVED = st.builds(
    received,
    SECONDS,
    st.sampled_from(SESSIONS),
    st.sampled_from(NAMES),
    st.sampled_from(TEXTS),
)
LISTED = st.lists(
    st.builds(
        Session,
        id=st.sampled_from([*SESSIONS, "s-neu"]),
        pid=st.just(7),
        started=st.none(),
        name=st.sampled_from(NAMES),
        folder=st.just(""),
        status=st.none(),
        address=st.sampled_from(NAMES),
        updated_ms=st.just(0),
    )
)


@given(st.lists(SENT, max_size=8), st.lists(RECEIVED, max_size=8), LISTED)
def test_who_is_listed_now_changes_names_but_never_the_number(
    sent: list[Sent], arrived: list[Received], listed: list[Session]
) -> None:
    period = Period(NOON, NOON + timedelta(days=2))
    now, later = (messages(sent, arrived, Directory(each), period) for each in (listed, []))
    assert [(each.at, each.text) for each in now] == [(each.at, each.text) for each in later]
    assert len(now) >= sum(each.at in period for each in sent)
