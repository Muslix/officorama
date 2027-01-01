"""Woher die Übernahme der Arbeitsregeln die Dateien bekommt: aus dem Projekt, in der Vorführung
erfunden."""

from typing import Protocol

from officorama.team.domain.rule_files import RuleFile


class RuleSource(Protocol):
    def read(self, folder: str) -> tuple[RuleFile, ...]:
        """`folder` ist der eines Büros. Nur, was es gibt. Wirft `SheetUnreadableError`."""
        ...
