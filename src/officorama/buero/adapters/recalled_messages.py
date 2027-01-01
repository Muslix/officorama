"""Nachrichten aus dem Verlauf ganz, am echten PC aus den Protokollen."""

from collections.abc import Callable, Mapping

from officorama.buero.adapters.session_talks import letters_heard
from officorama.buero.domain.events import USER
from officorama.buero.domain.spending import Former
from officorama.sitzungen.application.recalling import Recalling
from officorama.sitzungen.domain.talk import ReadLetters
from officorama.steuerung.domain.post import without_password
from officorama.verlauf.domain.recording import Said


class RecalledMessages:
    """Aus jedem Thread."""

    def __init__(
        self,
        recalling: Callable[[ReadLetters], Recalling],
        known: Callable[[], Mapping[str, Former]],
    ) -> None:
        """`known` nennt je Sitzung ihre Person, auch wenn sie längst gegangen ist."""
        self._recalling = recalling(letters_heard)
        self._known = known

    def whole(self, said: Said) -> str | None:
        """Aus einer Anfrage wird nie ein Pfad: Gesucht wird nur in Sitzungen, die wir kennen."""
        by_user = said.sender == USER
        person = said.recipient if by_user else said.sender
        sessions = [session for session, owner in self._known().items() if owner.person == person]
        text = self._recalling.whole(sessions, said.at, by_user, said.is_beginning_of)
        return None if text is None else without_password(text)
