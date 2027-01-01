"""Schutz vor fremden Webseiten im Browser des Nutzers, siehe ADR 0002.

- `Host` muss dieser Rechner mit dem eigenen Port sein (schützt vor DNS-Rebinding).
- Was etwas auslöst, braucht den eigenen `Origin` und das Kennzeichen aus der eigenen Seite.
"""

import secrets

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from officorama.shared.language import Say, Sentence, sentence

TOKEN_HEADER = "X-Officorama-Kennzeichen"  # noqa: S105 (Name der Kopfzeile, kein Geheimnis)
READING = frozenset({"GET", "HEAD"})
RESPONSE_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; base-uri 'none'; form-action 'self'; "
        "frame-ancestors 'none'; object-src 'none'"
    ),
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    # Nicht `no-referrer`: Damit schickt der Browser bei Formularen `Origin: null`.
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
    # Nach einem Update soll nie alter Browser-Code laufen, und Privates bleibt nicht liegen.
    "Cache-Control": "no-store",
}


def new_token() -> str:
    return secrets.token_urlsafe(32)


class Protection:
    def __init__(self, app: ASGIApp, port: int, token: str, say: Say) -> None:
        self._app = app
        self._hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
        self._token = token.encode()
        self._say = say

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":  # nur noch `lifespan`, WebSockets sind abgeschaltet
            await self._app(scope, receive, send)
            return

        async def send_protected(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(RESPONSE_HEADERS)
            await send(message)

        refusal = self._refusal(scope["method"], Headers(scope=scope))
        answer = PlainTextResponse(self._say(refusal), status_code=403) if refusal else self._app
        await answer(scope, receive, send_protected)

    def _refusal(self, method: str, headers: Headers) -> Sentence | None:
        hosts = headers.getlist("host")
        if len(hosts) != 1 or hosts[0] not in self._hosts:
            return sentence("protection.foreign_host")
        if method in READING:
            return None
        if headers.getlist("origin") != [f"http://{hosts[0]}"]:
            return sentence("protection.foreign_page")
        token = headers.get(TOKEN_HEADER, "").encode("latin-1")
        if not secrets.compare_digest(token, self._token):
            return sentence("protection.old_token")
        return None
