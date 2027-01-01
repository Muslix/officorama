"""Die Prüfung der Texte in zwei Sprachen (ADR 0024), als Prozess gegen einen kleinen Baum."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from tests.unit.repo import Repo

SCRIPT = Path(__file__).parents[2] / "scripts" / "check_texts.py"
STATIC = "src/officorama/buero/adapters/static"
TEXTS = f"{STATIC}/texts"
SHARED = "src/officorama/shared/texts"
LIST = "scripts/feste_texte.txt"
CARD = f"{STATIC}/card.mjs"
ROLES = "src/officorama/team/roles.py"

type Catalogue = dict[str, object]


class Tree(Repo):
    """Ein Stand, an dem nichts auszusetzen ist: Auf `main` stehen drei feste Texte in der Liste."""

    def __init__(self, folder: Path) -> None:
        super().__init__(folder)
        self.german: Catalogue = {
            "bar.open": "Büro eröffnen",
            "bar.files": {"one": "Eine Datei", "other": "{count} Dateien"},
        }
        self.english: Catalogue = {
            "bar.open": "Open an office",
            "bar.files": {"one": "{count} file", "other": "{count} files"},
        }
        self.write(f"{STATIC}/bar.mjs", 'text("bar.open"); say("bar.files");\n')
        self.write(CARD, 'const a = "Noch nichts";\nconst b = `Aufgabe ${n} fehlt`;\n')
        self.write(ROLES, '"""Nur Beschreibung, für die Leitung."""\n\nNAME = "für alle"\n')
        self.write("src/officorama/closing.py", 'sentence("closing.free")\nrow.text("Aufgabe")\n')
        for language in ("de", "en"):
            self.write(f"{SHARED}/{language}.json", json.dumps({"closing.free": language}))
        self.catalogues()
        self.write(LIST, f"# Kopf\n{CARD} 2\nsrc/officorama/closing.py 1\n{ROLES} 1\n")
        self.git("add", "--all")
        self.git("commit", "--quiet", "-m", "Stand von main")
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")

    def write(self, path: str, content: str) -> None:
        file = self.folder / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding="utf-8", newline="\n")

    def catalogues(self) -> None:
        self.write(f"{TEXTS}/de.json", json.dumps(self.german))
        self.write(f"{TEXTS}/en.json", json.dumps(self.english))

    def check(self, *arguments: str, github: str = "") -> str:
        """Was sie bemängelt; leer, wenn alles stimmt. `github`: Läuft sie dort?"""
        done = subprocess.run(
            [sys.executable, "-X", "utf8", SCRIPT, "--wurzel", self.folder, *arguments],
            capture_output=True,
            encoding="utf-8",
            check=False,
            env=os.environ | {"GITHUB_ACTIONS": github},
        )
        assert done.returncode == (1 if done.stderr else 0)
        assert "Traceback" not in done.stderr
        return done.stderr


@pytest.fixture
def tree(tmp_path: Path) -> Tree:
    return Tree(tmp_path / "baum")


def test_nothing_to_complain_about(tree: Tree) -> None:
    assert tree.check() == ""


@pytest.mark.parametrize(
    ("german", "english", "complaint"),
    [
        ({"bar.new": "Neu"}, {}, "bar.new fehlt auf Englisch"),
        ({}, {"bar.new": "New"}, "bar.new fehlt auf Deutsch"),
        (
            {"bar.open": "{name} öffnen"},
            {"bar.open": "Open {nmae}"},
            "bar.open: verschiedene Platzhalter, ['name'] und ['nmae']",
        ),
        (
            {"bar.files": {"one": "Eine Datei von {name}", "other": "{count} Dateien"}},
            {},
            "bar.files: verschiedene Platzhalter, ['name'] und ['count']",
        ),
        ({}, {"bar.files": "{count} files"}, "bar.files: ein Text oder `one` und `other`"),
        (
            {"bar.files": {"other": "{count} Dateien"}},
            {"bar.files": {"other": "{count} files"}},
            "bar.files: ein Text oder `one` und `other`",
        ),
        ({}, {"bar.open": " "}, "bar.open: leer"),
        ({"bar.old": "Alt"}, {"bar.old": "Old"}, "bar.old ist unbenutzt"),
        ({"bar.open": "Teambüro öffnen"}, {}, "bar.open: Teambüro heißt jetzt Officorama"),
        ({}, {"bar.open": "Open Teambüro"}, "bar.open: Teambüro heißt jetzt Officorama"),
    ],
)
def test_both_catalogues_have_to_match(
    tree: Tree, german: Catalogue, english: Catalogue, complaint: str
) -> None:
    tree.german |= german
    tree.english |= english
    tree.catalogues()
    assert f"{TEXTS}: {complaint}" in tree.check()


def test_a_key_that_stands_twice_in_a_catalogue(tree: Tree) -> None:
    tree.write(f"{TEXTS}/en.json", '{"bar.open": "Open", "bar.open": "Open an office"}')
    assert "steht zweimal da: bar.open" in tree.check()


@pytest.mark.parametrize(
    ("path", "code", "key"),
    [
        (f"{STATIC}/new.mjs", 'say(node, { title: "bar.opne" });', "bar.opne"),
        (f"{STATIC}/new.mjs", 'text("opne");', "opne"),
        ("src/officorama/new.py", 'sentence(\n    "nowhere.free")', "nowhere.free"),
    ],
)
def test_a_key_that_no_catalogue_knows(tree: Tree, path: str, code: str, key: str) -> None:
    tree.write(path, code)
    assert f"{key} steht im Code, aber in keinem Katalog" in tree.check()


@pytest.mark.parametrize(
    ("path", "code", "words"),
    [
        (f"{STATIC}/new.mjs", "const a = 'Noch nichts';", ":1  Noch nichts"),
        (f"{STATIC}/new.mjs", "\nconst a = `Seit ${wait(`${n} h`)} fertig`;", ":2  Seit … fertig"),
        (f"{STATIC}/new.html", '<p title="Alle Büros">', ":1  Alle Büros"),
        (f"{STATIC}/new.html", "<p>Niemand da</p>", ":1  Niemand da"),
        ("src/officorama/new.py", 'a = 1\nb = f"{a} fehlt"', ":2  … fehlt"),
        ("src/officorama/new.py", 'a = 1\nb = """\\\nNoch nichts\n"""', ":2  Noch nichts"),
    ],
)
def test_a_new_file_may_not_hold_fixed_german(tree: Tree, path: str, code: str, words: str) -> None:
    tree.write(path, code)
    complaint = tree.check()
    assert f"{path}: 1 feste deutsche Texte, erlaubt sind 0." in complaint
    assert f"{path}{words}" in complaint
    # Auch nicht, wenn man sie selbst einträgt.
    with (tree.folder / LIST).open("a", encoding="utf-8") as listed:
        listed.write(f"{path} 1\n")
    assert tree.check() == (f"{path}: Die Liste darf nur kürzer werden, auf main steht 0.\n")


@pytest.mark.parametrize(
    ("path", "code"),
    [
        (f"{STATIC}/new.mjs", '// "Noch nichts"\n/* `Noch nichts` */ const a = /["`]/;'),
        (f"{STATIC}/new.mjs", 'const a = "Büros"; // kein Text: Name in der Schnittstelle'),
        (f"{STATIC}/new.mjs", 'const a = ["zustand", "#nicht-da", "/api/alle", "Officorama"];'),
        ("src/officorama/new.py", 'logger.warning("Fehlt noch: %s", name)'),
        ("src/officorama/new.py", 'class A:\n    b: int\n    """Noch nichts."""'),
        ("src/officorama/new.py", 'A = "Nächste Aufgabe"  # kein Text: Spalte in AUFGABEN.md'),
        (
            "src/officorama/new.py",
            'A = """\\\n# Aufgaben\n\nNoch nichts\n"""  # kein Text: Vorlage',
        ),
    ],
)
def test_what_nobody_reads_on_the_screen_may_stay_german(tree: Tree, path: str, code: str) -> None:
    tree.write(path, code)
    assert tree.check() == ""


def test_one_more_fixed_text_in_a_listed_file(tree: Tree) -> None:
    tree.write(CARD, 'const a = ["Noch nichts", "Aufgabe fehlt", "Karte schließen"];')
    assert f"{CARD}: 3 feste deutsche Texte, erlaubt sind 2." in tree.check()


def test_after_a_move_the_list_has_to_shrink_and_does_it_by_itself(tree: Tree) -> None:
    tree.write(CARD, 'const a = "Noch nichts";')
    (tree.folder / ROLES).unlink()
    complaint = tree.check()
    assert f"{CARD}: nur noch 1 feste deutsche Texte statt 2." in complaint
    assert f"{ROLES}: nur noch 0 feste deutsche Texte statt 1." in complaint
    assert tree.check("--kuerzen") == ""
    listed = (tree.folder / LIST).read_text(encoding="utf-8")
    assert listed == f"# Kopf\n{CARD} 1\nsrc/officorama/closing.py 1\n"


def test_shortening_never_lets_more_in(tree: Tree) -> None:
    tree.write(CARD, 'const a = ["Noch nichts", "Aufgabe fehlt", "Karte schließen"];')
    before = (tree.folder / LIST).read_bytes()
    assert "erlaubt sind 2" in tree.check("--kuerzen")
    assert (tree.folder / LIST).read_bytes() == before


def test_in_the_ci_the_commit_before_counts_as_main(tree: Tree) -> None:
    assert "Zum Vergleichen mit main fehlt HEAD^1" in tree.check(github="true")
    tree.write(f"{STATIC}/new.mjs", 'const a = "Noch nichts";')
    with (tree.folder / LIST).open("a", encoding="utf-8") as listed:
        listed.write(f"{STATIC}/new.mjs 1\n")
    tree.git("add", "--all")
    tree.git("commit", "--quiet", "-m", "Neue Datei")
    # Was der Runner noch von früher als `origin/main` kennt, zählt nicht.
    tree.git("update-ref", "refs/remotes/origin/main", "HEAD")
    assert tree.check() == ""
    assert "auf main steht 0" in tree.check(github="true")


def test_without_main_there_is_nothing_to_compare_with(tree: Tree) -> None:
    tree.git("update-ref", "-d", "refs/remotes/origin/main")
    assert "Zum Vergleichen mit main fehlt origin/main" in tree.check()


def test_as_long_as_main_has_no_list_any_list_will_do(tree: Tree) -> None:
    tree.git("rm", "--quiet", "--cached", LIST)
    tree.git("commit", "--quiet", "-m", "Noch ohne Liste")
    tree.git("update-ref", "refs/remotes/origin/main", "HEAD")
    assert tree.check() == ""
