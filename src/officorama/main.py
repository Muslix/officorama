"""Die Web-App: nur auf diesem Rechner erreichbar, siehe ADR 0002."""

import mimetypes
from collections.abc import AsyncGenerator, Callable
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from officorama.buero.adapters.web import routes
from officorama.buero.adapters.web_settings import look_in_page
from officorama.buero.adapters.window_icon import window_icon
from officorama.buero.application.building import Building
from officorama.programm.domain.health import HEALTHY
from officorama.shared.protection import Protection

STATIC = Path(__file__).parent / "buero" / "adapters" / "static"
TOKEN_PLACEHOLDER = "{{kennzeichen}}"  # noqa: S105 (Platzhalter in index.html)
LANGUAGE_PLACEHOLDER = "{{sprache}}"
SETTINGS_PLACEHOLDER = "{{einstellungen}}"
BACK_PLACEHOLDER = "{{zurueck}}"

# Windows nimmt die Arten aus der Registry, und dort steht `.js` manchmal als `text/plain`.
for suffix in (".js", ".mjs"):
    mimetypes.add_type("text/javascript", suffix)
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/json", ".json")
mimetypes.add_type("font/woff2", ".woff2")


def create_app(
    building: Building,
    port: int,
    token: str,
    quit_program: Callable[[], None],
    back: str = "",
) -> FastAPI:
    """`back`: Das hier ist die Vorführung neben einem echten Büro, und dort ist es."""

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncGenerator[None]:
        async with building.open():
            yield

    app = FastAPI(
        title="Officorama", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.add_middleware(Protection, port=port, token=token, say=building.speech.say)
    app.include_router(routes(building, quit_program))

    @app.get("/health")
    def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return HEALTHY

    # Die Antwort geht noch hinaus, denn der Server lässt Angefangenes fertig werden.
    @app.post("/api/beenden", status_code=204)
    async def end() -> None:  # pyright: ignore[reportUnusedFunction]
        quit_program()

    @app.get("/")
    def page() -> HTMLResponse:  # pyright: ignore[reportUnusedFunction]
        html = (STATIC / "index.html").read_text(encoding="utf-8")
        html = html.replace(LANGUAGE_PLACEHOLDER, building.speech.language)
        html = html.replace(BACK_PLACEHOLDER, back)
        html = html.replace(SETTINGS_PLACEHOLDER, look_in_page(building.preferences))
        return HTMLResponse(html.replace(TOKEN_PLACEHOLDER, token))

    @app.get("/symbol/{waiting}.svg")
    def icon(waiting: int) -> Response:  # pyright: ignore[reportUnusedFunction]
        return Response(window_icon(waiting), media_type="image/svg+xml")

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
