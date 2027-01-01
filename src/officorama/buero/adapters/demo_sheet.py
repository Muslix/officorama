"""`AUFGABEN.md` und `ABLAUF.md` der Vorführung. Hängt noch nichts am Board, stehen dort dieselben
Aufgaben wie im Drehbuch, auch in seiner Sprache, samt Abschnitten und Spalten."""

from collections.abc import Callable
from dataclasses import replace
from datetime import datetime
from pathlib import Path

from officorama.buero.adapters.demo_script import Script
from officorama.buero.domain.readings import Offices, Teams
from officorama.buero.domain.returning import as_reference
from officorama.shared.language import Language
from officorama.team.application.sheet import TaskSheet
from officorama.team.domain.rule_files import PROCEDURE_FILE, TASK_FILE, RuleFile
from officorama.team.domain.team import OldRules, Team

SHEET = Path(__file__).parents[4] / "vorfuehrung" / "AUFGABEN.md"
PROCEDURE = SHEET.with_name("ABLAUF.md")


class DemoSheets:
    def __init__(
        self,
        script: Script,
        now: Callable[[], datetime],
        language: Language = Language.GERMAN,
    ) -> None:
        german = language is Language.GERMAN
        self._path = SHEET if german else SHEET.with_suffix(f".{language}.md")
        procedure = PROCEDURE if german else PROCEDURE.with_suffix(f".{language}.md")
        self._procedure = RuleFile(PROCEDURE_FILE, procedure.read_text(encoding="utf-8"))
        self._language = language
        self._now = now
        self._moved = {row.folder: row.board is not None for row in script.offices if row.team}

    def read(self, folder: str) -> TaskSheet | None:
        moved = self._moved.get(folder)
        if moved is None:
            return None
        text = as_reference((), self._language) if moved else self._path.read_text(encoding="utf-8")
        return TaskSheet(text, self._now())

    def beside(self, teams: Teams, offices: Offices) -> Teams:
        """Die Teams, wie das Büro sie aus den Dateien läse, mit diesen Texten."""
        texts = {office.id: self.read(office.folder) for office in offices}
        files = {office.id: self.rule_files.read(office.folder) for office in offices}
        return {
            office: replace(
                _holding(team, texts.get(office)), rules=OldRules(files.get(office, ()))
            )
            for office, team in teams.items()
        }

    @property
    def rule_files(self) -> DemoRules:
        return DemoRules(self)

    def rules(self, folder: str) -> tuple[RuleFile, ...]:
        sheet = self.read(folder)
        return (self._procedure, RuleFile(TASK_FILE, sheet.text)) if sheet else ()


class DemoRules:
    """Dieselben Dateien, wie sie das Übernehmen der Arbeitsregeln liest."""

    def __init__(self, sheets: DemoSheets) -> None:
        self._sheets = sheets

    def read(self, folder: str) -> tuple[RuleFile, ...]:
        return self._sheets.rules(folder)


def _holding(team: Team, sheet: TaskSheet | None) -> Team:
    if sheet is None:
        return team
    return replace(team, leftover=replace(team.leftover, sheet=sheet.text))
