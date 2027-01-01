import pytest

from officorama.sitzungen.domain.contacts import Contacts
from officorama.sitzungen.domain.session import Session, Status

PIPE = "\\\\.\\pipe\\LOCAL\\cc-msg-"


def session(identifier: str, name: str, address: str | None = None) -> Session:
    return Session(identifier, 7, None, name, "", Status.BUSY, address, 0)


RUNNING = [
    session("s-1", "Spiel", PIPE + "1"),
    session("s-2", "Weiter an der Grafik", PIPE + "2"),
    session("s-3", "Tester", PIPE + "3"),
    session("s-4", "Tester"),
]


@pytest.mark.parametrize(
    ("to", "recipient"),
    [
        ("Weiter an der Grafik", "s-2"),
        (" weiter an der grafik ", "s-2"),
        (f"uds:{PIPE}2", "s-2"),
        (f"{PIPE}3".upper(), "s-3"),
        ("Tester", None),  # Zwei heißen so: Lieber geht niemand los als der Falsche.
        ("*", None),
        ("Niemand", None),
        ("", None),
        (f"uds:{PIPE}9", None),
        ("Spiel", None),  # der Absender selbst
    ],
)
def test_who_is_meant(to: str, recipient: str | None) -> None:
    assert Contacts().recipient(to, "s-1", RUNNING) == recipient


def test_the_same_session_in_two_terminals_is_one_recipient() -> None:
    twice = [*RUNNING[:2], session("s-2", "Weiter an der Grafik", PIPE + "zweites")]
    assert Contacts().recipient("Weiter an der Grafik", "s-1", twice) == "s-2"


def test_an_address_stands_for_the_last_known_name() -> None:
    contacts = Contacts()
    contacts.learn(PIPE + "2", "Grafik")
    contacts.learn(None, "Niemand")
    assert contacts.name_of(f"uds:{PIPE}2".upper().replace("UDS:", "uds:")) == "Grafik"
    assert contacts.name_of("Spiel") == "Spiel"
    assert contacts.name_of(f"uds:{PIPE}9") == f"uds:{PIPE}9"


def test_an_old_address_leads_to_the_session_that_now_has_the_name() -> None:
    contacts = Contacts()
    contacts.learn(f"uds:{PIPE}alt", "Weiter an der Grafik")
    contacts.learn(f"uds:{PIPE}leer", "")
    assert contacts.recipient(f"uds:{PIPE}alt", "s-1", RUNNING) == "s-2"
    assert contacts.recipient(f"uds:{PIPE}leer", "s-1", RUNNING) is None
