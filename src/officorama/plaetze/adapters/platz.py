"""Der Befehl `platz`. Er läuft auch ohne das übrige Programm, denn Skripte rufen ihn oft:

python -I -S platz.py <eigener Ordner> <de|en> <Programm> [--anzahl 2] -- <Befehl>
"""

import argparse
import os
import sys
import time
import uuid
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from pathlib import Path

SOURCES = str(Path(__file__).resolve().parents[3])
if __name__ == "__main__" and SOURCES not in sys.path:
    sys.path.insert(0, SOURCES)

from officorama.plaetze.adapters.line_file import LineFile  # noqa: E402
from officorama.plaetze.adapters.programs import LocalPrograms  # noqa: E402
from officorama.plaetze.application.queueing_up import REFUSED, QueueingUp  # noqa: E402
from officorama.plaetze.domain.limits import MOST, called, same  # noqa: E402
from officorama.shared.language import Language, Say, Sentence, sentence, speaking  # noqa: E402
from officorama.shared.pointer import follow  # noqa: E402

SESSION = "CLAUDE_CODE_SESSION_ID"
INSIDE = "OFFICORAMA_PLATZ"
"""Steht bei allem, was mit einem Platz läuft: `2:Godot`. Holt ein Skript darin noch einmal einen,
wartete es sonst für immer auf sich selbst."""

INTERRUPTED = 130


def describe(parser: argparse.ArgumentParser, say: Say) -> None:
    parser.add_argument(
        "programm",
        metavar=say(sentence("slots.program")),
        help=say(sentence("slots.program_does")),
    )
    _describe_count(parser, say, default=1)
    parser.add_argument(
        "befehl",
        nargs=argparse.REMAINDER,
        metavar=f"-- {say(sentence('slots.command'))}",
        help=say(sentence("slots.command_does")),
    )


def _describe_count(parser: argparse.ArgumentParser, say: Say, default: object) -> None:
    parser.add_argument(
        "--anzahl",
        "--count",
        type=int,
        choices=range(1, MOST + 1),
        default=default,
        metavar="N",
        help=say(sentence("slots.count_does")),
    )


def _command(arguments: argparse.Namespace, say: Say) -> list[str]:
    """Was starten soll. `argparse` gibt dem Befehl auch, was zwischen Programm und `--` steht."""
    words: list[str] = arguments.befehl
    if "--" not in words:
        return words
    place = words.index("--")
    between = argparse.ArgumentParser(prog="officorama platz", add_help=False, allow_abbrev=False)
    _describe_count(between, say, default=argparse.SUPPRESS)
    _, before = between.parse_known_args(words[:place], arguments)
    return [*before, *words[place:]] if before else words[place + 1 :]


def carry_out(
    own: Path,
    arguments: argparse.Namespace,
    say: Say,
    environment: Mapping[str, str] = os.environ,
    wait: Callable[[float], None] = time.sleep,
) -> int:
    def tell(said: Sentence) -> None:
        # An stderr: Was der Befehl ausgibt, soll niemand davon trennen müssen.
        sys.stderr.write(f"{say(said)}\n")
        sys.stderr.flush()

    command = _command(arguments, say)
    program, count = called(arguments.programm), int(arguments.anzahl)
    if not command:
        tell(sentence("slots.no_command"))
        return REFUSED
    line = QueueingUp(
        LineFile(own),
        LocalPrograms({INSIDE: f"{count}:{program}"}),
        now=lambda: datetime.now().astimezone(),
        wait=wait,
        new_id=lambda: uuid.uuid4().hex,
        tell=tell,
        session=environment.get(SESSION, ""),
    )
    held, _, inside = environment.get(INSIDE, "").partition(":")
    within = int(held) if held.isdigit() and same(inside, program) else 0
    if within and count > within:
        tell(sentence("slots.inside", program=program))
        return REFUSED
    try:
        return line.start(command) if within else line.run(program, count, command)
    except KeyboardInterrupt:
        return INTERRUPTED


def main(argv: Sequence[str]) -> int:
    own, language, *rest = argv
    say = speaking(Language(language))
    parser = argparse.ArgumentParser(prog="officorama platz")
    describe(parser, say)
    return carry_out(Path(own), parser.parse_args(rest), say)


if __name__ == "__main__":
    follow(sys.argv[1], "plaetze.adapters.platz")
    raise SystemExit(main(sys.argv[1:]))
