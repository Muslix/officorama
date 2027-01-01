"""ADR 0002: Nur die eigene Seite auf diesem Rechner kommt durch."""

import pytest
from fastapi.testclient import TestClient
from starlette.applications import Starlette

from officorama.buero.adapters.not_connected import not_connected
from officorama.buero.application.building import Building
from officorama.main import create_app
from officorama.shared.language import Language, speaking
from officorama.shared.protection import TOKEN_HEADER, Protection, new_token
from tests.unit.offices import NOON

OWN = "http://127.0.0.1:8787"
TOKEN = "nur-die-eigene-seite"  # noqa: S105


@pytest.fixture
def client() -> TestClient:
    building = Building(not_connected(), lambda: NOON)
    return TestClient(create_app(building, 8787, TOKEN, lambda: None), base_url=OWN)


@pytest.mark.parametrize("host", ["127.0.0.1:8787", "localhost:8787"])
def test_the_own_address_is_let_in(client: TestClient, host: str) -> None:
    assert client.get("/health", headers={"Host": host}).status_code == 200


@pytest.mark.parametrize(
    "host",
    [
        "boese.example",
        "boese.example:8787",
        "127.0.0.1",
        "127.0.0.1:80",
        "localhost.x:8787",
        "",
    ],
)
@pytest.mark.parametrize("path", ["/", "/health", "/api/stand", "/api/strom", "/static/app.mjs"])
def test_a_foreign_host_gets_403_everywhere(client: TestClient, host: str, path: str) -> None:
    answer = client.get(path, headers={"Host": host})
    assert answer.status_code == 403
    assert "Officorama" not in answer.text


def test_two_hosts_are_one_too_many(client: TestClient) -> None:
    headers = [("Host", "127.0.0.1:8787"), ("Host", "boese.example")]
    assert client.get("/health", headers=headers).status_code == 403


@pytest.mark.parametrize("method", ["POST", "PUT", "PATCH", "DELETE", "OPTIONS"])
@pytest.mark.parametrize(
    "headers",
    [
        {},
        {"Origin": OWN},
        {TOKEN_HEADER: TOKEN},
        {"Origin": OWN, TOKEN_HEADER: "falsch"},
        {"Origin": OWN, TOKEN_HEADER: "ä".encode()},
        {"Origin": "null", TOKEN_HEADER: TOKEN},
        {"Origin": "http://boese.example", TOKEN_HEADER: TOKEN},
        {"Origin": "http://127.0.0.1:9999", TOKEN_HEADER: TOKEN},
        {"Origin": "http://localhost:8787", TOKEN_HEADER: TOKEN},
        {"Origin": "https://127.0.0.1:8787", TOKEN_HEADER: TOKEN},
    ],
)
def test_nothing_is_triggered_without_the_own_origin_and_token(
    client: TestClient, method: str, headers: dict[str, str]
) -> None:
    assert client.request(method, "/api/stand", headers=headers).status_code == 403


def test_the_own_page_gets_past_the_protection(client: TestClient) -> None:
    # 405 kommt vom Verteiler dahinter: Eine Aktion gibt es noch nicht.
    headers = {"Origin": OWN, TOKEN_HEADER: TOKEN}
    assert client.post("/api/stand", headers=headers).status_code == 405


def test_the_token_is_in_the_page_only_and_new_every_time(client: TestClient) -> None:
    page = client.get("/").text
    assert f'<meta name="kennzeichen" content="{TOKEN}">' in page
    assert "{{" not in page
    assert TOKEN not in client.get("/api/stand").text
    assert new_token() != new_token()
    assert len(new_token()) >= 40


@pytest.mark.parametrize("path", ["/", "/api/stand", "/static/app.mjs", "/fehlt"])
def test_every_answer_is_locked_down(client: TestClient, path: str) -> None:
    headers = client.get(path).headers
    assert headers["Content-Security-Policy"].startswith("default-src 'self';")
    assert "unsafe" not in headers["Content-Security-Policy"]
    assert headers["X-Content-Type-Options"] == "nosniff"
    assert headers["Cache-Control"] == "no-store"
    assert "Access-Control-Allow-Origin" not in headers


@pytest.mark.parametrize(
    ("language", "said"),
    [
        (
            Language.GERMAN,
            (
                "Nur auf diesem Rechner erreichbar.",
                "Nur die eigene Seite darf etwas auslösen.",
                "Kennzeichen fehlt oder ist veraltet. Bitte die Seite neu laden.",
            ),
        ),
        (
            Language.ENGLISH,
            (
                "Available only on this computer.",
                "Only the office's own page may do this.",
                "The page's token is missing or out of date. Please reload the page.",
            ),
        ),
    ],
)
def test_it_refuses_in_the_language_of_the_surface(
    language: Language, said: tuple[str, ...]
) -> None:
    protected = Protection(Starlette(), 8787, TOKEN, speaking(language))
    client = TestClient(protected, base_url=OWN)
    answers = (
        client.get("/", headers={"Host": "boese.example"}),
        client.post("/", headers={"Origin": "null"}),
        client.post("/", headers={"Origin": OWN}),
    )
    assert tuple(answer.text for answer in answers) == said
