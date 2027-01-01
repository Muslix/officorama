"""Startet eigene Fassungen der App, wo ein Test eine feste Stelle oder einen Abbruch braucht."""

import copy
import json
import os
import re
import signal
import socket
import sys
import time
import urllib.request
from collections.abc import Callable, Iterator, Sequence
from multiprocessing.process import BaseProcess
from pathlib import Path
from typing import Any

import pytest
from playwright.sync_api import Page, Route, expect

from tests.acceptance.app_process import launch

# Ein Rechner der CI hat vier Kerne für vier Browser und vier Büros. Was dort fünf Sekunden braucht,
# ist nicht kaputt. Grüne Tests macht die Frist nicht langsamer, sie warten nie länger als nötig.
expect.set_options(timeout=15_000)

CALM = Path(__file__).with_name("calm_frames.js").read_text(encoding="utf-8")


class App:
    """Die App auf einem festen freien Port, zum Anhalten und wieder Starten."""

    def __init__(self, log: Path) -> None:
        # Der Port bleibt belegt, auch wenn die App gerade steht: Sonst bekäme ihn ein anderer Test.
        # Sie darf ihn trotzdem öffnen, weil beide SO_REUSEADDR setzen und hier keiner lauscht.
        self.reserved = socket.socket()
        self.reserved.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.reserved.bind(("127.0.0.1", 0))
        self._port = self.reserved.getsockname()[1]
        self.url = f"http://127.0.0.1:{self._port}"
        self._process: BaseProcess | None = None
        self._log = log
        self.home: Path | None = None
        """Steht hier ein Ordner, hält die App ihn für den des Nutzers."""
        self.begins = 0.0
        """Mit dieser Sekunde beginnt die Vorführung, wenn sie läuft."""
        self.watchful = False
        """Damit kein Test eine Minute wartet, bis sie eine geänderte Datei bemerkt."""

    def start(self, *arguments: str) -> str:
        own = {"HOME": str(self.home), "LOCALAPPDATA": str(self.home)} if self.home else {}
        self._process = launch(
            ["start", "--port", str(self._port), *arguments],
            own,
            self._log,
            watchful=self.watchful,
            begins=self.begins,
        )
        for _ in range(1500):
            try:
                with urllib.request.urlopen(f"{self.url}/health"):  # noqa: S310
                    return self.url
            except OSError:
                time.sleep(0.02)
        raise AssertionError("Die App antwortet nicht.")

    def demo_at(self, second: int) -> str:
        return self.start("--vorfuehrung", "--zeit", str(second))

    def demo_from(self, second: float) -> str:
        """Sie läuft von hier an weiter, eine Minute je Sekunde."""
        self.begins = second
        return self.start("--vorfuehrung")

    def with_task_file(self, second: int) -> str:
        """Ein leeres Board, die Aufgaben stehen noch in `AUFGABEN.md`. Das Angebot öffnet sich."""
        return self.start("--vorfuehrung", "--ohne-board", "--zeit", str(second))

    def at_home(self, folder: Path) -> Path:
        """Hält diesen Ordner für den eines Nutzers, der schon Deutsch gewählt hat."""
        self.home = folder
        own = folder / "Officorama"
        own.mkdir(parents=True)
        (own / "einstellungen.json").write_text('{"sprache": "de"}', encoding="utf-8")
        return folder

    def stop(self) -> None:
        if self._process:
            assert self._process.pid
            os.kill(self._process.pid, signal.SIGINT)
            assert self.ended() == 0

    def ended(self) -> int:
        """Wartet, bis sie sich selbst beendet hat, und sagt, womit."""
        assert self._process
        self._process.join(20)
        code = self._process.exitcode
        assert code is not None, "Die App läuft noch."
        self._process = None
        return code

    def tell(self) -> None:
        """Was die App ausgab, zeigt pytest nur, wenn der Test scheitert."""
        if self._log.exists():
            sys.stdout.write(self._log.read_text(encoding="utf-8"))


type Change = Callable[[dict[str, Any]], None]


def pretend(
    page: Page,
    app: App,
    change: Change,
    later: Change | None = None,
    events: Sequence[dict[str, Any]] = (),
) -> None:
    """Zeigt den Stand der Vorführung, vorher verändert, danach `later` und einmal `events`.

    Die Sprache darin folgt dem Schalter wie beim echten Server. Bliebe sie stehen, spränge die
    Seite nach jedem Neuverbinden zurück, und der nächste Klick auf den Schalter änderte nichts.
    """
    first = page.request.get(f"{app.url}/api/stand").json()
    change(first)
    last = copy.deepcopy(first)
    if later:
        later(last)
    # Zuerst fragt die Seite nach dem Stand, dann öffnet sie den Strom; reißt er ab, fragt sie neu.
    asked = iter([first])
    told = iter([events])

    def stream(route: Route) -> None:
        news = [("stand", last), *(("ereignis", event) for event in next(told, ()))]
        body = "".join(f"event: {kind}\ndata: {json.dumps(item)}\n\n" for kind, item in news)
        route.fulfill(content_type="text/event-stream", body=body)

    def speak(route: Route) -> None:
        answer = route.fetch()
        if answer.ok:
            chosen = route.request.post_data_json | answer.json()
            for state in (first, last):
                state["einstellungen"] |= chosen
        route.fulfill(response=answer)

    page.route("**/api/sprache", speak)
    page.route("**/api/stand", lambda route: route.fulfill(json=next(asked, last)))
    page.route("**/api/strom", stream)
    page.goto(app.url)


def drawn(page: Page) -> None:
    """Wartet auf das erste Bild des Büros, bevor ein Test misst, wo dort etwas liegt.

    Schilder und Knöpfe sind schon vorher in der Seite, aber alle in der Ecke. Ihren Platz bekommen
    sie zusammen mit `--scale`, und mit der eigenen Schrift steht er fest.
    """
    expect(page.locator("#office")).to_have_attribute("style", re.compile("--scale"))
    page.evaluate("document.fonts.ready.then(() => new Promise(requestAnimationFrame))")


def caught_up(page: Page, second: float) -> None:
    """Wartet, bis die Seite diese Sekunde der Vorführung zeigt. Stellt ein Test die Uhr selbst,
    hinge die Seite auf einem überlasteten Rechner sonst immer weiter zurück."""
    minutes = int(
        second % 180
    )  # Eine Sekunde ist dort eine Minute, ein Tag geht von 14 bis 17 Uhr.
    shown = re.compile(rf"\b{14 + minutes // 60}:{minutes % 60:02}\b")
    expect(page.locator("#clock")).to_have_text(shown)


@pytest.fixture
def app(tmp_path_factory: pytest.TempPathFactory) -> Iterator[App]:
    app = App(tmp_path_factory.mktemp("app") / "ausgabe.log")
    with app.reserved:
        yield app
        try:
            app.stop()
        finally:
            app.tell()


@pytest.fixture
def page(page: Page, request: pytest.FixtureRequest) -> Page:
    """Zeichnet 20 statt 60 Bilder je Sekunde: Ohne Grafikkarte kostet jedes Bild Rechenzeit, und
    die CI prüft mehrere Pull Requests zugleich. Langsamer geht niemand (`room/pace.mjs`)."""
    # Das erste `page.route` schaltet das Abfangen im Browser ein. Auf einer laufenden Seite greift
    # es unter Last manchmal erst nach der nächsten Anfrage. Deshalb ist es von Anfang an
    # eingeschaltet, auch für weitere Fenster, mit einer Adresse, die es nicht gibt.
    page.context.route("nichts:", lambda route: route.fallback())
    if request.node.get_closest_marker("alle_bilder") is None:
        page.add_init_script(CALM)
        _calm_playwright(page)
    return page


def _calm_playwright(page: Page) -> None:
    """Playwright klickt erst, wenn ein Element zwei Bilder lang stillsteht. Es zählt die Bilder in
    seiner eigenen Welt. Liefen dort weiter 60, hielte es auch ein laufendes Schild für ruhig."""
    session = page.context.new_cdp_session(page)
    worlds: list[str] = []

    def found(event: dict[str, Any]) -> None:
        worlds.append(event["context"]["name"])

    session.on("Runtime.executionContextCreated", found)  # pyright: ignore[reportUnknownMemberType]
    send = session.send  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    send("Page.enable")
    send("Runtime.enable")
    send("Runtime.disable")
    [own] = [world for world in worlds if world.startswith("__playwright_utility_world")]
    send("Page.addScriptToEvaluateOnNewDocument", {"source": CALM, "worldName": own})


@pytest.fixture
def errors(page: Page) -> list[str]:
    """Was der Browser zu beklagen hatte."""
    found: list[str] = []
    page.on(
        "console", lambda message: found.append(message.text) if message.type == "error" else None
    )
    page.on("pageerror", lambda error: found.append(str(error)))
    return found
