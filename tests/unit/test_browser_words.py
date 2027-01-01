"""Der Browser-Code kennt dieselben Wörter wie der Server."""

import json
import re
from pathlib import Path

from officorama.buero.domain.handovers import HandoverStand
from officorama.buero.domain.outfits import USUAL, Outfit
from officorama.buero.domain.readings import Desk, WallColour
from officorama.buero.domain.roles import GUESTS, ROLES, TEAM_ROLES
from officorama.buero.domain.templates import LONGEST_NAME
from officorama.main import STATIC
from officorama.shared.language import Language
from officorama.shared.roles import Part
from officorama.steuerung.domain.enclosures import LARGEST, MOST
from officorama.steuerung.domain.models import EFFORTS, MODELS, PRESET
from officorama.steuerung.domain.post import LONGEST_TEXT
from officorama.team.domain.founding import (
    LONGEST_ROLE,
    LONGEST_TASK,
    Kind,
    suggested,
    task_from,
)

ROOM = STATIC / "room"


def words(file: Path, block: str, word: str) -> set[str]:
    """Die Treffer von `word` in dem Teil der Datei, auf den `block` passt."""
    found = re.search(block, file.read_text(encoding="utf-8"), re.DOTALL)
    assert found, block
    return set(re.findall(word, found[0], re.MULTILINE))


def test_the_room_has_every_wall_colour() -> None:
    walls = words(ROOM / "colours.mjs", r"const WALLS = \{.*?\}", r"^\s+(\w+):")
    assert walls == {colour.value for colour in WallColour}


def test_the_room_has_every_desk() -> None:
    desks = words(ROOM / "floorplan.mjs", r"export const DESKS = \[.*?\];", r'desk\("(\w+)"')
    assert desks == {desk.value for desk in Desk}


def test_the_room_has_something_to_put_on_the_desk_for_every_outfit() -> None:
    sets = words(ROOM / "props.mjs", r"const SETS = \{.*?\n\};", r"^  (\w+)\(")
    choice = words(STATIC / "founding.mjs", r"const OUTFITS = \{.*?\};", r"^\s+(\w+):")
    assert sets == choice == {outfit.value for outfit in Outfit}


def test_the_page_knows_which_roles_bring_along_what_is_on_their_desk() -> None:
    pairs = words(STATIC / "founding.mjs", r"const USUAL_OUTFITS = \{.*?\};", r'\w+: "\w*"')
    known = {role: outfit.strip('"') for role, outfit in (pair.split(": ") for pair in pairs)}
    assert known == {role: outfit.value if outfit else "" for role, outfit in USUAL.items()}


def test_the_card_has_a_sentence_for_every_unknown_age_of_a_handover() -> None:
    """Die beiden anderen Werte zeigt die Vorführung, für sie setzt die Karte den Satz zusammen."""
    known = words(STATIC / "facts.mjs", r"const HANDOVER_UNKNOWN = \{.*?\};", r"(\w+): \"")
    composed = {HandoverStand.WRITTEN, HandoverStand.NONE}
    assert known == {stand.value for stand in HandoverStand if stand not in composed}


def test_the_page_refuses_what_the_server_would_refuse() -> None:
    code = (STATIC / "steering.mjs").read_text(encoding="utf-8")
    assert f"export const LONGEST = {LONGEST_TEXT};" in code
    assert f"export const LARGEST = {LARGEST // 1024**2} * 1024 * 1024;" in code
    assert f"export const MOST = {MOST};" in code


def test_the_ready_templates_use_exactly_the_roles_every_office_starts() -> None:
    file = STATIC / "templates.mjs"
    assert words(file, r"const READY = \[.*?\];", r'(?:de|en): "(\w+)"') == set(GUESTS)
    code = file.read_text(encoding="utf-8")
    assert f"export const LONGEST_TASK = {LONGEST_TEXT};" in code
    assert f"export const LONGEST_NAME = {LONGEST_NAME};" in code


def test_the_page_offers_exactly_the_models_and_efforts_the_server_takes() -> None:
    file = STATIC / "models.mjs"
    assert words(file, r"export const MODELS = \{.*?\};", r"^\s+(\w+):") == set(MODELS)
    assert words(file, r"export const EFFORTS = \{.*?\};", r"^\s+(\w+):") == set(EFFORTS)
    preset = words(file, r"export const PRESET = .*?;", r'"(\w+)"')
    assert preset == {PRESET.model, PRESET.effort}


def test_the_page_says_of_every_role_the_office_knows_what_it_does() -> None:
    pairs = words(STATIC / "roles.mjs", r"const DOES = \{.*?\};", r'\w+: "[\w.]+"')
    keys = {role: key.strip('"') for role, key in (pair.split(": ") for pair in pairs)}
    for part in Part:
        # Beide Namen haben denselben Satz.
        assert len({keys.get(name) for name in part.value}) == 1
    english = {part.named(Language.ENGLISH) for part in Part} - {"Sound", "Research", "Writing"}
    assert set(keys) == {*ROLES, *TEAM_ROLES, *GUESTS, *english}
    for language in ("de", "en"):
        texts = json.loads((STATIC / "texts" / f"{language}.json").read_text(encoding="utf-8"))
        assert all(texts[key].strip() for key in keys.values())
    german = json.loads((STATIC / "texts" / "de.json").read_text(encoding="utf-8"))
    said = {role: german[key] for role, key in keys.items()}
    assert said["Tester"] == "probiert fertige Aufgaben aus und meldet Fehler"
    assert said["Prüfer"].startswith("kommt nur zum Rückblick und misst, ob die letzte Änderung")


def test_the_page_has_a_task_for_every_role_the_server_suggests() -> None:
    """Den Satz schreibt die Seite ins Feld, und der Server nimmt ihn an."""
    file = STATIC / "roles.mjs"
    pairs = words(file, r"const DOES = \{.*?\};", r'\w+: "[\w.]+"')
    also = words(file, r"const ALSO = \{.*?\};", r'\w+: "[\w.]+"')
    keys = {role: key.strip('"') for role, key in (pair.split(": ") for pair in pairs | also)}
    for language in ("de", "en"):
        texts = json.loads((STATIC / "texts" / f"{language}.json").read_text(encoding="utf-8"))
        names = {role for each in Language for roles in suggested(each).values() for role in roles}
        for role in names:
            assert task_from(role, texts[keys[role]]) == texts[keys[role]]


def test_team_founding_knows_the_same_kinds_and_limits() -> None:
    file = STATIC / "founding.mjs"
    kinds = words(file, r"const KINDS = \{.*?\};", r"^\s+(\w+):")
    assert kinds == {kind.value for kind in Kind}
    code = file.read_text(encoding="utf-8")
    assert f"export const LONGEST_ROLE = {LONGEST_ROLE};" in code
    assert f"export const LONGEST_TASK = {LONGEST_TASK};" in code


def test_both_fonts_come_with_their_licence() -> None:
    fonts = STATIC / "fonts"
    for font in fonts.glob("*.woff2"):
        licence = (fonts / f"OFL-{font.stem}.txt").read_text(encoding="utf-8")
        assert "SIL OPEN FONT LICENSE Version 1.1" in licence
    assert len(list(fonts.glob("*.woff2"))) == 2
