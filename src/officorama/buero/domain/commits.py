"""Wer hat das committet? Was nicht eindeutig ist, gehört dem Team (docs/adr/0012)."""

import re
from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from officorama.buero.domain.offices import nearest
from officorama.buero.domain.readings import Checkout, Condition, Person
from officorama.buero.domain.responsible import is_meant
from officorama.git.domain.repository import Commit, Worktree
from officorama.team.domain.team import Role


@dataclass(frozen=True, slots=True)
class Credit:
    commit: Commit
    person: Person | None
    """`None` heißt: das Team."""
    role: Role | None
    """Auch ohne Person bekannt: Der Commit ändert ihren Ordner, sie ist aber gerade nicht da."""

    @property
    def work(self) -> tuple[datetime, str]:
        """Bei einem übernommenen Commit (cherry-pick) dasselbe wie beim Original."""
        return self.commit.at, self.commit.title


def credited(checkout: Checkout, people: Sequence[Person], roles: Sequence[Role]) -> list[Credit]:
    """`people` sind die des Büros. Die Reihenfolge ist die von Git."""
    present = {person.id: person for person in people}
    found: list[Credit] = []
    for commit in checkout.repository.commits:
        makers = checkout.makers.get(commit.id, ())
        there = [present[maker] for maker in makers if maker in present]
        found.append(Credit(commit, *whose(commit.docs, there, people, roles)))
    return found


def whose(
    docs: Collection[str], there: Sequence[Person], people: Sequence[Person], roles: Sequence[Role]
) -> tuple[Person | None, Role | None]:
    """`there` sind die im selben Worktree; leer im Hauptordner, dort ist jeder einmal."""
    if len(there) == 1:
        return there[0], _only(role for role in roles if is_meant(role.name, there[0]))
    role = _only(role for role in roles if touches(docs, f"{role.folder}/"))
    if role is None:
        return None, None
    return _only(person for person in there or people if is_meant(role.name, person)), role


def touches(docs: Iterable[str], beginning: str) -> bool:
    """Windows unterscheidet Groß- und Kleinschreibung nicht, Git schon."""
    wanted = beginning.casefold()
    return any(path.casefold().startswith(wanted) for path in docs)


def inside(
    worktree: Worktree, worktrees: Sequence[Worktree], people: Iterable[Person]
) -> list[Person]:
    """Wer in diesem Worktree arbeitet. Arbeitet niemand mehr dort, wer es zuletzt tat.

    Wer abgelöst ist, zählt wie jemand, der gegangen ist: Dort arbeitet jetzt die frische Sitzung.
    """
    if worktree.main:
        return []
    found = seated(worktree, worktrees, people)
    return [person for person in found if is_working_there(person)] or found


def seated(
    worktree: Worktree, worktrees: Sequence[Worktree], people: Iterable[Person]
) -> list[Person]:
    """Wessen Sitzung in diesem Ordner läuft oder zuletzt lief, auch im Hauptordner."""
    return [
        person
        for person in people
        if nearest(person.folder, worktrees, lambda place: place.folder) == worktree
    ]


def is_working_there(person: Person) -> bool:
    return person.condition is not Condition.AWAY and not person.relieved


def is_busy(person: Person) -> bool:
    """Tut gerade etwas oder mittendrin nichts. Wer frei ist, dem kommt niemand in die Quere."""
    return is_working_there(person) and person.condition is not Condition.FREE


def of_today(found: Iterable[Credit], now: datetime) -> list[Credit]:
    """Das zuletzt Geschriebene zuerst und jeder einmal: Ein übernommener Commit (cherry-pick)
    steht in zwei Branches. Git nennt die Kopie vor dem Original, und das Original geht vor.

    Git nennt die Zeit in UTC, die Seite zeigt sie, wie sie dasteht: Darum gilt hier die von `now`.
    """
    once: dict[tuple[datetime, str], Credit] = {}
    for credit in found:
        at = credit.commit.at.astimezone(now.tzinfo)
        if at.date() != now.date():
            continue
        if credit.work not in once or credit.person:
            once[credit.work] = replace(credit, commit=replace(credit.commit, at=at))
    return sorted(once.values(), key=lambda credit: credit.commit.at, reverse=True)


def names_card(title: str, number: int) -> bool:
    """Ob die erste Zeile eines Commits diese Karte nennt. `#12` reicht nicht: So heißt bei GitHub
    ein Pull Request."""
    return re.search(rf"\b(karte|card)\s*#?{number}\b", title, re.IGNORECASE) is not None


def card_in(title: str) -> int | None:
    """Die erste Karte, die ein Commit nennt, wie bei `names_card`."""
    return _number(re.search(r"\b(?:karte|card)\s*#?(\d+)\b", title, re.IGNORECASE))


def card_of_branch(name: str) -> int | None:
    """Ein Branch wie `karte-12-kran`. Leerzeichen kann er nicht enthalten."""
    return _number(re.search(r"(?<![^\W_])(?:karte|card)[-_/#]?(\d+)(?!\d)", name, re.IGNORECASE))


def _number(found: re.Match[str] | None) -> int | None:
    return int(found[1]) if found else None


def _only[T](found: Iterable[T]) -> T | None:
    each = list(found)
    return each[0] if len(each) == 1 else None
