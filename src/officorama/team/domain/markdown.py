"""Liest Markdown so, wie Menschen es schreiben.

Spalten stehen in beliebiger Reihenfolge, Zellen fehlen, manches ist fett, verlinkt oder
durchgestrichen. Nichts davon ist ein Fehler: Was fehlt, ist leer, und keine Funktion hier wirft.
"""

import html
import re
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from itertools import pairwise

LONGEST = 2000
"""Mehr Zeichen hat kein Text, den ein Mensch auf einer Karte liest. Der Rest wird abgeschnitten."""

_FENCED = re.compile(r"^[ \t]*(`{3,}|~{3,})[^`\n]*\n.*?^[ \t]*\1[`~]*[ \t]*$", re.DOTALL | re.M)
_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
HEADING = re.compile(r"[ ]{0,3}(#{1,6})(?:[ \t]+(.*))?$")
MARKER = re.compile(r"[ \t>]*((?:[-*+]|\d{1,3}[.)])[ \t]+(?:\[[ xX]\][ \t]+)?)?")
BOLD_START = re.compile(r"(\*\*|__)(?=\S)(.+?)\1(.*)$")

_LITERAL = re.compile(r"(?<!`)`+([^`]+)`+|\\([\\`*_{}\[\]()#+\-.!|~<>])")
_STRUCK = re.compile(r"~~(?=\S)(.+?)~~")
_AUTOLINK = re.compile(r"<(https?://[^<>\s]+)>")
_LINK = re.compile(r"!?\[([^\[\]]*)\](?:\([^()]*(?:\([^()]*\)[^()]*)*\)|\[[^\[\]]*\])")
_SPECIAL = re.compile(r"[\\`*_\[\]<>~!|]")
"""Was irgendwo in einer Zelle etwas anderes bedeutet als sich selbst."""
_TAG = re.compile(r"</?(?:a|b|br|code|em|i|kbd|mark|small|span|strong|sub|sup|u)\b[^<>]*>", re.I)
_EMPHASIS = (
    re.compile(r"\*\*(?=\S)(.+?)(?<=\S)\*\*"),
    re.compile(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)"),
    re.compile(r"(?<![\w*])\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?![\w*])"),
    re.compile(r"(?<!\w)_(?=[^\s_])(.+?)(?<=[^\s_])_(?!\w)"),
)
_KEPT = re.compile("\ue000(\\d+)\ue001")
_PRIVATE = str.maketrans("", "", "\ue000\ue001")
_VEIL = re.compile("\ue002(\\d+)\ue003")
_MARKS = str.maketrans("", "", "\ue002\ue003")

_UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue"})  # kein Text: Buchstaben.
_WORD = re.compile(r"[^\W_]+")
DASHES = "-–—… "
_AROUND = (
    "noch|zurzeit|derzeit|gerade|aktuell|im moment|es gibt|hier"
    "|offene?n?|neuen?s?"  # kein Text: Muster.
)
_ENGLISH_AROUND = (
    "yet|still|currently|right now|at the moment|so far|there (?:is|are)|here|open|new|at all"
)
_NOTHING = re.compile(
    rf"(?:(?:{_AROUND}) )*(?:keine?|nichts|leer)"  # kein Text: Muster.
    rf"(?: (?:{_AROUND}|fragen?|aufgaben?|zettel|rueckblick|an den nutzer))*"
    # „No“ allein ist eine Antwort.
    rf"|(?:(?:{_ENGLISH_AROUND}) )*(?:none|nothing|empty"
    rf"|no (?:(?:{_ENGLISH_AROUND}) )*(?:questions?|tasks?|notes?|reviews?|ideas?))"
    rf"(?: (?:{_ENGLISH_AROUND}|for the user))*"
)

_IN_ENGLISH = {
    "Rolle": ("Role",),  # kein Text: je Sprache.
    "Übergabe": ("Handover",),  # kein Text: Spalten in den Dateien, wie alle hier.
    "Ordner": ("Folder",),  # kein Text: je Sprache.
    "Aufgabe": ("Task",),  # kein Text: je Sprache.
    "Aufgaben": ("Tasks",),  # kein Text: je Sprache.
    "Zuständig": ("Responsible",),  # kein Text: ebenso.
    "Macht": ("Does",),
    "Was": ("What",),
    "Wofür": ("Purpose",),  # kein Text: ebenso.
    "Titel": ("Title",),
    "Nr": ("No",),
    "Nummer": ("Number",),
    "Wer": ("Who",),  # kein Text: je Sprache.
    "Fertig, wenn": ("Done when",),  # kein Text: je Sprache.
    "Braucht": ("Needs",),  # kein Text: je Sprache.
    "Läuft": ("Running",),  # kein Text: ebenso.
    "Danach": ("Next", "After that", "Then"),
    "Frage": ("Question",),  # kein Text: je Sprache.
    "Thema": ("Topic",),
    "Antwort": ("Answer",),  # kein Text: je Sprache.
    "Antworten": ("Answers", "Options"),  # kein Text: je Sprache.
    "Empfehlung": ("Recommendation",),  # kein Text: je Sprache.
    "Steht in": ("Found in",),  # kein Text: je Sprache.
    "Entscheidung": ("Decision",),
    "Entschieden": ("Decided",),
    "Ergebnis": ("Result",),
    "Datum": ("Date",),
    "Von": ("From",),  # kein Text: je Sprache.
    "Technik": ("Technique",),
    "Beleg": ("Evidence",),  # kein Text: je Sprache.
    "Für wen": ("For whom", "For"),  # kein Text: ebenso.
    "Rückblick": ("Review", "Round"),  # kein Text: je Sprache.
    "Änderung": ("Change",),  # kein Text: ebenso.
    "Woran gemessen": ("Measured by", "Measure"),
    "Vorher": ("Before",),  # kein Text: ebenso.
    "Nachher": ("After",),  # kein Text: ebenso.
    "Urteil": ("Verdict",),
}
"""So heißt eine Spalte in den Dateien eines englischen Teams (ADR 0061)."""


def content(text: str) -> list[str]:
    """Die Zeilen ohne Kommentare und Codeblöcke: Dort stehen oft Beispiele, die nicht gelten."""
    unix = text.replace("\r\n", "\n").replace("\r", "\n")
    return _FENCED.sub("", _COMMENT.sub("", unix)).split("\n")


@dataclass(frozen=True, slots=True)
class Veiled:
    """Ein Text, in dem statt jedes Kommentars und Codeblocks eine Marke steht. Seine Zeilen sind
    die von `content`, wenn man die Marken weglässt."""

    lines: tuple[str, ...]
    parts: tuple[str, ...]

    @classmethod
    def of(cls, text: str) -> Veiled:
        parts: list[str] = []

        def hide(found: re.Match[str]) -> str:
            parts.append(found[0])
            return f"\ue002{len(parts) - 1}\ue003"

        unix = text.translate(_MARKS).replace("\r\n", "\n").replace("\r", "\n")
        return cls(tuple(_FENCED.sub(hide, _COMMENT.sub(hide, unix)).split("\n")), tuple(parts))

    def whole(self, line: str) -> str:
        """Wie es in der Datei steht. In einem Codeblock kann wieder ein Kommentar stehen."""
        while _VEIL.search(line):
            line = _VEIL.sub(lambda mark: self.parts[int(mark[1])], line)
        return line

    def hidden_in(self, line: str) -> tuple[str, ...]:
        return tuple(self.whole(mark[0]) for mark in _VEIL.finditer(line))


def unveiled(line: str) -> str:
    return _VEIL.sub("", line)


def plain(text: str) -> str:
    """Der Text, wie man ihn liest: ohne Auszeichnung, Links nur mit ihrem Namen.

    Durchgestrichenes gilt nicht mehr und fällt weg.
    """
    kept: list[str] = []

    def keep(literal: re.Match[str]) -> str:
        kept.append(literal[1] or literal[2])
        return f"\ue000{len(kept) - 1}\ue001"

    result = _LITERAL.sub(keep, html.unescape(_cut(text)).translate(_PRIVATE))
    result = _STRUCK.sub(" ", result)
    result = _LINK.sub(r"\1", _AUTOLINK.sub(r"\1", result))
    result = _TAG.sub(" ", result)
    for emphasis in _EMPHASIS:
        result = emphasis.sub(r"\1", result)
    return " ".join(_KEPT.sub(lambda place: kept[int(place[1])], result).split())


def is_struck(text: str) -> bool:
    """Alles darin ist durchgestrichen."""
    return _STRUCK.search(text) is not None and not words(text)


def folded(text: str) -> str:
    """Zum Suchen: lesbar, klein, „Nächstes“ und „Naechstes“ sind gleich."""
    return unicodedata.normalize("NFC", plain(text)).casefold().translate(_UMLAUTS)


def words(text: str) -> tuple[str, ...]:
    """Zum Vergleichen: dasselbe ohne Satzzeichen."""
    return tuple(_WORD.findall(folded(text)))


def says_nothing(text: str) -> bool:
    """Leer, oder jemand hat „keine“, „noch keine Fragen“ oder „nichts Neues“ hingeschrieben."""
    found = " ".join(words(text))
    return not found or _NOTHING.fullmatch(found) is not None


def _in_english(names: Iterable[str]) -> tuple[str, ...]:
    return tuple(english for name in names for english in _IN_ENGLISH.get(name, ()))


@dataclass(frozen=True, slots=True)
class Row:
    """Eine Zeile einer Tabelle. Spalten findet man über ihre Überschrift."""

    header: tuple[tuple[str, ...], ...]
    cells: tuple[str, ...]
    source: str = field(default="", compare=False)
    """Die Zeile, wie sie dasteht."""

    def column(self, *names: str) -> int | None:
        """Die erste Spalte, die so heißt oder deren Überschrift so beginnt. Englisch zählt sie
        erst, wenn es keine deutsche gibt."""
        found = self._column(names)
        return self._column(_in_english(names)) if found is None else found

    def _column(self, names: Iterable[str]) -> int | None:
        wanted = [words(name) for name in names]
        columns = list(enumerate(self.header[: len(self.cells)]))
        exact = (at for name in wanted for at, title in columns if title == name)
        similar = (at for name in wanted for at, title in columns if title[: len(name)] == name)
        found = next(exact, None)
        return next(similar, None) if found is None else found

    def raw(self, *names: str) -> str:
        at = self.column(*names)
        return "" if at is None else self.cells[at]

    def has(self, *names: str) -> bool:
        """Ob es eine Spalte gibt, die so heißt oder deren Überschrift so beginnt."""
        wanted = [words(name) for name in (*names, *_in_english(names))]
        return any(title[: len(name)] == name for name in wanted for title in self.header)

    def text(self, *names: str) -> str:
        """Lesbar; ein Strich als Platzhalter heißt, dass dort nichts steht."""
        text = plain(self.raw(*names))
        return text if text.strip(DASHES) else ""


def rows(lines: Sequence[str]) -> Iterator[Row]:
    """Die Zeilen aller Tabellen. Eine Leerzeile mitten in einer Tabelle beendet sie nicht.

    Fehlt der ersten der Strich unter der Kopfzeile, hat sie keine Spalten, die man finden könnte.
    """
    header: tuple[tuple[str, ...], ...] | None = None
    inside = False
    for line, following in pairwise([*lines, ""]):
        if "|" not in line:
            inside = False
            continue
        if not inside and is_rule(following):
            header = tuple(words(cell.replace("#", "Nr")) for cell in cells_of(line))
            inside = True
            continue
        if header is None and line.lstrip().startswith("|") and "|" in following:
            header = ()
        if header is not None and not is_rule(line):
            cells = cells_of(line)
            yield Row(header, cells + ("",) * (len(header) - len(cells)), line)
        inside = True


def cell(text: str) -> str:
    """`text`, eine Zeile, so geschrieben, dass `Row.text` ihn aus einer Tabelle Zeichen für Zeichen
    zurückliest. Verändert wird er nur, wenn es sein muss: Die Datei lesen auch Menschen."""
    bare = text.replace("|", "\\|")
    read = [row.text("Text") for row in rows(content(f"| Text |\n| --- |\n| {bare} |"))]
    # Ein Kommentar kann auch erst in einer anderen Zeile enden und verschluckt dann alles davor.
    if read == [text] and "<!--" not in text:
        return bare
    return _SPECIAL.sub(r"\\\g<0>", text.replace("&", "&amp;"))


def is_rule(line: str) -> bool:
    """Der Strich unter der Kopfzeile: `| --- | :-: |`."""
    return "-" in line and not line.strip("|-: \t")


def cells_of(line: str) -> tuple[str, ...]:
    parts = re.split(r"(?<!\\)\|", line.strip())
    if not parts[0]:
        parts = parts[1:]
    if not parts[-1]:
        parts = parts[:-1]
    return tuple(part.replace("\\|", "|").strip() for part in parts)


@dataclass(frozen=True, slots=True)
class Section:
    level: int
    """0 für alles vor der ersten Überschrift."""
    title: str
    lines: tuple[str, ...]


def sections(lines: Sequence[str]) -> list[Section]:
    found: list[tuple[int, str, list[str]]] = [(0, "", [])]
    for line in lines:
        if heading := HEADING.match(line):
            found.append((len(heading[1]), plain((heading[2] or "").rstrip("# \t")), []))
        else:
            found[-1][2].append(line)
    return [Section(level, title, tuple(body)) for level, title, body in found]


@dataclass(frozen=True, slots=True)
class Title:
    """Ein Abschnitt, den wir suchen, und wie Menschen ihn sonst noch nennen."""

    full: str
    short: str
    also: tuple[str, ...] = ()
    """So darf eine Überschrift auch beginnen."""
    without: re.Pattern[str] | None = None
    """So beginnt, gefaltet, was darunter steht und doch nicht dazugehört."""
    english: Title | None = None
    """So heißt er in den Dateien eines englischen Teams."""

    def heads(self, heading: str) -> bool:
        """Auch mit Nummer oder Anzahl: „2. In Arbeit“, „Offene Fragen (1)“, „Fragen (1 offen)“."""
        found = words(heading)
        while found and (found[0].isdigit() or found[0] in ("offene", "open")):
            found = found[1:]
        while found and (found[-1].isdigit() or found[-1] in ("offen", "open")):
            found = found[:-1]
        starts = (words(start) for start in (self.full, *self.also))
        if self._begins(found) or any(found[: len(start)] == start for start in starts):
            return True
        return self.english is not None and self.english.heads(heading)

    def labels(self, label: str) -> bool:
        """Strenger als bei Überschriften: „Änderung am Kran: …“ ist ein gewöhnlicher Satz."""
        return self._begins(words(label)) or bool(self.english and self.english.labels(label))

    def leaves_out(self, name: str) -> bool:
        return bool(self.without and self.without.match(" ".join(words(name))))

    def _begins(self, found: tuple[str, ...]) -> bool:
        """Ob es der volle Titel ist oder sein Anfang, mindestens die Kurzform."""
        short = words(self.short)
        return found[: len(short)] == short and found == words(self.full)[: len(found)]


def chapters(
    parts: Sequence[Section], titles: Sequence[Title], *, tables: bool = False
) -> dict[Title, list[str]]:
    """Was unter jedem Titel steht, samt Unterabschnitten.

    Ein Titel ist eine Überschrift oder steht vorn in einer Zeile: `**Lief gut:** …`. Mit `tables`
    suchen wir darunter Tabellen: Dann ist `**Wichtig:** F1 zuerst.` nur eine Bemerkung davor.
    """
    found: dict[Title, list[str]] = {title: [] for title in titles}
    around: list[tuple[int, Title | None]] = [(-1, None)]
    """Die Überschriften, unter denen wir gerade sind, mit ihrer Ebene."""
    for part in parts:
        while around[-1][0] >= part.level:
            around.pop()
        above = around[-1][1]
        title = next((title for title in titles if title.heads(part.title)), None)
        if title or (above and above.leaves_out(part.title)):
            around.append((part.level, title))
        for section, line in _labelled(part.lines, titles, around[-1][1], tables=tables):
            found[section].append(line)
    return found


def _labelled(
    lines: Sequence[str], titles: Sequence[Title], current: Title | None, *, tables: bool
) -> Iterator[tuple[Title, str]]:
    """Jede Zeile mit dem Titel, zu dem sie gehört, ausgehend von dem der Überschrift."""
    depth = -1
    """Wie tief das Stichwort steht, mit dem der Abschnitt begann; -1 nach einer Überschrift."""
    left_out = False
    before_table = tables
    for line in lines:
        if label := _label(line, titles):
            current, rest = label
            depth, left_out, before_table = _depth(line), False, tables
            yield current, rest
            continue
        if current and (bold := BOLD_START.match(MARKER.sub("", line, count=1))):
            alone = not bold[3].strip(" \t:")
            if alone:
                left_out = current.leaves_out(bold[2])
            # Ein fremdes Stichwort auf gleicher Höhe beendet den Abschnitt, ein Unterpunkt nicht.
            colon = bold[2].endswith(":") or bold[3].startswith(":")
            if colon and _depth(line) <= depth and (alone or not before_table):
                current = None
        before_table = before_table and "|" not in line
        if current and not left_out:
            yield current, line


def _depth(line: str) -> int:
    marker = MARKER.match(line)
    return len(line) - len(line.lstrip()) + bool(marker and marker[1])


def _label(line: str, titles: Sequence[Title]) -> tuple[Title, str] | None:
    text = MARKER.sub("", line, count=1)
    if bold := BOLD_START.match(text):
        name, colon, inner = bold[2].partition(":")
        rest = inner + bold[3]
    else:
        name, colon, rest = text.partition(":")
        if not colon:
            return None
    title = next((title for title in titles if title.labels(name)), None)
    return (title, rest.lstrip(" \t:.–—-")) if title else None


def paragraphs(lines: Sequence[str]) -> list[str]:
    """Absätze und Listenpunkte, je einer, mit umbrochenen Zeilen wieder zusammengesetzt."""
    found: list[list[str]] = []
    inside = False
    for line in lines:
        marker = MARKER.match(line)
        text = line[marker.end() :].strip() if marker else line.strip()
        if not text.strip("-*_ ") or text.startswith("|"):  # auch Trennlinien
            inside = False
            continue
        if inside and not (marker and marker[1]):
            found[-1].append(text)
        else:
            found.append([text])
        inside = True
    texts = (plain(" ".join(parts)) for parts in found)
    return [text for text in texts if text.strip(DASHES)]


def prose(lines: Sequence[str]) -> str:
    """Alles als fortlaufender Text; Listenpunkte ohne Satzzeichen bekommen einen Punkt."""
    parts = paragraphs(lines)
    closed = [part if part[-1] in ".!?…:;" else f"{part}." for part in parts[:-1]]
    text = _cut(" ".join([*closed, *parts[-1:]]))
    return "" if says_nothing(text) else text


def _cut(text: str) -> str:
    return text if len(text) <= LONGEST else text[: LONGEST - 1] + "…"
