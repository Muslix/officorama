"""Der Hook in jeder Sitzung, die das Büro gestartet hat (docs/adr/0003-briefkasten.md).

Claude Code startet ihn als eigenen Prozess vor und nach jedem Werkzeug. Er muss deshalb schnell da
sein: nur Standardbibliothek, davon wenig, und nichts aus dem Paket drumherum. Er braucht das Büro
nicht, alles liegt im Ordner dieser Sitzung.

    melden <Ordner>   sagt, was die Sitzung tut, wartet bei „Hold“ und bringt Nachrichten mit
    wachen <Ordner>   bleibt im Hintergrund und weckt die freie Sitzung mit einer Nachricht
    fragen <Ordner>   legt eine Rückfrage hin und wartet auf die Antwort aus dem Büro
    vorstellen <Ordner>   sagt einem fortgesetzten Gespräch, woran es Nachrichten aus dem Büro kennt

Code 2 heißt für Claude Code „weck sie“ oder „nicht weiter“. Jeder Fehler endet deshalb mit 0.
Über eine Freigabe sagt er nie etwas.
"""

import json
import os
import re
import sys
import time
from collections.abc import Callable, Sequence
from typing import BinaryIO, cast

REPORT, WATCH, ASK, INTRODUCE = "melden", "wachen", "fragen", "vorstellen"
ASKING = "AskUserQuestion"
"""Das Werkzeug, mit dem eine Sitzung den Nutzer etwas fragt."""

# Was im Ordner liegt. Das meiste sind leere Dateien, bei denen nur zählt, ob und seit wann.
HOLD = "hold"
"""Schreibt das Büro: Die Sitzung soll anhalten."""
FREE = "frei"
"""Die Sitzung wartet auf eine Eingabe. Nur dann darf der Wächter sie wecken."""
HALTED = "angehalten"
APPROVAL = "freigabe"
ANSWER = "antwort"
"""Im Terminal wartet eine Freigabe oder eine andere Frage auf den Nutzer."""
BROKEN = "abgerissen"
"""Der letzte Zug endete mit einem Fehler der API. Darin steht, welcher es war."""
SESSION = "sitzung"
"""Unter welcher Kennung Claude Code sie gerade führt."""
INQUIRY = "rueckfrage"
"""Schreibt der Hook: die Fragen, solange er auf eine Antwort aus dem Büro wartet. Danach ist die
Datei leer. Löschen ließe sie sich unter Windows nicht, während das Büro darin liest."""
REPLY = "rueckfrage-antwort"
"""Schreibt das Büro. Sie nennt die Kennung der Rückfrage: Eine alte Antwort gilt nie für eine neue
Frage."""
PASSWORD = "kennwort"  # noqa: S105 (Name der Datei)
INTRODUCTION = "vorstellung"
"""Was die Sitzung über das Büro wissen muss, mit dem Kennwort darin."""
WAITING, DELIVERED = "nachrichten", "zugestellt"
LETTER = re.compile(r"([0-9]{6,})-([0-9]+)(-hinweis)?\.txt")
"""Name einer Nachricht: die wievielte es ist und wann sie geschrieben wurde (Millisekunden). Was
anders heißt, hat nicht das Büro hingelegt."""
QUIET = "-hinweis"
"""So endet der Name eines Hinweises von anderen Sitzungen. Er weckt niemanden und kommt ohne
Kennwort an: Er ist nicht vom Nutzer."""
_WATCHER = "wache"
"""Welcher Wächter gilt. Ein neuer trägt sich ein, der alte sieht es und geht."""
_LOCK = "schloss"

LOOK_AGAIN = 0.25
"""Sekunden zwischen zwei Blicken in den Ordner, beim Warten."""
LONGEST = 9500
"""So viel kommt auf einmal an. Ab 10.000 Zeichen zeigt Claude Code nur noch den Anfang."""
_AROUND = 40
"""Platz für das Kennwort und die Leerzeile je Nachricht."""

_REASONS = {"permission_prompt": APPROVAL, "elicitation_dialog": ANSWER}
"""`idle_prompt` fehlt mit Absicht: Das meldet sich nach jedem fertigen Zug."""
_TURN_ENDS = ("Stop", "Interrupt", "StopFailure")
_AFTER_TOOL = ("PostToolUse", "PostToolUseFailure")

type Given = dict[str, object]


def main(
    arguments: Sequence[str],
    stdin: BinaryIO,
    stdout: BinaryIO,
    stderr: BinaryIO,
) -> int:
    try:
        task, folder = arguments
        given: Given = json.loads(stdin.read())
        if task == WATCH:
            return watch(folder, given, stderr)
        if task == ASK:
            ask(folder, given, stdout)
        elif task == INTRODUCE:
            _send(stdout, _as_context("SessionStart", _read(folder, INTRODUCTION)))
        else:
            report(folder, given, stdout)
    except Exception:
        return 0
    return 0


def report(folder: str, given: Given, stdout: BinaryIO) -> None:
    event = str(given["hook_event_name"])
    if given.get("agent_id"):  # Ein Helfer. Er hält mit an, sagt aber nichts über die Sitzung.
        if event == "PreToolUse":
            hold_on(folder, show=False)
        return
    announce(folder, given)
    settle(folder, given)
    if event == "Notification":
        if reason := _REASONS.get(str(given.get("notification_type"))):
            _put(folder, reason)
    elif event in _TURN_ENDS:
        end_turn(folder, given)
    elif event in _AFTER_TOOL:
        # Nach Esc käme sie zwar ins Gespräch, aber niemand läse sie: Dann weckt der Wächter.
        if not given.get("is_interrupt") and not _there(folder, HOLD):
            deliver(folder, lambda text: _send(stdout, _as_context(event, text)))
    else:
        _drop(folder, FREE)
        _drop(folder, BROKEN)
        if event == "PreToolUse":
            hold_on(folder, show=True)


def settle(folder: str, given: Given) -> None:
    """Sie ist weiter. Worauf sie gewartet hat, hat sich erledigt."""
    for name in (APPROVAL, ANSWER, HALTED):
        _drop(folder, name)
    # Ein anderes Werkzeug kann nebenher fertig werden, während die Frage noch offen ist.
    ends = given["hook_event_name"] in (*_TURN_ENDS, "UserPromptSubmit")
    if ends or given.get("tool_name") == ASKING:
        close_inquiry(folder)


def end_turn(folder: str, given: Given) -> None:
    if given["hook_event_name"] == "StopFailure":
        _put(folder, BROKEN, str(given.get("error") or "unknown"))
    else:
        _drop(folder, BROKEN)
    _put(folder, FREE)


def hold_on(folder: str, show: bool) -> None:
    """Wartet, solange „Hold“ gilt. Ist der Ordner weg, gilt es nicht mehr."""
    if not _there(folder, HOLD):
        return
    while _there(folder, HOLD):
        if show and not _there(folder, HALTED):
            _put(folder, HALTED)
        time.sleep(LOOK_AGAIN)
    if show:
        _drop(folder, HALTED)


def ask(folder: str, given: Given, stdout: BinaryIO) -> None:
    """Das Terminal zeigt die Frage die ganze Zeit auch. Wer zuerst antwortet, gilt.

    Beantwortet der Nutzer sie dort, leert der nächste Hook die Datei, und dieser hier geht.
    """
    if given.get("agent_id") or given.get("tool_name") != ASKING:
        return
    asked = cast("Given", given["tool_input"])
    questions = cast("list[Given]", asked["questions"])
    mine = f"{os.getpid()}-{time.time_ns()}"
    _write(folder, INQUIRY, json.dumps({"id": mine, "questions": questions}))
    while _is_open(folder, mine):
        if answers := _answers(folder, mine, {each["question"] for each in questions}):
            _send(stdout, _as_answer(asked, answers))
            close_inquiry(folder)
            return
        time.sleep(LOOK_AGAIN)


def _is_open(folder: str, mine: str) -> bool:
    try:
        return f'"{mine}"' in _read(folder, INQUIRY)
    except FileNotFoundError:
        return False  # Das Büro hat aufgeräumt.
    except OSError:
        return True  # Gerade gesperrt.


def _answers(folder: str, mine: str, questions: set[object]) -> Given | None:
    """`None`, solange keine da ist, die zu allen Fragen passt."""
    try:
        reply = json.loads(_read(folder, REPLY))
        answers = reply["answers"]
        fits = reply["id"] == mine and answers.keys() == questions
        return answers if fits and all(isinstance(each, str) for each in answers.values()) else None
    except OSError, ValueError, LookupError, TypeError, AttributeError:
        return None


def close_inquiry(folder: str) -> None:
    if _there(folder, INQUIRY):
        _put(folder, INQUIRY)


def watch(folder: str, given: Given, stderr: BinaryIO) -> int:
    if given.get("agent_id"):
        return 0  # Der Wächter der Sitzung bleibt.
    announce(folder, given)
    mine = f"{os.getpid()} {time.time_ns()}"
    _write(folder, _WATCHER, mine)
    while True:
        # Erst warten: Beginnt gerade ein Zug, verschwindet in diesem Augenblick die Marke `frei`.
        time.sleep(LOOK_AGAIN)
        try:
            if _read(folder, _WATCHER) != mine:
                return 0
        except FileNotFoundError:
            return 0  # Das Büro hat aufgeräumt.
        except OSError:
            continue
        ready = _there(folder, FREE) and not _there(folder, HOLD)
        if ready and deliver(folder, lambda text: _send(stderr, text.encode()), wakes=True):
            return 2


def announce(folder: str, given: Given) -> None:
    """Nach `/clear` hat die Sitzung eine neue Kennung, der Ordner bleibt."""
    session = str(given["session_id"])
    try:
        known = _read(folder, SESSION)
    except OSError:
        known = ""
    if known != session or given["hook_event_name"] == "SessionStart":
        _put(folder, SESSION, session)


def deliver(folder: str, send: Callable[[str], None], wakes: bool = False) -> bool:
    """Gibt alles weiter, was wartet: erst Hinweise, dann Nachrichten, je in der Reihenfolge des
    Schreibens. `wakes`: Hinweise allein sind kein Grund.

    Ob es angekommen ist, erfahren wir nicht. Was sich nicht abschicken ließ, wartet weiter.
    """
    try:
        lock = open(os.path.join(folder, _LOCK), "ab")  # noqa: SIM115 (schließt das `with` unten)
    except OSError:
        return False
    with lock:
        if not _only_one(lock.fileno()):
            return False
        names = _take(folder, wakes)
        try:
            if not names:
                return False
            password = _read(folder, PASSWORD)
            texts = {name: _read(folder, DELIVERED, name) for name in names}
        except OSError:
            _put_back(folder, names)
            return False
        try:
            # Was hinter dem Kennwort steht, gilt als Wort des Nutzers. Darum Hinweise davor.
            hints = [text for name, text in texts.items() if _is_quiet(name)]
            letters = [
                f"[Büro {password}] {text}"  # kein Text: Kennzeichen, in jeder Sprache gleich.
                for name, text in texts.items()
                if not _is_quiet(name)
            ]
            send("\n\n".join(hints + letters))
        except OSError:
            _put_back(folder, names)
            raise
        return True


def _only_one(file: int) -> bool:
    """Zwei Werkzeuge können zugleich fertig werden. Das Schloss endet mit dem Prozess."""
    try:
        if sys.platform == "win32":  # pragma: no cover (läuft nur auf dem PC)
            import msvcrt

            msvcrt.locking(file, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl

            fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


def _is_quiet(name: str) -> bool:
    return name.endswith(f"{QUIET}.txt")


def _take(folder: str, wakes: bool) -> list[str]:
    """Umbenennen kann eine Datei nur einer: So kommt jede Nachricht einmal an oder wird
    zurückgezogen, nie beides."""
    names: list[str] = []
    room = LONGEST
    try:
        waiting = sorted(filter(LETTER.fullmatch, os.listdir(os.path.join(folder, WAITING))))
    except OSError:
        return names
    waiting.sort(key=_is_quiet)  # Passt nicht alles hinein, gehen die Nachrichten vor.
    if wakes and waiting and _is_quiet(waiting[0]):
        return names
    for name in waiting:
        path, taken = os.path.join(folder, WAITING, name), os.path.join(folder, DELIVERED, name)
        try:
            # In Bytes gemessen ist ein Text nie kürzer als in Zeichen.
            room -= os.stat(path).st_size + _AROUND
            if names and room < 0:
                break
            os.replace(path, taken)
        except FileNotFoundError:
            continue  # Eben zurückgezogen.
        except OSError:
            break  # Gerade gesperrt. Die nächste darf sie nicht überholen.
        names.append(name)
        _touch(taken)
    return names


def _put_back(folder: str, names: list[str]) -> None:
    for name in names:
        os.replace(os.path.join(folder, DELIVERED, name), os.path.join(folder, WAITING, name))


def _touch(path: str) -> None:
    """Die Zeit der Datei sagt jetzt, wann die Nachricht zugestellt wurde."""
    try:
        os.utime(path)
    except OSError:
        return


def _as_context(event: str, text: str) -> bytes:
    said = {"hookEventName": event, "additionalContext": text}
    return json.dumps({"hookSpecificOutput": said}).encode()


def _as_answer(asked: Given, answers: Given) -> bytes:
    """Claude Code will die ganze Eingabe zurück, mit den Antworten darin."""
    decision = {"behavior": "allow", "updatedInput": {**asked, "answers": answers}}
    said = {"hookEventName": "PermissionRequest", "decision": decision}
    return json.dumps({"hookSpecificOutput": said}).encode()


def _send(stream: BinaryIO, data: bytes) -> None:
    stream.write(data)
    stream.flush()


def _there(folder: str, name: str) -> bool:
    return os.path.exists(os.path.join(folder, name))


def _read(folder: str, *name: str) -> str:
    with open(os.path.join(folder, *name), "rb") as file:
        return file.read().decode("utf-8", "replace")


def _write(folder: str, name: str, text: str) -> None:
    with open(os.path.join(folder, name), "wb") as file:
        file.write(text.encode())


def _put(folder: str, name: str, text: str = "") -> None:
    """Lässt sich etwas nicht vermerken, arbeitet die Sitzung trotzdem weiter."""
    try:
        _write(folder, name, text)
    except OSError:
        return


def _drop(folder: str, name: str) -> None:
    try:
        os.remove(os.path.join(folder, name))
    except OSError:
        return


def in_force(script: str, mailbox: str) -> tuple[str, bytes]:
    """Der Hook der Fassung, die gerade gilt (docs/adr/0058-fassungen.md), und sein Pfad. Diese
    Sitzung kennt den Pfad der Fassung, die sie startete. Leer, wenn es diese ist."""
    try:
        with open(os.path.join(mailbox, os.pardir, os.pardir, "fassung.txt"), "rb") as file:
            folder = file.read().decode().splitlines()[1]
        # Eine Fassung von vor der Umbenennung hat nur das alte Paket (ADR 0088).
        path = _hook_in(folder, "officorama")
        if not os.path.isfile(path):
            path = _hook_in(folder, "teambuero")
        if os.path.samefile(path, script):
            return "", b""
        with open(path, "rb") as file:
            return path, file.read()
    except OSError, ValueError, IndexError:
        return "", b""


def _hook_in(folder: str, package: str) -> str:
    return os.path.join(folder, "src", package, "steuerung", "adapters", "hook.py")


if __name__ == "__main__":
    # Danach steht vorn der andere Pfad: Er sieht noch einmal nach und findet sich selbst.
    sys.argv[0], _other = in_force(sys.argv[0], sys.argv[-1])
    if _other:
        exec(compile(_other, sys.argv[0], "exec"))  # noqa: S102 (ein Skript des Büros selbst)
    # Ohne Aufräumen: Scheitert es daran, dass niemand mehr zuhört, hieße das Ende sonst „Fehler“.
    os._exit(main(sys.argv[1:], sys.stdin.buffer, sys.stdout.buffer, sys.stderr.buffer))
