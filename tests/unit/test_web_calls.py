"""Eine Verbindung nach außen, gegen einen echten Server auf diesem Rechner."""

import socket
import ssl
from datetime import timedelta
from email.message import Message
from typing import Any

import pytest

from officorama.git.adapters import web_calls
from officorama.git.adapters.web_calls import LONGEST_REST, REST, Line, limited
from officorama.git.domain.refusals import ForgeError, LimitError
from tests.unit.forge import NOON, TOKEN, Asked, Reply, serving
from tests.unit.language import said

SECRET = {"Authorization": f"token {TOKEN}"}


def line(server: str, **more: Any) -> Line:
    return Line(server, SECRET, lambda: NOON, **more)


def trouble(caught: pytest.ExceptionInfo[ForgeError]) -> str:
    """Was der Nutzer liest. Das Token steht nirgends, auch nicht in dem, was daran hängt."""
    assert TOKEN not in repr(caught.value)
    assert TOKEN not in str(caught.getrepr(style="native"))
    return said(caught.value.why)


def test_one_connection_for_all_questions_and_nothing_about_him() -> None:
    with serving(Reply({"a": 1})) as server, line(server.address) as open_line:
        assert open_line.get("/eins").json() == {"a": 1}
        assert open_line.post("/zwei", {"b": 2}).status == 200
    first, second = server.asked
    assert (first.method, first.path, second.method, second.body) == (
        "GET",
        "/eins",
        "POST",
        {"b": 2},
    )
    assert first.headers["Authorization"] == f"token {TOKEN}"
    assert set(first.headers) == {
        "Host",
        "Accept-Encoding",
        "User-Agent",
        "Accept",
        "Authorization",
    }
    assert first.headers["User-Agent"] == "Officorama"


def test_a_server_may_close_between_two_questions() -> None:
    with (
        serving(Reply({}, hangs_up=True)) as server,
        line(server.address) as open_line,
    ):
        assert [open_line.get("/").status for _ in range(3)] == [200] * 3
    assert len(server.asked) == 3


def test_a_server_may_say_that_it_closes() -> None:
    with (
        serving(Reply({}, headers={"Connection": "close"})) as server,
        line(server.address) as open_line,
    ):
        assert [open_line.get("/").status for _ in range(2)] == [200] * 2


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
def test_the_token_never_goes_to_another_server(status: int) -> None:
    with serving(Reply({})) as other:
        away = Reply(status=status, headers={"Location": f"{other.address}/hafen/mond"})
        with serving(away) as server, line(server.address) as open_line:
            with pytest.raises(ForgeError) as caught:
                open_line.get("/hafen/mond")
            assert f"{server.host} leitet auf {other.address} um" in trouble(caught)
            with pytest.raises(ForgeError) as caught:
                open_line.post("/hafen/mond", {})
            assert other.address in trouble(caught)
    assert other.asked == []


@pytest.mark.parametrize(
    "goal", ["https://{host}/x", "//boese.example/x", "ftp://{host}/x", "mailto:x"]
)
def test_another_scheme_is_another_server(goal: str) -> None:
    def away(_: Asked) -> Reply:
        return Reply(status=302, headers={"Location": goal.format(host=server.host)})

    with serving(away) as server, line(server.address) as open_line:
        with pytest.raises(ForgeError) as caught:
            open_line.get("/")
        assert "Dorthin schickt das Büro nichts" in trouble(caught)
    assert len(server.asked) == 1


def test_on_the_same_server_it_follows() -> None:
    def moved(asked: Asked) -> Reply:
        if asked.path == "/alt?a=1":
            return Reply(status=301, headers={"Location": "/neu ort?a=1&b= 2"})
        return Reply({"path": asked.path})

    with serving(moved) as server, line(server.address) as open_line:
        assert open_line.get("/alt?a=1").json() == {"path": "/neu%20ort?a=1&b=%202"}


def test_it_does_not_run_in_circles() -> None:
    round_ = Reply(status=302, headers={"Location": "/"})
    with serving(round_) as server, line(server.address) as open_line:
        with pytest.raises(ForgeError) as caught:
            open_line.get("/")
        assert "immer weiter" in trouble(caught)
        assert len(server.asked) == 3
        with pytest.raises(ForgeError) as caught:
            open_line.post("/", {})
        assert "immer weiter" in trouble(caught)
    assert len(server.asked) == 4, "eine Frage mit Inhalt geht nur einmal hinaus"


def test_a_goal_that_is_no_address() -> None:
    with (
        serving(Reply(status=302, headers={"Location": "http://[x/"})) as server,
        line(server.address) as open_line,
        pytest.raises(ForgeError) as caught,
    ):
        open_line.get("/")
    assert "nicht zu verstehen" in trouble(caught)


def test_without_a_network() -> None:
    with socket.create_server(("127.0.0.1", 0)) as free:
        port = free.getsockname()[1]
    with line(f"http://127.0.0.1:{port}") as open_line, pytest.raises(ForgeError) as caught:
        open_line.get("/")
    assert trouble(caught) == (
        f"127.0.0.1:{port} ist gerade nicht zu erreichen. Alles andere geht weiter."
    )


def test_a_server_that_says_nothing() -> None:
    with (
        socket.create_server(("127.0.0.1", 0)) as silent,
        line(f"http://127.0.0.1:{silent.getsockname()[1]}", patience=0.05) as open_line,
        pytest.raises(ForgeError) as caught,
    ):
        open_line.get("/")
    assert "antwortet zu langsam" in trouble(caught)


def test_all_questions_together_have_an_end() -> None:
    with (
        serving(Reply({})) as server,
        line(server.address, together=0) as open_line,
        pytest.raises(ForgeError) as caught,
    ):
        open_line.get("/")
    assert "antwortet zu langsam" in trouble(caught)
    assert server.asked == []


def test_an_answer_that_never_ends(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(web_calls, "LARGEST", 10)
    with (
        serving(Reply(raw=b"x" * 100)) as server,
        line(server.address) as open_line,
        pytest.raises(ForgeError) as caught,
    ):
        open_line.get("/")
    assert "nicht zu verstehen" in trouble(caught)


def test_an_answer_that_is_no_json() -> None:
    with (
        serving(Reply(raw=b"<html>")) as server,
        line(server.address) as open_line,
        pytest.raises(ForgeError) as caught,
    ):
        open_line.get("/").json()
    assert "nicht zu verstehen" in trouble(caught)


class _Distrustful(ssl.SSLContext):
    def wrap_socket(self, *_: object, **__: object) -> ssl.SSLSocket:
        raise ssl.SSLCertVerificationError


def test_a_certificate_nobody_here_trusts() -> None:
    with serving(Reply({})) as server:
        address = server.address.replace("http:", "https:")
        trust = _Distrustful(ssl.PROTOCOL_TLS_CLIENT)
        with line(address, trust=trust) as open_line, pytest.raises(ForgeError) as caught:
            open_line.get("/")
        assert "Zertifikat" in trouble(caught)
        # Und einer, der gar kein TLS spricht, bekommt nichts Lesbares.
        with line(address, patience=2) as open_line, pytest.raises(ForgeError):
            open_line.get("/")
    assert server.asked == []


@pytest.mark.parametrize(
    ("status", "headers"),
    [(429, {}), (403, {"X-RateLimit-Remaining": "0"}), (403, {"Retry-After": "600"})],
)
def test_a_limit_names_when_it_goes_on(status: int, headers: dict[str, str]) -> None:
    with (
        serving(Reply(status=status, headers=headers)) as server,
        line(server.address) as open_line,
        pytest.raises(LimitError) as caught,
    ):
        open_line.get("/")
    minutes = 10 if "Retry-After" in headers else 15
    assert caught.value.until == NOON + timedelta(minutes=minutes)
    assert f"bis 12:{minutes} Uhr" in trouble(caught)


def test_a_plain_refusal_is_no_limit() -> None:
    with serving(Reply(status=403)) as server, line(server.address) as open_line:
        assert open_line.get("/").status == 403


@pytest.mark.parametrize(
    ("headers", "rest"),
    [
        ({}, REST),
        ({"Retry-After": "1"}, timedelta(minutes=2)),
        ({"Retry-After": "9" * 30}, LONGEST_REST),
        ({"Retry-After": "Tue, 29 Dec 2026 12:30:00 GMT"}, timedelta(minutes=30)),
        ({"Retry-After": "bald"}, REST),
        ({"X-RateLimit-Reset": str(int(NOON.timestamp()) + 1200)}, timedelta(minutes=20)),
        ({"X-RateLimit-Reset": "0"}, timedelta(minutes=2)),
        ({"X-RateLimit-Reset": "9" * 40}, REST),
        ({"X-RateLimit-Reset": "nie"}, REST),
    ],
)
def test_how_long_it_rests(headers: dict[str, str], rest: timedelta) -> None:
    given = Message()
    for name, value in headers.items():
        given[name] = value
    assert limited(given, "x", NOON).until == NOON + rest
