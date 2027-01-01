"""Ein Token in der echten Anmeldeinformationsverwaltung, unter einem eigenen Namen."""

from collections.abc import Iterator
from uuid import uuid4

import pytest

from officorama.git.adapters.windows_keyring import WindowsKeyring
from officorama.git.domain.refusals import KeyringError

pytestmark = pytest.mark.windows

NAS = "http://nas.example:3000/git"


@pytest.fixture
def keyring() -> Iterator[WindowsKeyring]:
    keyring = WindowsKeyring(f"Officorama-Test-{uuid4().hex}")
    yield keyring
    for server in (NAS, "https://anderswo.example"):
        keyring.forget(server)


def test_a_token_is_kept_replaced_and_forgotten(keyring: WindowsKeyring) -> None:
    assert keyring.read(NAS) is None
    keyring.keep(NAS, "erfunden-1")
    keyring.keep(NAS, "erfunden-2")
    assert keyring.read(NAS) == "erfunden-2"
    assert keyring.read("https://anderswo.example") is None
    for _ in range(2):  # Ein zweites Mal ändert nichts.
        keyring.forget(NAS)
        assert keyring.read(NAS) is None


def test_the_longest_token_we_take_fits(keyring: WindowsKeyring) -> None:
    keyring.keep(NAS, "x" * 512)
    assert keyring.read(NAS) == "x" * 512


def test_what_windows_refuses_names_no_token(keyring: WindowsKeyring) -> None:
    with pytest.raises(KeyringError) as caught:
        keyring.keep(NAS, "geheim" * 1000)
    assert "geheim" not in repr(caught.value)
