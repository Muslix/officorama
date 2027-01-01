"""Vorlagen für den ersten Auftrag, die der Nutzer selbst gespeichert hat (docs/spec.md, 8).

Die fertigen, etwa „Ideen sammeln“, kennt nur die Seite: Hier käme davon nichts an als ihr Text.
"""

import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from officorama.shared.language import Sentence, sentence
from officorama.steuerung.domain.models import ModelChoice
from officorama.steuerung.domain.post import LONGEST_TEXT, text_length
from officorama.team.domain.founding import accepted

MOST_TEMPLATES = 12
LONGEST_NAME = 40


class TemplateRefusedError(Exception):
    """Damit geht es nicht. `why` steht so in der Oberfläche."""

    def __init__(self, why: Sentence) -> None:
        super().__init__(why)
        self.why = why


@dataclass(frozen=True, slots=True)
class Template:
    name: str
    role: str
    model: ModelChoice
    task: str


type Templates = tuple[Template, ...]


def fitting(task: str) -> str:
    """Ein erster Auftrag, wie er in den Briefkasten geht; leer, wenn es keinen gibt."""
    text = task.strip()
    if text_length(text) > LONGEST_TEXT:
        raise TemplateRefusedError(sentence("template.task_too_long", longest=LONGEST_TEXT))
    return text


def kept(templates: Templates, template: Template, before: str | None = None) -> Templates:
    """Mit `template` statt der, die bisher `before` heißt; ohne `before` ist es eine neue."""
    new = _checked(template)
    if before is not None and all(each.name != before for each in templates):
        raise TemplateRefusedError(sentence("template.unknown", name=before))
    if any(
        each.name.casefold() == new.name.casefold() and each.name != before for each in templates
    ):
        raise TemplateRefusedError(sentence("template.exists", name=new.name))
    if before is not None:
        return tuple(new if each.name == before else each for each in templates)
    if len(templates) >= MOST_TEMPLATES:
        raise TemplateRefusedError(sentence("template.too_many", most=MOST_TEMPLATES))
    return (*templates, new)


def without(templates: Templates, name: str) -> Templates:
    return tuple(each for each in templates if each.name != name)


def with_role_names(templates: Templates, called: Callable[[str], str]) -> Templates:
    """Mit den Namen, die die Rollen heute haben."""
    return tuple(replace(each, role=called(each.role)) for each in templates)


def legible(templates: Iterable[Template]) -> Templates:
    """Was in einer von Hand geschriebenen Datei zu gebrauchen ist."""
    good: Templates = ()
    for template in templates:
        try:
            good = kept(good, template)
        except TemplateRefusedError:
            continue
    return good


def _checked(template: Template) -> Template:
    letters = (" " if unicodedata.category(c).startswith("C") else c for c in template.name)
    name = " ".join("".join(letters).split())
    if not name:
        raise TemplateRefusedError(sentence("template.no_name"))
    if len(name) > LONGEST_NAME:
        raise TemplateRefusedError(sentence("template.name_too_long", longest=LONGEST_NAME))
    role = accepted(template.role)
    if role is None:
        raise TemplateRefusedError(sentence("template.no_such_role"))
    task = fitting(template.task)
    if not task:
        raise TemplateRefusedError(sentence("template.no_task"))
    return replace(template, name=name, role=role, task=task)
