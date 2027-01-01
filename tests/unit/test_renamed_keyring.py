"""Tokens von vor der Umbenennung gelten weiter (ADR 0085). Gegen Windows: `tests/windows`."""

import pytest

from officorama.git.application.passing_keyring import PassingKeyring
from officorama.git.application.renamed_keyring import RenamedKeyring
from officorama.git.domain.refusals import KeyringError
from officorama.shared.language import sentence

NAS = "http://nas.example:3000/git"


class Vault(PassingKeyring):
    """Löscht nichts, sobald `stuck`."""

    stuck = False

    def forget(self, server: str) -> None:
        if self.stuck:
            raise KeyringError(sentence("forge.keyring", code="5"))
        super().forget(server)


@pytest.fixture
def vaults() -> tuple[Vault, Vault]:
    """Der neue Name und der von früher, darin schon ein Token."""
    new, before = Vault(), Vault()
    before.keep(NAS, "alt")
    return new, before


def test_a_token_from_before_is_still_found(vaults: tuple[Vault, Vault]) -> None:
    new, _ = vaults
    keyring = RenamedKeyring(*vaults)
    assert keyring.read(NAS) == "alt"
    assert keyring.read("https://anderswo.example") is None
    assert new.read(NAS) is None  # Gelesen heißt nicht umgezogen.


def test_a_new_token_goes_under_the_new_name_and_counts(vaults: tuple[Vault, Vault]) -> None:
    new, before = vaults
    keyring = RenamedKeyring(new, before)
    keyring.keep(NAS, "neu")
    assert (keyring.read(NAS), new.read(NAS), before.read(NAS)) == ("neu", "neu", "alt")


def test_disconnecting_forgets_both(vaults: tuple[Vault, Vault]) -> None:
    keyring = RenamedKeyring(*vaults)
    keyring.keep(NAS, "neu")
    for _ in range(2):  # Ein zweites Mal ändert nichts.
        keyring.forget(NAS)
        assert [each.read(NAS) for each in (keyring, *vaults)] == [None] * 3


@pytest.mark.parametrize("stuck", [0, 1])
def test_half_forgotten_never_brings_the_old_token_back(
    vaults: tuple[Vault, Vault], stuck: int
) -> None:
    keyring = RenamedKeyring(*vaults)
    keyring.keep(NAS, "neu")
    vaults[stuck].stuck = True
    with pytest.raises(KeyringError):
        keyring.forget(NAS)
    assert keyring.read(NAS) == "neu"
    vaults[stuck].stuck = False
    keyring.forget(NAS)
    assert keyring.read(NAS) is None
