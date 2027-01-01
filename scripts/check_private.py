"""Sucht, was nicht öffentlich werden darf (docs/adr/0078-offenes-repo.md).

    uv run python scripts/check_private.py       der jetzige Stand, läuft in `ci.sh pruefungen`
    uv run python scripts/check_private.py --alles --woerter <Datei> --bilder <Ordner>

`--alles` nimmt sich ein frisches Abbild von `origin` vor: jede Fassung jeder Datei, jede
Commit-Nachricht, alle Namen, auch die Branches geschlossener Pull Requests, dazu Texte der Pull
Requests, Releases und CI-Protokolle (über `gh`). Das dauert ein bis zwei Minuten.
`--woerter` nennt eine Datei außerhalb des Repos mit Namen, die niemand lesen soll, einen je Zeile.
`--bilder` legt alle verschiedenen Bilder auf Übersichtsblätter: Ansehen muss sie ein Mensch.

Zugangsdaten nennt es nur mit ihrer Stelle, nie mit ihrem Wert. Endet mit 1, wenn es etwas fand, und
mit 2, wenn es etwas nicht abrufen konnte. Das ist dann nicht geprüft. Schriften, Klänge, Bilder und
andere Dateien, die kein Text sind, durchsucht es nicht und zählt sie am Ende auf.
"""

import argparse
import codecs
import io
import json
import re
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Iterable, Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SECRET = "Zugangsdaten"  # noqa: S105 (der Name der Regel)
RULES = {
    SECRET: r"gh[pousr]_[A-Za-z0-9]{20,}|github_pat_\w{20,}|sk-[\w-]{20,}|AKIA[0-9A-Z]{16}"
    r"|xox[abprs]-[\w-]{10,}|AIza[\w-]{35}|glpat-[\w-]{20}|eyJ[\w-]{10,}\.eyJ[\w-]{10,}"
    r"|-----BEGIN [A-Z ]*PRIVATE KEY|://[^/\s:@\"']+:[^@\s/\"'{}]{12,}@",
    "Mailadresse": r"[\w.%+-]+(?:\[bot\])?@[\w-]+(?:\.[\w-]+)*\.[A-Za-z]{2,}",
    "Adresse im Heimnetz": r"\b(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}\b"
    r"|\b[\w-]+\.(?:fritz\.box|home\.arpa|lan|duckdns\.org|dedyn\.io|ts\.net)\b",
    "Ordner eines Benutzers": r"(?:/home/|/Users/|\b[A-Za-z]:[\\/]+Users[\\/]+)"
    r"[^\\/\s\"'`<>:,()|]+",
    "Name eines Rechners": r"(?:Runner|Machine) name: '[^']+'",
}
INVENTED = re.compile(
    r".*@(?:[\w-]+\.)*(?:example|example\.org|boese\.example|users\.noreply\.github\.com)"
    r"|noreply@github\.com|(?:git|geheim|ich)@(?:ssh\.)?github\.com|192\.168\.1\.5"
    r"|.*[\\/](?:erika|jörg|du|beispiel|hafen|käthe_1|runner|runneradmin)"
    r"|(?:Runner|Machine) name: '(?:GitHub Actions \d+|runnervm\w+)'",
    re.IGNORECASE,
)
"""Was in Beispielen und Tests steht oder zu den Rechnern von GitHub gehört."""

PICTURES = (".png", ".webp", ".gif", ".jpg", ".jpeg")
STAMP = re.compile(r"^\ufeff?\d{4}-\d\d-\d\dT[\d:.]+Z ")


class Search:
    def __init__(self, words: Iterable[str]) -> None:
        self._rules = {name: re.compile(rule) for name, rule in RULES.items()}
        if hidden := [re.escape(word.strip()) for word in words if word.strip()]:
            self._rules["Privates Wort"] = re.compile("|".join(hidden), re.IGNORECASE)
        self._seen: set[str] = set()
        self.found: dict[tuple[str, str], list[str]] = {}
        self.unread: list[str] = []
        self.binary: dict[str, list[str]] = {}

    def read_file(self, name: str, place: str, data: bytes) -> None:
        if (text := text_of(data)) is None:
            self.binary.setdefault(Path(name).suffix.lower() or name, []).append(name)
        else:
            self.read(place, text)

    def read(self, place: str, text: str) -> None:
        """Jede Zeile nur einmal: Tausend Fassungen einer Datei sind fast überall gleich."""
        lines = {STAMP.sub("", line) for line in text.splitlines()} - self._seen
        self._seen |= lines
        for line in lines:
            for rule, pattern in self._rules.items():
                for match in pattern.finditer(line):
                    self._keep(rule, match[0], place)

    def _keep(self, rule: str, value: str, place: str) -> None:
        if rule != SECRET and INVENTED.fullmatch(value):
            return
        places = self.found.setdefault((rule, "" if rule == SECRET else value), [])
        if place not in places:
            places.append(place)

    def report(self) -> int:
        for (rule, value), places in sorted(self.found.items()):
            more = f" und {len(places) - 3} weitere" if len(places) > 3 else ""
            print(f"{rule}{value and ': '}{value}\n    {', '.join(places[:3])}{more}")
        for ending, names in sorted(self.binary.items()):
            print(f"Kein Text, nicht durchsucht: {len(names)} mal {ending}, etwa {names[0]}")
        for what in self.unread:
            print(f"Nicht gelesen, also nicht geprüft: {what}")
        if self.unread:
            return 2
        print("Etwas gefunden" if self.found else "Nichts Privates gefunden")
        return 1 if self.found else 0


def run(*command: str) -> bytes:
    return subprocess.run(command, capture_output=True, check=True).stdout  # noqa: S603


def text_of(data: bytes) -> str | None:
    """PowerShell schreibt mit `>` UTF-16, voller Nullbytes und trotzdem Text."""
    if data.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
        return data.decode("utf-16", errors="replace")
    return None if b"\0" in data[:8000] else data.decode(errors="replace")


def names_in(tree: bytes, number: str) -> Iterator[str]:
    """Je Eintrag: Rechte, Leerzeichen, Name, Nullbyte und die Nummer des Objekts in Bytes."""
    while tree:
        head, _, tree = tree.partition(b"\0")
        tree = tree[len(number) // 2 :]
        yield head.partition(b" ")[2].decode(errors="replace")


def current(search: Search) -> None:
    """Was Git kennt oder gleich aufnähme."""
    for name in run("git", "ls-files", "-coz", "--exclude-standard").decode().split("\0"):
        path = Path(name)
        search.read("Dateiname", name)
        if name and path.is_file():
            search.read_file(name, name, path.read_bytes())


def objects(mirror: str) -> Iterator[tuple[str, str, str, bytes]]:
    """Alles, was von irgendeinem Branch, Tag oder Pull Request aus zu erreichen ist."""
    listed = run("git", "-C", mirror, "rev-list", "--all", "--objects").decode().splitlines()
    names = dict(line.partition(" ")[::2] for line in listed)
    with tempfile.TemporaryFile() as wanted:
        wanted.write("\n".join(names).encode() + b"\n")
        wanted.seek(0)
        command = ["git", "-C", mirror, "cat-file", "--batch"]
        with subprocess.Popen(command, stdin=wanted, stdout=subprocess.PIPE) as git:  # noqa: S603
            assert git.stdout  # noqa: S101
            while head := git.stdout.readline().split():
                data = git.stdout.read(int(head[2]))
                git.stdout.read(1)
                yield head[0].decode(), head[1].decode(), names[head[0].decode()], data


def history(search: Search, mirror: str) -> dict[str, tuple[str, bytes]]:
    """Liest alles außer Bildern und gibt die Bilder zurück."""
    pictures: dict[str, tuple[str, bytes]] = {}
    refs = run("git", "-C", mirror, "for-each-ref", "--format=%(refname)").decode()
    search.read("Name eines Branches oder Tags", refs)
    for number, kind, name, data in objects(mirror):
        search.read("Dateiname", name)
        if kind == "tree":  # `rev-list` nennt je Objekt nur einen Namen, frühere stehen nur hier.
            search.read("Dateiname", "\n".join(names_in(data, number)))
            continue
        if name.strip('"').lower().endswith(PICTURES):
            pictures[number] = (name, data)
        else:
            place = f"{name} (Objekt {number[:10]})" if name else f"Commit {number[:10]}"
            search.read_file(name, place, data)
    return pictures


def pages(search: Search, path: str, wanted: str) -> list[list[str]]:
    try:
        found = run("gh", "api", "--paginate", path, "--jq", f"{wanted} | tojson")
    except OSError, subprocess.CalledProcessError:
        search.unread.append(f"GitHub, {path.partition('?')[0]}")
        return []
    return [json.loads(line) for line in found.decode().splitlines()]


def texts(search: Search, repository: str) -> None:
    base = f"repos/{repository}"
    body = '[.html_url, (.title // .name // ""), (.body // "")]'
    pulls = pages(search, f"{base}/pulls?state=all&per_page=100", f".[] | {body}")
    others = [
        f"{base}/{what}?per_page=100" for what in ("issues/comments", "pulls/comments", "releases")
    ]
    others += [f"{base}/pulls/{pull[0].rpartition('/')[2]}/reviews" for pull in pulls]
    with ThreadPoolExecutor(8) as pool:
        for rows in [pulls, *pool.map(lambda path: pages(search, path, f".[] | {body}"), others)]:
            for address, title, text in rows:
                search.read(address, f"{title}\n{text}")


def logs(search: Search, repository: str) -> None:
    """Auch CI-Protokolle liest jeder, sobald das Repo offen ist, von jedem Versuch eines Laufs.

    Alte löscht GitHub von selbst.
    """
    base = f"repos/{repository}/actions/runs"
    wanted = (
        ".workflow_runs[] | . as $run | range(1; .run_attempt + 1)"
        ' | select(. < $run.run_attempt or ($run.conclusion | IN(null, "skipped") | not))'
        r' | ["\($run.id)/attempts/\(.)"]'
    )

    def load(run_id: str) -> tuple[str, bytes | None]:
        done = subprocess.run(["gh", "api", f"{base}/{run_id}/logs"], capture_output=True)  # noqa: S603, S607
        gone = re.search(rb"HTTP 4(?:04|10)", done.stderr)
        return run_id, b"" if gone else None if done.returncode else done.stdout

    with ThreadPoolExecutor(10) as pool:
        for run_id, packed in pool.map(
            load, [row[0] for row in pages(search, f"{base}?per_page=100", wanted)]
        ):
            if packed is None:
                search.unread.append(f"CI-Protokoll {run_id}")
            elif packed:
                with zipfile.ZipFile(io.BytesIO(packed)) as archive:
                    for name in archive.namelist():
                        text = archive.read(name).decode(errors="replace")
                        search.read(f"CI-Protokoll {run_id}", text)


def sheets(pictures: dict[str, tuple[str, bytes]], folder: Path) -> str:
    """Fast gleiche Bilder kommen einmal, je dreißig auf ein Blatt."""
    from PIL import Image, ImageDraw  # Nur hierfür nötig.

    folder.mkdir(parents=True, exist_ok=True)
    kept: list[tuple[int, str, Image.Image]] = []
    for number, (name, data) in sorted(pictures.items(), key=lambda item: item[1][0]):
        picture = Image.open(io.BytesIO(data)).convert("RGBA").convert("RGB")
        small = picture.convert("L").resize((17, 16)).tobytes()
        steps = [small[i] > small[i + 1] for i in range(272) if i % 17 < 16]
        print_ = sum(step << place for place, step in enumerate(steps))
        if all((print_ ^ other).bit_count() > 30 for other, _, _ in kept):
            picture.thumbnail((384, 226))
            kept.append((print_, f"{number[:8]} {name[-45:]}", picture))
    for first in range(0, len(kept), 30):
        sheet = Image.new("RGB", (1920, 1440), "white")
        for place, (_, label, picture) in enumerate(kept[first : first + 30]):
            left, top = place % 5 * 384, place // 5 * 240
            sheet.paste(picture, (left, top + 14))
            ImageDraw.Draw(sheet).text((left + 2, top + 1), label, fill="black")
        sheet.save(folder / f"{first // 30:02}.jpg", quality=80)
    return f"davon {len(kept)} verschiedene: {folder}"


def main() -> int:
    parser = argparse.ArgumentParser(description="Sucht, was nicht öffentlich werden darf.")
    parser.add_argument("--alles", action="store_true", help="Historie, Pull Requests, Protokolle")
    parser.add_argument("--woerter", type=Path, help="private Namen, einer je Zeile")
    parser.add_argument("--bilder", type=Path, help="Ordner für die Übersichtsblätter")
    parser.add_argument("--ohne-github", action="store_true", help="nur, was in Git steht")
    wanted = parser.parse_args()
    words = wanted.woerter.read_text(encoding="utf-8").splitlines() if wanted.woerter else ()
    search = Search(words)
    if not wanted.alles:
        current(search)
        return search.report()
    origin = run("git", "remote", "get-url", "origin").decode().strip()
    with tempfile.TemporaryDirectory() as mirror:
        run("git", "clone", "--quiet", "--mirror", origin, mirror)
        pictures = history(search, mirror)
    with ThreadPoolExecutor(1) as beside:
        if wanted.bilder:
            drawn = beside.submit(sheets, pictures, wanted.bilder)
        if not wanted.ohne_github:
            repository = "/".join(re.split(r"[/:]", origin.removesuffix(".git"))[-2:])
            texts(search, repository)
            logs(search, repository)
        said = drawn.result() if wanted.bilder else "nicht angesehen (--bilder <Ordner>)"
    print(f"{len(pictures)} Bilder, {said}")
    return search.report()


if __name__ == "__main__":
    sys.exit(main())
