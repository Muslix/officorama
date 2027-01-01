"""Veröffentlicht das kleine Release aus `changelog.py`, mit allem, was das Büro zum Aktualisieren
braucht (docs/adr/0058-fassungen.md).

    officorama-v0.23.0.zip          das Programm und `VERSION`, ohne Tests und Doku
    officorama-v0.23.0.zip.sha256   seine Prüfsumme, wie `sha256sum` sie schreibt
    teambuero-v0.23.0.zip           dasselbe noch einmal: Eine Version von vor der Umbenennung
    teambuero-v0.23.0.zip.sha256    sucht nur diesen Namen (docs/adr/0085-name-officorama.md)

Erst wenn alles oben ist, wird das Release sichtbar: Bis dahin ist es ein Entwurf ohne Tag. Geht
etwas schief, verschwindet der Entwurf wieder, und der nächste Merge versucht es noch einmal.
Braucht nur Git und die Standardbibliothek, denn der Runner führt es ohne `uv` aus.
"""

import contextlib
import hashlib
import io
import json
import os
import subprocess
import urllib.request
import zipfile

import changelog

CONTENTS = (
    "src",
    "pyproject.toml",
    "uv.lock",
    "README.md",
    "LICENSE",
    "vorfuehrung",
    "scripts/verknuepfung.ps1",
    "scripts/teambuero.ico",
    "Officorama starten.bat",
    "Teambüro starten.bat",
)


def archive(version: str) -> bytes:
    command = ["git", "archive", "--format=zip", "HEAD", "--", *CONTENTS]
    packed = io.BytesIO(subprocess.run(command, capture_output=True, check=True).stdout)  # noqa: S603
    with zipfile.ZipFile(packed, "a", zipfile.ZIP_DEFLATED) as file:
        file.writestr("VERSION", version)
    return packed.getvalue()


def call(method: str, url: str, body: bytes = b"", kind: str = "application/json") -> dict:
    headers = {
        "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
        "Accept": "application/vnd.github+json",
        "Content-Type": kind,
    }
    request = urllib.request.Request(url, body, headers, method=method)  # noqa: S310
    with urllib.request.urlopen(request, timeout=60) as answer:  # noqa: S310
        return json.loads(answer.read() or b"{}")


def publish(wanted: dict[str, str], files: dict[str, bytes]) -> None:
    releases = f"{os.environ['GITHUB_API_URL']}/repos/{os.environ['GITHUB_REPOSITORY']}/releases"
    draft = call("POST", releases, json.dumps(wanted | {"draft": True}).encode())
    upload = draft["upload_url"].partition("{")[0]
    try:
        for name, data in files.items():
            call("POST", f"{upload}?name={name}", data, "application/octet-stream")
        call("PATCH", draft["url"], json.dumps({"draft": False}).encode())
    except BaseException:
        with contextlib.suppress(OSError):
            call("DELETE", draft["url"])
        raise


def main() -> None:
    wanted = changelog.due()
    if wanted is None:
        print("Noch keine fünf Merges")
        return
    version = wanted["tag_name"]
    data = archive(version)
    checksum = hashlib.sha256(data).hexdigest()
    files: dict[str, bytes] = {}
    for name in (f"officorama-{version}.zip", f"teambuero-{version}.zip"):
        files |= {name: data, f"{name}.sha256": f"{checksum}  {name}\n".encode()}
    publish(wanted, files)
    print(f"{version}: {len(data) // 1000} kB\n\n{wanted['body']}")


if __name__ == "__main__":
    main()
