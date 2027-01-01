"""Gespräche am echten PC, bei Bedarf aus den Protokollen gelesen und nirgends gespeichert."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime

from officorama.buero.domain.readings import Person
from officorama.sitzungen.application.talking import Talking
from officorama.sitzungen.domain.talk import Letter, Part, ReadLetters, TalkPage
from officorama.steuerung.domain.enclosures import without_enclosures
from officorama.steuerung.domain.post import letters_in, without_password


class SessionTalks:
    def __init__(
        self, talking: Callable[[ReadLetters], Talking], now: Callable[[], datetime]
    ) -> None:
        self._talking = talking(letters_heard)
        self._now = now

    def latest(self, person: Person) -> TalkPage:
        return self._shown(self._talking.latest(person.all_sessions))

    def before(self, person: Person, place: str) -> TalkPage:
        return self._shown(self._talking.before(person.all_sessions, place))

    def after(self, person: Person, place: str) -> TalkPage:
        return self._shown(self._talking.after(person.all_sessions, place))

    def _shown(self, page: TalkPage) -> TalkPage:
        """Protokolle stehen in UTC, die Seite zeigt die Uhr des Nutzers."""
        zone = self._now().tzinfo

        def shown(part: Part) -> Part:
            at, until = (each and each.astimezone(zone) for each in (part.at, part.until))
            text = without_password(part.text) if isinstance(part.text, str) else part.text
            return replace(part, at=at, until=until, text=text)

        return replace(page, parts=tuple(map(shown, page.parts)))


def letters_heard(heard: str) -> tuple[Letter, ...]:
    """Was der Nutzer aus dem Büro schrieb, ohne Kennwort und Pfade."""
    found = map(without_enclosures, letters_in(heard))
    return tuple(Letter(text, len(names)) for text, names in found)
