"""Die Merge-Schlange eines Büros: was dran ist, was wartet und warum nichts geschieht
(docs/adr/0065-merge-schlange.md)."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from officorama.board.domain.actors import Meant
from officorama.board.domain.landing import TOO_OFT, Landing
from officorama.buero.domain.merging import OfficeMerging, Stop
from officorama.buero.domain.offers import Crew
from officorama.buero.domain.readings import Condition, Office, Person
from officorama.git.domain.merging import Failure, MergeError, Stage
from officorama.shared.language import Say, Sentence, sentence
from officorama.shared.roles import as_here, is_examiner, lead_of

SENT_BACK = (Failure.CONFLICT, Failure.RED, Failure.SLOW)
"""Das kann nur beheben, wer den Branch gebaut hat."""
STOPS = {
    Failure.MAIN_RED: Stop.MAIN_RED,
    Failure.REFUSED: Stop.REFUSED,
    Failure.PROTECTED: Stop.PROTECTED,
    Failure.CANCELLED: Stop.BY_HAND,
}
"""Das träfe jede andere Karte genauso, oder der Nutzer will es nicht."""
_FILES = 20
_TITLE = 120
_OUTPUT = 3_000
"""So viele Zeichen vom Ende der Ausgabe stehen an der Karte."""


@dataclass(frozen=True, slots=True)
class Running:
    number: int
    title: str
    branch: str
    stage: Stage
    since: datetime
    alone: bool
    """Ob es von selbst begann."""


@dataclass(frozen=True, slots=True)
class Waiting:
    number: int
    title: str
    branch: str | None
    missing: str | Sentence | None
    """Was noch fehlt; `None`: Sie kommt dran, sobald sie an der Reihe ist."""


@dataclass(frozen=True, slots=True)
class Queue:
    on: bool
    """Ob das Büro von selbst zusammenführt. Sonst steht hier nur, was der Nutzer begann."""
    stop: Stop | None = None
    stopped_at: int | None = None
    """Die Karte, an der es auffiel."""
    running: Running | None = None
    waiting: tuple[Waiting, ...] = ()
    """Die nächste zuerst."""
    lasted: float | None = None
    """So viele Sekunden dauerte das letzte."""


def stop_of(office: Office, choice: OfficeMerging, people: Iterable[Person]) -> Stop | None:
    if choice.stop:
        return choice.stop
    if office.evening or office.dispatch.resting:
        return Stop.EVENING
    present = [
        person
        for person in people
        if person.office == office.id and person.mailbox and person.condition is not Condition.AWAY
    ]
    return Stop.HOLD if present and all(person.pause for person in present) else None


def goes_back_to(landing: Landing, crew: Crew) -> Meant:
    """Wer sie gebaut hat, kennt den Branch, und die Rolle bleibt, wenn er geht. Gibt es auch die
    nicht mehr, ist es der Prüfer oder ging es schon einmal schief, entscheidet die Leitung."""
    here = [row.role for row in crew.rows]
    lead = Meant(lead_of(here))
    if is_last_try(landing):
        return lead
    role = landing.builder.role if landing.builder else None
    if role is None and landing.meant_for and landing.meant_for.person is None:
        role = landing.meant_for.name
    if role is None:
        return lead
    # Nennt das Projekt seine Rollen nirgends, kann auch eine fehlen, die es gibt.
    found = as_here(crew.called(role), here) or (None if crew.known else role)
    return Meant(found) if found and not is_examiner(found) else lead


def is_last_try(landing: Landing) -> bool:
    return landing.failed + 1 >= TOO_OFT


def why_back(landing: Landing, error: MergeError, branch: str, main: str, say: Say) -> str:
    """Was an der Karte steht und in der Nachricht dazu: Damit muss niemand etwas nachsehen."""
    if error.failure is Failure.CONFLICT:
        parts = [say(sentence("queue.conflict", branch=branch, main=main)), _files(error, say)]
        if error.commits:
            others = "\n".join(f"- {each[:_TITLE]}" for each in error.commits)
            parts.append(say(sentence("queue.others", main=main, commits=others)))
    else:
        key = "queue.red" if error.failure is Failure.RED else "queue.slow"
        parts = [say(sentence(key, branch=branch, main=main))]
        if output := _end(error.output):
            parts.append(say(sentence("queue.output", output=output)))
    if is_last_try(landing):
        parts.append(say(sentence("queue.twice")))
    return "\n\n".join(parts)


def _files(error: MergeError, say: Say) -> str:
    rows = [f"- {path}" for path in error.files[:_FILES]]
    if len(error.files) > _FILES:
        rows.append(say(sentence("queue.more_files", count=len(error.files) - _FILES)))
    return say(sentence("queue.files", files="\n".join(rows)))


def _end(output: str) -> str:
    """Ganze Zeilen vom Ende. Sagte der Befehl nichts, ist es leer."""
    said = output.strip()
    if len(said) <= _OUTPUT:
        return said
    end = said[-_OUTPUT:]
    return end.partition("\n")[2] or end
