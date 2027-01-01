"""Hält die lesbare Kopie im Projekt auf dem Stand des Boards, wo der Nutzer das will."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from threading import Lock

from officorama.board.application.readable import as_markdown
from officorama.board.domain.refusals import BoardError
from officorama.board.ports.paper import Paper
from officorama.board.ports.store import Reader
from officorama.shared.language import Language, Sentence, sentence, speaking


@dataclass(frozen=True, slots=True)
class Project:
    office: str
    name: str
    folder: str
    language: Language = Language.GERMAN
    """In ihr steht die Kopie dort."""


class Copying:
    """Aus jedem Thread."""

    def __init__(self, store: Reader, paper: Paper) -> None:
        self._store = store
        self._paper = paper
        self._lock = Lock()
        self._texts: dict[Project, tuple[int, str, bool]] = {}
        """Je Projekt der Stand, die Kopie davon und ob nichts daran hing."""

    def write(self, project: Project) -> None:
        """Wirft `BoardError`, etwa wenn dort eine fremde Datei liegt."""
        with self._lock:
            self._write(project, self._store.changes().get(project.office, 0))

    def refresh(self, projects: Iterable[Project]) -> Mapping[str, Sentence]:
        """Alle paar Sekunden gefragt. Schreibt nur, wo sich etwas geändert hat, und nennt je Büro,
        warum die Kopie nicht die des Büros ist.

        Wirft `BoardError`, wenn das Board selbst nicht lesbar ist.
        """
        with self._lock:
            wanted, problems = tuple(projects), dict[str, Sentence]()
            changes = self._store.changes() if wanted else dict[str, int]()
            self._texts = {each: text for each, text in self._texts.items() if each in wanted}
            for project in wanted:
                try:
                    self._write(project, changes.get(project.office, 0))
                except BoardError as error:
                    problems[project.office] = error.problem
            return problems

    def _write(self, project: Project, change: int) -> None:
        say = speaking(project.language)
        known = self._texts.get(project)
        if known is None or known[0] != change:
            text = as_markdown(self._store, project.office, project.name, say)
            self._texts[project] = known = (change, text, self._is_empty(project.office))
        hint = say(sentence("copy.hint"))
        self._paper.put(project.folder, known[1], hint=hint, empty=known[2])

    def _is_empty(self, office: str) -> bool:
        """Übergaben allein zählen nicht: Ist `board.db` weg, kommt oft zuerst eine, und die Kopie
        hat noch den letzten Stand."""
        with self._store.reading(office) as sheet:
            items = sheet.contents().items.keys() - {*sheet.laid_aside()}
            return not items and not sheet.observations() and not sheet.commissions()
