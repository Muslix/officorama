"""Wer nach dem Feierabend noch da ist, obwohl das Büro ihn nach Hause schickte.

Hängt es bei mehreren am selben Grund, liegt es nicht an ihnen: Dann erfährt es der Nutzer in „Für
dich“, mit dem Weg von Hand (docs/adr/0049-feierabend.md).
"""

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime

from officorama.buero.domain.homeward import Homeward, Leaving
from officorama.buero.domain.readings import Office, Person
from officorama.shared.language import Sentence, sentence

STAYING = "geht_nicht"
"""So beginnt die Kennung der Zeile in „Für dich“."""


@dataclass(frozen=True, slots=True)
class Staying:
    id: str
    why: Sentence
    people: tuple[Person, ...]
    since: datetime

    @property
    def words(self) -> Sentence:
        *others, last = (each.role or each.name for each in self.people)
        names = sentence("evening.names", names=", ".join(others), last=last)
        return sentence("evening.staying", names=names, why=self.why)


def staying(
    office: Office,
    ways: Iterable[tuple[Person, Homeward | None]],
    leavings: Mapping[str, Leaving],
) -> Iterator[Staying]:
    """Erst, wenn das Büro es nicht mehr von selbst versucht."""
    if office.evening is None:
        return
    together: dict[Sentence, list[Person]] = {}
    for person, way in ways:
        leaving = leavings.get(person.id)
        if way is None or leaving is None or leaving.understood:
            continue
        if way.failed and way.holds == way.failed:
            together.setdefault(way.failed, []).append(person)
    for why, people in together.items():
        if len(people) > 1:
            yield Staying(
                f"{STAYING}:{office.id}:{why.key}:{office.evening.begun:%Y%m%dT%H%M%S}",
                why,
                tuple(people),
                max(leavings[each.id].at for each in people),
            )
