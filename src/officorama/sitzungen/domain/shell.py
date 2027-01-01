"""Was ein Befehl auf der Kommandozeile tut.

Eine Schätzung für das Bild, kein Parser: Die Sitzungen schreiben und lesen fast nur über die
Kommandozeile, in Git Bash und PowerShell, und die Figur soll dabei das Richtige tun.
"""

import re
from collections.abc import Iterator
from itertools import pairwise

from officorama.sitzungen.domain.activity import Activity

EXAMINED = 4000
"""So viele Zeichen eines Befehls sehen wir an. Dahinter steht meist nur noch Dateiinhalt."""

_HEREDOC = re.compile(r"<<-?[ ]*(['\"]?)(\w+)\1(.*?)(?:\n[ \t]*\2\b|\Z)", re.DOTALL)
_QUOTED = re.compile(r"\"[^\"]*\"|'[^']*'")
_SEPARATOR = re.compile(r"&&|\|\||[;|\n]")
_TOKEN = re.compile(r"\"[^\"]*\"|'[^']*'|[^\s\"']+")
_INTO_FILE = re.compile(r"(?<![-=<>&])[12]?>>?(?![&>])\s*(?!/dev/null|\$null|nul\b)[^\s&]", re.I)
_REDIRECTION = re.compile(r"(?:^|\s)[12]?[<>]")
_ASSIGNMENT = re.compile(r"\$?[\w:]+=")
_TEST_NAME = re.compile(r"(?:^|[_.-])tests?(?:$|[_.-])|^ci\.sh$")
_TEST_TASK = re.compile(
    r"--test|(?:.*:)?(?:test(?:$|[A-Z:].*)|test-without-building$|connected\w*Test$)"
)
"""`test`, `test:unit`, bei Gradle auch `:app:testDebugUnitTest` und `connectedAndroidTest`."""


def _set(words: str) -> frozenset[str]:
    return frozenset(words.split())


# Diese Wörter stehen vor dem eigentlichen Programm.
_PREFIXES = _set(
    "& ( { ! do then else if while time timeout nohup env exec sudo command start"
    " start-process npx uvx uv run poetry bundle fvm bash sh pwsh powershell python python3 py"
)
_NEUTRAL = _set(
    "cd pushd popd read set-location echo printf write-host sleep start-sleep wait export set true"
    " false for done fi exit test [ [["
)
_TEST_PROGRAMS = ("godot", "pytest", "ctest", "jest", "vitest", "playwright", "rspec", "phpunit")
_WITH_TEST_COMMAND = _set(
    "npm pnpm yarn bun deno cargo go dotnet make node flutter dart gradle gradlew mvn mvnw"
    " xcodebuild swift mix rake rails"
)
_TESTS_TOO = {"gradle": "check", "gradlew": "check", "mvn": "verify", "mvnw": "verify"}
"""Diese Aufgaben nehmen dort die Tests mit."""
_LEFT_OUT = _set("-x --exclude-task")
"""Die Aufgabe dahinter lässt Gradle aus."""
_NO_TESTS = re.compile(r"-D(?:skipTests|maven\.test\.skip)(?:=true)?")
_ENGINES = ("unity", "unreal")
"""Ihre Tests startet ein Schalter: `-runTests` oder `-ExecCmds="Automation RunTests …"`."""
_RENDER_PROGRAMS = ("blender", "ffmpeg")
_READING = _set(
    "cat head tail less more ls dir tree find fd grep egrep rg ugrep findstr wc file stat du"
    " df diff cmp jq ffprobe awk sed cut sort uniq type which where pwd ps tasklist gc gci sls"
    " test-path measure-object compare-object format-table"  # kein Text: Namen von Befehlen.
)
_READING_VERBS = ("get-", "select-", "resolve-")
_GIT_READING = _set(
    "log diff status show blame branch grep ls-files ls-tree fetch rev-parse describe"
    " merge-base shortlog reflog"
)
_SHOWING = _set("cat head tail less more type gc get-content sed awk jq")
"""Diese zeigen Dateien, statt nur etwas über sie zu sagen."""
_DELETING = _set("rm rmdir del erase rd ri unlink remove-item")
_FILE_NAME = re.compile(r"[^*?{}$()|=^]*[^*?{}$()|=^\\/.]\.[A-Za-z]\w{0,7}")
_ORDER = (Activity.RENDERING, Activity.TESTING, Activity.WRITING, Activity.READING)


def shell_activity(command: str) -> Activity:
    """Das Auffälligste gewinnt: rendern vor testen vor schreiben vor lesen."""
    command = _without_content(command)
    found = {_segment_activity(words) for words in _segments(command)}
    if _INTO_FILE.search(_QUOTED.sub("''", command)):
        found.add(Activity.WRITING)
    return next((activity for activity in _ORDER if activity in found), Activity.READING)


def shell_works(command: str) -> bool:
    """Ob ein Befehl etwas tut. Git allein zählt nicht: Damit holt sich eine Sitzung nur den
    neuesten Stand oder ihren Worktree."""
    command = _without_content(command)
    found = {_segment_activity(words) for words in _segments(command) if words[0] != "git"}
    return bool(found - {None, Activity.READING} or _INTO_FILE.search(_QUOTED.sub("''", command)))


def shell_reads(command: str) -> tuple[str, ...]:
    """Die Dateien, die ein Befehl zeigt, wie sie dort stehen."""
    shown = [
        word
        for program, *arguments in _segments(_without_content(command))
        if program in _SHOWING
        for word in arguments
        if not word.startswith("-") and _FILE_NAME.fullmatch(word)
    ]
    return tuple(dict.fromkeys(shown))


def shell_tidies(command: str) -> bool:
    """Ob ein Befehl Dateien löscht oder Branches und Worktrees wegräumt."""
    return any(map(_deletes, _segments(_without_content(command))))


def shell_program(command: str) -> str:
    """Das erste Programm, das wirklich etwas tut, für einen Satz ohne Beschreibung."""
    names = [words[0] for words in _segments(_without_content(command))]
    return next((name for name in names if name not in _NEUTRAL), names[0] if names else "")


def _without_content(command: str) -> str:
    """Der Inhalt einer Datei, die im Befehl steht (`<<EOF`), ist kein Befehl."""
    return _HEREDOC.sub("<<", command[:EXAMINED])


def _segments(command: str) -> Iterator[list[str]]:
    """Zerlegt an `;`, `|` und Zeilenenden, aber nicht innerhalb von Anführungszeichen."""
    quoted = [match.span() for match in _QUOTED.finditer(command)]
    begin, ends = 0, [match.span() for match in _SEPARATOR.finditer(command)]
    for start, end in [*ends, (len(command), len(command))]:
        if not any(left < start < right for left, right in quoted):
            if words := _words(command[begin:start]):
                yield words
            begin = end


def _words(segment: str) -> list[str]:
    """Programm und Argumente, ohne Pfad, Endung und Umleitung und ohne, was davor steht."""
    tokens = [token.strip("\"'") for token in _TOKEN.findall(_REDIRECTION.split(segment)[0])]
    names = [_program(token) for token in tokens]
    for position, (token, name) in enumerate(zip(tokens, names, strict=True)):
        option = position > 0 and (name.startswith("-") or name.isdigit())
        if name and not (option or name in _PREFIXES or _ASSIGNMENT.match(token)):
            return [name, *tokens[position + 1 :]]
    return names[:1]  # `python -`: Was sonst davor steht, ist hier selbst das Programm.


def _program(token: str) -> str:
    name = re.split(r"[\\/]", token)[-1]
    return name.strip("${}").lower().removesuffix(".exe").removesuffix(".cmd").removesuffix(".bat")


def _segment_activity(words: list[str]) -> Activity | None:
    program, arguments = words[0], words[1:]
    if program in _NEUTRAL:
        return None
    if program.startswith(_RENDER_PROGRAMS):
        return Activity.RENDERING
    if _is_reading(program, arguments):  # vor dem Testen, wegen `Test-Path`
        return Activity.READING
    return Activity.TESTING if _is_test(program, arguments) else Activity.WRITING


def _deletes(words: list[str]) -> bool:
    program, arguments = words[0], words[1:]
    if program == "git":
        return _git_deletes(arguments)
    if program == "find" and "-delete" in arguments:
        return True
    if program == "xargs" or (program == "find" and "-exec" in arguments):
        begin = arguments.index("-exec") + 1 if program == "find" else 0
        run = [word for word in arguments[begin:] if not word.isdigit()]
        while run and run[0].startswith("-"):
            run.pop(0)
        return bool(run) and _deletes([_program(run[0]), *run[1:]])
    return program in _DELETING


def _git_deletes(arguments: list[str]) -> bool:
    given = set(arguments)
    if "branch" in arguments[:3]:
        return not given.isdisjoint({"-d", "-D", "--delete"})
    if "push" in arguments[:3]:
        return "--delete" in given or "-d" in given or any(word[0] == ":" for word in given if word)
    if "worktree" in arguments[:3]:
        return "remove" in given
    if "rm" in arguments[:3]:
        return "--cached" not in given
    return "clean" in arguments[:3] and given.isdisjoint({"-n", "--dry-run"})


def _is_test(program: str, arguments: list[str]) -> bool:
    if program.startswith(_TEST_PROGRAMS) or _TEST_NAME.search(program):
        return True
    if program.startswith(_ENGINES):
        return any("runtests" in word.casefold() for word in arguments)
    if program not in _WITH_TEST_COMMAND or any(map(_NO_TESTS.fullmatch, arguments)):
        return False
    return any(
        (_TEST_TASK.fullmatch(word) or word == _TESTS_TOO.get(program)) and before not in _LEFT_OUT
        for before, word in pairwise([program, *arguments])
    )


def _is_reading(program: str, arguments: list[str]) -> bool:
    if program == "sed":
        return not any(word.startswith(("-i", "--in-place")) for word in arguments)
    if program == "git":  # vor dem Befehl kann `-C <Ordner>` stehen
        return not _GIT_READING.isdisjoint(arguments[:4])
    return program in _READING or program.startswith(_READING_VERBS)
