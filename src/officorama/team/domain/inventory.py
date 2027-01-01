"""Alles, was in `AUFGABEN.md` steht, Stück für Stück: Was gehört zu welcher Aufgabe, was ist eine
Idee, und was kann nur in der Datei bleiben (docs/adr/0047-umstellen.md)?

Anders als `tasks.py` darf hier nichts verloren gehen. Was wir nicht zuordnen, steht unter `rest`.
"""

import hashlib
import html
import re
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import astuple, dataclass, field, replace
from datetime import datetime

from officorama.shared.language import Language
from officorama.team.domain.markdown import (
    BOLD_START,
    DASHES,
    HEADING,
    LONGEST,
    MARKER,
    Row,
    Title,
    Veiled,
    cells_of,
    chapters,
    content,
    is_rule,
    plain,
    rows,
    says_nothing,
    sections,
    unveiled,
    words,
)
from officorama.team.domain.tasks import (
    CHAPTERS,
    CHOICE,
    TITLE,
    TaskList,
    read_tasks,
    said_when_reopened,
    tasks_in,
    without_reopened,
)
from officorama.team.domain.team import Plan, Question, Stage, Task

IDEAS = Title(
    "Ideen des Nutzers",  # kein Text: je Sprache.
    "Ideen",  # kein Text: So heißt der Abschnitt.
    ("Ideen",),  # kein Text: ebenso.
    english=Title("Ideas of the user", "Ideas", ("Ideas",)),
)
TEXTS = {
    Language.GERMAN: "Texte zu den Aufgaben",  # kein Text: ebenso.
    Language.ENGLISH: "Texts for the tasks",
}
"""Darunter gibt das Büro aus, was in keine Tabelle passt."""

_NUMBER = ("Nr", "Nummer")
_TASK_COLUMNS = (_NUMBER, TITLE, ("Wer",), ("Fertig, wenn",), ("Braucht",))  # kein Text: Spalten.
_QUESTION_COLUMNS = (
    *(_NUMBER, ("Frage",), ("Empfehlung",), ("Steht in",)),  # kein Text: ebenso.
    CHOICE,
)
_PLAN_COLUMNS = (("Wer",), ("Läuft",), ("Danach",))  # kein Text: ebenso.
_STRUCK = re.compile(r"~~(?=\S)(.+?)~~")
_LINKED = re.compile(r"(?<=\])\(((?:[^()]|\([^()]*\))*)\)")
_CALLED = r"(?:(?P<said>zu|aufgaben?|fragen?|nummer|nr\.?|on|tasks?|questions?|number|no\.|#)\s*)*"
_SENTENCE_END = re.compile(r"(?<=[.!?:])\s")
_QUOTED = re.compile(r"[ ]{0,3}> ?")


@dataclass(frozen=True, slots=True)
class Passage:
    """Ein Absatz, ein Listenpunkt, eine Tabelle oder was sonst zusammengehört."""

    text: str
    """Wie es in der Datei steht."""
    under: tuple[str, ...] = ()
    """Die Überschriften darüber."""
    sure: bool = True
    """`False`, wenn wir nur vermuten, wozu es gehört."""
    loose: bool = True
    """Ob davor eine Leerzeile steht, wie zwischen Absätzen und selten zwischen Punkten."""
    title: str = ""
    """Die Überschrift, wenn sie etwas sagt, das an einer Karte dabeistehen muss. In der Datei steht
    sie darüber."""
    derived: bool = False
    """So steht es nicht in der Datei: Es ist der Rest einer Tabellenzeile."""

    @property
    def whole(self) -> str:
        return f"**{self.title}**\n\n{self.text}".rstrip() if self.title else self.text

    @property
    def key(self) -> str:
        """Bleibt gleich, solange sich nichts daran ändert."""
        whole = "\n".join((*self.under, "", self.text))
        return hashlib.sha256(whole.encode("utf-8", "surrogatepass")).hexdigest()[:12]


@dataclass(frozen=True, slots=True)
class Listed:
    """Eine Aufgabe oder Idee mit allem, was sonst noch zu ihr dasteht."""

    task: Task
    idea: bool = False
    passages: tuple[Passage, ...] = ()
    written: bool = False
    """Eine Idee, die als Text dasteht und nicht in einer Tabelle. Dann ist der erste Absatz ganz
    ihrer."""
    torn: bool = False
    """Ob ihre Zeile mehr Zellen hat als die Tabelle Spalten: Ein „|“ im Text schiebt den Rest in
    die falsche Spalte."""


@dataclass(frozen=True, slots=True)
class Asked:
    question: Question
    passages: tuple[Passage, ...] = ()
    torn: bool = False


@dataclass(frozen=True, slots=True)
class Stock:
    listed: tuple[Listed, ...] = ()
    asked: tuple[Asked, ...] = ()
    rest: tuple[Passage, ...] = ()


@dataclass(slots=True)
class _Block:
    """Zeilen, die zusammengehören, noch verhüllt (siehe `Veiled`)."""

    lines: list[str]
    under: tuple[str, ...]
    table: bool = False
    item: bool = False
    loose: bool = True
    """Ob davor eine Leerzeile steht."""
    header: tuple[str, ...] = ()
    """Kopfzeile und Strich einer Tabelle. Hat sie selbst keine, gelten die der letzten."""


@dataclass(slots=True)
class _Head:
    level: int
    title: str
    ideas: bool
    """Ob sie „Ideen des Nutzers“ ist oder darunter steht."""
    blocks: list[_Block] = field(default_factory=list[_Block])
    """Was direkt darunter steht."""
    below: list[_Head] = field(default_factory=lambda: list[_Head]())
    line: str = ""


type _Owner = tuple[bool, int]
"""Eine Aufgabe (`False`) oder Frage (`True`) und ihre Stelle in der Liste."""


def take_stock(text: str, changed: datetime) -> Stock:
    veiled = Veiled.of(text)
    return _Sorting(veiled, read_tasks(text, changed)).stock(_outline(veiled))


def joined(passages: Iterable[Passage]) -> str:
    text = ""
    for passage in passages:
        text += ("\n\n" if passage.loose else "\n") + passage.whole
    return text.strip("\n")


def placed_lines(text: str) -> tuple[tuple[str, str], ...]:
    """Was in der Datei etwas sagt, Zeile für Zeile: ohne Leerzeilen, Überschriften und Striche, mit
    einfachen Abständen. Bei Tabellenzeilen steht dabei, in welchem Abschnitt, denn das ist der
    Stand einer Aufgabe. So lassen sich zwei Fassungen vergleichen."""
    places: dict[str, list[str]] = {}
    for title, part in chapters(sections(content(text)), CHAPTERS, tables=True).items():
        for line in part:
            if "|" in line:
                places.setdefault(_spaced(line), []).append(title.full)
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return tuple(
        (_spaced(line), place)
        for line in lines
        if line.strip("|-: \t") and not HEADING.match(line)
        for place in places.get(_spaced(line), [""])
    )


def _spaced(line: str) -> str:
    return " ".join(line.split())


def _outline(veiled: Veiled) -> _Head:
    """Die Überschriften als Baum, jede mit ihren Absätzen."""
    root = _Head(0, "", ideas=False)
    path = [root]
    blocks = _Blocks(root, ())
    for at, line in enumerate(veiled.lines):
        bare = unveiled(line)
        if heading := HEADING.match(bare):
            title = plain((heading[2] or "").rstrip("# \t"))
            while path[-1].level >= len(heading[1]):
                path.pop()
            ideas = path[-1].ideas or IDEAS.heads(title)
            head = _Head(len(heading[1]), title, ideas, line=line)
            path[-1].below.append(head)
            path.append(head)
            under = tuple(each.title for each in path[1:] if each.title)
            blocks = _Blocks(head, under, blocks.header)
            continue
        following = veiled.lines[at + 1] if at + 1 < len(veiled.lines) else ""
        blocks.add(line, bare, unveiled(following))
    return root


class _Blocks:
    """Fasst die Zeilen unter einer Überschrift zu Absätzen, Punkten und Tabellen zusammen."""

    def __init__(self, head: _Head, under: tuple[str, ...], header: tuple[str, ...] = ()) -> None:
        self._head = head
        self._under = under
        self.header = header
        self._open: _Block | None = None
        self._blank = False

    def add(self, line: str, bare: str, following: str) -> None:
        if not line.strip():
            self._blank = True
            return
        blank, self._blank = self._blank, False
        if "|" in bare and self._in_table(bare, following, blank):
            self._add_row(line, bare, following)
            return
        if not bare.strip(" \t-*_=") and bare.strip():
            self._open = None  # eine Trennlinie
            return
        current = self._open
        marker = MARKER.match(bare)
        begins = bool(marker and marker[1])
        if current and not current.table and self._goes_on(current, line, begins, blank):
            if blank:
                current.lines.append("")
            current.lines.append(line)
            return
        self._start(_Block([line], self._under, item=begins, loose=blank))

    def _in_table(self, bare: str, following: str, blank: bool) -> bool:
        inside = self._open is not None and self._open.table and not blank
        return inside or bare.lstrip().startswith("|") or is_rule(following)

    def _add_row(self, line: str, bare: str, following: str) -> None:
        if not is_rule(bare) and is_rule(following):
            self.header = (line, following)
            self._start(_Block([], self._under, table=True, header=self.header))
        elif self._open and self._open.table:
            if not is_rule(bare):
                self._open.lines.append(line)
        else:
            self._start(_Block([line], self._under, table=True, header=self.header))

    def _goes_on(self, current: _Block, line: str, begins: bool, blank: bool) -> bool:
        first = current.lines[0]
        deeper = _indent(line) > _indent(first)
        if blank:
            return current.item and deeper
        return deeper or not begins

    def _start(self, block: _Block) -> None:
        self._open = block
        self._head.blocks.append(block)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" \t"))


class _Sorting:
    """Gibt jedem Stück seinen Platz."""

    def __init__(self, veiled: Veiled, found: TaskList) -> None:
        self._veiled = veiled
        self._listed = [Listed(task) for task in found.tasks]
        self._asked = [Asked(question) for question in found.questions]
        self._rest: list[Passage] = []
        self._rows: dict[str, list[_Owner | Plan]] = {}
        """Zu jeder verstandenen Zeile einer Tabelle, was wir daraus gelesen haben. Steht sie
        zweimal da, gilt die zweite nicht."""
        for at, task in enumerate(found.tasks):
            self._read(task.source, (False, at))
        for at, question in enumerate(found.questions):
            self._read(question.source, (True, at))
        for plan in found.plans:
            if plan.number:
                self._read(plan.source, plan)

    def _read(self, line: str, meant: _Owner | Plan) -> None:
        self._rows.setdefault(line, []).append(meant)

    def stock(self, root: _Head) -> Stock:
        self._find_ideas(root)
        self._names = _Names(self._listed, self._asked)
        self._sort(root, None)
        there = {
            passage.text
            for passages in (*(each.passages for each in (*self._listed, *self._asked)), self._rest)
            for passage in passages
            if not passage.derived
        }

        def once(passages: Iterable[Passage]) -> tuple[Passage, ...]:
            """Steht es vom letzten Ausgeben noch da, sonst stünde es jedes Mal einmal mehr da."""
            return tuple(each for each in passages if not each.derived or each.text not in there)

        return Stock(
            tuple(replace(each, passages=once(each.passages)) for each in self._listed),
            tuple(replace(each, passages=once(each.passages)) for each in self._asked),
            once(self._rest),
        )

    def _find_ideas(self, head: _Head) -> None:
        """Ideen in einer Tabelle zuerst: Auch auf sie kann sich ein Text beziehen."""
        if head.ideas:
            tables = (block for block in head.blocks if block.table)
            for row in (row for block in tables for row in _rows_of(block)):
                if row.source not in self._rows:
                    for task in tasks_in([_with_title(row)], Stage.NEXT):
                        self._read(row.source, (False, len(self._listed)))
                        self._listed.append(Listed(task, idea=True))
        for below in head.below:
            self._find_ideas(below)

    def _sort(self, head: _Head, owner: _Owner | None) -> None:
        """`owner`: wem gehört, was unter einer höheren Überschrift steht."""
        if head.title:
            owner = self._names.in_heading(head.title) or owner
            idea = head.ideas and not IDEAS.heads(head.title)
            if (owner or idea) and not self._is_mixed(head, owner):
                # Alles darunter gehört zusammen, samt Unterabschnitten.
                self._sort_whole(head, owner)
                return
        already = len(self._rest)
        before: _Owner | None = None
        for block in head.blocks:
            before = self._sort_block(block, head, owner, before)
        for below in head.below:
            self._sort(below, owner)
        if len(self._rest) == already and self._says_more(head, owner):
            # Sonst nennt sie niemand mehr: Alles darunter hängt schon an einer Karte.
            self._rest.append(Passage(self._veiled.whole(head.line).strip()))

    def _says_more(self, head: _Head, owner: _Owner | None) -> bool:
        """Ob eine Überschrift mehr sagt als einen Abschnitt oder eine Karte zu nennen."""
        if not head.title or is_known(head.title) or _is_name_of_file(head):
            return False
        return owner is None or not self._names.is_only_name(head.title, owner)

    def _is_mixed(self, head: _Head, owner: _Owner | None) -> bool:
        """Ob dort Aufgaben stehen oder etwas zu einer anderen."""
        for block in head.blocks:
            bare = [unveiled(line) for line in block.lines]
            named = None if block.table else self._names.leading("\n".join(bare).strip())
            if named not in (None, owner) or any(line in self._rows for line in bare):
                return True
        return any(self._is_mixed(below, owner) for below in head.below)

    def _sort_whole(self, head: _Head, owner: _Owner | None) -> None:
        text = _unquoted(self._region(head))
        if owner:
            title = head.title if self._says_more(head, owner) else ""
            if text or title:  # Sonst nennt die Überschrift nur die Karte.
                self._give(owner, Passage(text, (head.title,), title=title))
        else:
            self._add_idea(head.title, Passage(text, (head.title,)))

    def _region(self, head: _Head) -> str:
        text = ""
        for block in head.blocks:
            lines = [*block.header, *block.lines]
            text += ("\n\n" if block.loose else "\n") + self._text(lines)
        for below in head.below:
            text += f"\n\n{self._veiled.whole(below.line).strip()}\n\n{self._region(below)}"
        return text.strip("\n")

    def _text(self, lines: Iterable[str]) -> str:
        return self._veiled.whole("\n".join(lines)).strip("\n")

    def _sort_block(
        self, block: _Block, head: _Head, owner: _Owner | None, before: _Owner | None
    ) -> _Owner | None:
        """Liefert, wozu der nächste Absatz gehören könnte."""
        if block.table:
            self._sort_table(block, owner)
            return None
        passage = Passage(self._text(block.lines), block.under, loose=block.loose)
        bare = unveiled("\n".join(block.lines)).strip()
        named = self._names.leading(bare)
        if meant := named or owner:
            self._give(meant, passage)
            return named
        if not head.ideas or not bare:
            self._rest.append(passage)
            return before
        # Unter „Ideen“ ist ein Punkt oder ein Absatz mit fettem Anfang eine neue Idee. Ein
        # gewöhnlicher Absatz danach erzählt sie wohl weiter.
        lead = BOLD_START.match(MARKER.sub("", bare, count=1))
        if before and not block.item and not lead:
            self._give(before, replace(passage, sure=False))
            return before
        title = lead[2].rstrip(": ") if lead else _first_sentence(bare)
        own = MARKER.sub("", passage.text, count=1) if block.item else passage.text
        return self._add_idea(plain(title), replace(passage, text=own))

    def _add_idea(self, title: str, passage: Passage) -> _Owner:
        # „- **:**“ oder ganz durchgestrichen: Lesbar bleibt nichts, aber es steht etwas da.
        title = title or " ".join(passage.text.split())
        task = Task("", title, "", "", "", Stage.NEXT)
        self._listed.append(Listed(task, idea=True, passages=(passage,), written=True))
        return False, len(self._listed) - 1

    def _give(self, owner: _Owner, passage: Passage) -> None:
        is_question, at = owner
        if is_question:
            asked = self._asked[at]
            self._asked[at] = replace(asked, passages=(*asked.passages, passage))
        else:
            listed = self._listed[at]
            self._listed[at] = replace(listed, passages=(*listed.passages, passage))

    def _sort_table(self, block: _Block, owner: _Owner | None) -> None:
        left: list[str] = []
        for line in block.lines:
            bare = unveiled(line)
            if waiting := self._rows.get(bare):
                self._use(waiting.pop(0), block, line)
            elif line != bare or any(cell.strip(DASHES) for cell in cells_of(bare)):
                left.append(line)
        if not left:
            return
        passage = Passage(self._text([*block.header, *left]), block.under)
        if owner:
            self._give(owner, passage)
        else:
            self._rest.append(passage)

    def _use(self, meant: _Owner | Plan, block: _Block, line: str) -> None:
        """Was eine verstandene Zeile außerdem sagt. Zur Karte kommt nur, was ihr Feld nicht fasst;
        Spalten, die das Board nicht kennt, bleiben in der Datei."""
        titles = cells_of(unveiled(block.header[0])) if block.header else ()
        cells = cells_of(unveiled(line))
        row = _with_title(Row(tuple(words(title.replace("#", "Nr")) for title in titles), cells))
        if isinstance(meant, Plan):
            known, name = _PLAN_COLUMNS, meant.number
            if said := _said_beyond(row, meant):
                owner = self._names.numbered(meant.number)
                self._give(owner, Passage(said, block.under, derived=True))
        else:
            is_question, at = meant
            known = _QUESTION_COLUMNS if is_question else _TASK_COLUMNS
            item = self._asked[at].question if is_question else self._listed[at].task
            name = item.number or (item.text if isinstance(item, Question) else item.title)
            for cell in cells:
                if len(cell) > LONGEST:
                    self._give(meant, Passage(cell, block.under, derived=True))
            if not is_question:
                for said in said_when_reopened(row.text(*TITLE)):
                    self._give(meant, Passage(said, block.under, derived=True))
        used = {row.column(*names) for names in known}
        extras = [
            f"{plain(title)}: {cell}"
            for at, (title, cell) in enumerate(zip(titles, cells, strict=False))
            if at not in used and not is_blank(cell)
        ]
        if beyond := [cell for cell in cells[len(titles) :] if not is_blank(cell)]:
            extras += beyond
            self._tear(self._names.numbered(meant.number) if isinstance(meant, Plan) else meant)
        extras += self._lost(line, cells, used)
        extras += self._forgotten(meant, titles, cells, used, extras)
        if not extras:
            return
        # Die Nummer in Klammern: Sonst gehörte die Zeile beim nächsten Lesen zur Karte.
        passage = Passage(f"({name}) {'; '.join(extras)}", block.under, derived=True)
        if not isinstance(meant, Plan) and not meant[0] and self._listed[meant[1]].idea:
            self._give(meant, passage)  # Unter „Ideen“ würde daraus sonst eine eigene.
        else:
            self._rest.append(passage)

    def _tear(self, owner: _Owner) -> None:
        is_question, at = owner
        if is_question:
            self._asked[at] = replace(self._asked[at], torn=True)
        else:
            self._listed[at] = replace(self._listed[at], torn=True)

    def _lost(self, line: str, cells: Sequence[str], used: set[int | None]) -> Iterator[str]:
        """Was `plain` weglässt: Durchgestrichenes, Ziele von Links und Kommentare."""
        for at, cell in enumerate(cells):
            if at in used:
                yield from (struck[0] for struck in _STRUCK.finditer(cell))
                for link in _LINKED.finditer(cell):
                    if not _is_named(link, cell):
                        yield link[1].strip()
        yield from self._veiled.hidden_in(line)

    def _forgotten(
        self,
        meant: _Owner | Plan,
        titles: Sequence[str],
        cells: Sequence[str],
        used: set[int | None],
        extras: Iterable[str],
    ) -> Iterator[str]:
        """Zur Sicherheit: Fehlt bis hierher ein Wort aus einer verstandenen Zelle, bleibt sie ganz
        in der Datei."""
        if isinstance(meant, Plan):
            item, owner = meant, self._names.numbered(meant.number)
        else:
            owner = meant
            item = self._asked[owner[1]].question if owner[0] else self._listed[owner[1]].task
        passages = (self._asked[owner[1]] if owner[0] else self._listed[owner[1]]).passages
        said = _bare_words(
            " ".join((str(astuple(replace(item, source=""))), *extras, *(p.text for p in passages)))
        )
        for at, (title, cell) in enumerate(zip(titles, cells, strict=False)):
            missing = _bare_words(without_reopened(_without_named(cell))) - said
            if at in used and missing and not says_nothing(cell):
                yield f"{plain(title)}: {cell}"


class _Names:
    """Findet, von welcher Aufgabe oder Frage ein Text oder eine Überschrift spricht."""

    def __init__(self, listed: Sequence[Listed], asked: Sequence[Asked]) -> None:
        self._numbers: dict[str, _Owner] = {}
        self._titles: dict[tuple[str, ...], _Owner] = {}
        # Rückwärts: Gibt es eine Nummer zweimal, gilt die Aufgabe, die noch offen ist.
        for at, each in reversed(tuple(enumerate(listed))):
            self._titles[_named_as(each.task.title)] = (False, at)
            if each.task.number:
                self._numbers[each.task.number.casefold()] = (False, at)
        for at, each in reversed(tuple(enumerate(asked))):
            if each.question.number:
                self._numbers[each.question.number.casefold()] = (True, at)
        self._title_of: dict[_Owner, tuple[str, ...]] = {
            **{(False, at): _named_as(each.task.title) for at, each in enumerate(listed)},
            **{(True, at): _named_as(each.question.text) for at, each in enumerate(asked)},
        }
        known = "|".join(sorted(map(re.escape, self._numbers), key=len, reverse=True))
        self._leading = re.compile(
            rf"{_CALLED}(?P<number>{known})(?!\w|[.:–-]\w)(?P<after>\s*[:.)–—-]?)", re.IGNORECASE
        )

    def numbered(self, number: str) -> _Owner:
        return self._numbers[number.casefold()]

    def in_heading(self, title: str) -> _Owner | None:
        return self._titles.get(_named_as(title)) or self._named(title)

    def is_only_name(self, title: str, owner: _Owner) -> bool:
        """Ob eine Überschrift nur Nummer und Titel nennt: „Zu 5a: Laterne auf dem Leuchtturm“."""
        found = self._leading.match(title.strip())
        said = _named_as(title.strip()[found.end() :] if found else title)
        return said in ((), self._title_of.get(owner, ()))

    def leading(self, text: str) -> _Owner | None:
        """„5a: …“, „**5a:** …“, „Zu 5a: …“ oder „Aufgabe 12 …“ am Anfang eines Absatzes."""
        first = MARKER.sub("", text, count=1).partition("\n")[0]
        if lead := BOLD_START.match(first):
            first = lead[2] + (":" if lead[3].startswith(":") else "") + " " + lead[3].lstrip(":")
        return self._named(first)

    def _named(self, text: str) -> _Owner | None:
        found = self._leading.match(text.strip()) if self._numbers else None
        if found is None:
            return None
        owner = self._numbers[found["number"].casefold()]
        rest = _named_as(text.strip()[found.end() :])
        title = self._title_of.get(owner, ())
        # „4. Fertig“ und „2 Leute“ meinen keine Aufgabe, „4: …“ und „Aufgabe 4 …“ schon.
        clear = found["said"] or found["after"].strip() == ":" or not found["number"].isdigit()
        return owner if clear or (title and rest[: len(title)] == title) else None


def _rows_of(block: _Block) -> Iterator[Row]:
    return rows([unveiled(line) for line in (*block.header, *block.lines)])


def _with_title(row: Row) -> Row:
    """Unter „Ideen“ heißt die Spalte oft auch so."""
    header = tuple(
        words(TITLE[0]) if title[:1] in (("idee",), ("idea",)) else title for title in row.header
    )
    return replace(row, header=header)


def _said_beyond(row: Row, plan: Plan) -> str:
    """Was in `Wer | Läuft | Danach` außer der Nummer steht."""
    running, then = row.raw("Läuft"), row.raw("Danach")  # kein Text: ebenso.
    german = any(title[:1] in (("laeuft",), ("danach",)) for title in row.header)
    now, later = ("Läuft", "Danach") if german else ("Running", "Next")  # kein Text: ebenso.
    parts: list[str] = []
    if words(running) not in (words(plan.number), words(plan.title)):
        parts.append(f"{now}: {running}")
    if not says_nothing(then):
        parts.append(f"{later}: {then}")
    return "\n".join(parts)


def _is_named(link: re.Match[str], cell: str) -> bool:
    """„[KRAN.md](../spiel/KRAN.md)“: Das Ziel sagt nichts Neues."""
    return link[1].strip(" <>").rpartition("/")[2] in plain(cell)


def _named_as(title: str) -> tuple[str, ...]:
    """Zum Vergleichen von Titeln. „Wieder offen“ steht nur in der Tabelle dabei."""
    return words(without_reopened(title))


def _without_named(cell: str) -> str:
    return _LINKED.sub(lambda link: "" if _is_named(link, cell) else link[0], cell)


def _bare_words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+", html.unescape(text).casefold()))


def is_blank(cell: str) -> bool:
    return not cell.strip(DASHES)


def _is_name_of_file(head: _Head) -> bool:
    return head.level == 1 and words(head.title)[:1] in (("aufgaben",), ("tasks",))


def is_known(title: str) -> bool:
    return (
        title in TEXTS.values()
        or IDEAS.heads(title)
        or any(chapter.heads(title) for chapter in CHAPTERS)
    )


def _unquoted(text: str) -> str:
    """So gibt das Büro Texte aus: als Zitat, damit nichts darin die Datei durcheinanderbringt."""
    lines = text.split("\n")
    if not all(_QUOTED.match(line) for line in lines if line.strip()):
        return text
    return "\n".join(_QUOTED.sub("", line, count=1) for line in lines).replace("<\\!--", "<!--")


def _first_sentence(text: str) -> str:
    first = _SENTENCE_END.split(" ".join(MARKER.sub("", text, count=1).split()), maxsplit=1)[0]
    return first.rstrip(".:")
