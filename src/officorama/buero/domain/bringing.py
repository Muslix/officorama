"""Was aus den Dateien eines Teams als Arbeitsregel aufs Board kommt, und für wen
(docs/spec.md, Abschnitt 3.13)."""

from collections.abc import Collection, Iterable, Sequence
from dataclasses import dataclass, replace

from officorama.board.application.guiding import Rulebook, Taken
from officorama.board.domain.guidelines import LONGEST
from officorama.shared.roles import is_lead
from officorama.team.domain.markdown import words
from officorama.team.domain.rule_files import (
    LEAD_FILE,
    PROCEDURE_FILE,
    READING,
    TASK_FILE,
    Place,
    RuleFile,
    RulePassage,
    passages,
    unseen,
)
from officorama.team.domain.team import OldRules, Team

_LEAD_PATH = RuleFile(LEAD_FILE, "").path
WHOLE = tuple(RuleFile(name, "").path for name in (PROCEDURE_FILE, LEAD_FILE))
"""Darin stehen nur Regeln. Aus `AUFGABEN.md` kommen auch Aufgaben, die gehen einen eigenen Weg."""
_AROUND = frozenset(
    (
        *("fuer", "nur", "die", "der", "das", "den", "dem", "und", "alle"),
        *("rolle", "rollen", "regel", "regeln"),
        *("for", "only", "the", "and", "role", "roles", "rule", "rules"),
    )
)
"""Was in „Nur für die Leitung und den Prüfer“ keine Rolle ist, gefaltet."""


@dataclass(frozen=True, slots=True)
class Offered:
    """Ein Absatz zur Auswahl, wie die Vorschau ihn vorschlägt."""

    passage: RulePassage
    roles: tuple[str, ...]
    """Für wen; leer: für alle."""
    there: tuple[str, ...] | None
    """Für wen er am Board schon gilt; leer: für alle, `None`: Dort steht er nicht."""
    seen: bool
    """Der Nutzer sah ihn schon. Er ließ ihn liegen oder nahm ihn, vielleicht mit eigenen Worten."""
    missed: bool = False
    """Er hat schon übernommen, und damals fand das Büro diesen Absatz nicht. Ob er neu ist oder
    längst dastand, weiß niemand."""

    @property
    def ticked(self) -> bool:
        known = self.there is not None or self.seen or self.missed
        return not (self.passage.handled or known)


def offered(
    files: Iterable[RuleFile], book: Rulebook, taken: Taken | None, roles: Sequence[str]
) -> tuple[Offered, ...]:
    seen = taken.seen if taken else frozenset[str]()
    reading = taken.reading if taken else READING
    return tuple(
        Offered(
            each,
            _whom(each, roles),
            book.whom(each.text),
            each.key in seen,
            missed=each.key not in seen and each.reading > reading,
        )
        for each in passages(files, LONGEST)
    )


def _whom(passage: RulePassage, roles: Sequence[str]) -> tuple[str, ...]:
    """Steht er an einer Stelle, die für alle ist, gilt er für alle."""
    label, colon, _ = passage.text.partition(":")
    if colon and (named := _named(label, roles)):
        return named
    found = [_at(place, roles) for place in passage.places]
    if not all(found):
        return ()
    return tuple(dict.fromkeys(role for some in found for role in some))


def _at(place: Place, roles: Sequence[str]) -> tuple[str, ...]:
    for title in reversed(place.headings):
        if named := _named(title, roles):
            return named
    return tuple(filter(is_lead, roles)) if place.file == _LEAD_PATH else ()


def _named(title: str, roles: Sequence[str]) -> tuple[str, ...]:
    """Nur, wenn dort sonst nichts steht: „Spiel starten“ ist keine Regel für „Spiel“ allein."""
    said = f" {' '.join(word for word in words(title) if word not in _AROUND)} "
    found: dict[str, int] = {}
    for role in sorted(roles, key=len, reverse=True):
        name = f" {' '.join(words(role))} "
        if name.strip() and name in said:
            found[role] = said.index(name)
            said = said.replace(name, "  ")
    return tuple(sorted(found, key=roles.index)) if found and not said.strip() else ()


def with_rules(team: Team, taken: Taken | None) -> Team:
    """Das Team mit dem, was über seine Regeln am Board steht."""
    if taken is None:
        return replace(team, rules=replace(team.rules, waiting=_waiting(team.rules, (), READING)))
    waiting = _waiting(team.rules, taken.seen, taken.reading)
    rules = replace(team.rules, taken=taken.at, waiting=waiting, reading=taken.reading)
    return replace(team, rules=rules, table=None)


def _waiting(rules: OldRules, seen: Collection[str], reading: int) -> tuple[str, ...]:
    fresh = unseen(passages(rules.files, LONGEST), seen, reading)
    return tuple(each.places[0].file for each in fresh)


@dataclass(frozen=True, slots=True)
class Outlived:
    """Diese Dateien liegen noch da, obwohl ihre Regeln am Board stehen."""

    office: str
    files: tuple[str, ...]
    """Die niemand mehr braucht."""
    sheet: str = ""
    """`AUFGABEN.md`, wenn darin noch Regeln stehen, die der Nutzer schon sah."""
    missed: bool = False
    """Darin stehen auch welche, die er nie sah: Das Büro fand sie erst später."""


def outlived_rules(office: str, team: Team) -> Outlived | None:
    """Erst, wenn dort nichts Neues wartet und keine alte Übergabe mehr daliegt: Wo die liegt, sagt
    vielleicht nur die Tabelle der Rollen in `ABLAUF.md`."""
    rules = team.rules
    if rules.taken is None or rules.waiting or team.old_handovers:
        return None
    files = tuple(each.path for each in rules.files if each.path in WHOLE)
    sheets = [each for each in rules.files if each.name == TASK_FILE]
    found = passages(sheets, LONGEST)
    known = unseen(found, (), rules.reading)
    if not files and not known:
        return None
    return Outlived(office, files, sheets[0].path if known else "", len(known) < len(found))
