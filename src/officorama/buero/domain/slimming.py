"""Schlanke Sitzungen: was in einem Büro an bleibt, für alle und für einzelne Rollen
(docs/spec.md, Abschnitt 8)."""

from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field, replace

from officorama.steuerung.domain.slim import Call, Extra, Kind, needs

type Extras = frozenset[Extra]


@dataclass(frozen=True, slots=True)
class OfficeSlim:
    on: bool = False
    kept: Extras = frozenset()
    """Das behalten alle."""
    roles: Mapping[str, Extras] = field(default_factory=dict[str, Extras])
    """Das behält diese Rolle zusätzlich."""

    def of(self, role: str | None) -> Extras | None:
        """Was jemand mit dieser Rolle behält; `None`, wenn er alles lädt."""
        return self.kept | self.roles.get(role or "", frozenset()) if self.on else None

    @property
    def chosen(self) -> bool:
        """Der Nutzer hat hier schon einmal etwas gewählt, auch wenn es gerade aus ist."""
        return self != OfficeSlim()

    def copied(self, role: str, name: str) -> OfficeSlim:
        """`name` behält, was `role` behält. Die Ausnahme hängt an der Rolle, auch wenn sie
        umbenannt wird."""
        without = self.without(name)
        extras = self.roles.get(role)
        return replace(without, roles={**without.roles, name: extras}) if extras else without

    def without(self, role: str) -> OfficeSlim:
        return replace(self, roles={key: each for key, each in self.roles.items() if key != role})


@dataclass(frozen=True, slots=True)
class Used:
    """Wie oft etwas gebraucht wurde."""

    times: int = 0
    roles: frozenset[str | None] = frozenset()
    """Von wem; `None` steht für Sitzungen ohne Rolle und solche, die niemand mehr kennt."""


def used(
    there: Collection[Extra],
    calls: Mapping[str, Mapping[Call, int]],
    roles: Mapping[str, str | None],
) -> Mapping[Extra, Used]:
    """`calls` zählt je Sitzung ihre Aufrufe, `roles` sagt, wer sie war."""
    times, who = Counter[Extra](), defaultdict[Extra, set[str | None]](set)
    known: dict[Call, Extras] = {}
    for session, counted in calls.items():
        for call, count in counted.items():
            if call not in known:
                known[call] = needs(call, there)
            for extra in known[call]:
                times[extra] += count
                who[extra].add(roles.get(session))
    return {extra: Used(count, frozenset(who[extra])) for extra, count in times.items()}


def proposal(usage: Mapping[Extra, Used], roles: Iterable[str]) -> OfficeSlim:
    """An bleibt, was gebraucht wurde. Hatte ein Plugin, einen MCP-Server oder einen Skill nur eine
    der `roles`, behält ihn nur sie. Die Werkzeuge behalten alle: Wer zuletzt keines brauchte,
    braucht es vielleicht morgen."""
    present = set(roles)
    kept: set[Extra] = set()
    alone = defaultdict[str, set[Extra]](set)
    for extra, use in usage.items():
        [role, *others] = use.roles
        if extra.kind is Kind.TOOL or others or role is None or role not in present:
            kept.add(extra)
        else:
            alone[role].add(extra)
    return OfficeSlim(True, frozenset(kept), {role: frozenset(one) for role, one in alone.items()})
