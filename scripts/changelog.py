"""Nach je zehn Merges auf `main`: Version und Liste für ein kleines GitHub-Release (ADR 0001).

Gibt aus, was `POST /repos/…/releases` erwartet, oder nichts, wenn es noch zu früh ist; `publish.py`
veröffentlicht es. Die Liste entsteht aus den Titeln der Pull Requests und ist wie sie auf Englisch.
Braucht nur Git und die Standardbibliothek, denn der Runner führt es ohne `uv` aus.
"""

import json
import re
import subprocess

EVERY = 10
TITLE = re.compile(r"(?P<kind>[a-z]+)(\([^)]*\))?!?: (?P<text>.+)")
NEW, FIXED, OTHER = "New", "Fixed", "Under the hood"
SECTIONS = {"feat": NEW, "fix": FIXED}


def git(*arguments: str) -> str:
    command = ["git", *arguments]
    done = subprocess.run(command, capture_output=True, encoding="utf-8", check=True)  # noqa: S603
    return done.stdout.strip()


def release(last: str, titles: list[str]) -> dict[str, str]:
    lists: dict[str, list[str]] = {NEW: [], FIXED: [], OTHER: []}
    for title in titles:
        found = TITLE.fullmatch(title)
        section = SECTIONS.get(found["kind"], OTHER) if found else OTHER
        lists[section].append(f"- {found['text'] if found else title}")
    major, minor, patch = (int(part) for part in last.removeprefix("v").split("."))
    version = f"v{major}.{minor + 1}.0" if lists[NEW] else f"v{major}.{minor}.{patch + 1}"
    parts = [f"## {name}\n\n" + "\n".join(lines) for name, lines in lists.items() if lines]
    parts.append(f"{len(titles)} merges since {last}.")
    return {"tag_name": version, "name": version, "body": "\n\n".join(parts)}


def due() -> dict[str, str] | None:
    last = git("describe", "--tags", "--abbrev=0", "--match", "v[0-9]*")
    titles = git("log", "--first-parent", "--reverse", "--format=%s", f"{last}..HEAD").splitlines()
    if len(titles) < EVERY:
        return None
    return release(last, titles) | {"target_commitish": git("rev-parse", "HEAD")}


def main() -> None:
    wanted = due()
    if wanted:
        print(json.dumps(wanted))


if __name__ == "__main__":
    main()
