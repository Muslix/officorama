"""Prüft die Texte in zwei Sprachen (ADR 0024). Läuft in `scripts/ci.sh pruefungen`.

- Beide Kataloge haben dieselben Schlüssel, Formen und Platzhalter. Kein Schlüssel ist unbenutzt,
  keiner fehlt.
- Der alte Name steht in keinem Katalog.
- Feste deutsche Texte stehen nur noch in den Dateien aus `feste_texte.txt`, und dort nur so viele
  wie angegeben. Gegenüber `main` darf die Liste nur kürzer werden.

`--kuerzen` trägt nach einem Umzug die kleineren Zahlen ein. Ist ein Fund keine Oberfläche, etwa ein
Wort aus einer Datei, die das Programm liest, steht in derselben Zeile `kein Text: <Grund>`, bei
einem Text über mehrere Zeilen in Python hinter seinem Ende.
"""

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

SOURCES = "src/officorama"
STATIC = f"{SOURCES}/buero/adapters/static"
LIST = "scripts/feste_texte.txt"
PRAGMA = re.compile(r"kein Text: \S")
PLACEHOLDER = re.compile(r"\{(\w+)\}")
OLD_NAME = "Teambüro"
"""So hieß das Programm bis zum 31.12.2026 (ADR 0085). In keinem Text steht es mehr."""

LETTERS = re.compile(r"[äöüÄÖÜß„]")
# Häufige deutsche Wörter, die es im Englischen so nicht gibt. Ein einzelnes Hauptwort, das hier
# fehlt, fällt durch; dafür schlägt die Prüfung bei Bezeichnern, CSS und SQL nicht an.
WORDS = frozenset(
    """aber alle allem allen alles als anteil antwort antworten anzahl arbeit auch auf aufgabe
    aufgaben aufgebraucht aus ausgabe bei beide beleg bis bitte braucht brett da dann das dass
    datei dateien dein deine dem den der des dich diese diesem diesen dieser dieses dir doch
    dort durch ein einberufen eine einem einen einer eines eingabe empfehlung er erreicht erst
    es etwas fehlen fehler fehlt feierabend fertig frage fragen frei ganz geben gegen geht
    gemeinsame gerade geschrieben gewichtet gibt grafik gut habe haben hat heute hier ihm ihn
    ihr im immer industrie ist jede jeden jeder jemand jemanden jetzt kann kartenspeicher kein
    keine keinem keinen klammern kontext leitung lesbar letzte letzten lief mehr meisten meldung
    mit nach nachher nachricht nachrichten neu nicht nichts niemand noch nur oder ohne ordner
    personen programm programme projekt punkte rechner rolle schlecht schon schwarzes sehr seit
    seitdem selbst senden sich sie sind sitzung sitzungen sobald speicher speichern spiel
    starten startet steht strg stunde stunden tage taste testrechner trotzdem uhr unbekannt und
    verbrauch verlauf vom von vor vorher wann warten wartet weg weiter weitere wenn wer werden
    wert wie wieder wird wo woche zahl zahlen zeit zeitpunkt zu zugestellt zuletzt zum zur
    zusammen""".split()  # noqa: SIM905 (so bleibt es eine lesbare Liste)
)
IDENTIFIER = re.compile(r"[a-z0-9_-]*|\S*[/\\.:#=<>_]\S+")
"""Ein einzelnes kleines Wort, oder etwas mit Zeichen mitten darin, wie sie nur in Pfaden und Code
stehen: So heißen Felder der Schnittstelle, Klassen und Dateien."""


def is_german(text: str) -> bool:
    text = text.strip()
    if IDENTIFIER.fullmatch(text):
        return False
    return bool(LETTERS.search(text) or WORDS.intersection(re.findall(r"[a-z]+", text.lower())))


JS_TOKEN = re.compile(
    r"""(?P<comment>//[^\n]*|/\*.*?\*/)
    |(?P<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*')
    |(?P<regex>(?<=[(,=>:\[!&|?{};\n])\s*/(?![*/])(?:\\.|\[(?:\\.|[^\]\\\n])*\]|[^/\\\n\[])+/)
    |(?P<template>`)|(?P<open>\{)|(?P<close>\})""",
    re.DOTALL | re.VERBOSE,
)
JS_TEMPLATE = re.compile(r"((?:\\.|\$(?!\{)|[^`\\$])*)(`|\$\{)", re.DOTALL)


def texts_of_js(code: str) -> Iterator[tuple[int, str]]:
    """Alle Zeichenketten mit ihrer Stelle, von `…${x}…` das, was fest darin steht."""
    templates: list[tuple[int, list[str]]] = []
    depths: list[int] = []
    """Je offenem `${`, wie viele Klammern darin noch offen sind."""
    at = 0
    while found := JS_TOKEN.search(code, at):
        at = found.end()
        match found.lastgroup:
            case "string":
                yield found.start(), found[0][1:-1]
                continue
            case "open" if depths:
                depths[-1] += 1
                continue
            case "close" if depths and depths[-1]:
                depths[-1] -= 1
                continue
            case "close" if depths:
                depths.pop()
            case "template":
                templates.append((found.start(), []))
            case _:
                continue
        # Hier geht der feste Teil einer Vorlage los oder weiter.
        part = JS_TEMPLATE.match(code, at)
        if part is None:
            raise ValueError("Eine Vorlage mit ` hört nicht auf")
        at = part.end()
        templates[-1][1].append(part[1])
        if part[2] == "${":
            depths.append(0)
        else:
            start, parts = templates.pop()
            yield start, "…".join(parts)


def texts_of_html(code: str) -> Iterator[tuple[int, str]]:
    for found in re.finditer(
        r">([^<]+)<|\b(?:title|aria-label|placeholder|alt)=\"([^\"]*)\"", code
    ):
        yield found.start(), found[1] or found[2]


def texts_of_python(code: str) -> Iterator[tuple[int, str]]:
    """Ohne Beschreibungen im Code und ohne das Protokoll: Das liest, wer einen Fehler sucht."""
    begins = [0]
    rows = code.splitlines(keepends=True)
    for line in rows:
        begins.append(begins[-1] + len(line))

    def walk(node: ast.AST) -> Iterator[tuple[int, str]]:
        for child in ast.iter_child_nodes(node):
            match child:
                case (
                    ast.Expr(value=ast.Constant())
                    | ast.Call(func=ast.Attribute(value=ast.Name(id="logger")))
                ):
                    pass
                case ast.JoinedStr(values=values):
                    fixed = (
                        each.value if isinstance(each, ast.Constant) else "…" for each in values
                    )
                    yield begins[child.lineno - 1], "".join(str(each) for each in fixed)
                    for each in values:
                        if isinstance(each, ast.FormattedValue):
                            yield from walk(each)
                # Bei mehreren Zeilen passt der Vermerk nur hinter das Ende.
                case ast.Constant(value=str(), end_lineno=int(end)) if PRAGMA.search(rows[end - 1]):
                    pass
                case ast.Constant(value=str(text)):
                    yield begins[child.lineno - 1], text
                case _:
                    yield from walk(child)

    yield from walk(ast.parse(code))


READERS = {".mjs": texts_of_js, ".html": texts_of_html, ".py": texts_of_python}


def fixed_texts(file: Path) -> list[tuple[int, str]]:
    """Zeile und Text von allem, was fest auf Deutsch dasteht."""
    code = file.read_text(encoding="utf-8")
    rows = code.split("\n")
    found = [(code.count("\n", 0, at), text) for at, text in READERS[file.suffix](code)]
    return [
        (row + 1, text) for row, text in found if is_german(text) and not PRAGMA.search(rows[row])
    ]


def read_list(content: str) -> dict[str, int]:
    rows = (line.rsplit(" ", 1) for line in content.splitlines() if not line.startswith("#"))
    return {path: int(count) for path, count in rows}


def list_on_main(root: Path) -> dict[str, int] | None:
    """Die Liste, gegen die dieser Stand antritt; `None`, solange es dort noch keine gibt.

    Beim Entwickeln ist das `origin/main`. In GitHub Actions ist der erste Vorgänger des geprüften
    Commits der Stand von `main`, dafür holt der Workflow zwei Commits. `origin/main` gilt dort
    nicht: Der eigene Runner behält seinen Ordner, es könnte noch von einem früheren Lauf sein.
    """

    def git(*arguments: str) -> str | None:
        done = subprocess.run(  # noqa: S603 (feste Befehle)
            ["git", "-C", str(root), *arguments],  # noqa: S607 (git aus dem Pfad, wie überall)
            capture_output=True,
            encoding="utf-8",
            check=False,
        )
        return done.stdout if done.returncode == 0 else None

    base = "HEAD^1" if os.environ.get("GITHUB_ACTIONS") else "origin/main"
    if git("rev-parse", "--verify", "--quiet", f"{base}^{{commit}}") is None:
        raise SystemExit(f"Zum Vergleichen mit main fehlt {base}, `git fetch` holt es.")
    content = git("show", f"{base}:{LIST}")
    return None if content is None else read_list(content)


def compare_list(
    now: dict[str, list[tuple[int, str]]], listed: dict[str, int], main: dict[str, int] | None
) -> Iterator[str]:
    for path in sorted(now.keys() | listed.keys()):
        found, allowed = now.get(path, []), listed.get(path, 0)
        if len(found) > allowed:
            places = "".join(f"\n    {path}:{line}  {text.strip()[:80]}" for line, text in found)
            yield (
                f"{path}: {len(found)} feste deutsche Texte, erlaubt sind {allowed}. "
                f"Neue gehören in beide Kataloge.{places}"
            )
        elif len(found) < allowed:
            yield (
                f"{path}: nur noch {len(found)} feste deutsche Texte statt {allowed}. "
                "`uv run python scripts/check_texts.py --kuerzen` trägt das ein."
            )
        if main is not None and allowed > main.get(path, 0):
            yield f"{path}: Die Liste darf nur kürzer werden, auf main steht {main.get(path, 0)}."


def read_catalogue(file: Path) -> dict[str, object]:
    def once(pairs: list[tuple[str, object]]) -> dict[str, object]:
        keys = [key for key, _ in pairs]
        if twice := {key for key in keys if keys.count(key) > 1}:
            raise SystemExit(f"{file}: steht zweimal da: {', '.join(sorted(twice))}")
        return dict(pairs)

    return json.loads(file.read_text(encoding="utf-8"), object_pairs_hook=once)


def forms(entry: object) -> dict[str, str]:
    """Ein Text ohne Mehrzahl hat eine einzige Form."""
    return entry if isinstance(entry, dict) else {"": str(entry)}


def compare_catalogues(german: dict[str, object], english: dict[str, object]) -> Iterator[str]:
    for key in sorted(german.keys() ^ english.keys()):
        yield f"{key} fehlt auf {'Englisch' if key in german else 'Deutsch'}"
    for key in sorted(german.keys() & english.keys()):
        one, other = forms(german[key]), forms(english[key])
        if set(one) != set(other) or set(one) not in ({""}, {"one", "other"}):
            yield f"{key}: ein Text oder `one` und `other`, in beiden Sprachen gleich"
            continue
        for form in one:
            # „Eine Aufgabe“ braucht die Zahl nicht, „1 task“ schon.
            optional = {"count"} if form == "one" else set[str]()
            wanted, given = (set(PLACEHOLDER.findall(each[form])) for each in (one, other))
            if (wanted ^ given) - optional:
                yield f"{key}: verschiedene Platzhalter, {sorted(wanted)} und {sorted(given)}"
            if not one[form].strip() or not other[form].strip():
                yield f"{key}: leer"
            if OLD_NAME in one[form] + other[form]:
                yield f"{key}: {OLD_NAME} heißt jetzt Officorama"


def compare_use(keys: set[str], code: str) -> Iterator[str]:
    """Schlüssel stehen im Code immer ausgeschrieben, nie zusammengesetzt."""
    sections = "|".join(sorted({re.escape(key.split(".")[0]) for key in keys}))
    named = set(re.findall(rf"\"((?:{sections})\.[a-z_]+)\"", code))
    called = set(re.findall(r"(?<![.\w])(?:text|sentence)\(\s*\"([^\"]+)\"", code))
    for key in sorted(keys - named):
        yield f"{key} ist unbenutzt"
    for key in sorted((named | called) - keys):
        yield f"{key} steht im Code, aber in keinem Katalog"


def problems(root: Path) -> Iterator[str]:
    files = [each for each in sorted((root / SOURCES).rglob("*")) if each.suffix in READERS]
    page = [each for each in files if each.suffix != ".py"]
    server = [each for each in files if each.suffix == ".py"]
    for folder, users in ((STATIC, page), (f"{SOURCES}/shared", server)):
        german, english = (
            read_catalogue(root / folder / "texts" / f"{name}.json") for name in ("de", "en")
        )
        code = "\n".join(each.read_text(encoding="utf-8") for each in users)
        for problem in (
            *compare_catalogues(german, english),
            *compare_use(german.keys() | english.keys(), code),
        ):
            yield f"{folder}/texts: {problem}"
    listed = read_list((root / LIST).read_text(encoding="utf-8"))
    yield from compare_list(count(root, files), listed, list_on_main(root))


def count(root: Path, files: list[Path]) -> dict[str, list[tuple[int, str]]]:
    found = {each.relative_to(root).as_posix(): fixed_texts(each) for each in files}
    return {path: texts for path, texts in found.items() if texts}


def shorten(root: Path) -> None:
    """Trägt kleinere Zahlen ein. Größere nie, sonst wäre die Liste keine Grenze."""
    file = root / LIST
    content = file.read_text(encoding="utf-8")
    listed = read_list(content)
    files = [root / path for path in listed if (root / path).exists()]
    now = count(root, files)
    left = {path: min(allowed, len(now.get(path, []))) for path, allowed in listed.items()}
    head = [line for line in content.splitlines() if line.startswith("#")]
    rows = [f"{path} {number}" for path, number in sorted(left.items()) if number]
    file.write_text("\n".join([*head, *rows]) + "\n", encoding="utf-8", newline="\n")


def main() -> int:
    parser = argparse.ArgumentParser(description="Prüft die Texte in zwei Sprachen.")
    parser.add_argument("--kuerzen", action="store_true", help="kleinere Zahlen in die Liste")
    parser.add_argument("--wurzel", type=Path, default=Path(__file__).parents[1])
    arguments = parser.parse_args()
    if arguments.kuerzen:
        shorten(arguments.wurzel)
    found = list(problems(arguments.wurzel))
    for problem in found:
        sys.stderr.write(f"{problem}\n")
    return 1 if found else 0


if __name__ == "__main__":
    raise SystemExit(main())
