"""Das Startskript tippt `/clear`: jede Bedingung, unter der es das nicht darf (docs/adr/0042)."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from officorama.steuerung.adapters import clearing, hook
from officorama.steuerung.adapters.mailbox_folders import MailboxFolders
from officorama.steuerung.domain.clearing import Clearing, Outcome
from officorama.steuerung.domain.post import NotSteerableError

LOOKED = 1_800_000_000.0
RULE = "─" * 40
WAKE = "Nimm jetzt Karte 18."


COMMANDS = {
    "/exit": (
        "/exit                     Exit the CLI",
        "/context                  Show what fills the context",
        "/usage-credits            Configure usage credits or …",
    ),
    "/clear": (
        "/clear                    Start a new conversation",
        "/context                  Show what fills the context",
    ),
}
"""Die Vorschläge, die Claude Code 2.1.358 unter die Eingabezeile zeichnet, wenn man das tippt."""


def suggestions(word: str, pointer: str = ">", chosen: int = 0) -> list[str]:
    rows = COMMANDS.get(word, COMMANDS["/exit"])
    return [f"  {pointer if number == chosen else ' '} {row}" for number, row in enumerate(rows)]


def screen(typed: str = "", *below: str) -> list[str]:
    first, *more = typed.split("\n")
    return ["● Fertig.", "", RULE, f"❯\xa0{first}", *(f"  {row}" for row in more), RULE, *below]


@dataclass
class FakeConsole:
    """Die Eingabezeile von Claude Code. `entered` ist, was nach der Eingabetaste geschieht."""

    entered: Callable[[str], None]
    text: str = ""
    rows: list[str] | None = None
    typed: list[str] = field(default_factory=list[str])
    beside: str = ""
    """Das tippt der Nutzer im selben Augenblick."""
    below: Callable[[str], list[str]] = lambda _: []
    """Was unter der Eingabezeile steht, je nachdem, was darin steht."""
    marked: bool = False
    erased: Callable[[], None] = lambda: None
    """Was der Nutzer tut, während das Skript sein Wort herausnimmt."""

    def show(self) -> list[str]:
        return screen(self.text, *self.below(self.text)) if self.rows is None else self.rows

    def type(self, text: str) -> None:
        self.typed.append(text)
        self.text += text + self.beside

    def enter(self) -> None:
        self.typed.append("⏎")
        sent, self.text = self.text, ""
        self.entered(sent)

    def erase(self) -> None:
        self.typed.append("⌫")
        self.text = self.text[:-1]
        self.erased()

    def tools(self) -> dict[str, Callable[..., object]]:
        return {
            "rows": self.show,
            "type": self.type,
            "enter": self.enter,
            "erase": self.erase,
            "marked": lambda: self.marked,
        }


class Scene:
    def __init__(self, root: Path) -> None:
        self.folders = MailboxFolders(root)
        self.folders.create("k-1", "geheim", {})
        self.folder = root / "k-1"
        self.put(hook.SESSION, "s-1")
        self.put(hook.FREE, "", at=LOOKED - 60)
        self.console = FakeConsole(lambda _: self.put(hook.SESSION, "s-2"))
        self.alone = True
        """Kein Hook stellt gerade etwas zu."""

    def put(self, name: str, text: str = "", at: float | None = None) -> None:
        file = self.folder / name
        file.write_text(text, encoding="utf-8")
        if at is not None:
            os.utime(file, (at, at))

    def ask(self, number: str = "b-1", afterwards: str | None = WAKE) -> None:
        looked = datetime.fromtimestamp(LOOKED, UTC)
        self.folders.clear("k-1", Clearing(number, "s-1", looked, afterwards), looked)

    def sends_home(self, number: str = "b-1") -> None:
        looked = datetime.fromtimestamp(LOOKED, UTC)
        self.folders.leave("k-1", Clearing(number, "s-1", looked))

    @property
    def left(self) -> Outcome | None:
        [box] = self.folders.all()
        return box.left.outcome if box.left else None

    def look(self) -> None:
        clearing.look(str(self.folder), self.console.tools(), lambda _: self.alone)

    @property
    def outcome(self) -> Outcome | None:
        [box] = self.folders.all()
        return box.cleared.outcome if box.cleared else None

    @property
    def waiting(self) -> list[str]:
        [box] = self.folders.all()
        return [each.text for each in box.letters if each.delivered is None]

    def refuses(self, why: Outcome) -> None:
        """Nichts ist getippt, und die Nachricht für danach bekommt niemand."""
        self.look()
        assert (self.outcome, self.console.typed) == (why, [])
        assert list(self.folder.glob("*" + clearing.AFTERWARDS)) == []


@pytest.fixture
def scene(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Scene:
    monkeypatch.setattr(clearing, "LOOK_AGAIN", 0.001)
    monkeypatch.setattr(clearing, "SHOWS_WITHIN", 0.02)
    monkeypatch.setattr(clearing, "CLEARS_WITHIN", 0.02)
    monkeypatch.setattr(clearing, "WAKES_WITHIN", 0.02)
    return Scene(tmp_path)


def test_both_scripts_mean_the_same_files() -> None:
    """Beide laufen für sich und können nichts voneinander laden."""
    assert (clearing.HOLD, clearing.FREE, clearing.INQUIRY, clearing.SESSION, clearing.WAITING) == (
        hook.HOLD,
        hook.FREE,
        hook.INQUIRY,
        hook.SESSION,
        hook.WAITING,
    )
    assert f"{hook.QUIET}.txt" == clearing._QUIET  # pyright: ignore[reportPrivateUsage]
    assert clearing.LOCK == hook._LOCK  # pyright: ignore[reportPrivateUsage]
    assert clearing._ASKS == (hook.APPROVAL, hook.ANSWER)  # pyright: ignore[reportPrivateUsage]


def test_the_script_knows_every_outcome_the_office_knows() -> None:
    said = {
        clearing.DONE,
        *(clearing.LATE, clearing.OTHER, clearing.BUSY, clearing.HELD, clearing.ASKING),
        *(clearing.POST, clearing.DIALOG, clearing.TEXT, clearing.NOTHING),
    }
    assert said == {each.value for each in Outcome}


def test_it_types_clear_and_only_then_the_message_counts(scene: Scene) -> None:
    scene.ask()
    assert scene.waiting == []
    scene.look()
    assert scene.console.typed == ["/clear", "⏎"]
    assert (scene.outcome, scene.waiting) == (Outcome.DONE, [WAKE])
    scene.look()  # Jede Bitte gilt einmal.
    assert scene.console.typed == ["/clear", "⏎"]


def test_without_a_next_card_nobody_is_woken(scene: Scene) -> None:
    scene.ask(afterwards=None)
    scene.look()
    assert (scene.outcome, scene.waiting) == (Outcome.DONE, [])


def test_an_empty_conversation_is_free_even_if_no_hook_said_so(scene: Scene) -> None:
    def cleared(_sent: str) -> None:
        scene.put(hook.SESSION, "s-2")
        (scene.folder / hook.FREE).unlink()

    scene.console.entered = cleared
    scene.ask()
    scene.look()
    assert (scene.folder / hook.FREE).exists()


def test_nothing_happens_without_a_request_or_with_a_broken_one(scene: Scene) -> None:
    scene.look()
    for broken in ("", "{", "[]", "{}"):
        scene.put(clearing.ORDER, broken)
        scene.look()
    assert (scene.outcome, scene.console.typed) == (None, [])


def test_a_new_request_counts_after_a_broken_answer(scene: Scene) -> None:
    scene.put(clearing.ANSWER, "kaputt")
    scene.ask()
    scene.look()
    assert scene.outcome is Outcome.DONE


def test_an_old_request_no_longer_counts(scene: Scene) -> None:
    """Der PC war im Ruhezustand, oder das Skript stand still."""
    scene.ask()
    os.utime(scene.folder / clearing.ORDER, (1, 1))
    scene.refuses(Outcome.LATE)


def test_a_message_that_is_being_delivered_comes_first(scene: Scene) -> None:
    scene.alone = False
    scene.ask()
    scene.refuses(Outcome.POST)


def test_a_message_at_the_last_moment_comes_first(scene: Scene) -> None:
    scene.ask()
    scene.folders.write("k-1", "Halt, noch etwas", datetime.fromtimestamp(LOOKED, UTC))
    scene.refuses(Outcome.POST)
    assert scene.waiting == ["Halt, noch etwas"]


def test_a_message_during_clear_waits_for_the_new_conversation(scene: Scene) -> None:
    """Solange das Skript das Schloss hat, stellt kein Hook sie dem alten Gespräch zu."""

    def cleared(_sent: str) -> None:
        scene.folders.write("k-1", "Und danach die Möwen", datetime.fromtimestamp(LOOKED, UTC))
        scene.put(hook.SESSION, "s-2")

    scene.console.entered = cleared
    scene.ask()
    scene.look()
    assert sorted(scene.waiting) == sorted([WAKE, "Und danach die Möwen"])


@pytest.mark.parametrize(
    ("file", "why"),
    [
        (hook.HOLD, Outcome.HELD),
        (hook.APPROVAL, Outcome.ASKING),
        (hook.ANSWER, Outcome.ASKING),
        (hook.INQUIRY, Outcome.ASKING),
    ],
)
def test_on_hold_or_with_a_question_nothing_is_typed(scene: Scene, file: str, why: Outcome) -> None:
    scene.ask()
    scene.put(file, "etwas")
    scene.refuses(why)


def test_whoever_works_or_worked_since_the_office_looked_is_left_alone(scene: Scene) -> None:
    scene.ask()
    scene.put(hook.FREE, at=LOOKED + 1)  # Dazwischen lief ein Zug.
    scene.refuses(Outcome.BUSY)
    (scene.folder / hook.FREE).unlink()
    scene.ask("b-2")
    scene.refuses(Outcome.BUSY)


def test_another_conversation_is_never_emptied(scene: Scene) -> None:
    scene.ask()
    scene.put(hook.SESSION, "s-9")
    scene.refuses(Outcome.OTHER)
    (scene.folder / hook.SESSION).unlink()
    scene.ask("b-2")
    scene.refuses(Outcome.OTHER)


@pytest.mark.parametrize("typed", ["Bau bitte", "Zeile eins\nZeile zwei", "/clear"])
def test_what_the_user_began_to_type_stays(scene: Scene, typed: str) -> None:
    scene.console.text = typed
    scene.ask()
    scene.refuses(Outcome.TEXT)
    assert scene.console.text == typed


@pytest.mark.parametrize(
    "rows",
    [
        [],
        ["● Fertig."],
        [RULE, "Darf ich das?", "❯ 1. Ja", "  2. Nein"],
        [RULE, "Modell wählen", RULE, "❯ Opus"],
        [RULE, RULE],
        screen("", "❯ 1. Ja", "  2. Nein"),
    ],
)
def test_with_a_dialog_open_nothing_is_typed(scene: Scene, rows: list[str]) -> None:
    scene.console.rows = rows
    scene.ask()
    scene.refuses(Outcome.DIALOG)


def test_while_something_is_marked_nothing_is_typed(scene: Scene) -> None:
    """Claude Code steht still und läse das Wort erst, wenn der Nutzer die Markierung aufhebt."""
    scene.console.marked = True
    scene.ask()
    scene.refuses(Outcome.DIALOG)


def test_the_prompt_is_found_with_or_without_a_frame() -> None:
    assert clearing.typed(screen("Bau", "  ? für Hilfe")) == "Bau"
    framed = ["╭" + RULE + "╮", "│ > /clear   │", "╰" + RULE + "╯", "  ? für Hilfe"]
    assert clearing.typed(framed) == "/clear"


def test_if_the_user_types_at_the_same_moment_nothing_is_sent(scene: Scene) -> None:
    scene.console.beside = " bitte"
    scene.ask()
    scene.look()
    assert (scene.outcome, scene.console.typed) == (Outcome.TEXT, ["/clear"])
    assert scene.waiting == []


def test_what_was_refused_once_is_not_tried_again(scene: Scene) -> None:
    """Der angefangene Text ist weg, aber der Nutzer weiß schon, dass es nicht ging."""
    scene.console.text = "Bau bitte"
    scene.ask()
    scene.refuses(Outcome.TEXT)
    scene.console.text = ""
    scene.refuses(Outcome.TEXT)


def test_clear_without_effect_leaves_everything_as_it_was(scene: Scene) -> None:
    scene.console.entered = lambda _: None
    scene.ask()
    scene.look()
    assert (scene.outcome, scene.waiting) == (Outcome.NOTHING, [])
    assert list(scene.folder.glob("*" + clearing.AFTERWARDS)) == []


class Locked:
    """Windows gibt eine Datei gerade nicht her, `times` Mal."""

    def __init__(self, real: Callable[..., Any], name: str, times: int) -> None:
        self.real, self.name, self.times = real, name, times

    def __call__(self, *given: Any) -> Any:
        if self.times and any(str(each).endswith(self.name) for each in given):
            self.times -= 1
            raise PermissionError
        return self.real(*given)


def test_a_message_locked_for_a_moment_still_arrives(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    scene.ask()
    monkeypatch.setattr(clearing.os, "replace", Locked(os.replace, clearing.AFTERWARDS, 2))
    scene.look()
    assert (scene.outcome, scene.waiting) == (Outcome.DONE, [WAKE])


def test_a_message_locked_for_long_arrives_later(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Ihr Kontext ist schon leer. Ginge die Nachricht verloren, weckte sie niemand."""
    scene.ask()
    locked = Locked(os.replace, clearing.AFTERWARDS, 1_000_000)
    monkeypatch.setattr(clearing.os, "replace", locked)
    scene.look()
    assert (scene.outcome, scene.waiting) == (Outcome.DONE, [])
    locked.times = 0
    scene.look()
    scene.look()
    assert scene.waiting == [WAKE]
    assert scene.console.typed == ["/clear", "⏎"]


def test_after_clear_a_locked_file_is_no_reason_to_fail(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Der Hook schreibt die neue Sitzung gerade, und das Zeichen für „frei“ ist gesperrt."""
    read, write = Locked(clearing._read, hook.SESSION, 0), Locked(clearing._write, hook.FREE, 1)  # pyright: ignore[reportPrivateUsage]

    def cleared(_sent: str) -> None:
        scene.put(hook.SESSION, "s-2")
        (scene.folder / hook.FREE).unlink()
        read.times = 1

    monkeypatch.setattr(clearing, "_read", read)
    monkeypatch.setattr(clearing, "_write", write)
    scene.console.entered = cleared
    scene.ask()
    scene.look()
    assert (scene.outcome, scene.waiting) == (Outcome.DONE, [WAKE])
    assert (scene.folder / hook.FREE).exists()
    assert (read.times, write.times) == (0, 0)


def test_if_the_message_is_already_gone_that_is_no_reason_to_fail(scene: Scene) -> None:
    scene.ask()
    [letter] = scene.folder.glob("*" + clearing.AFTERWARDS)
    letter.unlink()
    scene.put(hook.HOLD)
    scene.look()
    assert scene.outcome is Outcome.HELD


def test_a_request_needs_a_mailbox_and_names_no_text_to_type(scene: Scene) -> None:
    looked = datetime.fromtimestamp(LOOKED, UTC)
    for afterwards in (None, WAKE):
        with pytest.raises(NotSteerableError):
            scene.folders.clear("k-9", Clearing("b-1", "s-1", looked, afterwards), looked)
    scene.ask()
    order = json.loads((scene.folder / clearing.ORDER).read_text(encoding="utf-8"))
    assert order.keys() == {"id", "sitzung", "gesehen", "danach"}
    assert WAKE not in json.dumps(order)


def test_it_types_exit_once_and_never_clear(scene: Scene) -> None:
    scene.sends_home()
    scene.look()
    scene.look()
    assert scene.console.typed == ["/exit", "⏎"]
    assert (scene.left, scene.outcome) == (Outcome.DONE, None)


@pytest.mark.parametrize(
    ("file", "why"), [(hook.HOLD, Outcome.HELD), (hook.APPROVAL, Outcome.ASKING)]
)
def test_nobody_who_is_not_free_is_ended(scene: Scene, file: str, why: Outcome) -> None:
    scene.sends_home()
    scene.put(file, "etwas")
    scene.look()
    assert (scene.left, scene.console.typed) == (why, [])


def test_whoever_works_again_or_types_is_not_ended(scene: Scene) -> None:
    scene.sends_home()
    scene.console.text = "Bau bitte"
    scene.look()
    assert (scene.left, scene.console.typed) == (Outcome.TEXT, [])
    scene.console.text = ""
    scene.sends_home("b-2")
    scene.put(hook.FREE, at=LOOKED + 1)
    scene.look()
    assert (scene.left, scene.console.typed) == (Outcome.BUSY, [])


def test_a_message_at_the_last_moment_keeps_her_here(scene: Scene) -> None:
    """Auch „Doch weitermachen“ ist eine Nachricht."""
    scene.sends_home()
    scene.folders.write("k-1", "Doch weiter", datetime.fromtimestamp(LOOKED, UTC))
    scene.look()
    assert (scene.left, scene.console.typed) == (Outcome.POST, [])


def test_an_old_or_locked_request_ends_nobody(scene: Scene) -> None:
    scene.sends_home()
    os.utime(scene.folder / clearing.LEAVE, (1, 1))
    scene.look()
    assert scene.left is Outcome.LATE
    scene.sends_home("b-2")
    (scene.folder / hook.SESSION).unlink()
    scene.look()
    assert (scene.left, scene.console.typed) == (Outcome.OTHER, [])


def test_a_request_taken_back_ends_nobody(scene: Scene) -> None:
    scene.sends_home()
    scene.folders.stay("k-1")
    scene.folders.stay("k-1")
    scene.look()
    assert (scene.left, scene.console.typed) == (None, [])


def test_a_request_to_leave_needs_a_mailbox(scene: Scene) -> None:
    with pytest.raises(NotSteerableError):
        scene.folders.leave("k-9", Clearing("b-1", "s-1", datetime.fromtimestamp(LOOKED, UTC)))


# Was unter der Eingabezeile steht (TB-175)


def asks(scene: Scene, word: str, number: str = "b-1") -> None:
    if word == clearing.FAREWELL:
        scene.sends_home(number)
    else:
        scene.ask(number)


def answer(scene: Scene, word: str) -> Outcome | None:
    return scene.left if word == clearing.FAREWELL else scene.outcome


both = pytest.mark.parametrize("word", ["/exit", "/clear"])


@both
@pytest.mark.parametrize("pointer", [">", "❯"])
def test_the_list_of_commands_does_not_keep_enter_away(
    scene: Scene, word: str, pointer: str
) -> None:
    scene.console.below = lambda text: suggestions(text, pointer) if text else []
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.typed) == (Outcome.DONE, [word, "⏎"])
    assert not (scene.folder / clearing.TYPED).exists()


def test_the_screen_from_the_pc_of_the_user(scene: Scene) -> None:
    """Zeile für Zeile, wie es dort stand."""
    empty = ["─" * 36, "> ", "─" * 36]
    full = [
        "─" * 36,
        "> /exit",
        "─" * 36,
        "  > /exit                     Exit the CLI",
        "    /context                  Show what fills the context",
        "    /usage-credits            Configure usage credits or …",
    ]
    tools = scene.console.tools() | {"rows": lambda: full if scene.console.text else empty}
    scene.sends_home()
    clearing.look(str(scene.folder), tools, lambda _: True)
    assert (scene.left, scene.console.typed) == (Outcome.DONE, ["/exit", "⏎"])


@both
def test_with_another_command_chosen_it_takes_its_own_word_out(scene: Scene, word: str) -> None:
    scene.console.below = lambda text: suggestions(word, chosen=1) if text else []
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.text) == (Outcome.DIALOG, "")
    assert scene.console.typed == [word, *"⌫" * len(word)]
    assert not (scene.folder / clearing.TYPED).exists()


@both
@pytest.mark.parametrize(
    "dialog", [["❯ 1. Ja", "  2. Nein"], ["> /exit  Exit", "> /clear  Clear"], [">"]]
)
def test_a_dialog_that_opens_meanwhile_gets_no_key(
    scene: Scene, word: str, dialog: list[str]
) -> None:
    scene.console.below = lambda text: dialog if text else []
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.typed) == (Outcome.DIALOG, [word])


@both
def test_a_word_left_from_the_last_try_is_taken_out_first(scene: Scene, word: str) -> None:
    dialog = ["❯ 1. Ja", "  2. Nein"]
    scene.console.below = lambda text: dialog if text else []
    asks(scene, word)
    scene.look()
    assert scene.console.text == word
    scene.console.typed.clear()
    scene.console.below = lambda text: suggestions(text) if text else []
    asks(scene, word, "b-2")
    scene.look()
    assert scene.console.typed == [*"⌫" * len(word), word, "⏎"]
    assert answer(scene, word) is Outcome.DONE


@both
def test_what_the_user_types_beside_it_is_never_erased(scene: Scene, word: str) -> None:
    scene.console.beside = " bitte"
    scene.console.below = lambda text: suggestions(word) if text else []
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.text) == (Outcome.TEXT, f"{word} bitte")
    # Von jetzt an gehört die Zeile ihm, auch wenn er nur das Wort stehen lässt.
    scene.look()
    scene.console.text = word
    asks(scene, word, "b-2")
    scene.look()
    assert (answer(scene, word), scene.console.text) == (Outcome.TEXT, word)
    assert "⌫" not in scene.console.typed


def test_if_the_user_types_while_it_erases_it_stops(scene: Scene) -> None:
    def types() -> None:
        scene.console.text += "x"

    scene.console.below = lambda text: suggestions("/exit", chosen=1) if text else []
    scene.console.erased = types
    scene.sends_home()
    scene.look()
    assert (scene.console.typed, scene.console.text) == (["/exit", "⌫"], "/exix")


def test_an_exit_that_enter_did_not_send_is_taken_out_again(scene: Scene) -> None:
    def stays(sent: str) -> None:
        scene.console.text = sent

    scene.console.entered = stays
    scene.sends_home()
    scene.look()
    assert (scene.left, scene.console.text) == (Outcome.NOTHING, "")


def test_a_word_that_never_showed_is_only_its_own_for_a_while(scene: Scene) -> None:
    """Claude Code war so langsam, dass es erst nach dem Versuch dasteht."""
    scene.console.rows = screen()
    scene.sends_home()
    scene.look()
    assert (scene.left, scene.console.typed) == (Outcome.DIALOG, ["/exit"])
    scene.look()
    assert (scene.folder / clearing.TYPED).exists()
    os.utime(scene.folder / clearing.TYPED, (1, 1))
    scene.look()
    assert not (scene.folder / clearing.TYPED).exists()


def test_a_locked_note_about_the_word_is_no_reason_to_fail(
    scene: Scene, monkeypatch: pytest.MonkeyPatch
) -> None:
    scene.put(clearing.TYPED, "/exit")
    monkeypatch.setattr(clearing, "_changed", Locked(clearing._changed, clearing.TYPED, 1))  # pyright: ignore[reportPrivateUsage]
    scene.look()
    assert (scene.folder / clearing.TYPED).exists()


# Hinweise und Nachrichten (TB-175)


def writes(scene: Scene, text: str, *, quiet: bool = False) -> None:
    scene.folders.write("k-1", text, datetime.fromtimestamp(LOOKED, UTC), quiet)


@both
def test_a_quiet_hint_keeps_nobody(scene: Scene, word: str) -> None:
    writes(scene, "Der Kran klemmt.", quiet=True)
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.typed) == (Outcome.DONE, [word, "⏎"])
    # Beim Leeren kommt er im neuen Gespräch an.
    assert "Der Kran klemmt." in scene.waiting


@both
@pytest.mark.parametrize("hint", [True, False])
def test_a_message_that_wakes_still_comes_first(scene: Scene, word: str, hint: bool) -> None:
    if hint:
        writes(scene, "Der Kran klemmt.", quiet=True)
    writes(scene, "Halt, noch etwas")
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.typed) == (Outcome.POST, [])
    assert "Halt, noch etwas" in scene.waiting


@both
def test_a_message_while_it_types_comes_first_too(scene: Scene, word: str) -> None:
    """Ginge die Sitzung jetzt, läse sie niemand mehr."""

    def below(text: str) -> list[str]:
        if text == word and not scene.waiting:
            writes(scene, "Halt, noch etwas")
        return suggestions(text) if text else []

    scene.console.below = below
    asks(scene, word)
    scene.look()
    assert (answer(scene, word), scene.console.text) == (Outcome.POST, "")
    assert "⏎" not in scene.console.typed
    assert scene.waiting == ["Halt, noch etwas"]


@pytest.mark.parametrize("gone", [clearing.LEAVE, hook.SESSION])
def test_a_request_taken_back_while_it_types_ends_nobody(scene: Scene, gone: str) -> None:
    """„Doch weitermachen“ im letzten Augenblick, oder die Sitzung ist nicht zu lesen."""

    def below(text: str) -> list[str]:
        if text == "/exit":
            (scene.folder / gone).unlink(missing_ok=True)
        return []

    scene.console.below = below
    scene.sends_home()
    scene.look()
    assert (scene.left, scene.console.text) == (Outcome.OTHER, "")
    assert "⏎" not in scene.console.typed
