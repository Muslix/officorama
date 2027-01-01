"""Wer etwas am Board tut: der Nutzer oder eine Sitzung."""

from dataclasses import dataclass

from officorama.shared.roles import is_examiner, is_lead

TESTERS = ("tester", "test")
"""So heißen, klein geschrieben, die Rollen, die prüfen, was andere gebaut haben."""


@dataclass(frozen=True, slots=True)
class Actor:
    id: str
    """Bleibt gleich, solange es dieselbe Person ist, auch nach `/clear`. Daran hängt, wer eine
    Karte hat und wer an ihr gebaut hat."""
    name: str
    role: str | None = None

    @property
    def is_user(self) -> bool:
        return self.id == USER.id

    @property
    def leads(self) -> bool:
        """Verteilen und ordnen dürfen nur die Leitung und der Nutzer."""
        return self.is_user or is_lead(self.role)

    @property
    def tests(self) -> bool:
        return (self.role or "").casefold() in TESTERS


def same_role(one: Actor, other: Actor) -> bool:
    return bool(one.role) and (one.role or "").casefold() == (other.role or "").casefold()


USER = Actor("du", "du")
"""Keine Sitzung bekommt je diese Kennung. Wie er heißt, entscheidet, wer ihn zeigt: Auf der Seite
ist er „Du“, für eine Sitzung nicht."""
THE_OFFICE = Actor("buero", "Büro")  # kein Text: Wie es heißt, sagt auch hier, wer es zeigt.
"""Was von selbst geschah, ohne dass es jemand tat."""


@dataclass(frozen=True, slots=True)
class Meant:
    """Für wen eine Karte ist: eine Rolle oder eine bestimmte Person."""

    name: str
    person: str | None = None
    """Kennung der Person; `None`, wenn jeder mit dieser Rolle gemeint ist."""

    def means(self, actor: Actor) -> bool:
        if self.person is not None:
            return self.person == actor.id
        if self.leads:  # Auch, wenn die Karte noch aus einem Büro mit der anderen Sprache ist.
            return is_lead(actor.role)
        return self.name.casefold() == (actor.role or "").casefold()

    @property
    def leads(self) -> bool:
        return self.person is None and is_lead(self.name)

    @property
    def examines(self) -> bool:
        """Die Rolle Prüfer. Eine Karte für sie ginge nie hinaus (ADR 0064). Welche Rolle eine
        Person hat, weiß nur das Büro: Es nimmt ihr die Karte beim Zustellen wieder ab."""
        return self.person is None and is_examiner(self.name)


def for_someone(meant: Meant | None) -> Meant | None:
    """`None`, wenn die Karte nur der Prüfer bekäme: Dann verteilt sie die Leitung."""
    return None if meant and meant.examines else meant
