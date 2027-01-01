"""Was in einem Bericht nicht stehen darf: Namen von Sitzungen und der des Nutzers in Pfaden."""

import re

from officorama.shared.language import Sentence, Value

HIDDEN = "…"
USER = "<Benutzer>"
_HARMLESS = frozenset(
    {"error", "file", "files", "count", "version", "tested", "field", "fields", "status", "part"}
)
"""Diese Werte setzt das Programm selbst ein. In allen anderen kann stehen, was jemand schrieb."""
_HOMES = re.compile(rf"(?i)([/\\](?:users|benutzer|home)[/\\]+)(?!{USER})[^/\\\"“”„`\n]+")


def discreet(text: str | Sentence) -> str | Sentence:
    """Derselbe Satz, aber ohne die Namen darin. Ein fertiger Text könnte alles sein."""
    if isinstance(text, str):
        return HIDDEN
    return Sentence(text.key, tuple((name, _value(name, value)) for name, value in text.values))


def _value(name: str, value: Value) -> Value:
    if isinstance(value, Sentence):
        inner = discreet(value)
        assert isinstance(inner, Sentence)  # noqa: S101 (für den Typ: Satz bleibt Satz)
        return inner
    return value if isinstance(value, int) or name in _HARMLESS else HIDDEN


def without_user(text: str, user: str) -> str:
    """Ersetzt den Namen des Nutzers, wo er in einem Pfad steht, auch in einem anderen Ordner."""
    text = _HOMES.sub(rf"\1{USER}", text)
    if not user:
        return text
    named = rf"(?i)(?<=[/\\]){re.escape(user)}(?=[/\\\"“”„`\s,;)]|$)"
    return re.sub(named, USER, text)
