"""Aufholen in der Vorführung: Wer die Bitte gelesen hat, holt den Hauptbranch gleich danach
herein. Das tut auch hier die erfundene Sitzung, nicht das Büro."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

from officorama.buero.domain.readings import Person
from officorama.git.domain.repository import Commit
from officorama.shared.language import Language, sentence, speaking

TAKES = timedelta(minutes=2)
"""So lange braucht sie, nach der Uhr der Vorführung."""


@dataclass(frozen=True, slots=True)
class CaughtUp:
    commit: Commit
    """Die Zusammenführung, mit der er wieder auf dem neuesten Stand ist."""
    main: str
    """So weit war der Hauptbranch da."""


class DemoCatchingUp:
    def __init__(self) -> None:
        self._finished: set[tuple[str, str]] = set()
        """Personen und ihre Nachrichten."""
        self._done: dict[str, dict[str, CaughtUp]] = {}

    def of(self, office: str) -> Mapping[str, CaughtUp]:
        """Je Branch."""
        return self._done.get(office, {})

    def through(self, person: Person, branches: Sequence[str], now: datetime) -> Iterator[str]:
        """Um welche Branches das Büro sie bat und mit welchen sie jetzt fertig ist. Jeden einmal:
        Danach geht der Hauptbranch weiter."""
        for letter in person.letters:
            branch = next((each for each in branches if _asks_for(each, letter.text)), None)
            key = person.id, letter.id
            if branch is None or letter.delivered is None or key in self._finished:
                continue
            if now - letter.delivered >= TAKES:
                self._finished.add(key)
                yield branch

    def note(self, office: str, branch: str, caught: CaughtUp) -> None:
        self._done.setdefault(office, {})[branch] = caught


def _asks_for(branch: str, text: str) -> bool:
    wanted = sentence("catchup.ask", state="\0", main="main", branch=branch)
    return any(
        text.startswith(before) and text.endswith(after)
        for language in Language
        for before, _, after in (speaking(language)(wanted).partition("\0"),)
    )
