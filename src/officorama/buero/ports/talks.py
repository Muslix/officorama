"""Was der Nutzer und eine Person einander geschrieben haben."""

from typing import Protocol

from officorama.buero.domain.readings import Person
from officorama.sitzungen.domain.talk import TalkPage


class Talks(Protocol):
    """Aus jedem Thread. Eine Stelle ist, was eine frühere Seite als `older` oder `newer` nannte.

    Wirft `OSError`, wenn sich gerade nichts lesen lässt.
    """

    def latest(self, person: Person) -> TalkPage: ...

    def before(self, person: Person, place: str) -> TalkPage: ...

    def after(self, person: Person, place: str) -> TalkPage: ...
