"""Der Stand, den jemand zum Prüfen abgibt (docs/adr/0075-abgegebener-stand.md).

Er hängt an der Karte. Wer sie braucht, wartet, bis dieser Commit im Hauptbranch ist.
"""

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime

from officorama.board.domain.history import Entry, What
from officorama.git.domain.reach import Reach, Tip, Whereabouts
from officorama.shared.language import Sentence, sentence

SHORT = 7
"""So viele Zeichen einer Kennung genügen Menschen und Git."""
MOST_FILES = 3
_WHERE = {
    Reach.WAITING: "cards.reach_waiting",
    Reach.CLASHING: "cards.reach_clashing",
    Reach.THERE: "cards.reach_there",
    Reach.NEVER: "cards.reach_never",
    Reach.UNKNOWN: "cards.reach_unknown",
}


@dataclass(frozen=True, slots=True)
class HandedIn:
    tip: Tip | None
    """`None`: Beim Abgeben antwortete Git nicht. Das lässt sich nicht nachholen."""
    reached: Whereabouts = field(default_factory=Whereabouts)

    @property
    def is_open(self) -> bool:
        """Ob Git dazu noch etwas zu sagen hat. Antwortet es nur gerade nicht, bleibt es offen."""
        return self.tip is not None and not self.reached.is_final

    @property
    def holds_up(self) -> bool:
        return self.reached.holds_up


UNANSWERED = HandedIn(None, Whereabouts(Reach.UNKNOWN))


def named_files(handed: HandedIn) -> str:
    """Woran es liegt. Bei vielen genügen die ersten."""
    files = handed.reached.files
    return ", ".join(files[:MOST_FILES]) + (" …" if len(files) > MOST_FILES else "")


def whereabouts_of(handed: HandedIn) -> Sentence:
    """Was abgegeben wurde und ob es schon im Hauptbranch ist, als Satz."""
    if handed.tip is None:
        return sentence("cards.handed_in_silent")
    where = sentence(_WHERE[handed.reached.reach], files=named_files(handed))
    commit, branch = short(handed.tip.commit), handed.tip.branch
    if not branch:
        return sentence("cards.handed_in_loose", commit=commit, where=where)
    return sentence("cards.handed_in", commit=commit, branch=branch, where=where)


def short(commit: str) -> str:
    return commit[:SHORT]


def at_same_tip(then: HandedIn | None, now: HandedIn | None) -> HandedIn | None:
    """Aus einer Sicherung kommt der Stand von damals. Was Git seitdem über ihn sagte, bleibt."""
    return now if then and now and then.tip == now.tip else then


def built_since(entries: Iterable[Entry]) -> datetime | None:
    """Seit wann die Person baut, die sie zuletzt nahm; `entries` ist der Verlauf der Karte, das
    Älteste zuerst. Gab sie sie zwischendurch zurück, zählt auch, was davor entstand. Was vor dem
    letzten Abgeben liegt, ist schon abgegeben."""
    since: Entry | None = None
    for entry in entries:
        if entry.what is What.SUBMITTED:
            since = None
        elif entry.what is What.TAKEN and (since is None or since.who.id != entry.who.id):
            since = entry
    return since.at if since else None


def first_taken(entries: Iterable[Entry]) -> datetime | None:
    """Wann zum ersten Mal jemand die Karte nahm; `entries` wie bei `built_since`."""
    return next((entry.at for entry in entries if entry.what is What.TAKEN), None)
