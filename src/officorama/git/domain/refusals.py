"""Warum GitHub oder Forgejo gerade nichts sagt."""

from datetime import datetime

from officorama.shared.language import Sentence, SpokenError


class ForgeError(SpokenError):
    """Der Dienst sagt gerade nichts, oder nichts, was wir verstehen."""


class LoginError(ForgeError):
    """Ohne den Nutzer geht es nicht weiter: Die Anmeldung fehlt oder gilt nicht mehr."""

    def __init__(self, why: Sentence, *, asked: bool) -> None:
        super().__init__(why)
        self.asked = asked
        """Ob der Dienst das sagt. Sonst ging gar keine Anfrage hinaus."""


class LimitError(ForgeError):
    """Der Dienst will vorerst nicht mehr gefragt werden."""

    def __init__(self, why: Sentence, until: datetime) -> None:
        super().__init__(why)
        self.until = until


class KeyringError(SpokenError):
    """Die Anmeldeinformationsverwaltung nimmt es nicht an oder gibt es nicht her."""
