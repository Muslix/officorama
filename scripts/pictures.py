"""Macht die Bilder und den Film für README und Anleitung aus der Vorführung (docs/images/).

    uv run python scripts/pictures.py            alles neu, dauert gut eine Minute
    uv run python scripts/pictures.py --ohne-film

Die Vorführung hat nur erfundene Daten, deshalb darf jedes dieser Bilder ins offene Repo (ADR 0078).
Braucht einmal `uv run playwright install chromium`. Nach sichtbaren Änderungen neu laufen lassen.
"""

import argparse
import base64
import io
import json
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from PIL import Image
from playwright.sync_api import Browser, CDPSession, Page, sync_playwright

FOLDER = Path(__file__).parents[1] / "docs" / "images"
SIZE = (1440, 900)
MOMENT = 62
"""15:02 Uhr: Alle sind da, eine Frage und eine Freigabe warten auf den Nutzer."""
VIEWS = {"office": "", "building": "0", "board": "a", "answer": "3", "load": "l", "media": "m"}
"""Wie das Bild heißt, und welche Taste dorthin führt."""
FILM = (112, 123)
"""15:52 Uhr: Alle werden fertig und gehen zum Meeting. Eine Sekunde ist eine Minute."""
FILM_WIDTH, FILM_PAUSE = 960, 0.1


@contextmanager
def demo(*arguments: str) -> Iterator[str]:
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    command = [sys.executable, "-m", "officorama", "start", "--vorfuehrung", "--port", str(port)]
    running = subprocess.Popen([*command, *arguments])  # noqa: S603 (feste Befehle)
    try:
        url = f"http://127.0.0.1:{port}"
        for _ in range(100):
            try:
                urllib.request.urlopen(f"{url}/health").close()  # noqa: S310
                break
            except OSError:
                time.sleep(0.1)
        yield url
    finally:
        running.terminate()
        running.wait()


def opened(browser: Browser, url: str, scheme: str) -> Page:
    width, height = SIZE
    page = browser.new_page(viewport={"width": width, "height": height}, color_scheme=scheme)
    page.goto(url)
    page.wait_for_timeout(1500)
    return page


def stills(browser: Browser, language: str) -> None:
    with demo("--zeit", str(MOMENT), "--sprache", language) as url:
        for scheme in ("light", "dark"):
            for name, key in VIEWS.items():
                page = opened(browser, url, scheme)
                if key:
                    page.keyboard.press(key)
                    page.wait_for_timeout(1200)
                picture = Image.open(io.BytesIO(page.screenshot()))
                picture.save(FOLDER / f"{name}-{language}-{scheme}.webp", quality=88, method=6)
                page.close()


def second(url: str) -> float:
    with urllib.request.urlopen(f"{url}/api/stand") as answer:  # noqa: S310
        now = datetime.fromisoformat(json.load(answer)["zeit"])
    return (now.hour - 14) * 60 + now.minute + now.second / 60


def film(browser: Browser, language: str) -> None:
    """Die Vorführung läuft in Echtzeit bis zum Meeting, aufgenommen wird nur das Ende."""
    begin, end = FILM
    with demo("--sprache", language) as url:
        page = opened(browser, url, "light")
        while second(url) < begin:
            page.wait_for_timeout(200)
        screen = page.context.new_cdp_session(page)
        taken = recorded(screen)
        while second(url) < end:
            page.wait_for_timeout(200)
        screen.send("Page.stopScreencast")
        page.close()
    frames = [shrunk(data) for data in evenly(taken)]
    frames[0].save(
        FOLDER / f"meeting-{language}.webp",
        save_all=True,
        append_images=frames[1:],
        duration=int(FILM_PAUSE * 1000),
        loop=0,
        quality=60,
        method=4,
    )


def recorded(screen: CDPSession) -> list[tuple[float, str]]:
    taken: list[tuple[float, str]] = []

    def keep(frame: dict) -> None:
        taken.append((frame["metadata"]["timestamp"], frame["data"]))
        screen.send("Page.screencastFrameAck", {"sessionId": frame["sessionId"]})

    screen.on("Page.screencastFrame", keep)
    screen.send("Page.startScreencast", {"format": "png", "everyNthFrame": 3})
    return taken


def evenly(taken: list[tuple[float, str]]) -> Iterator[str]:
    """Der Browser schickt Bilder, wann er mag. Der Film zeigt alle 100 ms das letzte davor."""
    at, last = taken[0]
    for moment, data in taken:
        while moment >= at:
            yield last
            at += FILM_PAUSE
        last = data


def shrunk(data: str) -> Image.Image:
    picture = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
    height = round(picture.height * FILM_WIDTH / picture.width)
    return picture.resize((FILM_WIDTH, height), Image.Resampling.LANCZOS)


def main() -> None:
    wanted = argparse.ArgumentParser()
    wanted.add_argument("--ohne-film", action="store_true")
    without_film = wanted.parse_args().ohne_film
    FOLDER.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch()
        for language in ("en", "de"):
            stills(browser, language)
        if not without_film:
            film(browser, "en")
        browser.close()


if __name__ == "__main__":
    main()
