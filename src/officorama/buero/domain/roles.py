"""Welche Rolle hat eine Sitzung? (docs/spec.md, Abschnitt 4)"""

import re
from collections.abc import Collection, Iterable

from officorama.shared.language import Language
from officorama.shared.roles import Part, as_here

_BUILT_IN = (
    *(Part.LEAD, Part.GAME, Part.ART, Part.INDUSTRY),
    *(Part.PERFORMANCE, Part.TESTER, Part.EXAMINER),
)
_FOR_A_TASK = (Part.IDEAS, Part.REVIEW, Part.GUIDE)


def built_in(language: Language) -> tuple[str, ...]:
    """Diese kennt jedes Büro. Welche es ohne eigene anbietet, steht in `offers.py`."""
    return tuple(part.named(language) for part in _BUILT_IN)


def guests_in(language: Language) -> tuple[str, ...]:
    return tuple(part.named(language) for part in _FOR_A_TASK)


ROLES = built_in(Language.GERMAN)
"""Diese erkennt es in jedem Büro. Englische Namen zählen nur, wo es eine solche Rolle gibt: Sonst
bekäme in einem deutschen Projekt jede Sitzung namens „Review“ eine Rolle."""
TEAM_ROLES = tuple(
    part.named(Language.GERMAN) for part in (Part.PROGRAMMING, Part.DESIGN, Part.TEST)
)
"""Aus „Team einrichten“. Diese Wörter stehen auch über mancher Wegwerf-Sitzung, darum erkennt das
Büro sie nur dort, wo sein Team sie hat."""
GUESTS = tuple(guest for language in Language for guest in guests_in(language))
"""Rollen der fertigen Vorlagen für den ersten Auftrag (`static/templates.mjs`). Jedes Büro startet
sie, auch wenn sein Team sie nicht nennt. Dann sitzen sie an einem freien Tisch."""
KNOWN_ROLES = tuple(
    dict.fromkeys(
        part.named(language) for language in Language for part in Part if part not in _FOR_A_TASK
    )
)
"""Alle, die ein Büro jemals von sich aus anbietet, in beiden Sprachen."""
FIRST_SENTENCES = 10
"""So weit reicht der Anfang des Gesprächs. Dahinter steht oft eingefügter Text über andere."""

_ALWAYS = (*ROLES, *guests_in(Language.GERMAN))
_KNOWN = {role.casefold(): role for role in (*_ALWAYS, *TEAM_ROLES)}
_IN_ENGLISH = {
    name.casefold(): name
    for part in (*_BUILT_IN, *_FOR_A_TASK, Part.PROGRAMMING, Part.DESIGN, Part.TEST)
    for name in (part.named(Language.ENGLISH),)
}
"""Auch die Namen, die auf Deutsch genauso heißen: „The tester“."""
_ENGLISH = {key: name for key, name in _IN_ENGLISH.items() if key not in _KNOWN}
_BOTH = "|".join((*_KNOWN, *_ENGLISH))
_MARKS = r"[*_\"'„“”]*"
"""Hervorhebung und Anführungszeichen, vor oder nach dem Artikel."""
_ROLE = rf"{_MARKS}(?:(?:der|die|das)\s+{_MARKS})?(?P<role>{'|'.join(_KNOWN)})"
_NAME = re.compile(rf"\s*{_ROLE}(?:in)?\s*(?:\([^()]*\))?\s*", re.IGNORECASE)
"""Das Büro nennt Sitzungen „<Rolle> (<Projekt>)“."""
_THE = rf"{_MARKS}(?:the\s+{_MARKS})?(?P<role>{_BOTH})"
_ENGLISH_NAME = re.compile(rf"\s*{_THE}\s*(?:\([^()]*\))?\s*", re.IGNORECASE)
_WITH_THE = re.compile(
    rf"{_MARKS}the\s+{_MARKS}(?P<role>{'|'.join(_IN_ENGLISH)}){_MARKS}", re.IGNORECASE
)
_PROJECT = re.compile(r"\s*\([^()]*\)\s*$")
_YOU_ARE = (
    re.compile(rf"\bdu\s+bist\s+{_ROLE}(?:in)?(?!_*[^\W_]|-)", re.IGNORECASE),
    re.compile(
        # „If you are the lead“ sagt niemandem, wer er ist, und „the lead developer“ ist jemand
        # anderes: Dahinter endet der Satzteil oder es geht mit einem dieser Wörter weiter.
        r"(?<!\bif )(?<!\bwhen )(?<!\bonce )(?<!\bunless )(?<!\bwhether )(?<!\bwhile )"
        rf"\byou(?:\s+are|['’]re)\s+{_THE}{_MARKS}"
        r"(?=\s*(?:$|[,;:()–—])|\s+(?:-|(?:of|for|in|on|at|and|here|now|today|this|with)\b))",
        re.IGNORECASE,
    ),
)
_SENTENCE_ENDS = re.compile(r"[.!?]+|\n\s*\n")


def role_by_name(name: str, team: Collection[str] = ()) -> str | None:
    """Der ganze Name muss die Rolle sein: „Weiter am Spiel“ ist nur ein Name.

    `team` nennt die Rollen, die es außer den bekannten in diesem Büro gibt.
    """
    if role := _by_name(name, team):
        return as_here(role, team) or role
    match = _ENGLISH_NAME.fullmatch(name)
    here = (as_here(each, team) for each in (match["role"] if match else "", *_said(name)))
    return next(filter(None, here), None)


def _by_name(name: str, team: Collection[str]) -> str | None:
    """Ohne an die andere Sprache zu denken."""
    match = _NAME.fullmatch(name)
    role = known_role(match["role"]) if match else ""
    if role in _ALWAYS or role in team:
        return role
    said = _said(name)
    return next((role for role in team if role.casefold() in said), None)


def _said(name: str) -> tuple[str, ...]:
    return tuple(
        " ".join(each.split()).casefold() for each in (name, _PROJECT.sub("", name)) if each.strip()
    )


def only_names_role(name: str, role: str | None) -> bool:
    """Ob ein Name nichts sagt als eine Rolle: eine, die das Büro kennt, oder die eigene."""
    return _by_name(name, (*TEAM_ROLES, role) if role else TEAM_ROLES) is not None


def role_by_words(texts: Iterable[str], team: Collection[str] = ()) -> str | None:
    """„Du bist die Leitung“ oder „You are the lead“ in einem der ersten Sätze des Nutzers. Eigene
    Rollen aus `team` zählen hier nicht: Dort kann jedes Wort stehen, das zufällig eine ist."""
    sentences = [part for text in texts for part in _SENTENCE_ENDS.split(text) if part.strip()]
    for sentence in sentences[:FIRST_SENTENCES]:
        for pattern in _YOU_ARE:
            if (match := pattern.search(sentence)) and (role := _found(match, team)):
                return role
    return None


def _found(match: re.Match[str], team: Collection[str]) -> str | None:
    """Heißt sie in diesem Büro in der anderen Sprache, gilt der Name von dort."""
    role = known_role(match["role"])
    return as_here(role, team) or (role if role in _ALWAYS else None)


def as_filed(role: str) -> str | None:
    """Eine bekannte Rolle, wie sie in `ABLAUF.md` steht: Auch „Die Leitung“ und „The lead“ sind
    sie. Ein englischer Name ohne Artikel bleibt, wie er dasteht."""
    if found := _by_name(role, TEAM_ROLES):
        return found
    match = _WITH_THE.fullmatch(role)
    return _IN_ENGLISH.get(match["role"].casefold()) if match else None


def known_role(text: str) -> str:
    """Eine bekannte Rolle in ihrer Schreibweise; jede andere bleibt, wie der Nutzer sie nennt."""
    role = " ".join(text.split())
    return _KNOWN.get(role.casefold(), role)
