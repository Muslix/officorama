"""Welcher Server hinter `origin` steckt. Ein Fehler hier schickte das Token an den falschen."""

import pytest
from hypothesis import given
from hypothesis import strategies as st

from officorama.git.domain.remote import Service, is_token, remote_of

HARBOUR = "https://git.hafen.example"


@pytest.mark.parametrize(
    "origin",
    [
        "https://github.com/hafen/mondhafen.git",
        "https://github.com/hafen/mondhafen",
        "https://github.com/hafen/mondhafen/",
        "https://jemand:geheim@github.com/hafen/mondhafen.git",
        "http://www.github.com/hafen/mondhafen",
        "git@github.com:hafen/mondhafen.git",
        "github.com:hafen/mondhafen.git\n",
        "ssh://git@ssh.github.com:443/hafen/mondhafen.git",
        "git+ssh://git@GitHub.com/hafen/mondhafen",
    ],
)
def test_every_way_to_write_github(origin: str) -> None:
    remote = remote_of(origin)
    assert remote
    assert (remote.service, remote.page, remote.certain) == (
        Service.GITHUB,
        "https://github.com/hafen/mondhafen",
        True,
    )


@pytest.mark.parametrize(
    ("origin", "server", "certain"),
    [
        (f"{HARBOUR}/hafen/mond.git", HARBOUR, True),
        ("HTTPS://Git.Hafen.example:443/hafen/mond", HARBOUR, True),
        ("http://nas:3000/hafen/mond.git", "http://nas:3000", True),
        ("http://nas:80/hafen/mond.git", "http://nas", True),
        ("http://192.168.1.5:3000/git/hafen/mond", "http://192.168.1.5:3000/git", True),
        ("http://[fd00::5]:3000/hafen/mond", "http://[fd00::5]:3000", True),
        ("git@nas:hafen/mond.git", "https://nas", False),
        ("ssh://git@nas:2222/hafen/mond.git", "https://nas", False),
        ("ssh://git@[fd00::5]:22/hafen/mond.git", "https://[fd00::5]", False),
        ("git@[fd00::5]:hafen/mond.git", "https://[fd00::5]", False),
        ("ssh://git@nas/srv/hafen/mond.git", "https://nas", False),
    ],
)
def test_every_other_server_counts_as_forgejo(origin: str, server: str, certain: bool) -> None:
    remote = remote_of(origin)
    assert remote
    assert (remote.service, remote.server, remote.certain) == (Service.FORGEJO, server, certain)
    assert (remote.owner, remote.name, remote.page) == ("hafen", "mond", f"{server}/hafen/mond")
    assert remote.encrypted is server.startswith("https")


@pytest.mark.parametrize(
    "origin",
    [
        "",
        "D:\\Spiele\\Mondhafen",
        "D:/Spiele/Mondhafen",
        "/srv/git/mondhafen.git",
        "../mondhafen",
        "file:///srv/git/mondhafen.git",
        "https://github.com/mondhafen",
        "https://nas:viel/hafen/mond",
        "ssh:///hafen/mond",
        "https://nas/hafen/..",
        "https://nas/hafen/mond?x=1/..",
        "https://nas/hafen/m%0dond",
        "git@ein host:hafen/mond",
        "https://[kaputt/hafen/mond",
    ],
)
def test_a_folder_or_nonsense_is_no_server(origin: str) -> None:
    found = remote_of(origin)
    assert found is None or "?" in origin


@given(st.text(max_size=80))
def test_no_text_makes_it_fail(origin: str) -> None:
    remote_of(origin)


@given(st.text(alphabet=st.characters(min_codepoint=33, max_codepoint=126), max_size=40))
def test_nothing_before_the_at_sign_comes_along(secret: str) -> None:
    remote = remote_of(f"https://x:{secret}GEHEIM@nas/hafen/mond")
    assert remote is None or "GEHEIM" not in repr(remote)


def test_only_the_address_from_origin_can_be_confirmed() -> None:
    remote = remote_of("https://nas:3000/hafen/mond")
    assert remote
    assert remote.on("https://nas:3000/") == remote
    for other in (
        "https://nas",
        "http://nas:3000",
        "https://nas:3000/git",
        "https://nas:3000@boese.example",
        "https://boese.example",
        "",
    ):
        assert remote.on(other) is None, other


def test_behind_ssh_scheme_and_port_are_his_to_say_but_not_the_host() -> None:
    remote = remote_of("git@nas:hafen/mond.git")
    assert remote
    there = remote.on("http://nas:3000/git/")
    assert there
    assert (there.server, there.page) == ("http://nas:3000/git", "http://nas:3000/git/hafen/mond")
    for other in (
        "http://nas.boese.example",
        "http://nas@boese.example",
        "http://ich:wort@nas",
        "http://nas/?a",
        "http://nas/#a",
        "http://nas/..",
        "http://nas:zahl",
        "ftp://nas",
    ):
        assert remote.on(other) is None, other


def test_a_token_fits_into_one_header_line() -> None:
    assert is_token("a1b2")
    for bad in ("", "a b", "a\r\nHost: x", "ä", "a" * 513):
        assert not is_token(bad)


def test_the_page_that_opens_a_pull_request() -> None:
    github, forgejo = remote_of("git@github.com:hafen/mond.git"), remote_of(f"{HARBOUR}/a/b")
    assert github
    assert forgejo
    page = "https://github.com/hafen/mond/compare/main...karte-1/kr%C3%A4ne%231?expand=1"
    assert github.compare("main", "karte-1/kräne#1") == page
    assert forgejo.compare("master", "kran") == f"{HARBOUR}/a/b/compare/master...kran"
