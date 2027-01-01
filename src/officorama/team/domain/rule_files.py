"""Die Arbeitsregeln in den Dateien eines Teams, Stück für Stück, um sie einmal aufs Board zu holen
(docs/spec.md, Abschnitt 3.13).

Nichts fällt still weg: Was niemand als Regel erkennt, kommt trotzdem heraus, so wie es dasteht.
"""

import hashlib
import re
from collections.abc import Collection, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from functools import lru_cache

from officorama.team.domain.markdown import (
    HEADING,
    MARKER,
    Row,
    Veiled,
    cells_of,
    folded,
    is_rule,
    is_struck,
    plain,
    unveiled,
    words,
)
from officorama.team.domain.procedure import tells_roles
from officorama.team.domain.team import RuleFile

PROCEDURE_FILE = "team/ABLAUF.md"
LEAD_FILE = "team/LEITUNG.md"
TASK_FILE = "team/AUFGABEN.md"
"""Alle unterhalb von `docs`. Aus der letzten zählt nur, was unter einer Überschrift für Regeln
steht oder sich im Kopf selbst eine nennt: Alles andere holt das Umstellen der Aufgaben
(`inventory.py`), und die Vorschau sagt in einem Satz, dass es noch da ist (`beside`)."""
RULE_FILES = (PROCEDURE_FILE, LEAD_FILE, TASK_FILE)
READING = 2
"""Nach welcher Lesart das Büro die Dateien zerlegt. Sie steigt, wenn es darin mehr findet als
früher: Wer schon übernommen hat, bekäme sonst alten Text als neu angeboten. Seit der zweiten
kommen die Regeln im Kopf von `AUFGABEN.md` dazu."""


class Handled(StrEnum):
    """Warum ein Absatz keine Regel mehr sein muss: Das regelt das Büro selbst."""

    ROLES = "rollen"
    BOARD = "board"
    HANDOVER = "uebergabe"
    MEETING = "meeting"
    AT_ONCE = "zugleich"
    FILE = "datei"
    """Er schickt jemanden in eine Datei, die danach niemand mehr braucht."""
    OPEN = "offen"
    """Er steht unter „Offene Absprachen“: oft eine Notiz zum Tag, die niemand wegnahm."""
    COMMENT = "kommentar"
    """Er war in der Datei auskommentiert und galt nicht."""
    STRUCK = "durchgestrichen"
    """Er ist es in der Datei von Anfang bis Ende und gilt nicht mehr."""


@dataclass(frozen=True, slots=True)
class Place:
    file: str
    """Wie `RuleFile.path`."""
    headings: tuple[str, ...] = ()
    """Die Überschriften darüber, die oberste zuerst."""


@dataclass(frozen=True, slots=True)
class RulePassage:
    text: str
    places: tuple[Place, ...]
    """Meist einer. Unter zwei Überschriften kann derselbe Satz für zwei Rollen gelten."""
    handled: Handled | None = None
    reading: int = 1
    """Seit welcher Lesart (`READING`) ihn die Vorschau zeigt."""

    @property
    def key(self) -> str:
        """Nur der Text zählt: Wandert er unter eine andere Überschrift, ist er nicht neu."""
        same = " ".join(self.text.split()).casefold()
        return hashlib.sha256(same.encode("utf-8", "surrogatepass")).hexdigest()[:16]


@dataclass(frozen=True, slots=True)
class Beside:
    """Was in `AUFGABEN.md` außer Regeln steht. Die Vorschau zeigt es nicht, sie nennt es nur."""

    file: str
    """Wie `RuleFile.path`."""
    head: bool
    """Auch vor dem ersten Abschnitt."""
    sections: tuple[str, ...]


_RULE_CHAPTERS = re.compile(
    r"(?:.* )?(?:regeln?|arbeitsregeln|absprachen?|vereinbarungen?|spielregeln"
    r"|rules?|agreements?)(?: .*)?"
)
"""So heißt in `AUFGABEN.md`, gefaltet, ein Abschnitt mit Regeln."""

_SAYS_RULE = re.compile(
    r"\b(?:fuer alle|(?:gilt|gelten) weiter(?:hin)?|weiterhin (?:gilt|gelten)"  # kein Text: Muster.
    r"|(?<!in der )(?:arbeits|grund|spiel)?regeln?"  # kein Text: Muster.
    r"|for (?:all|everyone|everybody)|(?:still|always) appl(?:y|ies)|(?<!as a )rules?)\b"
)
"""So nennt sich, gefaltet, ein Satz selbst eine Regel. „In der Regel“ heißt nur „meistens“."""

_TITLES = (
    (
        Handled.ROLES,
        re.compile(
            r"(?:die |the |unsere |our )?(?:rollen|roles)(?: .*)?"
            r"|wer macht was|who does what"  # kein Text: Muster.
        ),
    ),
    (
        Handled.HANDOVER,
        re.compile(r"(?:die |the )?(?:uebergaben?|handovers?|handing over)(?: .*)?"),
    ),
    (
        Handled.MEETING,
        re.compile(
            r"(?:der |das |the )?"  # kein Text: Muster.
            r"(?:rueckblicke?|retrospektiven?|meetings?|pruefung"
            r"|reviews?|retrospectives?|examination)"
        ),
    ),
    (
        Handled.BOARD,
        re.compile(
            r"(?:das |the )?(?:board|werkzeuge?|tools?"  # kein Text: Muster.
            r"|schwarzes brett|notice board)(?: .*)?"  # kein Text: Muster.
            r"|aufgaben und fragen|tasks and questions"
        ),
    ),
    (
        Handled.OPEN,
        re.compile(
            r"(?:die |unsere |the |our )?(?:noch |still )?(?:offenen?|open|pending)"
            r" (?:absprachen?|vereinbarungen?|agreements?)(?: .*)?"  # kein Text: Muster.
        ),
    ),
)
"""Gefaltete Überschriften. Das gilt für alles, was darunter steht, nur nicht für eine ganze Datei:
Auch unter „Übergabe: Leitung“ stehen Regeln."""

_SEVERAL = (
    r"(?:\d+|zwei|drei|vier|fuenf|sechs|sieben|acht|neun|zehn"  # kein Text: Muster.
    r"|one|two|three|four|five|six|seven|eight|nine|ten)"
)
_TOGETHER = r"(?:zugleich|gleichzeitig|parallel|at once|at the same time|in parallel)"
_WORKERS = (
    r"(?:sitzung(?:en)?|rollen?|leute|person(?:en)?"  # kein Text: Muster.
    r"|agenten|mitarbeiter|kollegen"  # kein Text: Muster.
    r"|sessions?|roles?|people|persons?|agents?|teammates?)"
)
_WORK = r"(?:arbeiten|work)"
_AT_MOST = (
    r"(?:hoechstens|maximal|(?:nie|nicht) mehr als"  # kein Text: Muster.
    r"|at most|no more than|never more than)"
)
_AMOUNT = rf"(?:{_SEVERAL}|eine?[rns]?|one)"  # kein Text: Muster.
_CREW = (
    rf"(?:{_SEVERAL}|(?:{_AT_MOST}|nur|only) {_AMOUNT}) (?:\w+ )?{_WORKERS}"  # kein Text: Muster.
)
"""Vier Sitzungen, höchstens eine Rolle. „Eine Sitzung“ allein ist keine Zahl."""
_NEVER = r"(?:nie|niemals|nicht|never|not)"  # kein Text: Muster.
_FORBIDDEN = (
    rf"(?:{_NEVER}\b(?![^,.;:]*\b(?:mehr als|more than)\b)"  # kein Text: Muster.
    rf"[^,.;:]*\b{_TOGETHER}"
    rf"|(?:{_NEVER}|no) {_AMOUNT})"
)
"""„Zwei Sitzungen bearbeiten nie gleichzeitig …“ sagt, was sie lassen, nicht, wie viele es sind."""
_AT_ONCE = re.compile(
    # Begrenzt der Satz etwas anderes, etwa Programme, ist er eine Regel.
    rf"^(?!.*\b{_AT_MOST} {_AMOUNT} (?!(?:(?:\w+ )?{_WORKERS}|{_WORK}|{_TOGETHER})\b))"
    rf"(?!.*\b{_FORBIDDEN}\b)"
    rf"(?:.*\b{_CREW}\b.*\b{_TOGETHER}\b"
    rf"|.*\b{_TOGETHER}\b.*\b{_CREW}\b"
    rf"|.*\b{_AT_MOST} {_AMOUNT} {_WORK}\b.*\b{_TOGETHER}\b"
    rf"|.*\b{_WORK} (?:{_TOGETHER} {_AT_MOST} {_AMOUNT}|{_AT_MOST} {_AMOUNT} {_TOGETHER})\b)"
)
"""Ein gefalteter Satz darüber, wie viele zugleich arbeiten."""
_TEXTS = (
    (
        Handled.HANDOVER,
        re.compile(r"\buebergabe\.md\b|`uebergabe`"),
    ),
    (
        Handled.MEETING,
        re.compile(r"\b(?:rueckblick|pruefung)\.md\b|`(?:meeting|aufgefallen|fall)`"),
    ),
    (
        Handled.BOARD,
        re.compile(r"\b(?:aufgaben|brett)\.md\b|`(?:aufgaben|melden|wissen|frage|nehmen|karte)`"),
    ),
    (
        Handled.FILE,
        re.compile(
            r"\b(?:ablauf|leitung)\.md\b|\bdiese datei\b|\bthis file\b"  # kein Text: Muster.
        ),
    ),
)
"""Gefaltete Absätze, die Schreibweise der Werkzeuge bleibt dabei stehen."""

_SENTENCE = re.compile(r"(?<=[.!?:;])\s+")
_SPACE = re.compile(r"\s+")
_WORD = re.compile(r"\w+")


def passages(files: Iterable[RuleFile], longest: int) -> tuple[RulePassage, ...]:
    """Je Absatz, Punkt und Zeile einer Tabelle eine, in der Reihenfolge der Dateien, derselbe Text
    nur einmal. `longest`: So viele Zeichen hat eine höchstens, was länger ist, wird geteilt."""
    return _passages(tuple(files), longest)


@lru_cache(maxsize=32)
def _passages(files: tuple[RuleFile, ...], longest: int) -> tuple[RulePassage, ...]:
    """Alle zwei Sekunden gefragt, die Dateien ändern sich selten."""
    found: dict[str, RulePassage] = {}
    for file in files:
        for _, passage, is_rule_there in _in_file(file):
            if not is_rule_there:
                continue
            for text in _pieces(passage.text, longest):
                piece = replace(passage, text=text)
                before = found.get(piece.key)
                found[piece.key] = _both(before, piece) if before else piece
    return tuple(found.values())


def _both(one: RulePassage, other: RulePassage) -> RulePassage:
    places = tuple(dict.fromkeys((*one.places, *other.places)))
    handled, reading = one.handled and other.handled, min(one.reading, other.reading)
    return replace(one, places=places, handled=handled, reading=reading)


def beside(files: Iterable[RuleFile]) -> Beside | None:
    """Was `passages` auslässt."""
    for file in files:
        if left := [section for section, _, is_rule_there in _in_file(file) if not is_rule_there]:
            return Beside(file.path, "" in left, tuple(dict.fromkeys(filter(None, left))))
    return None


def _in_file(file: RuleFile) -> Iterator[tuple[str, RulePassage, bool]]:
    """Alles, was dasteht: in welchem Abschnitt, was, und ob es für eine Regel in Frage kommt. Vor
    dem ersten Abschnitt ist der leer."""
    veiled = Veiled.of(file.text)
    chapters = list(_chapters(veiled.lines))
    whole = _names_the_file(chapters)
    above: list[_Heading] = []
    """Die Überschriften, unter denen wir gerade sind, mit ihrer Ebene."""
    for heading, lines, goes_on in chapters:
        if heading:
            above = [each for each in above if each[0] < heading[0]]
            above.append((heading[0], _title(unveiled(heading[1]))))
        headings = tuple(title for _, title in above if title)
        parts = [each for each in above if each != whole]
        in_head = all(level == _LOWEST for level, _ in parts)
        chosen = file.name != TASK_FILE or any(map(_is_for_rules, headings))
        ruled = _handled_by_title([title for _, title in parts])
        said: list[tuple[str, Handled | None, tuple[str, ...]]] = [
            (text, Handled.COMMENT, headings)
            for text in (_comments(veiled, heading[1]) if heading else ())
        ]
        texts = list(_texts(_apart(lines) if in_head and not chosen else lines, veiled))
        if heading and not texts and not goes_on:
            # Darunter steht nichts: Dann ist sie selbst der Satz.
            title = unveiled(heading[1]).strip()
            texts = [(title, _struck(title) or _handled_by_title([above[-1][1]]))]
            headings = tuple(title for _, title in above[:-1] if title)
        for text, known in texts:
            meant = None if ruled is Handled.OPEN and _says_rule(text) else ruled
            said.append((text, known or meant or _handled_by_text(text), headings))
        named = chosen or (in_head and any(_says_rule(title) for _, title in parts))
        for text, handled, over in said:
            passage = RulePassage(
                text, (Place(file.path, over),), handled, reading=1 if chosen else READING
            )
            is_rule_there = named or (in_head and _says_rule(text))
            yield "" if in_head else parts[0][1], passage, is_rule_there


def _apart(lines: Iterable[str]) -> list[str]:
    """Im Kopf von `AUFGABEN.md` steht oft Zeile unter Zeile, jede mit ihrem Namen davor:
    „**Stand:** …“, „**Für alle:** …“. Jede ist ein Absatz für sich."""
    return [part for line in lines for part in (("", line) if _NAMED.match(line) else (line,))]


def _names_the_file(chapters: Iterable[_Chapter]) -> _Heading | None:
    """Beginnt die Datei mit einer Überschrift der obersten Ebene, ist es ihr Name. Kommen davon
    noch mehr, sind das Abschnitte."""
    first = next((each for each, _, _ in chapters if each and each[0] < _LOWEST), None)
    return (1, _title(unveiled(first[1]))) if first and first[0] == 1 else None


def _struck(*texts: str) -> Handled | None:
    said = [text for text in texts if text.strip()]
    return Handled.STRUCK if said and all(map(is_struck, said)) else None


def _title(heading: str) -> str:
    """Wie man eine Überschrift oder Spalte liest. Fiele dabei ein Wort weg, durchgestrichen oder
    die Adresse eines Links, bleibt sie, wie sie dasteht."""
    title = plain(heading)
    return title if set(_WORD.findall(heading)) <= set(_WORD.findall(title)) else heading.strip()


def _comments(veiled: Veiled, line: str) -> Iterator[str]:
    for part in veiled.hidden_in(line):
        if part.startswith("<!--") and (said := part[4:-3].strip()):
            yield said


_LABEL = re.compile(r"[ ]{0,3}\*\*([^*]+?)(?::\*\*|\*\*:)[ \t]*$")
"""„**Regeln für alle:**“ allein in einer Zeile ist auch eine Überschrift, die kleinste."""
_LOWEST = 7
_NAMED = re.compile(r"\*\*[^*]+(?::\*\*|\*\*:)[ \t]")
type _Heading = tuple[int, str]
type _Chapter = tuple[_Heading | None, tuple[str, ...], bool]


def _chapters(lines: Sequence[str]) -> Iterator[_Chapter]:
    """Jede Überschrift mit den Zeilen bis zur nächsten, und ob es darunter mit einer kleineren
    weitergeht. Eine ohne Text zählt dafür nicht: Unter ihr steht vielleicht nichts mehr."""
    found: list[tuple[_Heading | None, list[str]]] = [(None, [])]
    for line in lines:
        if heading := HEADING.match(line):
            found.append(((len(heading[1]), (heading[2] or "").rstrip("# \t")), []))
        elif label := _LABEL.match(line):
            found.append(((_LOWEST, label[1]), []))
        else:
            found[-1][1].append(line)
    for at, (heading, body) in enumerate(found):
        following = found[at + 1][0] if at + 1 < len(found) else None
        goes_on = heading and following and following[0] > heading[0]
        yield heading, tuple(body), bool(goes_on and following and unveiled(following[1]).strip())


def _is_for_rules(title: str) -> bool:
    return _RULE_CHAPTERS.fullmatch(" ".join(words(title))) is not None


def _says_rule(text: str) -> bool:
    return _SAYS_RULE.search(" ".join(words(text))) is not None


def _handled_by_title(headings: Sequence[str]) -> Handled | None:
    """Die nächste Überschrift zählt. Steht unter „Offene Absprachen“ noch „Für alle:“, gilt es."""
    says_rule = False
    for title in reversed(headings):
        name = " ".join(word for word in words(title) if not word.isdigit())
        for handled, pattern in _TITLES:
            if pattern.fullmatch(name):
                return None if handled is Handled.OPEN and says_rule else handled
        says_rule = says_rule or _says_rule(title)
    return None


def _handled_by_text(text: str) -> Handled | None:
    ticked = " ".join(text.casefold().split())
    flat = folded(text)
    if _AT_ONCE.search(flat):
        return Handled.AT_ONCE
    for handled, pattern in _TEXTS:
        if pattern.search(flat) or pattern.search(ticked):
            return handled
    return None


def _texts(lines: Sequence[str], veiled: Veiled) -> Iterator[tuple[str, Handled | None]]:
    """Jeder Text und was seine Form schon über ihn sagt. Ein Punkt hat seine Unterpunkte bei
    sich. Endet ein Absatz mit einem Doppelpunkt, steht er vor jedem Punkt der Liste darunter:
    Allein sagte keiner von beiden genug."""
    intro = ""
    for block in _with_intros(_Reader(lines, veiled).read()):
        if block.handled is Handled.COMMENT:
            yield block.text, block.handled
        elif block.is_point:
            yield f"{intro} {block.text}".strip(), block.handled
        else:
            intro = ""
            if block.introduces:
                intro = block.text
            else:
                yield block.text, block.handled


@dataclass(frozen=True, slots=True)
class _Block:
    text: str
    is_point: bool = False
    handled: Handled | None = None
    """Auskommentiert, durchgestrichen oder eine Zeile aus der Tabelle der Rollen."""
    introduces: bool = False
    """Ein Absatz mit Doppelpunkt am Ende, und danach kommt eine Liste."""


class _Reader:
    """Liest Zeile für Zeile, was zusammen ein Absatz oder ein Punkt ist."""

    def __init__(self, lines: Sequence[str], veiled: Veiled) -> None:
        self.found: list[_Block] = []
        self._lines = lines
        self._veiled = veiled
        self._parts: list[str] = []
        """Der Absatz oder Punkt, an dem wir gerade lesen."""
        self._depth = _PARAGRAPH
        self._header: tuple[str, ...] | None = None
        """Die Spalten der Tabelle, in der wir gerade sind."""
        self._rows: list[tuple[str, ...]] = []
        self._about: Handled | None = None
        """Was ihre Spalten schon über jede Zeile sagen."""

    def read(self) -> list[_Block]:
        for at, line in enumerate(self._lines):
            self._take_hidden(line)
            bare = unveiled(line)
            if bare.strip():
                self._take(at, bare)
            elif not line.strip():
                # Eine Leerzeile beendet einen Absatz. Was danach eingerückt ist, gehört zum Punkt.
                self._end_table()
                if self._depth == _PARAGRAPH:
                    self._close()
        self._end_table()
        self._close()
        return self.found

    def _take_hidden(self, line: str) -> None:
        for said in _comments(self._veiled, line):
            self.found.append(_Block(said, handled=Handled.COMMENT))
        # Ein Beispiel gehört zu dem, was davor steht.
        shown = self._veiled.hidden_in(line)
        self._parts.extend(part for part in shown if not part.startswith("<!--"))

    def _take(self, at: int, line: str) -> None:
        if "|" in line and (self._header is not None or _heads_table(self._lines, at)):
            self._take_row(line)
            return
        self._end_table()
        if not line.strip("-*_ \t>"):
            self._close()  # Eine Trennlinie.
            return
        marker = MARKER.match(line)
        depth = len(line) - len(line.lstrip())
        text = line[marker.end() :].strip() if marker else line.strip()
        if marker and marker[1]:
            self._take_point(text, depth)
        else:
            self._take_text(text, depth, after_gap=at > 0 and not self._lines[at - 1].strip())

    def _take_row(self, line: str) -> None:
        if self._header is None:
            self._close()
            self._header = tuple(_title(cell) for cell in cells_of(line))
            self._about = Handled.ROLES if tells_roles(_row_of(line)) else None
        elif not is_rule(line) and any(cells := cells_of(line)):
            self._rows.append(cells)

    def _end_table(self) -> None:
        """Die Spalten stehen in jeder Zeile. Gibt es keine, stehen sie allein da."""
        texts = _told(self._header or (), self._rows)
        for text, cells in zip(texts, self._rows or [()], strict=False):
            self.found.append(_Block(text, True, _struck(*cells) or self._about))
        self._header, self._rows = None, []

    def _take_point(self, text: str, depth: int) -> None:
        if self._depth != _PARAGRAPH and depth > self._depth:
            self._parts.append(f"- {text}")
            return
        self._close()
        self._parts, self._depth = [text], depth

    def _take_text(self, text: str, depth: int, *, after_gap: bool) -> None:
        if after_gap and self._depth != _PARAGRAPH and depth <= self._depth:
            self._close()
        if not self._parts or self._parts[-1].lstrip().startswith(("```", "~~~")):
            self._parts.append(text)
        else:
            self._parts[-1] = f"{self._parts[-1]} {text}"

    def _close(self) -> None:
        if text := "\n".join(self._parts).strip():
            self.found.append(_Block(text, self._depth != _PARAGRAPH, _struck(text)))
        self._parts, self._depth = [], _PARAGRAPH


_PARAGRAPH = -1
"""So tief steht ein Absatz. Ein Punkt steht so tief, wie er eingerückt ist."""


def _with_intros(found: Sequence[_Block]) -> list[_Block]:
    """Ein Kommentar dazwischen trennt einen Absatz nicht von seiner Liste."""
    result: list[_Block] = []
    then_point = False
    for each in reversed(found):
        if each.handled is not Handled.COMMENT:
            leads = not each.is_point and each.text.rstrip("*_ ").endswith(":")
            each = replace(each, introduces=leads and then_point)
            then_point = each.is_point
        result.append(each)
    return result[::-1]


def _heads_table(lines: Sequence[str], at: int) -> bool:
    return at + 1 < len(lines) and "|" in lines[at + 1] and is_rule(unveiled(lines[at + 1]))


def _row_of(header: str) -> Row:
    return Row(tuple(words(cell) for cell in cells_of(header)), ())


def _told(header: Sequence[str], rows: Sequence[Sequence[str]]) -> list[str]:
    """„Rolle: Bau; Aufgabe: baut Kräne“. Hat eine Zelle keine Spalte, steht sie allein da. Ein
    Strich steht nur, wo die Spalte in jeder Zeile leer ist: Sonst nennte sie niemand."""
    if not rows:
        titles = "; ".join(filter(None, header))
        return [titles] if titles else []
    width = max(len(header), *map(len, rows))
    names = (*header, *("",) * (width - len(header)))
    table = [(*row, *("",) * (width - len(row))) for row in rows]
    empty = [not any(column) for column in zip(*table, strict=True)]
    return [
        "; ".join(
            f"{name}: {cell or '–'}" if name else cell
            for name, cell, bare in zip(names, row, empty, strict=True)
            if cell or (name and bare)
        )
        for row in table
    ]


def _pieces(text: str, longest: int) -> Iterator[str]:
    """Geteilt wird zwischen zwei Sätzen, sonst zwischen zwei Wörtern, zur Not mitten darin."""
    while len(text) > longest:
        gaps = (_SENTENCE.finditer(text), _SPACE.finditer(text))
        ends = ([gap.start() for gap in kind if 0 < gap.start() <= longest] for kind in gaps)
        at = next((each[-1] for each in ends if each), longest)
        yield text[:at].rstrip()
        text = text[at:].lstrip()
    if text:
        yield text


def unseen(
    found: Iterable[RulePassage], seen: Collection[str], reading: int = READING
) -> tuple[RulePassage, ...]:
    """Was neu ist. `reading`: die Lesart, nach der er sie sah. Was erst eine spätere findet, stand
    vielleicht längst da und zählt nicht."""
    return tuple(each for each in found if each.reading <= reading and each.key not in seen)
