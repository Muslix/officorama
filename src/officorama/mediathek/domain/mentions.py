"""Welche Dateien Code, Szenen und Daten nennen, auch mit zusammengesetzten Namen.

`"%s_work" % id` nennt `kran_work`, wenn `kran` irgendwo vorkommt, und `"mg_" + str(number)` nennt
`mg_3`. Im Zweifel gilt ein Name als genannt: Wer zu viel meldet, dem glaubt niemand mehr.
"""

import re
from collections import defaultdict
from collections.abc import Iterable, Iterator
from pathlib import PurePosixPath

from officorama.mediathek.domain.media import Kind, kind_of, suffix_of

_CODE = """.bat .c .cfg .cjs .cpp .cs .css .dart .gd .gdshader .go .godot .h .hpp .htm .html .ini
    .java .js .json .json5 .jsonc .jsx .kt .less .lua .mjs .php .plist .ps1 .py .rb .rs .sass .scss
    .sh .svelte .swift .tmj .tmx .toml .tres .ts .tscn .tsx .vue .webmanifest .xml .yaml .yml"""
MARKDOWN = ".md"
_TEXTS = frozenset((*_CODE.split(), MARKDOWN))

_GAP = "\0"
"""Steht für das, was erst beim Laufen feststeht."""
_PLACEHOLDER = re.compile(
    r"%(?:\(\w+\))?[-+#]?\d*(?:\.\d+)?[a-z]"  # %s, %02d, %(id)s
    r"|[$#]?\{[^{}\n]{0,80}\}"  # {}, {id}, ${id}
    r"|\*(?=[_.-])|(?<=[_/-])\*"  # mg_*.ogg
)
# Szenen und Karten enthalten auch Base64: hunderttausend Zeichen ohne Lücke. Darum beginnt jedes
# Muster nur vorn an einem Wort. Von jeder Stelle aus gesucht, stünde das Büro minutenlang still.
_WORD = re.compile(r"\w+")
_DASHED = re.compile(r"(?<!\w)\w++(?:-++\w++)+")
_WITH_GAP = re.compile(rf"(?<![\w-])[\w-]*+{_GAP}[\w{_GAP}-]*")
_AFTER_NAME = re.compile(r"""["'`]([_-][\w-]*)""")
_BEFORE_NAME = re.compile(r"""(?<![\w-])([\w-]*[_-])["'`]""")
_BETWEEN_NAMES = re.compile(r"""["'`]([_-](?:[\w-]*[_-])?)["'`]""")
_PLAIN = re.compile(r"[\w-]+")
_NUMBER = re.compile(r"[_-]?\d+$")
_UID = re.compile(r"uid://\w+")
_LINK = re.compile(r"""\]\(\s*<?([^)>\n]+)|\bsrc\s*=\s*["']([^"'\n]+)""", re.IGNORECASE)
_DEEPEST = 2
"""`tank_1_build` aus `"%s_build"` und `"tank_%d"`: Mehr als zweimal setzt niemand zusammen."""

_QUOTED = re.compile(r"""(["'`])([^"'`\n\0]{1,200}?\.\w{3,5})\1""")
_UNSURE = re.compile(r"[%{}*$<>|?+]|^[a-z]{2,}:(?!//)|^[a-z]:|^//", re.IGNORECASE)
_ELSEWHERE = re.compile(r"^(?!res://)[a-z]+://", re.IGNORECASE)
_COMMENTS = ("#", "//", "/*", "*", ";", "<!--", "--")
_CLOSED = re.compile(r""""[^"\n]*"|'[^'\n]*'|`[^`\n]*`|/\*.*?\*/""")
_COMMENT_BEHIND = re.compile(r"\s(?:#|//|/\*|<!--)")
"""Was hinter Code beginnt. In Anführungszeichen ist `#` ein Zeichen wie jedes andere."""
_LINE = 300

type _Template = tuple[str, ...]
"""Was fest dasteht; dazwischen, und an einem leeren Ende auch davor oder dahinter, ist etwas."""


def is_text(path: str) -> bool:
    return suffix_of(path) in _TEXTS


class Mentions:
    """`names` sind die Namen, nach denen später jemand fragt."""

    def __init__(self, names: Iterable[str]) -> None:
        wanted = {name.casefold() for name in names}
        self._all = "\n".join(wanted)
        self._longest = max(map(len, wanted), default=0)
        self._odd = {name for name in wanted if not _PLAIN.fullmatch(name)}
        self._words: set[str] = set()
        self._described: dict[str, set[str]] = defaultdict(set)
        """Je Wort die JSON-Dateien von Sprites, in denen es steht."""
        self._templates: set[_Template] = set()
        self._useless: set[_Template] = set()
        """Muster, zu denen hier kein Name passt. Dieselben stehen in vielen Dateien."""
        self._uids: set[str] = set()

    def read(self, path: str, text: str, *, describes: bool = False) -> None:
        """`describes`: Die Datei beschreibt ein Sprite. Dass sie es selbst nennt, heißt nichts."""
        text = (cited(text) if suffix_of(path) == MARKDOWN else text).casefold()
        words = self._words_of(text)
        if describes:
            for word in words:
                self._described[word].add(path)
        else:
            self._words |= words
        self._uids.update(_UID.findall(text))
        for template in _templates(text):
            if template in self._templates or template in self._useless:
                continue
            fits = all(piece in self._all for piece in template)
            (self._templates if fits else self._useless).add(template)

    def knows(self, name: str, own: str | None = None) -> bool:
        """`own` ist die JSON, die das Ding selbst beschreibt."""
        return self._knows(name.casefold(), own, _DEEPEST)

    def knows_uid(self, uid: str) -> bool:
        return uid.casefold() in self._uids

    @property
    def any_uid(self) -> bool:
        return bool(self._uids)

    def _words_of(self, text: str) -> set[str]:
        words = {
            word
            for pattern in (_WORD, _DASHED)
            for found in pattern.finditer(text)
            if len(word := found[0]) <= self._longest and not word.isdecimal()
        }
        if self._odd:
            plain = text.replace("%20", " ")
            words.update(name for name in self._odd if name in plain)
        return words

    def _knows(self, name: str, own: str | None, depth: int) -> bool:
        if self._says(name, own) or self._says(_NUMBER.sub("", name), own):
            return True
        return depth > 0 and any(
            self._fits(template, name, own, depth) for template in self._templates
        )

    def _says(self, word: str, own: str | None) -> bool:
        if word in self._words:
            return True
        return any(path != own for path in self._described.get(word, ()))

    def _fits(self, template: _Template, name: str, own: str | None, depth: int) -> bool:
        first, *between, last = template
        if not (name.startswith(first) and name.endswith(last)):
            return False
        return self._fills(name[len(first) : len(name) - len(last)], between, own, depth)

    def _fills(self, rest: str, between: list[str], own: str | None, depth: int) -> bool:
        """Ob in den Lücken etwas steht, das es gibt: eine Zahl oder selbst ein genannter Name."""
        if not between:
            return rest.isdecimal() or (rest != "" and self._knows(rest, own, depth - 1))
        fixed, *others = between
        at = rest.find(fixed, 1)
        while at > 0:
            if self._fills(rest[:at], [], own, depth) and self._fills(
                rest[at + len(fixed) :], others, own, depth
            ):
                return True
            at = rest.find(fixed, at + 1)
        return False


def _templates(text: str) -> Iterator[_Template]:
    for found in set(_WITH_GAP.findall(_PLACEHOLDER.sub(_GAP, text))):
        first, *between, last = found.split(_GAP)
        between = [piece for piece in between if piece]
        if first or between or last:
            yield (first, *between, last)
    for after in set(_AFTER_NAME.findall(text)):
        yield ("", after)
    for before in set(_BEFORE_NAME.findall(text)):
        yield (before, "")
    for middle in set(_BETWEEN_NAMES.findall(text)):
        yield ("", middle, "")


def cited(markdown: str) -> str:
    """In einer Beschreibung zählt nur, was sie zeigt oder verlinkt, nicht jedes Wort."""
    return "\n".join(link or source for link, source in _LINK.findall(markdown))


def uid_in(note: str) -> str | None:
    """Godot schreibt neben jede Datei eine `.import`. Szenen dürfen statt des Pfades ihre `uid`
    nennen."""
    found = _UID.search(note)
    return found[0] if found else None


def references(path: str, text: str) -> frozenset[str]:
    """Dateien, die es geben muss, so geschrieben, wie sie dort stehen, nur mit `/`.

    In JSON zählt jedes Medium, sonst jeder Klang und alles mit `res://`: Ein Skript nennt auch
    Bilder, die es erst schreibt. Was zusammengesetzt ist oder aus dem Netz kommt, fehlt. In
    Markdown zählt nichts: Dort steht auch, was erst kommen soll oder schon weg ist."""
    if suffix_of(path) == MARKDOWN:
        return frozenset()
    everything = suffix_of(path) == ".json"
    found: set[str] = set()
    for match in _QUOTED.finditer(text):
        name = match[2].replace("\\\\", "/").replace("\\", "/")
        kind = kind_of(name)
        in_project = name.casefold().startswith("res://")
        if kind is None or not (everything or in_project or kind is Kind.SOUND):
            continue
        last = PurePosixPath(name).name
        if _UNSURE.search(name) or _ELSEWHERE.search(name) or last[0] in "_-.":
            continue
        if not everything and _is_comment(text, match.start()):
            continue
        found.add(_in_project(name))
    return frozenset(found)


def _is_comment(text: str, at: int) -> bool:
    before = max(0, at - _LINE)
    line = _CLOSED.sub("", text[max(before, text.rfind("\n", before, at) + 1) : at])
    return line.lstrip().startswith(_COMMENTS) or _COMMENT_BEHIND.search(line) is not None


def _in_project(name: str) -> str:
    name = re.sub(r"^res://", "", name, flags=re.IGNORECASE)
    parts = [part for part in name.split("/") if part not in {"", "."}]
    while ".." in parts:
        del parts[: parts.index("..") + 1]
    return "/".join(parts)
