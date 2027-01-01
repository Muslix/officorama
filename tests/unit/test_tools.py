import pytest

from officorama.buero.domain.readings import Activity as ShownActivity
from officorama.sitzungen.domain.activity import Activity
from officorama.sitzungen.domain.tools import LONGEST_SENTENCE, activity_of, sentence_of, shorten
from tests.unit.language import said


def test_the_activities_are_those_of_the_interface() -> None:
    assert {activity.value for activity in Activity} == {shown.value for shown in ShownActivity}


@pytest.mark.parametrize(
    ("tool", "activity"),
    [
        ("Read", Activity.READING),
        ("Grep", Activity.READING),
        ("WebSearch", Activity.READING),
        ("mcp__godot__get_scene", Activity.READING),
        ("Edit", Activity.WRITING),
        ("Write", Activity.WRITING),
        ("SendMessage", Activity.WRITING),
        ("Agent", Activity.THINKING),
        ("AskUserQuestion", Activity.THINKING),
    ],
)
def test_activity_of_a_tool(tool: str, activity: Activity) -> None:
    assert activity_of(tool, {}) is activity


@pytest.mark.parametrize("tool", ["Bash", "PowerShell"])
def test_a_shell_does_what_its_command_does(tool: str) -> None:
    assert activity_of(tool, {"command": "godot --path game"}) is Activity.TESTING


@pytest.mark.parametrize(
    ("tool", "given", "sentence"),
    [
        (
            "Bash",
            {"command": "ls", "description": "Prüft die\nneue  Karte"},
            "Prüft die neue Karte",
        ),
        ("Bash", {"command": "cd a && godot --path ."}, "Führt godot aus"),
        ("Bash", {}, "Benutzt Bash"),
        ("Read", {"file_path": "E:\\Beispiel\\game\\tor.gd"}, "Liest tor.gd"),
        ("Edit", {"file_path": "/home/beispiel/tor.gd"}, "Ändert tor.gd"),
        ("Write", {"file_path": "tor.gd"}, "Schreibt tor.gd"),
        ("Read", {}, "Benutzt Read"),
        ("Grep", {"pattern": "func _ready"}, "Sucht „func _ready“"),
        ("WebFetch", {"url": "https://docs.example.org/a?b=c"}, "Liest docs.example.org"),
        ("SendMessage", {"to": "Grafik"}, "Schreibt an Grafik"),
        ("SendMessage", {"to": "uds:\\\\.\\pipe\\x"}, "Schreibt an eine andere Sitzung"),
        ("AskUserQuestion", {"questions": [{"question": "Tor oder Tür?"}]}, "Tor oder Tür?"),
        ("AskUserQuestion", {"questions": ["?"]}, "Hat eine Frage"),
        ("AskUserQuestion", {"questions": []}, "Hat eine Frage"),
        ("TodoWrite", {}, "Ordnet die eigenen Aufgaben"),
        ("mcp__godot__run_scene", {}, "Benutzt run scene (godot)"),
        ("Neuheit", {"description": 5}, "Benutzt Neuheit"),
    ],
)
def test_sentence_of_a_tool(tool: str, given: dict[str, object], sentence: str) -> None:
    assert said(sentence_of(tool, given)) == sentence


def test_a_long_description_becomes_one_short_line() -> None:
    sentence = said(sentence_of("Bash", {"description": "Wort " * 1000}))
    assert len(sentence) <= LONGEST_SENTENCE
    assert sentence.endswith("Wort…")
    assert shorten("  genau \n so ") == "genau so"
