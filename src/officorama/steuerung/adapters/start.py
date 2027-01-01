"""Startet `claude` in dem Fenster, das das Büro dafür geöffnet hat.

    python -I -S start.py <Datei mit dem Auftrag>

Was zu starten ist, steht in der Datei. So muss kein Text heil durch Windows Terminal kommen, und
die Umgebung ist sauber, egal von wem das Terminal seine hat. Wie der Hook nutzt das Skript nur die
Standardbibliothek und nichts aus dem Paket drumherum. Warum so: docs/adr/0021-sitzungen-starten.md

Was es dem Nutzer sagt, bringt der Auftrag mit, in der Sprache der Oberfläche.

Läuft die Sitzung im Hintergrund, meldet es dem Büro sein Fenster und bleibt nach einem Fehler
offen: docs/adr/0037-terminals-im-hintergrund.md. Bittet das Büro darum, leert es dort auch den
Kontext der Sitzung (docs/adr/0042-frisch-weitermachen.md) oder beendet sie
(docs/adr/0049-feierabend.md), und es sagt ihm, ob in dem Fenster etwas markiert ist.
"""

import json
import os
import runpy
import signal
import subprocess
import sys
import traceback
from collections.abc import Callable, Mapping, Sequence
from typing import Any, BinaryIO

STAYS = "bleibt"
"""Steht es hinter der Datei, bleibt das Fenster nach einem Fehler offen. Windows Terminal hält es
selbst offen, eine gewöhnliche Konsole ginge zu, bevor jemand gelesen hat, warum."""
_BATCH = (".cmd", ".bat")
_LOOK_AGAIN = 1.0
"""Sekunden zwischen zwei Blicken, ob das Büro um etwas bittet."""
_FAR_OUT = 1 << 20
"""Hinter allem, was je in der Datei steht: Unter Windows liest niemand, was verschlossen ist."""


def main(arguments: Sequence[str]) -> int:
    with open(arguments[0], encoding="utf-8") as file:
        order = json.load(file)
    background = order["hintergrund"]
    if background is None:
        return watched(order) if STAYS in arguments[1:] else alone(order)
    with open(background["datei"], "ab") as reports:
        locked_far_out(reports.fileno())
        return unseen(order, background, reports, os.path.dirname(arguments[0]))


def watched(order: Mapping[str, Any]) -> int:
    """In einer gewöhnlichen Konsole. Sie geht mit diesem Skript zu."""
    console = own_console()
    console["stop_marking_by_click"]()
    code = kept(lambda: alone(order))
    if code:
        sys.stderr.write(f"\n{order['texte']['abschied']}\n")
        console["wait"]()
    return code


def kept(work: Callable[[], int]) -> int:
    """Auch ein Fehler in diesem Skript soll im Fenster stehen, bevor es zugeht."""
    try:
        return work()
    except Exception:
        traceback.print_exc()
        return 1


def unseen(
    order: Mapping[str, Any], background: Mapping[str, Any], reports: BinaryIO, mailbox: str
) -> int:
    """Solange dieses Skript läuft, weiß das Büro, dass es das Fenster noch gibt."""
    console = own_console()
    clearing, marking = beside("clearing.py"), beside("marking.py")

    def look() -> None:
        marking["look"](mailbox, console)
        clearing["look"](mailbox, console, only_one)

    # `leert` und `beendet`: Skripte von früheren Starten können es nicht, und das Büro soll es
    # wissen.
    report(reports, fenster=console["prepare"](background["titel"]), leert=1, beendet=1)
    code = kept(lambda: alone(order, look))
    if code:
        report(reports, ende=code)
        sys.stderr.write(f"\n{background['abschied']}\n")
        console["wait"]()
    return code


def own_console() -> Mapping[str, Any]:
    if sys.platform == "win32":  # pragma: no cover (läuft nur auf dem PC)
        return beside("windows_own_console.py")
    return {
        "prepare": lambda _title: 0,
        "stop_marking_by_click": lambda: None,
        "wait": lambda: None,
        "rows": lambda: [],
        "marked": lambda: False,
    }


def beside(script: str) -> Mapping[str, Any]:
    """Was in diesem Skript steht, das neben unserem liegt."""
    return runpy.run_path(os.path.join(os.path.dirname(__file__), script))


def report(reports: BinaryIO, **facts: int) -> None:
    reports.write(json.dumps(facts).encode() + b"\n")
    reports.flush()


def alone(order: Mapping[str, Any], look: Callable[[], None] | None = None) -> int:
    """Nie zweimal dasselbe Gespräch. `look`: siehe `run`."""
    lock = order["schloss"]
    if lock is None:
        return run(order, look)
    with open(lock, "ab") as held:
        if not only_one(held.fileno()):
            return complain(order["texte"]["laeuft_schon"])
        return run(order, look)


def run(order: Mapping[str, Any], look: Callable[[], None] | None = None) -> int:
    """`look` läuft jede Sekunde, solange `claude` läuft."""
    program, folder = str(order["programm"]), str(order["ordner"])
    # Strg+C gilt `claude`. Ginge dieses Skript daran ein, schlösse sich das Fenster.
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        claude = subprocess.Popen(  # noqa: S603 (Programm und Angaben kommen vom Büro)
            command_line(program, order["argumente"]), cwd=folder, env=environment(order)
        )
    except OSError as error:
        return complain(f"{order['texte']['startet_nicht']}: {error.strerror}")
    while look:
        try:
            return claude.wait(_LOOK_AGAIN)
        except subprocess.TimeoutExpired:
            look()
    return claude.wait()


def complain(text: str) -> int:
    """Endet es nicht mit 0, lässt Windows Terminal das Fenster offen, und der Text steht da."""
    sys.stderr.write(f"{text}\n")
    return 1


def environment(order: Mapping[str, Any]) -> dict[str, str]:
    background = order["hintergrund"]
    if background is None:
        return cleaned(os.environ)
    # Ein grauer Vorschlag in der Eingabezeile sähe aus wie ein angefangener Text des Nutzers.
    own = {"CLAUDE_CODE_ENABLE_PROMPT_SUGGESTION": "false"}
    if background["titel"]:
        # Sonst hieße das Fenster bald wie das Gespräch, und niemand fände darin die Rolle wieder.
        own["CLAUDE_CODE_DISABLE_TERMINAL_TITLE"] = "1"
    return cleaned(os.environ) | own


def cleaned(environment: Mapping[str, str]) -> dict[str, str]:
    """Wurde das Büro aus einer Sitzung gestartet, hielte sich die neue sonst für deren Helfer und
    schriebe womöglich kein Protokoll."""
    return {
        name: value
        for name, value in environment.items()
        if name.upper() != "CLAUDECODE" and not name.upper().startswith("CLAUDE_CODE_")
    }


def command_line(program: str, arguments: Sequence[str]) -> list[str] | str:
    """Eine Liste, außer bei `claude.cmd`: Das liest immer `cmd.exe`, und nach eigenen Regeln."""
    if not program.lower().endswith(_BATCH):
        return [program, *arguments]
    inside = " ".join(f'"{part}"' for part in (program, *map(_for_batch, arguments)))
    # `/v:OFF`: Sonst gälte auch `!` als Variable. `/e:ON` braucht der Trick mit `%`.
    return f'"{_shell()}" /e:ON /v:OFF /d /c "{inside}"'


def _shell() -> str:
    return os.path.join(os.environ.get("SYSTEMROOT", r"C:\Windows"), "System32", "cmd.exe")


def _for_batch(argument: str) -> str:
    """Für den Platz zwischen zwei Anführungszeichen, dort sind `&`, `|`, `<`, `>` und `^` harmlos.

    Dieselben Regeln wie in der Standardbibliothek von Rust (`make_bat_command_line`).
    """
    if set(argument) & set("\0\r\n"):
        raise ValueError("Ein Umbruch beendet für cmd.exe den Befehl.")  # kein Text: intern.
    text, backslashes = "", 0
    for sign in argument:
        if sign == '"':
            text += "\\" * backslashes + '"'
        elif sign == "%":
            # Ein leeres Stück aus der Variablen `cd`: Übrig bleibt das Prozentzeichen.
            text += "%%cd:~,"
        text += sign
        backslashes = backslashes + 1 if sign == "\\" else 0
    return text + "\\" * backslashes


def locked_far_out(file: int) -> bool:
    """Wie `only_one`, aber die Datei bleibt für andere lesbar."""
    os.lseek(file, _FAR_OUT, os.SEEK_SET)
    return only_one(file)


def only_one(file: int) -> bool:
    """Das Schloss einer Sitzung. Es endet mit dem Prozess, auch wenn der abstürzt."""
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


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
