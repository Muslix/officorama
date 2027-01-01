"""Ob zwei Angaben zu Dateien dieselbe Datei treffen können (docs/adr/0091-dieselben-dateien.md).

An einer Karte steht, was jemand schrieb: eine Datei, ein Ordner, ein Muster wie `*.gd` oder nur ein
Name. Git nennt immer die ganze Datei vom Projekt aus.
"""

import re
from collections.abc import Collection, Iterable
from functools import lru_cache

_WILD = re.compile(r"[*?]")


def meeting(named: Iterable[str], others: Iterable[str]) -> tuple[str, ...]:
    """Was beide Angaben treffen, je mit der genaueren von beiden. Ohne Angabe ist nichts bekannt,
    und dann kommt auch nichts heraus."""
    found = (_closer(one, other) for other in others for one in named if can_meet(one, other))
    return tuple(dict.fromkeys(found))


@lru_cache(maxsize=2048)
def touching(named: tuple[str, ...], changed: frozenset[str]) -> tuple[str, ...]:
    """Welche der Dateien, die Git nennt, unter die Angaben fallen, sortiert. Endet eine mit `/`,
    ist es ein neuer Ordner, in den noch niemand hineinsah."""
    patterns = [_as_regex(each) for one in named for each in _readings(one)]
    return tuple(
        sorted(
            file
            for file in changed
            if (
                any(can_meet(one, file) for one in named)
                if file.endswith("/")
                else any(pattern.fullmatch(_plain(file)) for pattern in patterns)
            )
        )
    )


def _plain(file: str) -> str:
    """Windows unterscheidet weder Groß und Klein noch die beiden Schrägstriche."""
    return file.replace("\\", "/").casefold().strip().removeprefix("./").strip("/ ")


@lru_cache(maxsize=4096)
def _readings(named: str) -> tuple[str, ...]:
    """Was die Angabe alles heißen kann. Ob sie eine Datei oder ein Ordner ist, steht nicht dabei.
    Ohne `/` gilt sie in jedem Ordner, wie in `gemeinsame_dateien`."""
    one = _plain(named)
    # Ein `/` am Ende sagt schon: dieser Ordner, nicht einer, der irgendwo so heißt.
    anywhere = one.startswith("**/") or not re.search(r"[\\/]", named.strip().removeprefix("./"))
    one = one.removeprefix("**/")
    if not one:
        return ()
    # `a/**/b` meint auch `a/b`.
    ways = {one, one.replace("/**/", "/")}
    if anywhere:
        ways |= {f"*/{way}" for way in ways}
    return tuple(sorted(ways | {f"{way}/*" for way in ways}))


def _as_regex(pattern: str) -> re.Pattern[str]:
    words = (
        {"*": ".*", "?": "."}.get(each, re.escape(each)) for each in re.sub(r"\*+", "*", pattern)
    )
    return re.compile("".join(words), re.DOTALL)


@lru_cache(maxsize=4096)
def can_meet(one: str, other: str) -> bool:
    """Ob es eine Datei geben kann, die beide meinen."""
    return any(_overlap(mine, theirs) for mine in _readings(one) for theirs in _readings(other))


def _overlap(one: str, other: str) -> bool:
    """Ob es einen Namen gibt, auf den beide Muster passen. `reached` sind die Stellen in `other`,
    an denen man nach einem Stück von `one` stehen kann."""
    reached = _past_stars({0}, other)
    for sign in one:
        if sign == "*":
            reached = set(range(min(reached, default=len(other) + 1), len(other) + 1))
            continue
        after: set[int] = set()
        for at in reached:
            if at < len(other):
                there = other[at]
                if there == "*":
                    after.add(at)
                elif "?" in (sign, there) or sign == there:
                    after.add(at + 1)
        reached = _past_stars(after, other)
    return len(other) in reached


def _past_stars(places: Collection[int], pattern: str) -> set[int]:
    """Ein `*` darf auch für nichts stehen."""
    found = set(places)
    for at in places:
        while at < len(pattern) and pattern[at] == "*":
            at += 1
            found.add(at)
    return found


def _closer(one: str, other: str) -> str:
    """Eine Datei sagt mehr als ihr Ordner und der mehr als ein Muster."""
    if bool(_WILD.search(one)) != bool(_WILD.search(other)):
        return other if _WILD.search(one) else one
    return one if len(_plain(one)) > len(_plain(other)) else other
