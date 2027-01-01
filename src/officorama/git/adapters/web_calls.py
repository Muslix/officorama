"""Fragt einen Dienst im Netz: nur diesen einen, und das Token geht an niemanden sonst.

Kein Proxy, kein Cookie, kein Zwischenspeicher. Leitet der Server auf eine andere Adresse um, ist
Schluss, bevor dort jemand etwas von uns hört. Was hier schiefgeht, nennt nie, womit wir uns
angemeldet haben.
"""

import json
import ssl
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from email.message import Message
from email.utils import parsedate_to_datetime
from http.client import HTTPConnection, HTTPException, HTTPResponse, HTTPSConnection
from urllib.parse import SplitResult, quote, urljoin, urlsplit

from officorama.git.domain.refusals import ForgeError, LimitError
from officorama.shared.language import sentence

PATIENCE = 10.0
"""Sekunden, die der Server für jeden Schritt hat."""
TOGETHER = 45.0
"""Sekunden für alle Fragen zu einem Projekt."""
MOST_TURNS = 3
LARGEST = 8_000_000
"""Bytes je Antwort. Eine Seite mit Pull Requests hat keine Million."""
REST = timedelta(minutes=15)
"""So lange fragen wir nicht, wenn der Dienst nur sagt, dass es zu viel war."""
LONGEST_REST = timedelta(hours=2)
AGENT = "Officorama"
_TURNED = (301, 302, 303, 307, 308)
_PLAIN = "/%?~!$&'()*+,;=:@"


@dataclass(frozen=True, slots=True)
class Answer:
    status: int
    headers: Message
    body: bytes

    def json(self) -> object:
        try:
            return json.loads(self.body)
        except ValueError:
            raise ForgeError(sentence("forge.unclear")) from None


class Line:
    """Eine Verbindung für alle Fragen einer Runde. `server` ist Schema, Rechner und Anschluss."""

    def __init__(
        self,
        server: str,
        headers: Mapping[str, str],
        now: Callable[[], datetime],
        *,
        patience: float = PATIENCE,
        together: float = TOGETHER,
        trust: ssl.SSLContext | None = None,
    ) -> None:
        self._server = urlsplit(server)
        self._headers = {"User-Agent": AGENT, "Accept": "application/json", **headers}
        self._now = now
        self._patience = patience
        self._until = time.monotonic() + together
        self._trust = trust
        self._connection: HTTPConnection | None = None

    def __enter__(self) -> Line:
        return self

    def __exit__(self, *_: object) -> None:
        self._hang_up()

    def get(self, path: str) -> Answer:
        """Folgt einer Umleitung nur auf demselben Server, etwa wenn das Projekt dort umzog."""
        for _ in range(MOST_TURNS):
            answer = self._ask("GET", path, None)
            if answer.status not in _TURNED:
                return answer
            path = self._elsewhere(path, answer)
        raise ForgeError(sentence("forge.circles", server=self._host))

    def post(self, path: str, question: object) -> Answer:
        answer = self._ask("POST", path, json.dumps(question).encode())
        if answer.status in _TURNED:
            self._elsewhere(path, answer)
            raise ForgeError(sentence("forge.circles", server=self._host))
        return answer

    @property
    def _host(self) -> str:
        return self._server.netloc

    def _ask(self, method: str, path: str, body: bytes | None) -> Answer:
        try:
            answer = self._exchange(method, path, body)
        except ssl.SSLCertVerificationError:
            self._hang_up()
            raise ForgeError(sentence("forge.certificate", server=self._host)) from None
        except TimeoutError:
            self._hang_up()
            raise ForgeError(sentence("forge.slow", server=self._host)) from None
        except OSError, HTTPException:
            self._hang_up()
            raise ForgeError(sentence("forge.unreachable", server=self._host)) from None
        _heed_limit(answer, self._host, self._now())
        return answer

    def _exchange(self, method: str, path: str, body: bytes | None) -> Answer:
        kept = self._connection is not None
        connection = self._connection = self._connection or self._connected()
        self._give_time(connection)
        headers = self._headers | ({"Content-Type": "application/json"} if body else {})
        try:
            connection.request(method, path, body, headers)
            response = connection.getresponse()
        except ConnectionError, HTTPException:
            self._hang_up()
            if not kept:
                raise
            # Der Server darf eine Verbindung zwischen zwei Fragen schließen.
            return self._exchange(method, path, body)
        answer = Answer(response.status, response.headers, self._read(connection, response))
        if response.will_close:
            self._hang_up()
        return answer

    def _read(self, connection: HTTPConnection, response: HTTPResponse) -> bytes:
        found = bytearray()
        while piece := response.read1(65536):
            found += piece
            if len(found) > LARGEST:
                self._hang_up()
                raise ForgeError(sentence("forge.unclear"))
            self._give_time(connection)
        return bytes(found)

    def _connected(self) -> HTTPConnection:
        host, port = self._server.hostname or "", self._server.port
        if self._server.scheme == "https":
            trust = self._trust or ssl.create_default_context()
            return HTTPSConnection(host, port, timeout=self._patience, context=trust)
        return HTTPConnection(host, port, timeout=self._patience)

    def _give_time(self, connection: HTTPConnection) -> None:
        left = self._until - time.monotonic()
        if left <= 0:
            raise TimeoutError
        connection.timeout = min(self._patience, left)
        if connection.sock:
            connection.sock.settimeout(connection.timeout)

    def _hang_up(self) -> None:
        if self._connection:
            self._connection.close()
        self._connection = None

    def _elsewhere(self, path: str, answer: Answer) -> str:
        base = f"{self._server.scheme}://{self._server.netloc}"
        try:
            goal = urlsplit(urljoin(base + path, answer.headers.get("Location", "")))
            same = _place(goal) == _place(self._server)
        except ValueError:
            raise ForgeError(sentence("forge.unclear")) from None
        if not same:
            raise ForgeError(
                sentence("forge.redirected", server=self._host, goal=_shown(goal))
            ) from None
        # Was in einer Kopfzeile steht, passt nicht immer in die nächste Anfrage.
        return quote(goal.path, _PLAIN) + (f"?{quote(goal.query, _PLAIN)}" if goal.query else "")


def _place(parts: SplitResult) -> tuple[str, str | None, int | None]:
    return parts.scheme, parts.hostname, parts.port or {"https": 443, "http": 80}.get(parts.scheme)


def _shown(goal: SplitResult) -> str:
    port = f":{goal.port}" if goal.port else ""
    return f"{goal.scheme}://{goal.hostname or '–'}{port}"[:100]


def _heed_limit(answer: Answer, host: str, now: datetime) -> None:
    """GitHub antwortet mit 403 oder 429, Forgejo mit 429. Ein 403 heißt sonst: kein Zugriff."""
    spent = answer.headers.get("X-RateLimit-Remaining") == "0"
    pause = "Retry-After" in answer.headers
    if answer.status == 429 or (answer.status == 403 and (spent or pause)):
        raise limited(answer.headers, host, now)


def limited(headers: Message, host: str, now: datetime) -> LimitError:
    until = min(max(_until(headers, now), now + timedelta(minutes=2)), now + LONGEST_REST)
    clock = until.astimezone(now.tzinfo).strftime("%H:%M")
    return LimitError(sentence("forge.limit", server=host, until=clock), until)


def _until(headers: Message, now: datetime) -> datetime:
    after = headers.get("Retry-After", "").strip()
    reset = headers.get("X-RateLimit-Reset", "").strip()
    try:
        if after.isdecimal():
            return now + timedelta(seconds=min(int(after), LONGEST_REST.total_seconds()))
        if after:
            return parsedate_to_datetime(after).astimezone(UTC)
        if reset:
            return datetime.fromtimestamp(int(reset), UTC)
    except ValueError, OverflowError, OSError:
        pass
    return now + REST
