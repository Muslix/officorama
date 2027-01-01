"""Was eine Sitzung liest, bevor sie das erste Mal etwas tut (docs/spec.md, 3.7).

Mit jeder Antwort steht im Protokoll, wie groß der Kontext war. Was von einer Antwort zur nächsten
dazukam, brachten die Werkzeuge dazwischen. Es verteilt sich auf sie nach der Länge dessen, was sie
lieferten.
"""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Asked:
    """Claude hat geantwortet. Eine Antwort steht oft in mehreren Zeilen, zählt aber einmal."""

    answer: str
    prompt: int
    """So viele Tokens las es dafür."""


@dataclass(frozen=True, slots=True)
class Called:
    call: str
    reads: tuple[str, ...]
    """Die Dateien, die der Aufruf liest, wie die Sitzung sie nennt."""
    works: bool
    """Er tut etwas, statt nur zu lesen oder zu schreiben, dass man da ist."""


@dataclass(frozen=True, slots=True)
class Got:
    call: str
    length: int


type Step = Asked | Called | Got


@dataclass(frozen=True, slots=True)
class FileRead:
    names: tuple[str, ...]
    """Mehrere, wenn ein Befehl sie zusammen las: Wie viel auf jede kommt, weiß dann niemand."""
    tokens: int


@dataclass(frozen=True, slots=True)
class Beginning:
    base: int
    """Was schon vor der ersten Antwort im Kontext stand: Claude Code selbst, seine Werkzeuge,
    `CLAUDE.md` und die erste Nachricht."""
    read: int = 0
    """Was danach dazukam, bis zur ersten Arbeit."""
    files: tuple[FileRead, ...] = ()
    """Die größte zuerst."""
    done: bool = False
    """Die erste Arbeit hat begonnen, die Zahlen bleiben."""


class Beginner:
    """Liest die Schritte einer Sitzung von vorn mit."""

    def __init__(self) -> None:
        self.done = False
        self._base: int | None = None
        self._answer = ""
        self._prompt = 0
        self._read = 0.0
        self._calls: dict[str, tuple[str, ...]] = {}
        self._got: list[Got] = []
        self._files: dict[tuple[str, ...], float] = {}

    def take(self, step: Step) -> None:
        if self.done:
            return
        match step:
            case Asked():
                self._ask(step)
            case Called():
                self.done = step.works
                self._calls[step.call] = step.reads
            case _:
                self._got.append(step)

    def so_far(self) -> Beginning | None:
        """`None`, solange Claude noch nicht geantwortet hat."""
        if self._base is None:
            return None
        files = [FileRead(names, round(tokens)) for names, tokens in self._files.items()]
        files.sort(key=lambda file: (-file.tokens, file.names))
        return Beginning(self._base, round(self._read), tuple(files), self.done)

    def _ask(self, step: Asked) -> None:
        if step.answer == self._answer:
            return
        self._answer = step.answer
        if self._base is None:
            self._base = step.prompt
        else:
            # Nach einer Zusammenfassung ist der Kontext kleiner. Gelesen ist trotzdem gelesen.
            self._share(max(0, step.prompt - self._prompt))
        self._prompt, self._got = step.prompt, []

    def _share(self, tokens: int) -> None:
        self._read += tokens
        whole = sum(got.length for got in self._got)
        for got in self._got:
            if (names := self._calls.get(got.call)) and whole:
                part = tokens * got.length / whole
                self._files[names] = self._files.get(names, 0) + part
