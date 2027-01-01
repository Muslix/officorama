"""Der ganze Text zu einer Kennung aus dem Stand."""

from dataclasses import replace
from datetime import timedelta

from officorama.buero.domain.events import Message
from officorama.buero.domain.readings import MESSAGES_KEPT, Checkout, Office
from officorama.buero.domain.state import Readings, State, assemble
from officorama.buero.domain.texts import whole_text
from officorama.git.domain.repository import Commit, Repository, Worktree
from officorama.steuerung.domain.post import Letter
from tests.unit.offices import NOON, person

LONG = "Erst der Kran.\n\n- dann die Kiste\n" * 60


def message(text: str = LONG, minute: int = 0) -> Message:
    return Message("hafen", NOON + timedelta(minutes=minute), "p2", "p1", text)


def state() -> State:
    commit = Commit("c0ffee", NOON, LONG, worktree="D:\\Hafen")
    git = Repository(NOON, worktrees=(Worktree("D:\\Hafen", main=True),), commits=(commit,))
    someone = person(
        "p1", messages=(message(),), letters=(Letter("7", LONG, NOON),), folder="D:\\Hafen"
    )
    readings = Readings(
        offices=(Office("leer", "Leer", "D:\\Leer"), Office("hafen", "Hafen", "D:\\Hafen")),
        people=(person("p2"), someone),
        checkouts={"hafen": Checkout(git)},
    )
    found = assemble(NOON, readings, ())
    [_, office] = found.offices
    # Wem ein Commit gehört, klären andere Tests.
    members = (office.members[0], replace(office.members[1], commits=(commit,)))
    return replace(found, offices=(found.offices[0], replace(office, members=members)))


def test_messages_letters_and_commits_are_found_whole() -> None:
    for known in (message().id, "7", "c0ffee"):
        assert whole_text(state(), "p1", known) == LONG


def test_what_somebody_else_wrote_or_nobody_knows_is_not_found() -> None:
    assert whole_text(state(), "p1", "8") is None
    assert whole_text(state(), "p2", "7") is None
    assert whole_text(state(), "p3", "7") is None


def test_a_message_keeps_its_name_and_shares_it_with_no_other() -> None:
    others = [message(minute=each) for each in range(MESSAGES_KEPT)] + [message("Kurz")]
    assert len({each.id for each in others}) == len(others)
    assert message().id == message().id
    assert message("Los \ud83d").id != message("Los \ufffd").id
